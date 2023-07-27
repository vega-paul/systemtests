import json
import logging
import time
from typing import List, Optional
import uuid
import grpc
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToDict
from google.protobuf.json_format import MessageToJson

import settings
from modules import exceptionHandler
from decorators import timefunc
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.utils import utils, tendermint
from modules.walletMod import walletsMod
from modules.apiMod import apiMod
from data_node.api.v2 import trading_data_pb2 as trd_v2
from modules.lpMod.liqProvMod import LiquidityProvider
from vega import vega_pb2 as vega
from vega.commands.v1 import commands_pb2 as cmd
from settings import (
    sideDict,
    tifDict,
    orderTypeDict,
    peggOrdRef,
    busEventTypeDict,
    statusDict,
    orderErrorDict,
    stopOrderExpiryStrategyDict,
)

last_order_ref = None
last_order_time = None

api = apiMod.get_api()
liq_prov = LiquidityProvider()


def process_wallet_response(wallet_response:dict, tx_expected_err=None):
    txhash = wallet_response.get("txHash", None)

    if txhash is not None:
        transaction_result = utils.find_failed_transaction_by_hash(txhash, timeout=3)
    else:
        transaction_result = {}

    if tx_expected_err is not None:
        assert tx_expected_err in transaction_result, f"Found txHash and expected {tx_expected_err} in transaction result {transaction_result}"
    else:
        failure = json.loads(transaction_result).get("failure", None)
        assert failure is not None, f"Transaction result {failure=}"
    return txhash




def limit_order_submit(
    context,
    market,
    side,
    price,
    trader,
    tforce,
    size=1,
    expireInSecs=None,
    confirm_order=True,
    confirm_datanode=False,
    ord_ref=None,
    already_scaled=False,
    confirm_status=True,
    reason=None,
    tx_err=None,
    return_request_command=False,
    return_epoch=False,
    post_only: bool = False,
    reduce_only: bool = False,
):
    # check and convert price and size in case set to exponential
    pubkey = context["pubkeys"][trader]
    ord_id = None
    if ord_ref is None:
        ord_ref = f"{context['current_test_name']}-{str(uuid.uuid4())[:8]}"
    else:
        if ord_ref in context["current_test_name"]:
            raise AssertionError(
                f"Cannot submit order with reference partially matching testId - pls choose a unique order reference"
            )
    expiresAt = 0
    if expireInSecs:
        if isinstance(expireInSecs, int):
            expiresAt = int(api.grpc_stub_trd_data_v2.GetVegaTime(Empty()).timestamp) + int(expireInSecs) * 1000000000
        else:
            expiresAt = int(expireInSecs)

    if not already_scaled:
        precision_size = marketsTrading.apply_position_precision(market, size)
        precision_price = marketsTrading.apply_market_precision(market, price)
    else:
        precision_price = price
        precision_size = size

    req = {
        "orderSubmission": {
            "marketId": market,
            "price": str(precision_price),
            "size": str(precision_size),
            "side": sideDict.get(side)["Val"],
            "timeInForce": tifDict.get(tforce)["Val"],
            "expiresAt": expiresAt,
            "type": orderTypeDict.get("Limit")["Val"],
            "reference": ord_ref,
            "post_only": post_only,
            "reduce_only": reduce_only,
        }
    }
    if return_request_command:
        return req
    logging.info(f"Submitting Limit order with ref: {ord_ref} {req}")
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    epoch_seq = networkMod.getEpochData().epoch.seq
    # if "txHash" not in wallet_response:
    #     assert not confirm_order, f"Unexpected error for order: {wallet_response}"
    #     logging.info(f"txHash not in wallet_response: {wallet_response=}")
    #     return wallet_response
    #
    # err_msg = utils.find_failed_transaction_by_hash(wallet_response["txHash"])
    # if tx_err:
    #     assert tx_err in err_msg, f"Order submission error: {err_msg=}"
    #     if not continue_on_tx_err:
    #         return ord_ref
    # else:
    #     assert err_msg == "", f"Order submission error: {err_msg=}"
    # txHash = wallet_response["txHash"]
    txHash = walletsMod.verify_wallet_response(wallet_response, tx_err)
    if confirm_order and not tx_err:
        logging.info(f"Confirming limit order {ord_ref}")
        try:
            ord_id = find_and_verify_order_event(
                context,
                market=market,
                trader=trader,
                size=precision_size,
                side=side,
                price=precision_price,
                ordRef=ord_ref,
                tforce=tforce,
                ordtype="Limit",
                already_scaled=True,
                status=confirm_status,
                reason=reason,
                post_only=post_only,
                reduce_only=reduce_only,
            )
        except Exception as e:
            if "Could not find expected order event" in str(e):
                trace_missing_order(ord_ref, pubkey, txHash)
            raise
        if ord_id in [None, False]:
            trace_missing_order(ord_ref, pubkey, txHash)
            logging.info(f"Could not find order in event stream. Checking to see if it can be found via API:")
            order = Get_Order_ByRef(ord_ref)
            raise AssertionError(
                f"Could not find expected order event in event log by ID. Finding by order reference found: {order}"
            )
        if return_epoch:

            return_params = ord_ref, ord_id, epoch_seq
        else:
            return_params = ord_ref, ord_id
    else:
        return_params = wallet_response
    if confirm_datanode:
        Get_Order_ByRef(ord_ref)
    else:
        set_last_order(ord_ref)
    return return_params


def trace_missing_order(ord_ref, pubkey, txHash):
    """Attempts to trace a missing order to provide additional information for diagnostics."""
    logging.info(f"Could not find order ref {ord_ref} in event stream. Checking to see if it can be found via API...")
    try:
        Get_Order_ByRef(ord_ref)
    except:
        logging.info(
            "Nope! For additional info, just dumping all orders by this party, in case that sheds any light..."
        )
        logging.info(f"This party has the following orders: {GetOrdersByParty(pubkey)}")
        logging.info(f"Checking the original transaction hash in tendermint to see if it knows about it...")
        tendermint.transaction_verify(txHash)
        raise


def market_order_submit(
    context,
    market,
    side,
    trader,
    tforce,
    size=1,
    confirm_order=True,
    confirm_status=None,
    confirm_datanode=False,
    already_scaled=False,
    reduce_only=False,
    error_msg=None,
    ord_ref=None,
):
    pubkey = context["pubkeys"][trader]
    ord_ref = f"{context['current_test_name']}-{str(uuid.uuid4())[:8]}" if ord_ref is None else ord_ref

    if not already_scaled:
        precision_size = marketsTrading.apply_position_precision(market, size)
    else:
        precision_size = size

    submission = cmd.OrderSubmission(market_id=market)
    submission.type = orderTypeDict.get("Market")["Val"]
    submission.time_in_force = tifDict.get(tforce)["Val"]
    submission.side = sideDict.get(side)["Val"]
    submission.size = int(precision_size)
    submission.reference = ord_ref
    submission.reduce_only = reduce_only
    req = {"orderSubmission": MessageToDict(submission, including_default_value_fields=True)}
    logging.info(f"Submitting market order with ref: {ord_ref} {req}")
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    txHash = walletsMod.verify_wallet_response(wallet_response, error_msg)
    # if "transactionHash" not in wallet_response:
    #     return wallet_response
    #
    # txHash = wallet_response["transactionHash"]
    if not error_msg:
        ord_id = None
        if confirm_order:
            ord_id = find_and_verify_order_event(
                context,
                market=market,
                trader=trader,
                size=precision_size,
                side=side,
                ordRef=ord_ref,
                tforce=tforce,
                ordtype="Market",
                already_scaled=True,
                status=confirm_status,
            )
            if ord_id in [None, False]:
                trace_missing_order(ord_ref, pubkey, txHash)
                raise AssertionError(f"Could not find order in event stream. See logs for details: {ord_ref}")
        if confirm_datanode:
            Get_Order_ByRef(ord_ref)
        else:
            set_last_order(ord_ref)
        return ord_ref, ord_id


def set_last_order(ord_ref):
    global last_order_ref
    global last_order_time
    # Use this to work out if data-node has updated. Helps us decide if we've cancelled all orders on a market
    last_order_ref = ord_ref
    last_order_time = time.time()


def pegged_order_submit(
    context,
    market=None,
    size=1,
    side=None,
    trader=None,
    tforce=None,
    expireInSecs=None,
    pegRef=None,
    pegOffset=None,
    confirm_order=True,
    confirm_status=None,
    confirm_datanode=False,
    ord_ref=None,
    ordtype="Limit",
    error_msg=None,
):
    pubkey = context["pubkeys"][trader]
    ord_id = None

    precision_offset_price = marketsTrading.apply_market_precision(market, pegOffset)
    precision_size = marketsTrading.apply_position_precision(market, size)

    if ord_ref is None:
        ord_ref = f"{context['current_test_name']}-{str(uuid.uuid4())[:8]}"
    submission = cmd.OrderSubmission(market_id=market)
    submission.type = orderTypeDict.get(ordtype)["Val"]
    submission.time_in_force = tifDict.get(tforce)["Val"]
    submission.side = sideDict.get(side)["Val"]
    submission.size = int(precision_size)
    submission.reference = ord_ref
    submission.pegged_order.reference = peggOrdRef.get(pegRef)["Val"]
    submission.pegged_order.offset = str(precision_offset_price)

    if expireInSecs:
        if isinstance(expireInSecs, int):
            submission.expires_at = (
                int(api.grpc_stub_trd_data_v2.GetVegaTime(Empty()).timestamp) + int(expireInSecs) * 1000000000
            )
        else:
            submission.expires_at = int(expireInSecs)

    req = {"orderSubmission": MessageToDict(submission, including_default_value_fields=True)}
    logging.info(f"Submitting Pegged order with ref: {ord_ref} {req}")
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    txHash = walletsMod.verify_wallet_response(wallet_response, error_msg)
    #
    # if "txHash" not in wallet_response:
    #     if confirm_order:
    #         raise AssertionError(f"Error submitting pegged order. Wallet returned: {wallet_response}")
    #     return wallet_response
    #
    # txHash = wallet_response["txHash"]
    # tx_error = utils.find_failed_transaction_by_hash(txHash)
    # if error_msg:
    #     assert len(tx_error) > 0, f"Cant find event failed transaction result for {txHash}"
    #     assert (
    #         error_msg in json.loads(tx_error)["transactionResult"]["failure"]["error"]
    #     ), f"Error message mismatch {error_msg} in {tx_error}"
    # else:
    #     assert tx_error == "", f"Order submission error: {tx_error=}"

    if not error_msg:
        if confirm_order:
            logging.info(f"Confirming pegged order {ord_ref}")
            try:
                ord_id = find_and_verify_order_event(
                    context,
                    market=market,
                    trader=trader,
                    size=precision_size,
                    pegOrdRef=pegRef,
                    pegOrdOff=precision_offset_price,
                    ordRef=ord_ref,
                    tforce=tforce,
                    ordtype=ordtype,
                    status=confirm_status,
                    already_scaled=True,
                )
            except Exception as e:
                if "Could not find expected order event" in str(e):
                    trace_missing_order(ord_ref, pubkey, txHash)
                raise

            assert ord_id is not None, f"Unable to confirm pegged order from events after retries"
            return_params = ord_ref, ord_id
        else:
            return_params = ord_ref
        if confirm_datanode:
            Get_Order_ByRef(ord_ref)
        else:
            set_last_order(ord_ref)
        return return_params


def iceberg_order_submit(
    context,
    market=None,
    size=1,
    side=None,
    trader=None,
    tforce=None,
    expireInSecs=None,
    pegRef=None,
    confirm_order=True,
    confirm_status=None,
    confirm_datanode=False,
    ord_ref=None,
    ordtype="Limit",
    error_msg=None,
    wallet_error_msg=None,
    peak_size=None,
    minimum_visible_size=None,
    already_scaled=False,
    price=None,
    post_only: bool = False,
    reduce_only: bool = False,
):
    pubkey = context["pubkeys"][trader]
    ord_id = None

    if not already_scaled:
        precision_price = marketsTrading.apply_market_precision(market, price)
        precision_size = marketsTrading.apply_position_precision(market, size)
        precision_peak_size = marketsTrading.apply_position_precision(market, peak_size)
        precision_minimum_visible = marketsTrading.apply_position_precision(market, minimum_visible_size)
    else:
        precision_price = price
        precision_size = size
        precision_peak_size = peak_size
        precision_minimum_visible = minimum_visible_size

    if ord_ref is None:
        ord_ref = f"{context['current_test_name']}-{str(uuid.uuid4())[:8]}"
    submission = cmd.OrderSubmission(market_id=market)
    submission.type = orderTypeDict.get(ordtype)["Val"]
    submission.time_in_force = tifDict.get(tforce)["Val"]
    submission.side = sideDict.get(side)["Val"]
    submission.size = precision_size
    submission.reference = ord_ref
    try:
        submission.iceberg_opts.peak_size = precision_peak_size
        submission.iceberg_opts.minimum_visible_size = precision_minimum_visible
    except ValueError as e:
        assert wallet_error_msg in str(e)
        return None, None
    submission.price = str(precision_price)
    submission.post_only = post_only
    submission.reduce_only = reduce_only

    if expireInSecs:
        if isinstance(expireInSecs, int):
            submission.expires_at = (
                int(api.grpc_stub_trd_data_v2.GetVegaTime(Empty()).timestamp) + int(expireInSecs) * 1000000000
            )
        else:
            submission.expires_at = int(expireInSecs)

    req = {"orderSubmission": MessageToDict(submission, including_default_value_fields=True)}
    logging.info(f"Submitting iceberg order with ref: {ord_ref} {req}")
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    txHash = walletsMod.verify_wallet_response(wallet_response, wallet_error_msg)
    #
    # if wallet_error_msg:
    #     assert wallet_error_msg in wallet_response
    #     return False, False
    # if "txHash" not in wallet_response:
    #     if confirm_order:
    #         raise AssertionError(f"Error submitting iceberg order. Wallet returned: {wallet_response}")
    #     return wallet_response
    #
    # txHash = wallet_response["txHash"]
    # tx_error = utils.find_failed_transaction_by_hash(txHash)
    # if error_msg:
    #     assert len(tx_error) > 0, f"Cant find event failed transaction result for {txHash}"
    #     assert (
    #         error_msg in json.loads(tx_error)["transactionResult"]["failure"]["error"]
    #     ), f"Error message mismatch {error_msg} in {tx_error}"
    # else:
    #     assert tx_error == "", f"Order submission error: {tx_error=}"

    if not wallet_error_msg:
        if confirm_order:
            logging.info(f"Confirming iceberg order {ord_ref}")
            try:
                ord_id = find_and_verify_order_event(
                    context,
                    market=market,
                    trader=trader,
                    size=precision_size,
                    pegOrdRef=pegRef,
                    ordRef=ord_ref,
                    tforce=tforce,
                    ordtype=ordtype,
                    status=confirm_status,
                    already_scaled=True,
                    post_only=post_only,
                    reduce_only=reduce_only,
                )
            except Exception as e:
                if "Could not find expected order event" in str(e):
                    trace_missing_order(ord_ref, pubkey, txHash)
                raise

            assert ord_id is not None, f"Unable to confirm iceberg order from events after retries"
            return_params = ord_ref, ord_id
        else:
            return_params = ord_ref
        if confirm_datanode:
            Get_Order_ByRef(ord_ref)
        else:
            set_last_order(ord_ref)
        return return_params


def stop_order_submit(
    falls_below=True,
    rises_above=True,
    falls_below_expiry_strategy="Cancel",
    falls_below_trailing_percent=0.5,
    falls_below_price=None,
    rises_above_expiry_strategy="Cancel",
    rises_above_trailing_percent=0.5,
    rises_above_price=None,
    market_id=None,
    size=1,
    side=None,
    trader=None,
    tforce=None,
    expire_in_secs=0,
    confirm_status="Pending",
    confirm_datanode=True,
    ord_ref=None,
    ordtype="Limit",
    error_msg=None,
    wallet_error_msg=None,
    already_scaled=False,
    price=None,
    post_only: bool = False,
    reduce_only: bool = False,
):
    pubkey = settings.context["pubkeys"][trader]

    if falls_below:
        if falls_below_trailing_percent is None and falls_below_price is None:
            assert False, f"Both training percentage and price can't be None, please provide one of the values."

    if rises_above:
        if rises_above_trailing_percent is None and rises_above_price is None:
            assert False, f"Both training percentage and price can't be None, please provide one of the values."

    if not already_scaled:
        precision_price = marketsTrading.apply_market_precision(market_id, price)
        precision_size = marketsTrading.apply_position_precision(market_id, size)
        precision_rises_above_price = marketsTrading.apply_position_precision(market_id, rises_above_price)
        precision_falls_below_price = marketsTrading.apply_position_precision(market_id, falls_below_price)
    else:
        precision_price = price
        precision_size = size
        precision_rises_above_price = rises_above_price
        precision_falls_below_price = falls_below_price

    if ord_ref is None:
        ord_ref = settings.get_default_order_ref()

    expires_at = int(api.grpc_stub_trd_data_v2.GetVegaTime(Empty()).timestamp) + int(expire_in_secs) * 1000000000

    submission = cmd.StopOrdersSubmission()

    if rises_above:
        if expire_in_secs != 0:
            submission.rises_above.expires_at = expires_at
            submission.rises_above.expiry_strategy = stopOrderExpiryStrategyDict.get(rises_above_expiry_strategy)["Val"]
        if rises_above_price is not None:
            submission.rises_above.price = str(precision_rises_above_price)
        else:
            submission.rises_above.trailing_percent_offset = str(rises_above_trailing_percent)

        submission.rises_above.order_submission.type = orderTypeDict.get(ordtype)["Val"]
        submission.rises_above.order_submission.time_in_force = tifDict.get(tforce)["Val"]
        submission.rises_above.order_submission.market_id = market_id
        submission.rises_above.order_submission.side = sideDict.get(side)["Val"]
        submission.rises_above.order_submission.size = precision_size
        submission.rises_above.order_submission.reference = f"{ord_ref}-RISES_ABOVE"
        submission.rises_above.order_submission.price = str(precision_price)
        submission.rises_above.order_submission.post_only = post_only
        submission.rises_above.order_submission.reduce_only = reduce_only

    if falls_below:
        if expire_in_secs != 0:
            submission.falls_below.expires_at = expires_at
            submission.falls_below.expiry_strategy = stopOrderExpiryStrategyDict.get(falls_below_expiry_strategy)["Val"]
        if falls_below_price is not None:
            submission.falls_below.price = str(precision_falls_below_price)
        else:
            submission.falls_below.trailing_percent_offset = str(falls_below_trailing_percent)

        submission.falls_below.order_submission.type = orderTypeDict.get(ordtype)["Val"]
        submission.falls_below.order_submission.time_in_force = tifDict.get(tforce)["Val"]
        submission.falls_below.order_submission.market_id = market_id
        submission.falls_below.order_submission.side = sideDict.get(side)["Val"]
        submission.falls_below.order_submission.size = precision_size
        submission.falls_below.order_submission.reference = f"{ord_ref}-FALLS_BELOW"
        submission.falls_below.order_submission.price = str(precision_price)
        submission.falls_below.order_submission.post_only = post_only
        submission.falls_below.order_submission.reduce_only = reduce_only

    req = {"stopOrdersSubmission": MessageToDict(submission, including_default_value_fields=True)}

    logging.info(f"Submitting stop order with ref: {ord_ref} {req}")
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(settings.context, trader, req)
    _ = walletsMod.verify_wallet_response(wallet_response, wallet_error_msg)
    #
    # if wallet_error_msg:
    #     assert wallet_error_msg in wallet_response
    #     return False, False
    # if "txHash" not in wallet_response:
    #     if confirm_order:
    #         raise AssertionError(f"Error submitting stop order. Wallet returned: {wallet_response}")
    #     return wallet_response
    #
    # txHash = wallet_response["txHash"]
    # tx_error = utils.find_failed_transaction_by_hash(txHash)
    # if error_msg:
    #     assert len(tx_error) > 0, f"Cant find event failed transaction result for {txHash}"
    #     assert (
    #         error_msg in json.loads(tx_error)["transactionResult"]["failure"]["error"]
    #     ), f"Error message mismatch {error_msg} in {tx_error}"
    # else:
    #     assert tx_error == "", f"Order submission error: {tx_error=}"

#     if not wallet_error_msg:
#         if confirm_order:
#             logging.info(f"Confirming stop order {ord_ref}")
#             try:
#                 ord_id = find_and_verify_order_event(
#                     settings.context,
#                     market=market_id,
#                     trader=trader,
#                     size=precision_size,
#                     pegOrdRef=pegRef,
#                     ordRef=ord_ref,
#                     tforce=tforce,
#                     ordtype=ordtype,
#                     status=confirm_status,
#                     already_scaled=True,
#                     post_only=post_only,
#                     reduce_only=reduce_only,
#                 )
#             except Exception as e:
#                 if "Could not find expected order event" in str(e):
#                     trace_missing_order(ord_ref, pubkey, txHash)
#                 raise
#
#             assert ord_id is not None, f"Unable to confirm stop order from events after retries"
#             return_params = ord_ref, ord_id
#         else:
#             return_params = ord_ref
#         if confirm_datanode:
#             Get_Order_ByRef(ord_ref)
#         else:
#             set_last_order(ord_ref)
#         return return_params
# =======
#     if wallet_error_msg:
#         assert wallet_error_msg in wallet_response
#         return False, False
#     if "txHash" not in wallet_response:
#         raise AssertionError(f"Error submitting stop order. Wallet returned: {wallet_response}")
#     if error_msg:
#         txHash = wallet_response["txHash"]
#         tx_error = utils.find_failed_transaction_by_hash(txHash)
#         assert len(tx_error) > 0, f"Cant find event failed transaction result for {txHash}"
#         assert (
#             error_msg in json.loads(tx_error)["transactionResult"]["failure"]["error"]
#         ), f"Error message mismatch {error_msg} in {tx_error}"

    ord_refs = []
    ord_ids = []
    if rises_above:
        ord_refs.append(f"{ord_ref}-RISES_ABOVE")

    if falls_below:
        ord_refs.append(f"{ord_ref}-FALLS_BELOW")

    if confirm_datanode:
        stop_orders = get_all_stop_orders(
            status=confirm_status, party_id=pubkey, market_id=market_id, stop_order_ref=ord_ref
        )
        for i in range(len(ord_refs)):
            trigger_direction = ""
            stop_order_found = False
            if "RISES_ABOVE" in ord_refs[i]:
                expiry_strategy = rises_above_expiry_strategy
                trigger_direction = "TRIGGER_DIRECTION_RISES_ABOVE"
                trailing_percent = rises_above_trailing_percent
                trigger_price = precision_rises_above_price
            elif "FALLS_BELOW" in ord_refs[i]:
                expiry_strategy = falls_below_expiry_strategy
                trigger_direction = "TRIGGER_DIRECTION_FALLS_BELOW"
                trailing_percent = falls_below_trailing_percent
                trigger_price = precision_falls_below_price

            for stop_order in stop_orders["orders"]["edges"]:
                if stop_order["node"]["submission"]["reference"] == ord_refs[i]:
                    stop_order_found = True
                    # Get the stop order ID
                    ord_ids.append(stop_order["node"]["stopOrder"]["id"])
                    # Now assert the data
                    assert_stop_order_fields(
                        stop_order=stop_order,
                        expire_in_secs=expire_in_secs,
                        expiry_strategy=expiry_strategy,
                        trigger_direction=trigger_direction,
                        trailing_percent=trailing_percent,
                        trigger_price=trigger_price,
                        status=confirm_status,
                        market_id=market_id,
                        size=precision_size,
                        price=precision_price,
                        side=side,
                        party_id=pubkey,
                        tforce=tforce,
                        ord_ref=ord_refs[i],
                        ordtype=ordtype,
                    )
                    break
            assert stop_order_found, f"Stop Order not found for stop order ref {ord_refs[i]}"

    return ord_refs, ord_ids


def stop_order_cancel(
    market_id=None,
    stop_ord_id=None,
    trader=None,
    confirm_order=True,
    confirm_status="Cancelled",
    confirm_datanode=True,
    error_msg=None,
    wallet_error_msg=None,
):
    submission = cmd.StopOrdersCancellation()

    if market_id is not None:
        submission.market_id = market_id

    if stop_ord_id is not None:
        submission.stop_order_id = stop_ord_id

    req = {"stopOrdersCancellation": MessageToDict(submission, including_default_value_fields=True)}

    logging.info(f"Submitting stop order cancellation request: {req}")
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(settings.context, trader, req)
    # if wallet_error_msg:
    #     assert wallet_error_msg in wallet_response
    #     return False, False
    # if "txHash" not in wallet_response:
    #     if confirm_order:
    #         raise AssertionError(f"Error submitting stop order cancellation. Wallet returned: {wallet_response}")
    #     return wallet_response
    # if error_msg:
    #     txHash = wallet_response["txHash"]
    #     tx_error = utils.find_failed_transaction_by_hash(txHash)
    #     assert len(tx_error) > 0, f"Cant find event failed transaction result for {txHash}"
    #     assert (
    #         error_msg in json.loads(tx_error)["transactionResult"]["failure"]["error"]
    #     ), f"Error message mismatch {error_msg} in {tx_error}"

    if confirm_datanode:
        check_stop_order_by_id_and_status(stop_order_id=stop_ord_id, status=confirm_status)

    return stop_ord_id



def Exception_Pegged_Order_Submit(
    context,
    trader,
    market=None,
    size=None,
    side=None,
    tforce=None,
    ordType=None,
    expireInSecs=None,
    pegRef=None,
    pegOffset=None,
    post_only=False,
    reduce_only=False,
    errMsg=None,
):
    pubkey = context["pubkeys"][trader]
    ord_ref = f"{context['current_test_name']}-{str(uuid.uuid4())[:8]}"
    submission = cmd.OrderSubmission(market_id=market)

    if ordType:
        submission.type = orderTypeDict.get(ordType)["Val"]
    if tforce:
        submission.time_in_force = tifDict.get(tforce)["Val"]
    if side:
        submission.side = sideDict.get(side)["Val"]
    if size:
        submission.size = size
    if pegRef:
        submission.pegged_order.reference = peggOrdRef.get(pegRef)["Val"]
    if pegOffset is not None:
        submission.pegged_order.offset = str(pegOffset)
    if expireInSecs:
        if isinstance(expireInSecs, int):
            submission.expires_at = (
                int(api.grpc_stub_trd_data_v2.GetVegaTime(Empty()).timestamp) + int(expireInSecs) * 1000000000
            )
            # 120000000000
        else:
            submission.expires_at = int(expireInSecs)
    submission.post_only = post_only
    submission.reduce_only = reduce_only
    req = {"orderSubmission": MessageToDict(submission, including_default_value_fields=True)}
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    assert errMsg in wallet_response, f"Unable to find {errMsg} in {wallet_response}"


def cancel_traders_orders(context, traders, timeout=10):
    wait_for_last_order_in_data_node()

    logging.info(f"Cancelling orders for traders - {traders}")
    now = time.time()
    ord_cnt = 0
    active_order_statuses = ["STATUS_ACTIVE", "STATUS_PARKED"]
    for t in traders:
        orders = GetOrdersByParty(context["pubkeys"][t])["orders"]
        logging.info(f"Found these orders to cancel for trader {t} {orders}")
        if len(orders) == 0:
            logging.info(f"No orders found for trader {t}")
        else:
            logging.info(f"Found {len(orders)} for trader {t}. Judge if any need cancelling.")
            for ord in orders:
                if ord["status"] in active_order_statuses:
                    ord_cnt += 1
                    logging.info(f"Cancelling order: {ord['id']}")
                    cancel_order(context, market=ord["marketId"], trader=t, orderId=ord["id"])
                else:
                    logging.info(f"Due to status {ord['status']}, will not cancel order {ord['id']}")

    if ord_cnt>0:
        # Now check data node knows they have been cancelled.
        orders = []
        while time.time() - now <= timeout:
            for t in traders:
                orders.extend(GetOrdersByParty(context["pubkeys"][t])["orders"])
            orders = [o for o in orders if o["status"] in active_order_statuses]
            if len(orders) == 0:
                break
            logging.info("Waiting for confirmation orders have been cancelled.")
            time.sleep(0.1)
            orders = []
        assert len(orders) == 0, f"Could not cancel the following orders: {orders}"
    logging.info(f"Cancel Orders {ord_cnt} processed in {time.time() - now}s")


def wait_for_last_order_in_data_node():
    # Data node can be quite slow picking up on changes. Sadly, it's not easy to reliably work out which order we
    # last sent, to check it appeared in data node, since we often launch orders in multiprocessing pools, and it turns
    # out it's really easy to run into "connection issues" with multiprocessing.Manager to manage the multi fork/process
    # issues, particularly when using pdb, even when following tried/tested methods.
    # https://bugs.python.org/issue43768
    # https://stackoverflow.com/questions/63412864/pythons-multiprocessing-manager-dict-connection-error
    # About the best we can manage, is to look at the last 4-5 orders on the event stream, and wait until data node
    # knows about them.
    # There is technically a tiny window where vega may not have emitted an event yet. It seems the best compromise
    # to expect that in those cases we'd expect tests playing that fast and loose to safely manage their own orders/env.
    # This sequence should cover almost all cases, since almost all existing test code at least waits for the event.
    # There is another alternative where we indiscriminately sleep a few seconds when called, but that seems awful.
    # If the current solution doesn't prove good enough, we should invest more time in tracking across threads.
    orders = utils.scan_events(
        busEventTypeDict.get("Order")["Name"],
        tmout=time.time() + 0.05,  # Just long enough to go once through the loop.
        OnlyFirstOrder=False,  # Find everything
    )
    if len(orders) > 2:
        orders = orders[-2:]
    logging.info(f"Checking that {len(orders)} orders appeared in data node.")
    logging.info(f"Orders to check {orders} - filtering if no reference found (LP orders sometimes)")
    for order in orders:
        logging.info(f"Locating reference in order {order}")
        if "reference" in order:
            o_ref = order.split('"reference":"')[1].split('"')[0]
            Get_Order_ByRef(o_ref, timeout=15)
            logging.info(f"Found order ref: {o_ref}")


@timefunc
def cancel_all_market_orders(context, market, side=None):
    wait_for_last_order_in_data_node()
    if side:
        assert side in ["SIDE_BUY", "SIDE_SELL"]
        logging.info(f"Cancel all applicable orders for {market=} and {side=}")
    else:
        logging.info(f"Cancel all applicable orders for {market=}")

    now = time.time()

    orders = marketsTrading.GetOrdersByMarket(marketId=market)
    if len(orders) == 0:
        logging.info(f"No orders found for market")
        return

    def should_cancel_order(order):
        return (
            (side is None or order["side"] == side)
            and order["partyId"] != "network"
            and order["type"] != "TYPE_NETWORK"
            and order["status"] not in settings.off_book_status
            and order["liquidityProvisionId"] == ""
        )

    logging.info(f"Orders found for market {len(orders)} {orders}")

    orders_to_cancel = [o for o in orders if should_cancel_order(o)]
    logging.info(f"Cancel {len(orders_to_cancel)} relevant orders.")
    traders_cancelled = []
    for ord in orders_to_cancel:
        logging.info(f"Cancelling {ord['id']} status {ord['status']} from {market}")
        trader = utils.inverse_trader_lookup(context, ord["partyId"])
        if trader not in traders_cancelled:
            # Cancel all orders for each trader we find. Might reduce the number of transactions we have to make.
            cancel_order(context, market=ord["marketId"], trader=trader, confirm_cancel=False)
            traders_cancelled.append(trader)

    # Now check all the ones we cancelled were cancelled
    for ord in orders_to_cancel:
        wait_for_order_status(ord["reference"], "STATUS_CANCELLED")

    logging.info(f"Cancel Orders processed in {time.time() - now}s")


def cancel_order_request(
    market=None,
    orderId=None,
) -> cmd.OrderCancellation:
    cancellation = cmd.OrderCancellation()
    if market:
        cancellation.market_id = market
    if orderId:
        order_status = get_order_by_id(orderId)["status"]
        if order_status in settings.off_book_status:
            logging.info(f"Order to cancel is not correct status {order_status}")
            # return False
        cancellation.order_id = orderId
    return cancellation


def cancel_order(context, market=None, trader=None, orderId=None, confirm_cancel=False):
    cancellation = cancel_order_request(market=market, orderId=orderId)

    req = {"orderCancellation": MessageToDict(cancellation, including_default_value_fields=True)}
    logging.info(f"Cancelling order for trader {trader} {req}")
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.debug(f"{wallet_response}")
    assert "txHash" in wallet_response, f"unable to sign cancel order via wallet {wallet_response}"
    if orderId is not None and confirm_cancel:
        order_status = None
        now = time.time()
        while order_status != "STATUS_CANCELLED" and now + 10 > time.time():
            order_status = get_order_by_id(orderId)["status"]
            if order_status == "STATUS_FILLED":
                logging.info(f"Order filled during cancellation {orderId}")
                break
        logging.info(f"Confirmed STATUS_CANCELLED status on data-node")
    else:
        logging.info(f"Did not confirm order cancel status on data-node")
    return


def Exception_Order_Cancellation(context, market=None, trader=None, orderId=None, errMsg=None):
    cancellation = cmd.OrderCancellation()
    if market:
        cancellation.market_id = market
    if orderId:
        cancellation.order_id = orderId

    req = {"orderCancellation": MessageToDict(cancellation, including_default_value_fields=True)}
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    assert errMsg in wallet_response, f"Unable to find {errMsg} in wallet response {wallet_response}"


def Limit_Order_Submit_Exception(
    context,
    market,
    size,
    side,
    price,
    trader,
    tforce,
    errMsg=None,
    expireInSecs=None,
    post_only: bool = False,
    reduce_only: bool = False,
):
    if expireInSecs:
        expires_at = str(
            int(api.grpc_stub_trd_data_v2.GetVegaTime(Empty()).timestamp) + int(expireInSecs) * 1000000000
        )  # 120000000000
    else:
        expires_at = 0
    pubkey = context["pubkeys"][trader]
    ord_ref = f"{context['current_test_name']}-{str(uuid.uuid4())[:8]}"
    req = {
        "orderSubmission": {
            "marketId": market,
            "price": str(price),
            "size": size,
            "side": sideDict.get(side)["Val"],
            "timeInForce": tifDict.get(tforce)["Val"],
            "expiresAt": expires_at,
            "type": orderTypeDict.get("Limit")["Val"],
            "reference": ord_ref,
            "post_only": post_only,
            "reduce_only": reduce_only,
        }
    }

    err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    assert errMsg in err, f"Exception returned {err} does not contain {errMsg}"


def Market_Order_Submit_Exception(
    context,
    market,
    size,
    side,
    tforce,
    trader,
    errMsg=None,
    reduce_only=False,
):
    pubkey = context["pubkeys"][trader]
    ord_ref = f"{context['current_test_name']}-{str(uuid.uuid4())[:8]}"

    submission = cmd.OrderSubmission(market_id=market)
    submission.type = orderTypeDict.get("Market")["Val"]
    submission.time_in_force = tifDict.get(tforce)["Val"]
    submission.side = sideDict.get(side)["Val"]
    submission.size = size
    submission.reference = ord_ref
    submission.reduce_only = reduce_only

    req = {"orderSubmission": MessageToDict(submission, including_default_value_fields=True)}
    err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    assert "txHash" in err, f"Order submission error {err}"
    assert errMsg in err, f"Exception returned {err} does not contain {errMsg}"


def amend_order(
    context,
    market,
    trader,
    orderId,
    price=None,
    sizeDelta=None,
    expireInSecs=None,
    timeInForce=None,
    pegOff=None,
    pegRef=None,
    status="Active",
    reason=None,
    confirm_amendment=True,
    expected_events=None,
    wallet_error_msg=None,
    already_scaled=False
    # Override how many events we expect to have seen on the stream, i.e: Parked > Active
):
    if expireInSecs:
        expires_at = str(
            int(api.grpc_stub_trd_data_v2.GetVegaTime(Empty()).timestamp) + int(expireInSecs) * 1000000000
        )  # 120000000000
    else:
        expires_at = None

    if not already_scaled:
        precision_sizeDelta = marketsTrading.apply_position_precision(market, sizeDelta) or 0
        precision_price = marketsTrading.apply_market_precision(market, price)
        precision_pegOff = marketsTrading.apply_market_precision(market, pegOff)
    else:
        precision_sizeDelta = sizeDelta
        precision_price = price
        precision_pegOff = pegOff

    # find latest version of order to amend
    order_to_amend = get_latest_order_version(orderId)
    assert order_to_amend is not None, f"cant find order {orderId} to amend"

    logging.info(f"Building order amendment request - amending order {orderId}")
    amend = amend_order_request(
        market=market,
        orderId=orderId,
        price=precision_price,
        sizeDelta=precision_sizeDelta,
        expireInSecs=expires_at,
        timeInForce=timeInForce,
        pOff=precision_pegOff,
        pRef=pegRef,
    )
    req = {"orderAmendment": MessageToDict(amend, including_default_value_fields=True)}

    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    walletsMod.verify_wallet_response(wallet_response, wallet_error_msg)

    # if not "txHash" in wallet_response:
    #     logging.info(f"Error amending order: {wallet_response}")
    #
    #     if wallet_error_msg:
    #         assert wallet_error_msg in wallet_response, f"Unable to find {wallet_error_msg} in wallet response"
    #         return
    #
    #     # If we don't want to check error message or confirm the amendment happened, return response to caller.
    #     if not (confirm_amendment or error_msg):
    #         return wallet_response
    #
    # # if error msg supplied lets search for it
    # txHash = wallet_response["txHash"]
    # tx_error = utils.find_failed_transaction_by_hash(txHash)
    # if error_msg:
    #     assert len(tx_error) > 0, f"Cant find event failed transaction result for {txHash}"
    #     assert (
    #         error_msg in json.loads(tx_error)["transactionResult"]["failure"]["error"]
    #     ), f"Error message mismatch {error_msg} in {tx_error}"
    #     if not confirm_amendment:
    #         return orderId
    # else:
    #     assert tx_error == "", f"Order submission error: {tx_error=}"

    if confirm_amendment and not wallet_error_msg:
        new_size = int(order_to_amend["size"])
        if precision_sizeDelta is not None:
            new_size = new_size + int(precision_sizeDelta)
        new_version = int(order_to_amend["version"]) + 1
        found_ref = order_to_amend["reference"]

        ord_id = find_and_verify_order_event(
            context,
            ordRef=found_ref,
            market=market,
            trader=trader,
            price=precision_price,
            size=new_size,
            expiresAt=expires_at,
            tforce=timeInForce,
            pegOrdRef=pegRef,
            pegOrdOff=precision_pegOff,
            amendVer=new_version,
            status=status,
            reason=reason,
            first=not bool(expected_events),
            expected_events=expected_events,
            already_scaled=True,
        )
        assert ord_id not in [None, False], f"Cannot confirm order amendment {orderId}"

        return orderId


def amend_order_request(
    market,
    orderId,
    price=None,
    sizeDelta=None,
    expireInSecs=None,
    timeInForce=None,
    pOff=None,
    pRef=None,
):
    if not orderId:
        assert False, "Order id must be specified"

    amendment = cmd.OrderAmendment(
        market_id=market,
        order_id=orderId,
    )

    if price:
        amendment.price = str(price)
    if sizeDelta:
        sizeDelta = sizeDelta
        amendment.size_delta = sizeDelta
    if timeInForce:
        amendment.time_in_force = tifDict.get(timeInForce)["Val"]
    if expireInSecs:
        amendment.expires_at = int(expireInSecs)
    if pOff:
        amendment.pegged_offset = str(pOff)
    if pRef:
        amendment.pegged_reference = peggOrdRef.get(pRef)["Val"]
    return amendment


def Exception_Amend_Order(
    context,
    market,
    trader,
    orderId,
    errMsg=None,
    price=None,
    sizeDelta=None,
    expireInSecs=None,
    timeInForce=None,
    pegOff=None,
    pegRef=None,
):
    amend = amend_order_request(
        market=market,
        orderId=orderId,
        price=price,
        sizeDelta=sizeDelta,
        expireInSecs=expireInSecs,
        timeInForce=timeInForce,
        pOff=pegOff,
        pRef=pegRef,
    )

    req = {"orderAmendment": MessageToDict(amend, including_default_value_fields=True)}
    logging.info(f"Order Amendment req is {req}")
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    assert errMsg in wallet_response, f"Expected exception does not match actual {wallet_response}"


def create_order_request(
    marketId=None,
    ordType=None,
    side=None,
    size=1,
    tif=None,
    ordRef=None,
    pegOrdRef=None,
    pegOrdOff=None,
    errMsg=None,
    price=None,
) -> cmd.OrderSubmission:
    submission = cmd.OrderSubmission()

    if marketId:
        submission.market_id = marketId
    if ordType:
        submission.type = orderTypeDict.get(ordType)["Val"]
    if side:
        submission.side = sideDict.get(side)["Val"]
        # vega_pb2.Side.Buy
    if ordRef:
        submission.reference = ordRef
    if price:
        submission.price = price
    if tif:
        submission.time_in_force = tifDict.get(tif)["Val"]
        # vega_pb2.Order.TimeInForce.FOK
    if size:
        try:
            submission.size = size
        except ValueError as e:
            assert errMsg in str(e)
            return
    if pegOrdRef and pegOrdOff:
        peggedOrder = vega.PeggedOrder(
            reference=peggOrdRef.get(pegOrdRef)["Val"],
            offset=int(pegOrdOff),
        )
        submission.pegged_order = peggedOrder
    return submission


def Sub_Args_Order(
    context,
    trader,
    marketId=None,
    ordType=None,
    side=None,
    size=None,
    tif=None,
    pegOrdRef=None,
    pegOrdOff=None,
    errMsg=None,
):
    submission = create_order_request(
        marketId=marketId,
        ordType=ordType,
        side=side,
        size=size,
        tif=tif,
        pegOrdRef=pegOrdRef,
        pegOrdOff=pegOrdOff,
        errMsg=errMsg,
    )

    req = {"orderSubmission": MessageToDict(submission, including_default_value_fields=True)}
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    assert errMsg in wallet_response, f"Unable to find {errMsg} in {wallet_response}"


def find_and_verify_order_event(
    context,
    market,
    trader,
    status=None,
    tforce=None,
    ordtype=None,
    ordRef=None,
    price=None,
    size=None,
    side=None,
    remaining=None,
    reason=None,
    expiresAt=None,
    amendVer=None,
    pegOrdRef=None,
    pegOrdOff=None,
    post_only=None,
    reduce_only=None,
    ebusOrdList=None,
    first=True,  # set to true for selecting 2nd order with same status i.e. order amendments
    expected_events=None,  # Override if you know exactly how many events to expect i.e: pegged repricing.
    already_scaled=False,
):
    saved_args = locals()
    if ordRef is None:
        assert False, "Order ref must be supplied"

    if not already_scaled:
        size = marketsTrading.apply_position_precision(market, size)
        remaining = marketsTrading.apply_position_precision(market, remaining)
        price = marketsTrading.apply_market_precision(market, price)
        pegOrdOff = marketsTrading.apply_market_precision(market, pegOrdOff)

    if ebusOrdList is None:
        if status is None:
            search_state = None
        elif status == True:
            # TODO: Enable this. Leaving disabled while we fix remaining failures.
            # search_state = [statusDict.get(s)['Name'] for s in ['Active', 'Filled']]
            search_state = None  # Default behaviour temporarily remains to not check.
        else:
            search_state = statusDict.get(status)["Name"]

        if search_state == "STATUS_EXPIRED":
            order_id = find_and_verify_expired_event(market, ordRef)
            return order_id
        else:
            ebus_evnts = utils.scan_events(
                busEventTypeDict.get("Order")["Name"],
                search_list=[],
                tmout=time.time() + 10,
                ref=ordRef,
                state=search_state,
                OnlyFirstOrder=first,
                version=amendVer,
                rows_reqd=expected_events,
            )
        if len(ebus_evnts) == 0:
            logging.info(f"Failed to find order in stream {ordRef=} {search_state=}")

            ebus_evnts = utils.scan_events(
                busEventTypeDict.get("Order")["Name"],
                search_list=[],
                tmout=time.time() + 10,
                ref=ordRef,
                OnlyFirstOrder=False,
            )
            logging.info(f"Removing '{search_state}' requirement finds these events: {ebus_evnts}")
            ord_id = Get_Order_ByRef(ordRef)["id"]  # https://github.com/vegaprotocol/vega/issues/5441
            errs = utils.find_tx_errors(ord_id)
            raise AssertionError(
                f"Could not find expected order event. Removing '{search_state}'.\nFound these events: {ebus_evnts}.\nFound these TX Errors: {errs}"
            )

        if not first:
            expected_events = 1 if expected_events is None else expected_events
            assert (
                len(ebus_evnts) >= expected_events
            ), f"Expecting at least {expected_events} order events but we only found one {ebus_evnts}"
        found = False
        exception = None
        for event_order in ebus_evnts:
            order = json.loads(event_order)["order"]
            logging.info(f"Verifying order event content {order}")
            if amendVer and order.get("version") != str(amendVer):
                continue
            if verify_event_field(order, amendVer, "version"):
                assert order.get("updatedAt") != ""
            if first and type(status) == str:
                verify_event_field(order, status, "status", statusDict)
            elif search_state:
                if order.get("status") not in search_state:
                    continue
            try:
                verify_event_field(order, ordtype, "type", orderTypeDict)
                verify_event_field(order, tforce, "timeInForce", tifDict)
                verify_event_field(order, side, "side", sideDict)
                verify_event_field(order, price, "price")
                verify_event_field(order, size, "size")
                verify_event_field(order, remaining, "remaining")
                verify_event_field(order, reason, "reason")
                verify_event_field(order, expiresAt, "expiresAt")
                verify_event_field(order.get("peggedOrder"), pegOrdRef, "reference", peggOrdRef)
                verify_event_field(order.get("peggedOrder"), pegOrdOff, "offset")

                if post_only:
                    verify_event_field(order, post_only, "postOnly")
                else:
                    assert "postOnly" not in order
                if reduce_only:
                    verify_event_field(order, reduce_only, "reduceOnly")
                else:
                    assert "reduceOnly" not in order
                found = True
            except AssertionError as e:
                exception = e
                continue
            logging.info(f"Success! Order {ordRef} confirmed match returning {order.get('id')}")
            return order.get("id")
        if not found and exception:
            # Throw last exception if we didn't find an order and there was one.
            raise exception
        logging.info(f"Couldn't confirm order using events {ebus_evnts} so will get Order by ordRef")
        order = Get_Order_ByRef(ordRef)
        if order:
            if "id" in order:
                logging.info(
                    f"Order found ordRef {ordRef}"
                    f"size {size} price {price} tforce {tforce} status {status} side {side} ordtype {ordtype}"
                )
                if size and price and tforce and status and side and ordtype:
                    Verify_Order(
                        context,
                        order,
                        id=order["id"],
                        marketId=market,
                        partyId=trader,
                        size=str(size),
                        price=str(price),
                        remaining=remaining,
                        version=amendVer,
                        tif=tforce,
                        status=status,
                        side=side,
                        kind=ordtype,
                        post_only=post_only,
                        reduce_only=reduce_only,
                        already_scaled=already_scaled,
                    )
                    return order["id"]

                assert False, "Order {} not as expected".format(order)
        else:
            assert False, "Order ref.: {} not found by reference. This should never happen".format(ordRef)
    else:
        for i in range(0, len(ebusOrdList)):
            if ebusOrdList[i].order.reference == ordRef:
                chk_ord_match = OrderStreamCheck(
                    context,
                    ebusOrdList[i].order,
                    market,
                    trader,
                    status,
                    tforce,
                    ordtype,
                    price,
                    size,
                    side,
                    remaining,
                    reason,
                    expiresAt,
                    amendVer,
                    pegOrdRef,
                    pegOrdOff,
                )
                if chk_ord_match:
                    return ebusOrdList[i].order.id
        return None
    return None


def find_and_verify_expired_event(market, ordRef):
    """
    when we see the event, the datanode will need to process it, and the updates to the data are batched and don't get
    flushed/persisted to DB instantly, so after seeing the event, a 1s wait should be more than enough to
    ensure the DB will be updated
    """
    logging.info(f"Order expected to expire so locating ExpiredOrder event {ordRef=}")

    reached_expiry = False
    now = time.time()
    while now + 10 > time.time():
        datanode_data = Get_Order_ByRef(ordRef)
        datanode_expiryAt = int(datanode_data["expiresAt"]) / 1000000000
        if int(datanode_expiryAt) > 0:
            break
    if int(datanode_expiryAt) > time.time():
        if (int(datanode_expiryAt) - time.time()) > 60:
            raise AssertionError(
                f"Asked to wait at least 60s to reach expiry to scan for ExpiredOrder event - consider reducing offset"
            )
    at_expiry = False
    sleep_for = datanode_expiryAt - time.time()
    if sleep_for > 0:
        logging.info(f"Waiting for {sleep_for}s until GTT expiry time reached")
        time.sleep(sleep_for)

    # order has reached expiry - check DN status...

    tmout = 10  # allow time for core->dn refresh
    dn_status_updated = False
    now = time.time()
    logging.info(f"Waiting for datanode to recognise expiry")
    while now + tmout > time.time():
        datanode_data = Get_Order_ByRef(ordRef)
        datanode_status = datanode_data["status"]
        if datanode_status == "STATUS_EXPIRED":
            dn_status_updated = True
            break
        time.sleep(0.2)
    assert dn_status_updated, f"Datanode not updated with expity status - still {datanode_status}"

    datanode_order_id = datanode_data["id"]
    assert market is not None, "Expired order searches require mrket Id to be supplied"
    event_data = utils.scan_events(
        busEventTypeDict.get("ExpiredOrders")["Name"], order_id=datanode_order_id, marketId=market, rows_reqd=1
    )
    assert len(event_data) == 1, f"Missing ExpiredOrder event for {market=} containing {datanode_order_id=}"
    return datanode_order_id


def CheckLPOrderbookOrdersOnStream(
    market,
    trader=None,
    liq_prov_id=None,
    status=None,
    only_first=True,
    expected_events=None,
    ebus_evnts=None,
):
    if only_first is True and expected_events is not None and expected_events > 1:
        raise Exception("Cannot set both only_first to True and expected_events > 1")

    if ebus_evnts is None:
        ebus_evnts = utils.scan_events(
            busEventTypeDict.get("Order")["Name"],
            search_list=[],
            tmout=time.time() + 10,
            marketId=market,
            trader=trader,
            ref="liquidityProvisionId",
            OnlyFirstOrder=False,
            state=status,
        )
        if len(ebus_evnts) == 0:
            if expected_events > 0:
                logging.info(f"Failed to find LP orderbook orders in stream")
                no_status_orders = CheckLPOrderbookOrdersOnStream(
                    market, trader, liq_prov_id=None, ebus_evnts=ebus_evnts
                )
                logging.info(f"Removing status:'{status}' requirement finds these events:" f" {no_status_orders}")
                raise Exception("No events were found when events were expected")
            else:
                return
        assert len(ebus_evnts) >= expected_events, "Insufficient events found, expected {} but found {}".format(
            expected_events, len(ebus_evnts)
        )
        loaded_orders = (json.loads(e)["order"] for e in ebus_evnts)
        if trader is not None:
            loaded_orders = filter(lambda o: o.get("partyId") == trader, loaded_orders)
        if liq_prov_id is not None:
            loaded_orders = filter(lambda o: o.get("liquidityProvisionId") == liq_prov_id, loaded_orders)
        return next(loaded_orders) if only_first else list(loaded_orders)[:expected_events]


def CheckLPsOnStream(
    market,
    trader=None,
    liq_prov_id=None,
    tx_id=None,
    only_first=True,
    expected_events=None,
    ebus_evnts=None,
):
    if ebus_evnts is None:
        ebus_evnts = utils.scan_events(
            busEventTypeDict.get("LiqProvision")["Name"],
            search_list=[],
            tmout=time.time() + 10,
            marketId=market,
            ref=tx_id,
            OnlyFirstOrder=False,
        )
        if len(ebus_evnts) == 0:
            logging.info(f"Failed to find LP orders in stream")
            no_status_orders = CheckLPsOnStream(
                market,
                trader,
                ebus_evnts=ebus_evnts,
            )
            logging.info(f"Removing status:'{tx_id}' requirement finds these events: {no_status_orders}")
            return False
        loaded_lps = (json.loads(e)["order"] for e in ebus_evnts)
        if trader is not None:
            loaded_lps = filter(lambda o: o.get("partyId") == trader, loaded_lps)
        if liq_prov_id is not None:
            loaded_lps = filter(lambda o: o.get("liquidityProvision").get("id") == liq_prov_id, loaded_lps)
        return next(loaded_lps) if only_first else list(loaded_lps)[:expected_events]


def OrderStreamCheck(
    context,
    order,
    market,
    trader,
    status,
    tforce,
    ordtype,
    price,
    size,
    side,
    remaining,
    reason,
    expiresAt,
    amendVer,
    pegOrdRef,
    pegOrdOff,
):
    if market:
        if market != order.market_id:
            return False
    if trader:
        if context["pubkeys"][trader] != order.party_id:
            return False
    if price:
        if str(price) != order.price:
            return False
    if size:
        if size != order.size:
            return False
    if side:
        if sideDict.get(side)["Val"] != order.side:
            return False
    if remaining:
        if remaining != order.remaining:
            return False
    if reason:
        if orderErrorDict.get(reason)["Val"] != order.reason:
            return False
    if status:
        if statusDict.get(status)["Val"] != order.status:
            return False
    if price:
        if str(price) != order.price:
            return False
    if expiresAt:
        if expiresAt != order.expires_at:
            return False
    if pegOrdOff:
        if pegOrdOff != order.pegged_order.offset:
            return False
    if pegOrdRef:
        if peggOrdRef.get(pegOrdRef)["Val"] != order.pegged_order.reference:
            return False
    if amendVer:
        if int(amendVer) != order.version:
            return False
    if tforce:
        if tifDict.get(tforce)["Val"] != order.time_in_force:
            return False
    if ordtype:
        if orderTypeDict.get(ordtype)["Val"] != order.type:
            return False
    return True


def Verify_Order(
    context,
    order,
    id=None,
    marketId=None,
    partyId=None,
    size=None,
    price=None,
    status=None,
    remaining=None,
    side=None,
    tif=None,
    kind=None,
    reason=None,
    version=None,
    already_scaled=False,
    post_only=None,
    reduce_only=None,
):
    logging.info(f"Verifying order data {id}")
    assert marketId is not None, f"To verify order, market must be supplied"
    if not already_scaled:
        precision_size = marketsTrading.apply_position_precision(marketId, size)
        precision_remaining = marketsTrading.apply_position_precision(marketId, remaining)
        precision_price = marketsTrading.apply_market_precision(marketId, price)
    else:
        precision_size = size
        precision_remaining = remaining
        precision_price = price
    if marketId:
        assert order["marketId"] == marketId, "marketId mismatch %s!=%s" % (marketId, order["marketId"])
    if partyId:
        if partyId in context["pubkeys"]:
            assert order["partyId"] == context["pubkeys"][partyId], "partyId mismatch %s!=%s" % (
                context["pubkeys"][partyId],
                order["partyId"],
            )
        else:
            assert order["partyId"] == partyId, "partyId mismatch %s!=%s" % (partyId, order["partyId"])
    if size:
        assert order["size"] == str(precision_size), "size mismatch %s!=%s" % (str(precision_size), order["size"])
    if price:
        assert order["price"] == str(precision_price), "price mismatch %s!=%s" % (str(precision_price), order["price"])
    if remaining:
        assert order["remaining"] == str(precision_remaining), "remaining mismatch %s!=%s" % (
            str(precision_remaining),
            order["remaining"],
        )
    if status:
        assert order["status"] == statusDict.get(status)["Name"], "status mismatch %s!=%s" % (
            statusDict.get(status)["Name"],
            order["status"],
        )
    if reason:
        assert order["reason"] == orderErrorDict.get(reason)["Name"], "reason mismatch %s!=%s" % (
            orderErrorDict.get(reason)["Name"],
            order["reason"],
        )
    if tif:
        assert order["timeInForce"] == tifDict.get(tif)["Name"], "timeInForce mismatch %s!=%s" % (
            tifDict.get(tif)["Name"],
            order["timeInForce"],
        )
    if side:
        assert order["side"] == sideDict.get(side)["Name"], "side mismatch %s!=%s" % (
            sideDict.get(side)["Name"],
            order["side"],
        )
    if kind:
        assert order["type"] == orderTypeDict.get(kind)["Name"], "type mismatch %s!=%s" % (
            orderTypeDict.get(kind)["Name"],
            order["type"],
        )
    if version:
        assert order["version"] == str(version), "version mismatch %s!=%s" % (str(version), order["version"])
        assert order["updatedAt"] != "", "updatedAt not set for order"
    if post_only:
        assert order["post_only"] == post_only, "post_only mismatch %s!=%s" % (post_only, order["post_only"])
    else:
        assert "post_only" not in order, "Found unexpected post_only %s!=%s" % (post_only, order["post_only"])
    if reduce_only:
        assert order["reduce_only"] == reduce_only, "reduce_only mismatch %s!=%s" % (reduce_only, order["reduce_only"])
    else:
        assert "reduce_only" not in order, "Found unexpected reduce_only %s!=%s" % (reduce_only, order["reduce_only"])


def get_latest_order_version(orderId, start_ver=1):
    now = time.time()
    ver = start_ver
    found_order = None
    retry_time = 30
    while now + retry_time > time.time():
        found = get_order_by_id(orderId, ver, assert_response=False)
        if found is None and ver == 1:
            logging.info(f"Unable to find original order {orderId} {ver}")
            return None
        else:
            if found is None:
                return found_order
            else:
                found_order = found
                ver += 1
    logging.info(f"Exceeded {retry_time}s at {ver} version when locating latest order version for {orderId}")


def get_latest_order_by_id(orderId, assert_response=True, timeout=10):
    """
    sometimes (for lp orders for e.g. we have to wait for the very latest auto order
    to be produced where we have multiple orders for same orderID
    We always wait for timeout
    """
    now = time.time()
    jsons = {}
    while now + timeout > time.time():
        try:
            request = api.trd_v2.GetOrderRequest(order_id=orderId)
            response = api.grpc_stub_trd_data_v2.GetOrder(request)
            jsons = to_json(response)
        except grpc.RpcError as e:
            time.sleep(0.2)
    if len(jsons) > 0 or not assert_response:
        return jsons
    assert False, f"Unable to retrieve order_by_id {orderId}"


def get_order_by_id(orderId, ver=1, assert_response=True, all=False, timeout=10):
    request = api.trd_v2.GetOrderRequest(order_id=orderId, version=ver)
    now = time.time()
    while now + timeout > time.time():
        try:
            response = api.grpc_stub_trd_data_v2.GetOrder(request)
            jsons = to_json(response)
        except grpc.RpcError as e:
            continue
            time.sleep(0.2)
        else:
            return jsons["order"]
    if assert_response:
        assert False, f"Unable to retrieve order_by_id {orderId} {ver}"
    else:
        return None


def Get_Order_ByRef(ref_id, timeout=30, assert_response=True):
    order = {}
    now = time.time()
    while time.time() <= now + timeout:
        try:
            request = api.trd_v2.ListOrdersRequest(filter=api.trd_v2.OrderFilter(reference=str(ref_id)))
            response = api.grpc_stub_trd_data_v2.ListOrders(request)
            if len(response.orders.edges) == 0:
                continue
            else:
                # Note: there is nothing stopping multiple orders having the same reference; how
                #       do we know we've got the one we want?
                order = to_json(response.orders.edges[0].node)
                break
        except IndexError or grpc.RpcError:
            time.sleep(0.2)
    if assert_response:
        if len(order) == 0:
            logging.info(f"Order not found via {ref_id=}")
        assert order, f"Unable to retrieve ListOrdersRequest within {timeout=} seconds {ref_id=} {order=}"
    return order


def OrderVersions_ById(orderId):
    request = api.trd_v2.ListOrderVersionsRequest(order_id=str(orderId))
    response = api.grpc_stub_trd_data_v2.ListOrderVersions(request)
    orders = [to_json(edge.node) for edge in response.orders.edges]
    return {"orders": orders}


def OrderHasAllFields(order):
    assert order["order"].get("id"), "No Order ID"
    assert order["order"].get("marketId"), "No MarketId in Order"
    assert order["order"].get("partyId"), "No PartyId in order"
    assert order["order"].get("size"), "No Size in Order"
    assert order["order"].get("price"), "No Price in Order"
    assert order["order"].get("remaining"), "No Remaining in Order"
    assert order["order"].get("status"), "No Status in Order"
    assert order["order"].get("timeInForce"), "No TimeInForce in Order"
    assert order["order"].get("side"), "No Side in Order"
    assert order["order"].get("type"), "No Type in Order"
    assert order["order"].get("version"), "No Version in Order"
    assert order["order"].get("updatedAt"), "No UpdatedAt in Order"


def OrderListHasAllFields(order):
    # print(order)
    assert "id" in order, "No Order ID"
    assert "marketId" in order, "No MarketId in Order"
    assert "partyId" in order, "No PartyId in order"
    assert "size" in order, "No Size in Order"
    assert "price" in order, "No Price in Order"
    assert "remaining" in order, "No Remaining in Order"
    assert "status" in order, "No Status in Order"
    assert "timeInForce" in order, "No TimeInForce in Order"
    assert "side" in order, "No Side in Order"
    assert "type" in order, "No Type in Order"
    assert "version" in order, "No Version in Order"
    assert "updatedAt" in order, "No UpdatedAt in Order"


def VegaOrder(
    marketId=None,
    price=None,
    size=None,
    side=None,
    ordType=None,
    tif=None,
    pegRef=None,
    pegOff=None,
):
    if pegRef and pegOff:
        vo = vega.Order(pegged_order=vega.PeggedOrder(reference=peggOrdRef.get(pegRef)["Val"], offset=int(pegOff)))
    else:
        vo = vega.Order()
    if ordType:
        vo.type = orderTypeDict.get("Limit")["Val"]
    if tif:
        vo.time_in_force = tifDict.get(tif)["Val"]
    if side:
        vo.side = sideDict.get(side)["Val"]
    vo.market_id = marketId
    vo.size = size
    if price:
        vo.price = str(price)
    else:
        vo.price = price
    # print(vo)
    return vo


def EstimateOrderFees(order):
    request = api.trd_v2.EstimateFeeRequest(order=order)
    return to_json(estimate_fee(request))


def EstimateOrderMargins(order):
    request = api.trd_v2.EstimateMarginRequest(order=order)
    return to_json(estimate_margin(request))


def CheckOrdersAfterAuctionEnd(marketId):
    m_orders = marketsTrading.GetOrdersByMarket(marketId)
    if not m_orders:
        assert False, "Expected orders but got none for: {}".format(marketId)
    for i in range(0, len(m_orders["orders"])):
        if "time_in_force" in m_orders["orders"][i]:
            if m_orders["orders"][i]["timeInForce"] == tifDict.get("GFA")["Val"]:
                if (
                    m_orders["orders"][i]["status"] != statusDict.get("Cancelled")["Val"]
                    or m_orders["orders"][i]["status"] != statusDict.get("Filled")["Val"]
                ):
                    assert False, "GFA order not Cancelled/Filled: {}".format(m_orders["orders"][i])


def CheckOrderStatus(
    order_id=None,
    order_ref=None,
    status="STATUS_ACTIVE",
):
    assert order_id or order_ref, "Please provide either order id or order ref."
    if order_id:
        order = get_order_by_id(order_id)
    else:
        order = Get_Order_ByRef(order_ref)
    logging.info(order["status"])
    assert order["status"] == status


def CheckLPOrders(lpd=None, status=None, sides="both"):
    bsList = ["buys", "sells"]
    if sides != "both":
        bsList = [sides]
    for bs in bsList:
        for ordId in lpd.get(bs):
            if ordId != "":
                response = utils.catch_rpc_error(lambda: get_order_by_id(ordId))
                if isinstance(response, dict):
                    assert response.get("status") == statusDict[status]["Name"], response


def estimate_fee(req):
    return utils.catch_rpc_error(lambda: api.grpc_stub_trd_data_v2.EstimateFee(req))


def estimate_margin(req):
    return utils.catch_rpc_error(lambda: api.grpc_stub_trd_data_v2.EstimateMargin(req))


def order_by_id(grpc_stub, req):
    return utils.catch_rpc_error(lambda: grpc_stub().OrderByID(req))


def orders_by_party(grpc_stub, req):
    return utils.catch_rpc_error(lambda: grpc_stub().OrdersByParty(req))


def orders_by_ref(grpc_stub, req):
    return utils.catch_rpc_error(lambda: grpc_stub().OrderByReference(req))


def to_json(payload):
    return json.loads(MessageToJson(payload, including_default_value_fields=True))


def ensure_order_submit_id(payload):
    assert payload["blob"] != ""
    assert payload["submitId"] != "", "No submitID for order: %s" % payload
    return payload["submitId"]


def submit_limit_orders_to_pool(order_profile_dict, duplicate=1):
    """Submits limit orders to a pool."""
    return utils.submit_to_pool(settings.get_context(), limit_order_submit, order_profile_dict, duplicate=duplicate)


def leave_price_mon_auction(context, marketId):
    """
    submit two orders to cross which moves market to continuous trading
    from price monitoring auction
    """
    logging.info("Trade inside price mon boundries to leave monitoring auction - submitting orders to cross")
    mid_price = marketsTrading.get_market_data(marketId)["midPrice"]
    market_details = marketsTrading.get_market(marketId=marketId)
    asset = market_details["tradableInstrument"]["instrument"]["future"]["settlementAsset"]
    marketsTrading.traders(
        context,
        trader_type="auction_volume_traders",
        count=2,
        deposit=True,
        update_balance=True,
        asset_to_deposit=asset,
    )
    _tr = context["auction_volume_traders"]
    order_profile_dict = [
        {"market": marketId, "size": 5, "price": mid_price, "side": "Buy", "trader": _tr[0], "tforce": "GTC"},
        {"market": marketId, "size": 5, "price": mid_price, "side": "Sell", "trader": _tr[1], "tforce": "GTC"},
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    assert marketsTrading.market_check(marketId) is None


@timefunc
def submit_price_orders_volume(context, marketId, bestBid=100, bestAsk=100100, asset_to_use="AssetID"):
    logging.info("Provide market liquidity - create/update auction trader sets")
    marketsTrading.traders(context, trader_type="auction_volume_traders", count=2, asset_to_deposit=asset_to_use)
    networkMod.top_up_asset_balance(context["auction_volume_traders"], asset=asset_to_use, min_required=10000)

    logging.info(f"Provide market liquidity - submit orders to provide price and volume to market")
    _tr = context["auction_volume_traders"]

    # ensure market exists on datanode
    marketsTrading.get_market(marketId)

    # check LP state
    lp = liq_prov.GetLiqProvOrders(context, live=False, marketId=marketId, max_wait=10)
    liq_prov.log_and_check_lp_status(lp)

    logging.info(f"Lets now create orders to price price and liquidity {marketId}")
    order_profile_dict = [
        {"market": marketId, "size": 5, "price": 1001, "side": "Buy", "trader": _tr[0], "tforce": "GTC"},
        {"market": marketId, "size": 5, "price": 951, "side": "Sell", "trader": _tr[1], "tforce": "GTC"},
        {"market": marketId, "size": 5, "price": 900, "side": "Buy", "trader": _tr[0], "tforce": "GTC"},
        {"market": marketId, "size": 5, "price": 1200, "side": "Sell", "trader": _tr[1], "tforce": "GTC"},
        {"market": marketId, "size": 1, "price": bestBid, "side": "Buy", "trader": _tr[0], "tforce": "GTC"},
        {"market": marketId, "size": 1, "price": bestAsk, "side": "Sell", "trader": _tr[1], "tforce": "GTC"},
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    # one pair of orders should have matched so we wait for that
    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    marketsTrading.wait_for_trade(marketId, passive_id, aggressive_id, wait_time=60)


def GetOrdersByParty(pubkey, expected=False, wait=20):
    if pubkey is None:
        request = api.trd_v2.ListOrdersRequest()
    else:
        request = api.trd_v2.ListOrdersRequest(filter=api.trd_v2.OrderFilter(party_ids=[pubkey]))

    now = time.time()
    while time.time() <= now + wait:
        try:
            response = api.grpc_stub_trd_data_v2.ListOrders(request)
        except grpc.RpcError:
            logging.debug(f"OrdersByPartyRequest response not ready yet {pubkey}")
            continue
        else:
            if expected:
                if not response.orders.edges:
                    continue
            orders = [to_json(edge.node) for edge in response.orders.edges]
            return {"orders": orders}
    if expected:
        raise AssertionError(f"Timeout reached when expecting to receive order response content")
    else:
        return None


@timefunc
def reset_market(
    context,
    market,
    state_reqd="TRADING_MODE_CONTINUOUS",
    bestBid=100,
    bestAsk=100000,
    keep_orders=False,
    recursive=False,
    asset_to_use="AssetID",
    top_up_lp=True,
    cancel_lps=True,
):
    md = marketsTrading.get_market_data(marketId=market)
    current_state = md["marketTradingMode"]
    market_state = md["marketState"]
    supplied_stake = md["suppliedStake"]
    target_stake = md["targetStake"]
    lp_fee = md["liquidityProviderFeeShare"]
    logging.info(f"Current market data {current_state=} {market_state=} {target_stake=} {supplied_stake=} {lp_fee=}")

    if cancel_lps:
        # remove all additional LPs if added
        liq_prov.cancel_additional_lps(context, market)

    if top_up_lp:
        liq_prov.top_up_default_lp_provider(context, market)

    # If currently in opening auction, but we want to be in Auction, we have to become continuous first.
    if state_reqd == "TRADING_MODE_MONITORING_AUCTION" and current_state == "TRADING_MODE_OPENING_AUCTION":
        reset_market(context, market, "TRADING_MODE_CONTINUOUS", bestBid, bestAsk, keep_orders)
        current_state = marketsTrading.get_market_data(marketId=market, marketData="marketTradingMode")

    if state_reqd == "TRADING_MODE_MONITORING_AUCTION" and current_state == "TRADING_MODE_MONITORING_AUCTION":
        if not keep_orders:
            cancel_all_market_orders(context, market)
        current_state = marketsTrading.get_market_data(marketId=market, marketData="marketTradingMode")

    if "CONTINUOUS" in state_reqd and "CONTINUOUS" in current_state:
        if not keep_orders:
            cancel_all_market_orders(context, market)
            submit_price_orders_volume(context, market, bestBid, bestAsk, asset_to_use)
        current_state = marketsTrading.get_market_data(marketId=market, marketData="marketTradingMode")

    if "AUCTION" in state_reqd and "CONTINUOUS" in current_state:
        cancel_traders_orders(context, context["auction_volume_traders"])
        if not keep_orders:
            cancel_all_market_orders(context, market)

        current_state = marketsTrading.get_market_data(marketId=market, marketData="marketTradingMode")

    if "CONTINUOUS" in state_reqd and "AUCTION" in current_state:
        # opening auction also falls in here
        if not keep_orders and "OPENING" not in current_state:
            cancel_all_market_orders(context, market)
        submit_price_orders_volume(context, market, bestBid, bestAsk, asset_to_use)

    try:
        marketsTrading.market_check(market, reqd_state=state_reqd)
    except AssertionError:
        if not recursive:
            # Very occasionally there wasn't long enough left to read all required state and cancel the correct orders.
            # By *this* point, however, data-node has had 5 seconds to catch up, and a single recursive call will allow
            # another 3 seconds. If state hasn't caught up by this point, that's a bug. If there's still a failure to reset
            # after here, it's like a sign that something is actually wrong.
            logging.info(
                "Failed to reset market. Very occasionally, this happens because data-node is slow. Retry once."
            )
            reset_market(
                context,
                market=market,
                state_reqd=state_reqd,
                bestBid=bestBid,
                bestAsk=bestAsk,
                keep_orders=keep_orders,
                recursive=True,  # So that we don't potentially enter an infinite loop!
            )
        else:
            logging.info("!!!!!!!!!!!!Second attempt to reset market failed!")
            # We already failed once, we've been called again. raise the error!
            raise


def verify_event_field(event_order, expected, actual_val, lookup_dict=None):
    if expected is not None and event_order is not None:
        if lookup_dict:
            expected = lookup_dict.get(expected)["Name"]
        actual = event_order.get(actual_val)
        if str(expected) != str(actual):
            pass
        assert str(expected) == str(
            actual
        ), f"Order mismatch field {actual_val} expected {expected} actual {actual} {event_order}"


def WaitOrderFilled(order_ref, timeout=10):
    order_status = False
    start = time.time()
    order = Get_Order_ByRef(order_ref)
    if "status" in order:
        order_status = order["status"]
    logging.info(order)
    while time.time() <= start + timeout and order_status != "STATUS_FILLED":
        time.sleep(0.2)
        order = Get_Order_ByRef(order_ref)
        if "status" in order:
            order_status = order["status"]
        logging.info(f"Waiting for order to be filled... {order}")
    assert order_status == "STATUS_FILLED"


def wait_for_order_status(order_ref, status, timeout=10):
    logging.info(f"Waiting for order {order_ref} to have status: {status}")
    order_status = False

    order = Get_Order_ByRef(order_ref)
    if "status" in order:
        order_status = order["status"]
    logging.info(order)
    c = 1
    start = time.time()
    while time.time() <= start + timeout and order_status != status:
        c += 1
        time.sleep(0.2)
        order = Get_Order_ByRef(order_ref)
        if "status" in order:
            order_status = order["status"]
        if c % 5 == 0:
            logging.info(f"Waiting for order {order_ref} to have status: {status}")
    assert order_status == status


def wait_for_order_price_to_equal(ord_ref, expected_price, timeout=10):
    order_price = Get_Order_ByRef(ord_ref)["price"]
    start = time.time()
    while time.time() <= start + timeout and order_price != expected_price:
        order_price = Get_Order_ByRef(ord_ref)["price"]
        if float(order_price) == expected_price:
            return True
        else:
            logging.info(f"Waiting for order price {order_price} to update to {expected_price}")
            time.sleep(0.5)
    assert float(order_price) == expected_price


def wait_for_order_volume_remaining(order_ref, volume, timeout=10):
    remaining = None

    order = Get_Order_ByRef(order_ref)
    if "remaining" in order:
        remaining = int(order["remaining"])
    logging.info(order)
    c = 1
    start = time.time()
    while time.time() <= start + timeout and int(volume) != remaining:
        c += 1
        time.sleep(0.2)
        order = Get_Order_ByRef(order_ref)
        if "remaining" in order:
            remaining = int(order["remaining"])
        if c % 5 == 0:
            logging.info(f"Waiting for order to be remaining: {volume}... {order}")
    assert remaining == int(volume)


def WaitForOrdersAtPrice(market, price, side, timeout=10):
    start = time.time()
    active_order_statuses = ["STATUS_ACTIVE", "STATUS_PARKED"]

    while time.time() <= start + timeout:
        orders = marketsTrading.GetOrdersByMarket(marketId=market)
        if len(orders) == 0:
            logging.info(f"No orders found for market {market}")
            continue
        for ord in orders:
            if ord["price"] == price and ord["side"] == side and ord["status"] in active_order_statuses:
                logging.info(f"Order found at price {ord}")
                return

    assert False, f"failed to observe {side} orders for {market} at expected price: {price}"


def WaitForOrdersCount(market, count, timeout=10):
    start = time.time()

    while time.time() <= start + timeout:
        orders = marketsTrading.GetOrdersByMarket(marketId=market)
        if len(orders) != count:
            logging.info(f"No valid orders count found for market {market}...")
            continue
        else:
            return orders

    assert False, f"failed to observe {count} orders for {market}"


def WaitForOrdersCountByParty(party, count, timeout=10):
    start = time.time()

    while time.time() <= start + timeout:
        orders = GetOrdersByParty(party)["orders"]
        if len(orders) != count:
            logging.info(f"No valid orders count found for party {party}...")
            continue
        else:
            return orders

    assert False, f"failed to observe {count} orders for party {party}"


def WaitForMarketTradesCount(market, count, timeout=10):
    start = time.time()

    while time.time() <= start + timeout:
        market_trades = marketsTrading.GetTradesForMarket(marketId=market)
        if len(market_trades) != count:
            logging.info(f"No valid trades count found for market {market}...")
            continue
        else:
            return market_trades

    assert False, f"failed to observe {count} trades for {market}"


def batch_transaction_submit(
    context,
    trader,
    create_orders: Optional[List[cmd.OrderSubmission]] = None,
    amend_orders: Optional[List[cmd.OrderAmendment]] = None,
    cancel_orders: Optional[List[cmd.OrderCancellation]] = None,
) -> str:
    submission = cmd.BatchMarketInstructions(
        cancellations=cancel_orders,
        amendments=amend_orders,
        submissions=create_orders,
    )

    req = {"batchMarketInstructions": MessageToDict(submission, including_default_value_fields=True)}

    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    if "txHash" not in wallet_response:
        return wallet_response

    return wallet_response["txHash"]


def fund_insurance_bal_by_closeout(context, proposer, asset_name, market=None, **kwargs) -> int:
    """
    Trading scenario to closeout a party, empty accounts and transfer tokens to insurance pool

    3 network trades produced
    1. buy_provider trades with designated_loser
    2. buy_provider trades with sell_provider to change mark price and because mark price changed, MTM happens, designated_loser is closed-out and network trades are produced
    3. Network trades with designated_loser
    4. Network trades with buy_provider

    """

    aux_deposit = 1000000
    sellSideProvider_deposit = 200000
    buySideProvider_deposit = 200000
    designatedloser_deposit = 33000

    aux_parties = marketsTrading.traders(
        context,
        count=2,
        new_trader_set=True,
        deposit=True,
        deposit_amount=aux_deposit,
        trader_type="aux",
        asset_to_deposit=asset_name,
    )

    sell_provider = marketsTrading.traders(
        context,
        count=1,
        new_trader_set=True,
        deposit=True,
        deposit_amount=sellSideProvider_deposit,
        trader_type="sellSideProvider",
        asset_to_deposit=asset_name,
    )
    buy_provider = marketsTrading.traders(
        context,
        count=1,
        new_trader_set=True,
        deposit=True,
        deposit_amount=buySideProvider_deposit,
        trader_type="buySideProvider",
        asset_to_deposit=asset_name,
    )
    designated_loser = marketsTrading.traders(
        context,
        count=1,
        new_trader_set=True,
        deposit=True,
        deposit_amount=designatedloser_deposit,
        trader_type="designatedloser",
        asset_to_deposit=asset_name,
    )

    liqProvDict = dict()
    liqProvDict["buy_shape"] = [
        {"proportion": 2, "reference": "bestBidPrice", "offset": 100},
    ]
    liqProvDict["sell_shape"] = [{"proportion": 13, "reference": "bestOfferPrice", "offset": 100}]

    market = governMod.Market(
        context,
        proposer,
        rmod_tau=0.01,
        rmodp_r=0,
        rmodp_sgm=1.2,
        rmod_ravp=0.001,
        assetId=context[asset_name],
        linear_slippage_factor=0.1,
        quadratic_slippage_factor=0,
        dec=0,
        pos_dec=0,
        liqProv=liqProvDict,
        oracle=kwargs.get("oracle", None),
    )
    market.propose(proposer)

    order_profile_dict = [
        {
            "market": market.id,
            "size": 400,
            "price": 1,
            "side": "Buy",
            "trader": context["aux"][0],
            "tforce": "GTC",
        },
        {
            "market": market.id,
            "size": 300,
            "price": 2000,
            "side": "Sell",
            "trader": context["aux"][0],
            "tforce": "GTC",
        },
        {
            "market": market.id,
            "size": 1,
            "price": 150,
            "side": "Buy",
            "trader": context["aux"][0],
            "tforce": "GTC",
        },
        {
            "market": market.id,
            "size": 1,
            "price": 150,
            "side": "Sell",
            "trader": context["aux"][1],
            "tforce": "GTC",
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    marketsTrading.market_check(market.id)

    assert len(marketsTrading.get_trade_for_orders(order_list, expected_orders=True, wait_time=10)) == 1
    traders = [sell_provider[0], buy_provider[0], designated_loser[0]]
    g = accountsMod.get_balances(traders, type="General", asset=context[asset_name])
    m = accountsMod.get_balances(traders, type="Margin", asset=context[asset_name])
    b = accountsMod.get_balances(traders, type="Bond", asset=context[asset_name])

    logging.info(f"{g=} {m=} {b=}")

    sell_provider_ref_1, sell_provider_id_1 = limit_order_submit(
        context,
        market=market.id,
        size=290,
        price=150,
        side="Sell",
        trader=sell_provider[0],
        tforce="GTC",
        ord_ref="sell-provider-1_290@150",
    )

    buy_provider_1_ref, buy_provider_1_id = limit_order_submit(
        context,
        market=market.id,
        size=1,
        price=140,
        side="Buy",
        trader=buy_provider[0],
        tforce="GTC",
        ord_ref="buy-provider-1_1@140",
    )

    designated_loser_ref_1, designated_loser_id_1 = limit_order_submit(
        context,
        market=market.id,
        size=290,
        price=150,
        side="Buy",
        trader=designated_loser[0],
        tforce="GTC",
        ord_ref="designated_loser_ref_1_290@150",
    )

    marketsTrading.wait_for_trade(market.id, ord1=sell_provider_id_1, ord2=designated_loser_id_1)

    traders = [sell_provider[0], buy_provider[0], designated_loser[0]]
    g = accountsMod.get_balances(traders, type="General", asset=context[asset_name])
    m = accountsMod.get_balances(traders, type="Margin", asset=context[asset_name])
    b = accountsMod.get_balances(traders, type="Bond", asset=context[asset_name])

    logging.info(f"{g=} {m=} {b=}")

    buy_provider_ref_2, buy_provider_id_2 = limit_order_submit(
        context,
        market=market.id,
        size=290,
        price=120,
        side="Buy",
        trader=buy_provider[0],
        tforce="GTC",
        ord_ref="buy-provider-1_290@120",
    )

    sell_provider_ref_2, sell_provider_id_2 = limit_order_submit(
        context,
        market=market.id,
        size=1,
        price=140,
        side="Sell",
        trader=sell_provider[0],
        tforce="GTC",
        ord_ref="sell-provider-1_1@140",
    )

    buy_provider_ref_3, buy_provider_id_3 = limit_order_submit(
        context,
        market=market.id,
        size=1,
        price=140,
        side="Buy",
        trader=buy_provider[0],
        tforce="GTC",
        ord_ref="buy-provider-1_1@140",
    )

    marketsTrading.wait_for_trade(market.id, ord1=buy_provider_id_3, ord2=sell_provider_id_2)

    g = accountsMod.get_balances(traders, type="General", asset=context[asset_name])
    m = accountsMod.get_balances(traders, type="Margin", asset=context[asset_name])
    b = accountsMod.get_balances(traders, type="Bond", asset=context[asset_name])
    logging.info(f"{g=} {m=} {b=}")

    found_network_trades = marketsTrading.get_network_trades(market.id)
    assert len(found_network_trades) > 1, f"Cant find 'network' party trades for {market.id} so assume closeout failed"
    traders = [sell_provider[0], buy_provider[0], designated_loser[0]]

    insurance_pool_bal = accountsMod.wait_for_market_acc_balance(
        marketId=market.id,
        acctype="Insurance",
        asset=context[asset_name],
        operator=">",
        balance=0,
        max_wait=20,
    )
    assert insurance_pool_bal > 0, f"Insurance balance for {market.id} is zero"
    logging.info(f"{insurance_pool_bal=}")
    accountsMod.WaitUpdatePartyAccountBal(context, designated_loser[0], "General", context[asset_name], 0)
    accountsMod.WaitUpdatePartyAccountBal(context, designated_loser[0], "Margin", context[asset_name], 0)
    logging.info(f"Insurance pool value now {insurance_pool_bal} for {market.id}")
    return market, insurance_pool_bal


def wait_for_all_lp_status(context, market, status="STATUS_STOPPED", timeout=10):
    """
    Iterate over LP orders in market and ensure all match expected status
    """
    now = time.time()
    while now + timeout > time.time():
        found_diff_status = False
        all_lp_for_market = liq_prov.GetLiqProvOrders(context, marketId=market)
        for node in all_lp_for_market.get("liquidityProvisions").get("edges"):
            if node.get("node").get("status") != status:
                found_diff_status = True
                break
        if not found_diff_status:
            # all match so lets return
            return
    raise AssertionError(f"Unable to confirm LP orders are all at {status=} {market=}")


def assert_iceberg_order_fields(iceberg_order=None):
    assert int(iceberg_order["icebergOrder"].get("peakSize")) > 0, f"Iceberg order peakSize field not found"
    assert (
        int(iceberg_order["icebergOrder"].get("minimumVisibleSize")) > 0
    ), f"Iceberg order minimumVisibleSize field not found"
    assert (
        int(iceberg_order["icebergOrder"].get("reservedRemaining")) > 0
    ), f"Iceberg order reservedRemaining field not found"
    assert int(iceberg_order.get("size")) > 0, f"Iceberg order size field not found"
    assert int(iceberg_order.get("remaining")) > 0, f"Iceberg order remaining field not found"


def get_all_stop_orders(
    timeout=30, stop_order_ref=None, status=None, party_id=None, market_id=None, assert_response=True
):
    stop_order = {}
    now = time.time()
    if status is not None:
        status = [settings.stopOrderStatusDict.get(status)["Name"]]
    else:
        status = []

    if party_id is not None:
        party_id = [party_id]
    else:
        party_id = []

    if market_id is not None:
        market_id = [market_id]
    else:
        market_id = []

    while time.time() <= now + timeout:
        try:
            request = api.trd_v2.ListStopOrdersRequest(
                filter=api.trd_v2.StopOrderFilter(statuses=status, party_ids=party_id, market_ids=market_id)
            )
            response = api.grpc_stub_trd_data_v2.ListStopOrders(request)
            if len(response.orders.edges) == 0 or (
                (stop_order_ref is not None and stop_order_ref not in str(response))
            ):
                continue
            else:
                # Note: there is nothing stopping multiple orders having the same reference; how
                #       do we know we've got the one we want?
                stop_order = to_json(response)
                break
        except IndexError or grpc.RpcError:
            time.sleep(0.2)
    if assert_response:
        if len(stop_order) == 0:
            logging.info(f"Stop Order not found")
        assert (
            stop_order
        ), f"Unable to retrieve stop orders using ListStopOrders within {timeout=} seconds for {status=} and {party_id=}"
    return stop_order


def check_stop_order_by_id_and_status(
    timeout=30,
    stop_order_id=None,
    assert_response=True,
    status=None,
    wait_for_no_status_change=False,
):
    now = time.time()
    if status is not None:
        status = settings.stopOrderStatusDict.get(status)["Name"]

    while time.time() <= now + timeout:
        try:
            request = api.trd_v2.GetStopOrderRequest(order_id=stop_order_id)
            response = api.grpc_stub_trd_data_v2.GetStopOrder(request)
            stop_order = to_json(response)
            if len(stop_order) == 0 or (status is not None and stop_order["order"]["stopOrder"]["status"] != status):
                continue
            else:
                if wait_for_no_status_change:
                    continue
                else:
                    break
        except IndexError or grpc.RpcError:
            time.sleep(0.2)
    if assert_response:
        if len(stop_order) == 0:
            logging.info(f"Stop Order not found")
        assert stop_order, f"Unable to retrieve GetStopOrder within {timeout=} seconds"
    if status is not None:
        assert stop_order["order"]["stopOrder"]["status"] == status
    return stop_order


def assert_stop_order_fields(
    stop_order=None,
    expire_in_secs=0,
    expiry_strategy=None,
    trigger_direction=None,
    trailing_percent=None,
    trigger_price=None,
    status=None,
    market_id=None,
    size=None,
    price=None,
    side=None,
    party_id=None,
    tforce=None,
    ord_ref=None,
    ordtype=None,
    root_element="node",
):
    logging.info(f"Stop Order fields checking")
    # First asset the order submission fields
    if status == "Triggered":
        assert stop_order[root_element]["submission"]["price"] == str(
            marketsTrading.apply_market_precision(market_id, price)
        )
    else:
        assert stop_order[root_element]["submission"]["price"] == str(price)
    assert stop_order[root_element]["submission"]["marketId"] == market_id

    assert stop_order[root_element]["submission"]["size"] == str(size)
    assert stop_order[root_element]["submission"]["side"] == sideDict.get(side)["Name"]
    assert stop_order[root_element]["submission"]["timeInForce"] == tifDict.get(tforce)["Name"]
    assert stop_order[root_element]["submission"]["type"] == orderTypeDict.get(ordtype)["Name"]
    assert stop_order[root_element]["submission"]["reference"] == ord_ref

    # Now assert the stop order submission fields
    assert stop_order[root_element]["stopOrder"]["triggerDirection"] == trigger_direction
    if expire_in_secs != 0:
        assert (
            stop_order[root_element]["stopOrder"]["expiryStrategy"]
            == settings.expiryStrategyDict.get(expiry_strategy)["Name"]
        )
    assert stop_order[root_element]["stopOrder"]["status"] == settings.stopOrderStatusDict.get(status)["Name"]
    assert stop_order[root_element]["stopOrder"]["partyId"] == party_id
    assert stop_order[root_element]["stopOrder"]["marketId"] == market_id
    if trigger_price is not None:
        assert stop_order[root_element]["stopOrder"]["price"] == str(trigger_price)
    else:
        assert stop_order[root_element]["stopOrder"]["trailingPercentOffset"] == str(trailing_percent)


def assert_graphql_stop_order_fields(
    stop_orders=None,
    stop_order_id=None,
    expire_in_secs=None,
    expiry_strategy=None,
    trigger_direction=None,
    trailing_percent=None,
    trigger_price=None,
    status=None,
    market_id=None,
    size=None,
    price=None,
    side=None,
    party_id=None,
    tforce=None,
    ord_ref=None,
    ord_type=None,
):
    logging.info(f"Stop Order fields checking")
    for stop_order in stop_orders["stopOrders"]["edges"]:
        if stop_order["node"]["submission"]["reference"] == ord_ref:
            if status == "Triggered":
                assert stop_order["node"]["submission"]["price"] == str(
                    marketsTrading.apply_market_precision(market_id, price)
                )
            else:
                assert stop_order["node"]["submission"]["price"] == str(price)
            assert stop_order["node"]["submission"]["marketId"] == market_id

            assert stop_order["node"]["submission"]["size"] == str(size)
            assert stop_order["node"]["submission"]["side"] == sideDict.get(side)["Name"]
            assert stop_order["node"]["submission"]["timeInForce"] == tifDict.get(tforce)["Name"]
            assert stop_order["node"]["submission"]["type"] == orderTypeDict.get(ord_type)["Name"]
            assert stop_order["node"]["submission"]["reference"] == ord_ref

            # Now assert the stop order submission fields
            assert stop_order["node"]["id"] == stop_order_id
            assert stop_order["node"]["triggerDirection"] == trigger_direction
            if expire_in_secs != 0:
                assert stop_order["node"]["expiryStrategy"] == settings.expiryStrategyDict.get(expiry_strategy)["Name"]
            assert stop_order["node"]["status"] == settings.stopOrderStatusDict.get(status)["Name"]
            assert stop_order["node"]["partyId"] == party_id
            assert stop_order["node"]["marketId"] == market_id
            if trigger_price is not None:
                assert stop_order["node"]["price"] == str(trigger_price)
            else:
                assert stop_order["node"]["trigger"]["trailingPercentOffset"] == str(trailing_percent)
            break


def cancel_all_stop_orders(status="Pending"):
    # Function to cancel all stop orders on the network
    # First retrieve the list of Pending stop orders in the network
    # Note: Its possible there might be no Pending stop orders and hence the flag assert_response is set to False
    stop_orders = get_all_stop_orders(status=status, assert_response=False)

    if len(stop_orders) > 0:
        # For each stop order from the list of Pending stop orders, cancel the stop order
        for stop_order in stop_orders["orders"]["edges"]:
            logging.info(f"The stop order is {stop_order}")
            party_id = stop_order["node"]["stopOrder"]["partyId"]
            stop_order_id = stop_order["node"]["stopOrder"]["id"]
            market_id = stop_order["node"]["submission"]["marketId"]
            trader = utils.inverse_trader_lookup(context=settings.context, pubkey=party_id)
            stop_order_cancel(stop_ord_id=stop_order_id, market_id=market_id, trader=trader)

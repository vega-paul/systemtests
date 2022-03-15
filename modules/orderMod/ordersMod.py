import copy
import logging
import concurrent.futures
import grpc
import json
import time
import uuid
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from google.protobuf.json_format import MessageToDict
from settings import *
from vegaapiclient.generated.vega import vega_pb2 as vega
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from vegaapiclient.generated.vega.commands.v1 import commands as cmd
from decorators import *
from modules.walletMod import walletsMod
from modules import grpc_stub_trd_data, exceptionHandler
from modules.marketTrad import marketsTrading
from modules.utils import utils
from modules.utils import tendermint
from managers.layer import Prep_data

prep_data = Prep_data()


def Limit_Order_Submit(
    context,
    market,
    side,
    price,
    trader,
    tforce,
    size=1,
    expireInSecs=None,
    confirm_order=True,
    max_retries=2,
):
    pubkey = context["pubkeys"][trader]
    ord_id = None
    ord_ref = None
    retry_order_count = 0
    while retry_order_count <= max_retries:
        ord_ref = f"{pubkey}-{uuid.uuid4()}"
        expiresAt = 0
        if expireInSecs:
            if isinstance(expireInSecs, int):
                expiresAt = (
                    int(grpc_stub_trd_data().GetVegaTime(Empty()).timestamp)
                    + int(expireInSecs) * 1000000000
                )
            else:
                expiresAt = int(expireInSecs)
        req = {
            "orderSubmission": {
                "marketId": market,
                "price": str(price),
                "size": size,
                "side": sideDict.get(side)["Val"],
                "timeInForce": tifDict.get(tforce)["Val"],
                "expiresAt": expiresAt,
                "type": orderTypeDict.get("Limit")["Val"],
                "reference": ord_ref,
            }
        }
        logging.info(f"Submitting Limit order with ref: {ord_ref} {req}")
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        logging.info(f"Order wallet response: {wallet_response}")
        if "txHash" not in wallet_response:
            assert not confirm_order, f"Unexpected error for order: {wallet_response}"
            return wallet_response
        txHash = wallet_response["txHash"]
        if confirm_order:
            ord_id = CheckOrderOnStream(
                context,
                market=market,
                trader=trader,
                size=size,
                side=side,
                price=str(price),
                ordRef=ord_ref,
                tforce=tforce,
                ordtype="Limit",
            )
            if ord_id not in [None, False]:
                break
            retry_order_count += 1
            trace_missing_order(ord_ref, pubkey, txHash)
            logging.info(f"Limit Order confirm failed - retrying...{retry_order_count}")
        else:
            break
    if confirm_order:
        if ord_id in [None, False]:
            logging.info(
                f"Could not find order in event stream. Checking to see if it can be found via API: {Get_Order_ByRef(ord_ref)}"
            )
        assert ord_id not in [
            None,
            False,
        ], f"Unable to confirm order from events after retries"
        return ord_ref, ord_id
    else:
        return ord_ref, None


def trace_missing_order(ord_ref, pubkey, txHash):
    """Attempts to trace a missing order to provide additional information for diagnostics."""
    logging.info(
        f"Could not find order in event stream. Checking to see if it can be found via API..."
    )
    try:
        Get_Order_ByRef(ord_ref)
    except:
        logging.info(
            "Nope! For additional info, just dumping all orders by this party, in case that sheds any light..."
        )
        logging.info(f"This party has the following orders: {GetOrdersByParty(pubkey)}")
        logging.info(
            f"Checking the original transaction hash in tendermint to see if it knows about it..."
        )
        tendermint.transaction_verify(txHash)
        raise


def Market_Order_Submit(
    context, market, side, trader, tforce, size=1, confirm_order=True
):
    pubkey = context["pubkeys"][trader]
    ord_ref = f"{pubkey}-{uuid.uuid4()}"

    submission = cmd.OrderSubmission(market_id=market)
    submission.type = orderTypeDict.get("Market")["Val"]
    submission.time_in_force = tifDict.get(tforce)["Val"]
    submission.side = sideDict.get(side)["Val"]
    submission.size = size
    submission.reference = ord_ref
    req = {
        "orderSubmission": MessageToDict(
            submission, including_default_value_fields=True
        )
    }
    logging.info(f"Submitting market order with ref: {ord_ref} {req}")
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Order wallet response: {wallet_response}")
    if "txHash" not in wallet_response:
        return wallet_response

    txHash = wallet_response["txHash"]
    ord_id = None
    if confirm_order:
        ord_id = CheckOrderOnStream(
            context,
            market=market,
            trader=trader,
            size=size,
            side=side,
            ordRef=ord_ref,
            tforce=tforce,
            ordtype="Market",
        )
        if ord_id in [None, False]:
            trace_missing_order(ord_ref, pubkey, txHash)
            raise AssertionError(
                f"Could not find order in event stream. See logs for details: {ord_ref}"
            )
    return ord_ref, ord_id


def Pegged_Order_Submit(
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
):
    pubkey = context["pubkeys"][trader]
    ord_id = None
    ord_ref = None
    retry_order_count = 0
    while retry_order_count < 3:
        ord_ref = f"{pubkey}-{uuid.uuid4()}"
        submission = cmd.OrderSubmission(market_id=market)
        submission.type = orderTypeDict.get("Limit")["Val"]
        submission.time_in_force = tifDict.get(tforce)["Val"]
        submission.side = sideDict.get(side)["Val"]
        submission.size = size
        submission.reference = ord_ref
        submission.pegged_order.reference = peggOrdRef.get(pegRef)["Val"]
        submission.pegged_order.offset = str(pegOffset)

        if expireInSecs:
            if isinstance(expireInSecs, int):
                submission.expires_at = (
                    int(grpc_stub_trd_data().GetVegaTime(Empty()).timestamp)
                    + int(expireInSecs) * 1000000000
                )
                # 120000000000
            else:
                submission.expires_at = int(expireInSecs)

        req = {
            "orderSubmission": MessageToDict(
                submission, including_default_value_fields=True
            )
        }
        logging.info(f"Submitting Pegged order with ref: {ord_ref} {req}")
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        if "txHash" not in wallet_response:
            if confirm_order:
                raise AssertionError(
                    f"Error submitting pegged order. Wallet returned: {wallet_response}"
                )
            return wallet_response

        if confirm_order:
            ord_id = CheckOrderOnStream(
                context,
                market=market,
                trader=trader,
                size=size,
                pegOrdRef=pegRef,
                pegOrdOff=pegOffset,
                ordRef=ord_ref,
                tforce=tforce,
                ordtype="Limit",
                status=confirm_status,
            )
            if ord_id is not None:
                break
            retry_order_count += 1
            logging.info(
                f"Pegged Order confirm failed - retrying...{retry_order_count}"
            )
        else:
            break
    if confirm_order:
        assert (
            ord_id is not None
        ), f"Unable to confirm pegged order from events after retries"
        return ord_ref, ord_id
    else:
        return ord_ref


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
    errMsg=None,
):
    pubkey = context["pubkeys"][trader]
    ord_ref = f"{pubkey}-{uuid.uuid4()}"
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
                int(grpc_stub_trd_data().GetVegaTime(Empty()).timestamp)
                + int(expireInSecs) * 1000000000
            )
            # 120000000000
        else:
            submission.expires_at = int(expireInSecs)
    req = {
        "orderSubmission": MessageToDict(
            submission, including_default_value_fields=True
        )
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Submitted Pegged Order {req} response {wallet_response}")
    assert errMsg in wallet_response, f"Unable to find {errMsg} in {wallet_response}"


def cancel_traders_orders(context, traders):
    logging.info(f"Cancelling orders for traders - {traders}")
    now = time.time()
    ord_cnt = 0
    time.sleep(3)  # this is required to allow data-node to catch up with core trx
    for t in traders:
        orders = GetOrdersByParty(context["pubkeys"][t])["orders"]
        if len(orders) == 0:
            logging.info(f"No orders found for trader {t}")
        else:
            logging.info(
                f"Found {len(orders)} for trader {t}. Judge if any need cancelling."
            )
            for ord in orders:
                if ord["status"] in ["STATUS_ACTIVE", "STATUS_PARKED"]:
                    ord_cnt += 1
                    logging.info(f"Cancelling order: {ord['id']}")
                    Cancel_Order(
                        context, market=ord["marketId"], trader=t, orderId=ord["id"]
                    )

    logging.info(f"Cancel Orders {ord_cnt} processed in {time.time() - now}s")
    # if ord_cnt > 0:
    #     time.sleep(3)  # have to sleep to allow data-node to refresh the order status


def cancel_market_orders(context, market):
    now = time.time()
    logging.info(f"Cancel orders for market {market}")
    orders = marketsTrading.GetOrdersByMarket(marketId=market)["orders"]
    if len(orders) == 0:
        logging.info(f"No orders found for market")
        return
    logging.info(f"Orders found for market {len(orders)} {orders}")
    for ord in orders:
        logging.info(f"cancelling {ord['id']} status {ord['status']}")
        # if ord['status'] in ["STATUS_ACTIVE", "STATUS_PARKED"]:
        trader = utils.inverse_trader_lookup(context, ord["partyId"])
        Cancel_Order(context, market=ord["marketId"], trader=trader, orderId=ord["id"])

    logging.info(f"Cancel Orders processed in {time.time() - now}s")
    time.sleep(3)  # have to sleep to allow data-node to refresh the order status
    orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    for o in orders:
        if o["status"] not in [
            "STATUS_CANCELLED",
            "STATUS_REJECTED",
            "STATUS_FILLED",
            "STATUS_EXPIRED",
        ]:
            logging.info(f"*********order still open {o}")


def Cancel_Order(context, market=None, trader=None, orderId=None, confirm_cancel=False):
    assert trader is not None, f"Trader must not be None"
    cancellation = cmd.OrderCancellation()
    if market:
        cancellation.market_id = market
    if orderId:
        cancellation.order_id = orderId
    order_status = Get_Order_ById(orderId)["status"]
    if order_status not in [
        "STATUS_FILLED",
        "STATUS_CANCELLED",
        "STATUS_REJECTED",
        "STATUS_STOPPED",
        "STATUS_EXPIRED",
    ]:
        req = {
            "orderCancellation": MessageToDict(
                cancellation, including_default_value_fields=True
            )
        }
        logging.info(f"Cancelling order for trader {trader} {req}")
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        logging.debug(f"{wallet_response}")
        assert (
            "txHash" in wallet_response
        ), f"unable to sign cancel order via wallet {wallet_response}"
        if orderId is not None and confirm_cancel:
            order_status = None
            now = time.time()
            while order_status != "STATUS_CANCELLED" and now + 10 > time.time():
                order_status = Get_Order_ById(orderId)["status"]
                if order_status == "STATUS_FILLED":
                    logging.info(f"Order filled during cancellation {orderId}")
                    break

            logging.info(f"Confirmed STATUS_CANCELLED status on data-node")
    return


def Exception_Order_Cancellation(
    context, market=None, trader=None, orderId=None, errMsg=None
):
    cancellation = cmd.OrderCancellation()
    if market:
        cancellation.market_id = market
    if orderId:
        cancellation.order_id = orderId

    req = {
        "orderCancellation": MessageToDict(
            cancellation, including_default_value_fields=True
        )
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    assert (
        errMsg in wallet_response
    ), f"Unable to find {errMsg} in wallet response {wallet_response}"


def Limit_Order_Submit_Exception(
    context, market, size, side, price, trader, tforce, errMsg=None, expireInSecs=None
):
    if expireInSecs:
        expires_at = str(
            int(grpc_stub_trd_data().GetVegaTime(Empty()).timestamp)
            + int(expireInSecs) * 1000000000
        )  # 120000000000
    else:

        expires_at = 0
    pubkey = context["pubkeys"][trader]
    ord_ref = f"{pubkey}-{uuid.uuid4()}"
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
        }
    }

    err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Submitted exception order with ref: {ord_ref} {req} {err}")
    assert errMsg in err, f"Exception returned {err} does not contain {errMsg} "


def Market_Order_Submit_Exception(
    context, market, size, side, tforce, trader, errMsg=None
):
    pubkey = context["pubkeys"][trader]
    ord_ref = f"{pubkey}-{uuid.uuid4()}"

    submission = cmd.OrderSubmission(market_id=market)
    submission.type = orderTypeDict.get("Market")["Val"]
    submission.time_in_force = tifDict.get(tforce)["Val"]
    submission.side = sideDict.get(side)["Val"]
    submission.size = size
    submission.reference = ord_ref

    req = {
        "orderSubmission": MessageToDict(
            submission, including_default_value_fields=True
        )
    }
    err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Submitted order with ref: {ord_ref} {req} {err}")
    assert "txHash" in err, f"Order submission error {err}"
    assert errMsg in err, f"Exception returned {err} does not contain {errMsg}"


def Amend_Order(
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
    error_msg=None,
    new_version=2,
    expected_events=None,  # Override how many events we expect to have seen on the stream, i.e: Parked > Active
):
    if expireInSecs:
        expires_at = str(
            int(grpc_stub_trd_data().GetVegaTime(Empty()).timestamp)
            + int(expireInSecs) * 1000000000
        )  # 120000000000
    else:
        expires_at = ""
    if sizeDelta:
        pre_amend_state = Get_Order_ById(orderId=orderId)
        new_size = int(pre_amend_state["size"]) + int(sizeDelta)
    else:
        new_size = None

    amend = Amend_Order_Request(
        market=market,
        trader=trader,
        orderId=orderId,
        price=price,
        sizeDelta=sizeDelta,
        expireInSecs=expires_at,
        timeInForce=timeInForce,
        pOff=pegOff,
        pRef=pegRef,
    )
    req = {"orderAmendment": MessageToDict(amend, including_default_value_fields=True)}
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Order wallet response: {wallet_response}")
    if not "txHash" in wallet_response:
        logging.info(f"Error amending order: {wallet_response}")
        # If we don't want to check error message or confirm the amendment happened, return response to caller.
        if not (confirm_amendment or error_msg):
            return wallet_response

    if error_msg:
        err = utils.find_tx_error_event_by_hash(wallet_response["txHash"])
        assert err
        err = json.loads(err)
        logging.info(err)
        assert error_msg in err["txErrEvent"]["errMsg"]
        return

    if confirm_amendment:
        if expires_at == "":
            expires_at = None

        order_version = new_version
        find_second_order_event = False
        found_ref = Get_Order_ById(
            orderId=orderId, ver=order_version, assert_response=False
        )
        if found_ref is not None:
            found_ref = found_ref["reference"]
        else:
            found_order = Get_Order_ById(orderId=orderId, ver=1)
            found_ref = found_order["reference"]
            order_version = new_version - 1
            find_second_order_event = True
            price = found_order["price"]
            new_size = found_order["size"]

        ord_id = CheckOrderOnStream(
            context,
            ordRef=found_ref,
            market=market,
            trader=trader,
            price=price,
            size=new_size,
            expiresAt=expires_at,
            tforce=timeInForce,
            pegOrdRef=pegRef,
            pegOrdOff=pegOff,
            amendVer=new_version,
            status=status,
            reason=reason,
            first=not bool(expected_events),
            expected_events=expected_events,
        )
        assert ord_id is not None, f"Cannot confirm order amendment {orderId}"

    return


def Amend_Order_Request(
    market,
    trader,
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
        try:
            amendment.price.value = str(price)
        except ValueError as e:
            return str(e)
    if sizeDelta:
        amendment.size_delta = sizeDelta
    if timeInForce:
        amendment.time_in_force = tifDict.get(timeInForce)["Val"]
    if expireInSecs:
        amendment.expires_at.value = int(expireInSecs)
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
    amend = Amend_Order_Request(
        market=market,
        trader=trader,
        orderId=orderId,
        price=price,
        sizeDelta=sizeDelta,
        expireInSecs=expireInSecs,
        timeInForce=timeInForce,
        pOff=pegOff,
        pRef=pegRef,
    )

    req = {"orderAmendment": MessageToDict(amend, including_default_value_fields=True)}
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    assert "txHash", f"Failed to submit order {wallet_response}"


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
    submission = cmd.OrderSubmission()
    if marketId:
        submission.market_id = marketId
    if ordType:
        submission.type = orderTypeDict.get(ordType)["Val"]
    if side:
        submission.side = sideDict.get(side)["Val"]
        # vega_pb2.Side.Buy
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
    req = {
        "orderSubmission": MessageToDict(
            submission, including_default_value_fields=True
        )
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    assert errMsg in wallet_response, f"Unable to find {errMsg} in {wallet_response}"


def CheckLPOrderbookOrdersOnStream(
    market,
    trader=None,
    liq_prov_id=None,
    status=None,
    only_first=True,
    expected_events=None,
    ebus_evnts=None,
):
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
            logging.info(f"Failed to find LP orderbook orders in stream")
            no_status_orders = CheckLPOrderbookOrdersOnStream(
                market, trader, liq_prov_id=None, ebus_evnts=ebus_evnts
            )
            logging.info(
                f"Removing status:'{status}' requirement finds these events: {no_status_orders}"
            )
            return False
        loaded_orders = (json.loads(e)["order"] for e in ebus_evnts)
        if trader is not None:
            loaded_orders = filter(lambda o: o.get("partyId") == trader, loaded_orders)
        if liq_prov_id is not None:
            loaded_orders = filter(
                lambda o: o.get("liquidityProvisionId") == liq_prov_id, loaded_orders
            )
        return (
            next(loaded_orders) if only_first else list(loaded_orders)[:expected_events]
        )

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
                market, trader, ebus_evnts=ebus_evnts,
            )
            logging.info(
                f"Removing status:'{tx_id}' requirement finds these events: {no_status_orders}"
            )
            return False
        loaded_lps = (json.loads(e)["order"] for e in ebus_evnts)
        if trader is not None:
            loaded_lps = filter(lambda o: o.get("partyId") == trader, loaded_lps)
        if liq_prov_id is not None:
            loaded_lps = filter(
                lambda o: o.get("liquidityProvision").get("id") == liq_prov_id, loaded_lps
            )
        return (
            next(loaded_lps) if only_first else list(loaded_lps)[:expected_events]
        )

def CheckOrderOnStream(
    context,
    market,
    trader,
    status=None,
    tforce=None,
    ordtype=None,
    ordRef=None,
    price=None,
    size=1,
    side=None,
    remaining=None,
    reason=None,
    expiresAt=None,
    amendVer=None,
    pegOrdRef=None,
    pegOrdOff=None,
    ebusOrdList=None,
    first=True,  # set to true for selecting 2nd order with same status i.e. order amendments
    expected_events=None,  # Override if you know exactly how many events to expect i.e: pegged repricing.
):
    if ordRef is None:
        assert False, "Order ref must be supplied"
    if ebusOrdList is None:
        if status is None:
            search_state = None
        else:
            search_state = statusDict.get(status)["Name"]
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
            logging.info(f"Failed to find order in stream ref {ordRef}")
            ebus_evnts = utils.scan_events(
                busEventTypeDict.get("Order")["Name"],
                search_list=[],
                tmout=time.time() + 10,
                ref=ordRef,
                OnlyFirstOrder=first,
            )
            logging.info(
                f"Removing '{search_state}' requirement finds these events: {ebus_evnts}"
            )
            return False

        if not first:
            expected_events = 1 if expected_events is None else expected_events
            assert (
                len(ebus_evnts) >= expected_events
            ), f"Expecting at least {expected_events} order events but we only found one {ebus_evnts}"
        found = False
        exception = None
        for event_order in ebus_evnts:
            order = json.loads(event_order)["order"]
            logging.info(f"Comparing order: {order}")
            if amendVer and order.get("version") != str(amendVer):
                continue
            if compare_order(order, amendVer, "version"):
                assert order.get("updatedAt") != ""
            if first and status:
                compare_order(order, status, "status", statusDict)
            elif status:
                if order.get("status") != statusDict.get(status)["Name"]:
                    continue
            try:
                compare_order(order, ordtype, "type", orderTypeDict)
                compare_order(order, tforce, "timeInForce", tifDict)
                compare_order(order, side, "side", sideDict)
                compare_order(order, price, "price")
                compare_order(order, size, "size")
                compare_order(order, remaining, "remaining")
                compare_order(order, reason, "reason")
                compare_order(order, expiresAt, "expiresAt")
                compare_order(
                    order.get("peggedOrder"), pegOrdRef, "reference", peggOrdRef
                )
                compare_order(order.get("peggedOrder"), pegOrdOff, "offset")
                found = True
            except AssertionError as e:
                exception = e
                continue
            logging.info(f"Order {ordRef} confirmed match")
            return order.get("id")
        if not found and exception:
            # Throw last exception if we didn't find an order and there was one.
            raise exception
        logging.info(
            f"Couldn't confirm order using events {ebus_evnts} so will get Order by ordRef"
        )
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
                    )
                    return order["id"]

                assert False, "Order {} not as expected".format(order)
        else:
            assert (
                False
            ), "Order ref.: {} not found by reference. This should never happen".format(
                ordRef
            )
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
):
    if "order" in order:
        order = order["order"]
    if id:
        assert order["id"] == id, "Order ID mismatch"
    if marketId:
        assert order["marketId"] == marketId, "Market ID mismatch: %s" % order["id"]
    if partyId:
        if partyId in context["pubkeys"]:
            assert order["partyId"] == context["pubkeys"][partyId], (
                "PartyId mismatch: %s" % order["id"]
            )
        else:
            assert order["partyId"] == partyId, "PartyId mismatch: %s" % order["id"]
    if size:
        assert order["size"] == str(size), "Size mismatch: %s" % order["id"]
    if price:
        assert order["price"] == str(price), "Price mismatch: %s" % order["id"]
    if remaining:
        assert order["remaining"] == str(remaining), (
            "Remaining mismatch: %s" % order["id"]
        )
    if status:
        assert order["status"] == statusDict.get(status)["Name"], (
            "Status mismatch: %s" % order["id"]
        )
    if reason:
        assert order["reason"] == orderErrorDict.get(reason)["Name"], (
            f"Order: {order['id']} - "
            f"Reason mismatch: Exp. "
            f"{orderErrorDict.get(reason)['Name']},"
            f"Rec: {orderErrorDict.get(order['reason'])['Name']}"
        )
    if tif:
        assert order["timeInForce"] == tifDict.get(tif)["Name"], (
            "TiF mismatch: %s" % order["id"]
        )
    if side:
        assert order["side"] == sideDict.get(side)["Name"], (
            "Side mismatch: %s" % order["id"]
        )
    if kind:
        assert order["type"] == orderTypeDict.get(kind)["Name"], (
            "Type mismatch: %s" % order["id"]
        )
    if version:
        assert order["version"] == str(version), "Version mismatch"
        assert order["updatedAt"] != "", "updatedAt not set for order: %s" % order["id"]


def Get_Order_ById(orderId, ver=1, assert_response=True):
    now = time.time()
    while now + 10 > time.time():
        try:
            request = trd.OrderByIDRequest(order_id=orderId, version=ver)
            response = grpc_stub_trd_data().OrderByID(request)
            jsons = to_json(response)
        except grpc.RpcError as e:
            time.sleep(0.2)
        else:
            return jsons["order"]
    if assert_response:
        assert False, f"Unable to retrieve order_by_id {orderId} {ver}"
    else:
        return None


def Get_Order_ByRef(ref_id):
    get_order_retry = 0
    jsons = {}
    while get_order_retry < 50:
        try:
            request = trd.OrderByReferenceRequest(reference=str(ref_id))
            response = grpc_stub_trd_data().OrderByReference(request)
            jsons = to_json(response)
        except grpc.RpcError as e:
            get_order_retry += 1
            time.sleep(0.2)
        else:
            break
    assert (
        get_order_retry < 50
    ), f"Unable to retrieve OrderByReference within 50 seconds {ref_id}"
    return jsons["order"]


def OrderVersions_ById(orderId):
    request = trd.OrderVersionsByIDRequest(order_id=str(orderId))
    return to_json(order_version_by_id(request))


def OrderHasAllFields(order):
    assert order["order"].get("id"), "No Order ID"
    assert order["order"].get("marketId"), "No MarketId in Order"
    assert order["order"].get("partyId"), "No PartyId in order"
    assert order["order"].get("size"), "No Size in Order"
    assert order["order"].get("price"), "No Price in Order"
    assert order["order"].get("remaining"), "No Remaining in Order"
    assert order["order"].get("status"), "No Status in Order"
    assert order["order"].get("reason"), "No Reason in Order"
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
    assert "reason" in order, "No Reason in Order"
    assert "timeInForce" in order, "No TimeInForce in Order"
    assert "side" in order, "No Side in Order"
    assert "type" in order, "No Type in Order"
    assert "version" in order, "No Version in Order"
    assert "updatedAt" in order, "No UpdatedAt in Order"


def _GetOrdsByParty(context, party_id):
    request = trd.OrdersByPartyRequest(party_id=context["pubkeys"][party_id])
    return to_json(orders_by_party(grpc_stub_trd_data, request))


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
        vo = vega.Order(
            pegged_order=vega.PeggedOrder(
                reference=peggOrdRef.get(pegRef)["Val"], offset=int(pegOff)
            )
        )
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
    request = trd.EstimateFeeRequest(order=order)
    return to_json(estimate_fee(request))


def EstimateOrderMargins(order):
    request = trd.EstimateMarginRequest(order=order)
    return to_json(estimate_margin(request))


def CheckOrdersAfterAuctionEnd(marketId):
    m_orders = marketsTrading.GetOrdersByMarket(marketId)
    if not m_orders:
        assert False, "Expected orders but got none for: {}".format(marketId)
    for i in range(0, len(m_orders["orders"])):
        if "time_in_force" in m_orders["orders"][i]:
            if m_orders["orders"][i]["timeInForce"] == tifDict.get("GFA")["Val"]:
                if (
                    m_orders["orders"][i]["status"]
                    != statusDict.get("Cancelled")["Val"]
                    or m_orders["orders"][i]["status"]
                    != statusDict.get("Filled")["Val"]
                ):
                    assert False, "GFA order not Cancelled/Filled: {}".format(
                        m_orders["orders"][i]
                    )


def CheckOrderStatus(
    order_id=None,
    order_ref=None,
    status="STATUS_ACTIVE",
):
    assert order_id or order_ref, "Please provide either order id or order ref."
    if order_id:
        order = Get_Order_ById(order_id)
    else:
        order = Get_Order_ByRef(order_ref)
    logging.info(order["status"])
    assert order["status"] == status


def LiqProvisionSubmission(
    context,
    marketId=None,
    trader=None,
    commitAmt=None,
    fee=None,
    sells=None,
    buys=None,
    ref=None,
):
    submission = cmd.LiquidityProvisionSubmission(market_id=marketId)
    submission.fee = str(fee)
    submission.commitment_amount = str(commitAmt)
    submission.buys.extend(buys)
    submission.sells.extend(sells)
    submission.reference = ref
    req = {
        "liquidityProvisionSubmission": MessageToDict(
            submission, including_default_value_fields=True
        )
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(
        f"Submitted LiqProvisionSubmission with ref: {ref} {req} {wallet_response}"
    )
    if "txHash" not in wallet_response:
        return wallet_response

    return wallet_response


def LiqProvisionCancellation(context, trader, marketId=None):
    submission = cmd.LiquidityProvisionCancellation(market_id=marketId)
    req = {
        "liquidityProvisionCancellation": MessageToDict(
            submission, including_default_value_fields=True
        )
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(
        f"Submitted LiqProvisionCancellation with ref: {req} {wallet_response}"
    )
    assert "txHash" in wallet_response
    return wallet_response


def LiqProvisionAmendment(
    context,
    marketId=None,
    trader=None,
    commitAmt=None,
    fee=None,
    sells=None,
    buys=None,
    ref=None,
):
    submission = cmd.LiquidityProvisionAmendment(market_id=marketId)
    submission.fee = str(fee)
    submission.commitment_amount = str(commitAmt)
    submission.buys.extend(buys)
    submission.sells.extend(sells)
    submission.reference = ref
    req = {
        "liquidityProvisionAmendment": MessageToDict(
            submission, including_default_value_fields=True
        )
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Submitted LiqProvisionAmendment with ref: {req} {wallet_response}")
    # assert "txHash" in wallet_response
    return wallet_response


def LiqProOrderShapes(shapeL=None):
    ordList = []
    if shapeL is None:
        return ordList
    if len(shapeL[0]) > 0:
        for i in range(len(shapeL)):
            lpord = vega.LiquidityOrder(
                reference=peggOrdRef.get(shapeL[i][1])["Val"],
                proportion=int((shapeL[i][0])),
                offset=str(shapeL[i][2]),
            )
            ordList.append(lpord)
    return ordList


def ProvideLiquidity(
    context,
    marketId=None,
    trader=None,
    commitment=None,
    fee=None,
    buyshape=None,
    sellshape=None,
    ref="",
):
    bshp = LiqProOrderShapes(buyshape)
    sshp = LiqProOrderShapes(sellshape)
    return LiqProvisionSubmission(
        context,
        marketId=marketId,
        trader=trader,
        commitAmt=commitment,
        fee=fee,
        sells=sshp,
        buys=bshp,
        ref=ref,
    )


def AmendLiquidity(
    context,
    marketId=None,
    trader=None,
    commitment=None,
    fee=None,
    buyshape=None,
    sellshape=None,
    ref="",
):
    bshp = LiqProOrderShapes(buyshape)
    sshp = LiqProOrderShapes(sellshape)
    return LiqProvisionAmendment(
        context,
        marketId=marketId,
        trader=trader,
        commitAmt=commitment,
        fee=fee,
        sells=sshp,
        buys=bshp,
        ref=ref,
    )


def CancelLiquidity(
    context,
    trader,
    marketId=None,
):
    LiqProvisionCancellation(context, trader, marketId=marketId)


def CheckLPOrders(lpd=None, status=None, sides="both"):
    bsList = ["buys", "sells"]
    if sides != "both":
        bsList = [sides]
    for bs in bsList:
        for ordId in lpd.get(bs):
            if ordId != "":
                response = catch_rpc_error(lambda: Get_Order_ById(ordId))
                if isinstance(response, dict):
                    assert (
                        response.get("status") == statusDict[status]["Name"]
                    ), response


def order_version_by_id(req):
    return catch_rpc_error(lambda: grpc_stub_trd_data().OrderVersionsByID(req))


def estimate_fee(req):
    return catch_rpc_error(lambda: grpc_stub_trd_data().EstimateFee(req))


def estimate_margin(req):
    return catch_rpc_error(lambda: grpc_stub_trd_data().EstimateMargin(req))


def order_by_id(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub().OrderByID(req))


def orders_by_party(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub().OrdersByParty(req))


def orders_by_ref(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub().OrderByReference(req))


def to_json(payload):
    return json.loads(MessageToJson(payload, including_default_value_fields=True))


def catch_rpc_error(func):
    try:
        return func()
    except grpc.RpcError as e:
        if (
            e.code() == grpc.StatusCode.INTERNAL
            or e.code() == grpc.StatusCode.INVALID_ARGUMENT
        ):
            exceptionHandler.get_status_metadata(e)
        else:
            raise e


def ensure_order_submit_id(payload):
    assert payload["blob"] != ""
    assert payload["submitId"] != "", "No submitID for order: %s" % payload
    return payload["submitId"]


def submit_orders_to_add_price_liquidity(
    context, marketId, bestBid=100, bestAsk=100100
):
    logging.info(
        "Provide market liquidity - submitting orders to cross and remain uncrossed"
    )
    prep_data.traders(
        context,
        trader_type="liquidity_providers",
        count=2,
        deposit=True,
        update_balance=True,
    )
    _tr = context["liquidity_providers"]

    order_profile_dict = [
        {
            "market": marketId,
            "size": 5,
            "price": 1001,
            "side": "Buy",
            "trader": _tr[0],
            "tforce": "GTC",
        },
        {
            "market": marketId,
            "size": 5,
            "price": 951,
            "side": "Sell",
            "trader": _tr[1],
            "tforce": "GTC",
        },
        {
            "market": marketId,
            "size": 5,
            "price": 900,
            "side": "Buy",
            "trader": _tr[0],
            "tforce": "GTC",
        },
        {
            "market": marketId,
            "size": 5,
            "price": 1200,
            "side": "Sell",
            "trader": _tr[1],
            "tforce": "GTC",
        },
        {
            "market": marketId,
            "size": 1,
            "price": bestBid,
            "side": "Buy",
            "trader": _tr[0],
            "tforce": "GTC",
        },
        {
            "market": marketId,
            "size": 1,
            "price": bestAsk,
            "side": "Sell",
            "trader": _tr[1],
            "tforce": "GTC",
        },
    ]
    order_list = prep_data.pool_limit_orders(context, order_profile_dict)

    # one pair of orders should have matched so we wait for that

    passive_id = order_list[0][1]
    aggressive_id = order_list[1][1]
    trade = []
    now = time.time()
    logging.info(f"Waiting for liq orders to produce trade....")
    wait_time = 30
    while now + wait_time > time.time():
        trade = utils.scan_events(
            busEventTypeDict.get("Trade")["Name"],
            search_list=[passive_id, aggressive_id],
        )
        if len(trade) > 0:
            secs = time.time() - now
            logging.info(f"Trade found in {secs}s")
            break
    if len(trade) == 0:
        logging.info("dump all orders for analysis as was unable to find trade")
        orders = marketsTrading.GetOrdersByMarket(marketId)
        for ord in orders:
            logging.info(ord)

    assert (
        len(trade) > 0
    ), f"Core did not match market reset orders in {wait_time}s- trade missing - market state in jeopardy!"


def GetOrdersByParty(pubkey):
    pagination = trd.Pagination(limit=0)
    request = trd.OrdersByPartyRequest(party_id=pubkey, pagination=pagination)
    response = None
    now = time.time()
    while time.time() < now + 20:
        try:
            response = grpc_stub_trd_data().OrdersByParty(request)
        except grpc.RpcError:
            logging.debug(f"OrdersByPartyRequest response not ready yet {pubkey}")
            continue
        else:
            break
    logging.debug(f"orders by party are {response}")
    return to_json(response)


@timefunc
def reset_market(
    context,
    market,
    cancel_traders=None,
    state_reqd="TRADING_MODE_CONTINUOUS",
    bestBid=100,
    bestAsk=100000,
    submit_liquidity=True,
    keep_orders=False,
    recursive=False,
):
    original_cancel_traders = copy.deepcopy(
        cancel_traders
    )  # Keep a note in case we need to try function at the end
    current_state = marketsTrading.GetMarketData(
        marketId=market, marketData="marketTradingMode"
    )
    # If currently in opening auction, but we want to be in Auction, we have to become continuous first.
    if (
        state_reqd == "TRADING_MODE_MONITORING_AUCTION"
        and current_state == "TRADING_MODE_OPENING_AUCTION"
    ):
        reset_market(
            context,
            market,
            cancel_traders,
            "TRADING_MODE_CONTINUOUS",
            bestBid,
            bestAsk,
            submit_liquidity,
            keep_orders,
        )
        current_state = marketsTrading.GetMarketData(
            marketId=market, marketData="marketTradingMode"
        )

    if not cancel_traders:
        cancel_traders = []
    else:
        cancel_traders = (
            [cancel_traders] if type(cancel_traders) is str else [cancel_traders]
        )
    logging.info(
        f"Reset - target state {state_reqd} current state {current_state} {market}"
    )

    if len(cancel_traders) > 0:
        logging.info(f"Reset - Cancelling specific traders orders {cancel_traders}....")
        cancel_traders_orders(context, [context["traders"][t] for t in cancel_traders])
        current_state = marketsTrading.GetMarketData(
            marketId=market, marketData="marketTradingMode"
        )

    if (
        state_reqd == "TRADING_MODE_MONITORING_AUCTION"
        and current_state == "TRADING_MODE_MONITORING_AUCTION"
    ):
        if not keep_orders:
            logging.info("Reset - Cancelling traders orders....")
            cancel_traders_orders(context, context["traders"])

    if "CONTINUOUS" in state_reqd and "CONTINUOUS" in current_state:
        logging.info("Reset - Cancelling traders orders....")
        cancel_traders_orders(context, context["traders"])
        current_state = marketsTrading.GetMarketData(
            marketId=market, marketData="marketTradingMode"
        )
        # do we need to submit liq here again?

    if "AUCTION" in state_reqd and "CONTINUOUS" in current_state:
        logging.info("Cancelling liquidity orders....")
        cancel_traders_orders(context, context["liquidity_providers"])
        if not keep_orders:
            logging.info("Reset - Cancelling traders orders....")
            cancel_traders_orders(context, context["traders"])
        current_state = marketsTrading.GetMarketData(
            marketId=market, marketData="marketTradingMode"
        )

    if "CONTINUOUS" in state_reqd and "AUCTION" in current_state:
        if not keep_orders:
            logging.info("Reset - Cancelling traders orders....")
            cancel_traders_orders(context, context["traders"])
        if submit_liquidity:
            logging.info("Reset - Resubmitting liquidity....")
            submit_orders_to_add_price_liquidity(context, market, bestBid, bestAsk)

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
                cancel_traders=original_cancel_traders,
                state_reqd=state_reqd,
                bestBid=bestBid,
                bestAsk=bestAsk,
                submit_liquidity=submit_liquidity,
                keep_orders=keep_orders,
                recursive=True,  # So that we don't potentially enter an infinite loop!
            )
        else:
            logging.info("!!!!!!!!!!!!Second attempt to reset market failed!")
            # We already failed once, we've been called again. raise the error!
            raise


def compare_order(order, expected, actual_val, lookup_dict=None):
    if expected is not None and order is not None:
        if lookup_dict:
            expected = lookup_dict.get(expected)["Name"]
        actual = order.get(actual_val)
        assert str(expected) == str(
            actual
        ), f"Order mismatch field {actual_val} expected {expected} actual {actual} {order}"


def clear_order_book(context, market, side=None):
    logging.info(f"Clearing {side} side of order book for market {market}")
    if side is None:
        side = ["Buy", "Sell"]
    if "Sell" in side:
        Market_Order_Submit(
            context,
            market=context["MarketID_Enacted"],
            size=500,
            side="Sell",
            trader=context["whales"][0],
            tforce="IOC",
        )
    if "Buy" in side:
        Market_Order_Submit(
            context,
            market=context["MarketID_Enacted"],
            size=500,
            side="Buy",
            trader=context["whales"][0],
            tforce="IOC",
        )
    time.sleep(2)


def WaitOrderFilled(order_ref, timeout=10):
    order_status = False
    start = time.time()
    order = Get_Order_ByRef(order_ref)
    if "status" in order:
        order_status = order["status"]
    logging.info(order)
    while time.time() < start + timeout and order_status != "STATUS_FILLED":
        time.sleep(0.2)
        order = Get_Order_ByRef(order_ref)
        if "status" in order:
            order_status = order["status"]
        logging.info(f"Waiting for order to be filled... {order}")
    assert order_status == "STATUS_FILLED"

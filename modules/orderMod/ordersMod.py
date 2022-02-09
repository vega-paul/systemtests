import json
import time
import uuid
import grpc
import pytest
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from google.protobuf.json_format import MessageToDict
from settings import *
from vegaapiclient.generated.vega import vega_pb2 as vega
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from vegaapiclient.generated.vega.commands.v1 import commands as cmd
from types import SimpleNamespace
from modules.walletMod import walletsMod
from modules import grpc_stub_trd_data, exceptionHandler
from modules.marketTrad import marketsTrading
from modules.utils import utils
from managers.layer import Prep_data

prep_data = Prep_data()


def Limit_Order_Submit(context, market, side, price, trader, tforce, size=1, expireInSecs=None, confirm_order=False,
                       confirm_status='Active', max_retries=2
                       ):
    pubkey = context["walletsPubKeys"][trader]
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
        logging.info(f"Submitting order with ref: {ord_ref} {req}")
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        assert "txHash" in wallet_response, f"Order submission error {wallet_response}"

        if confirm_order:
            ord_id = CheckOrderOnStream(
                context,
                market=market,
                trader=trader,
                size=size,
                price=str(price),
                ordRef=ord_ref,
                tforce=tforce,
                ordtype="Limit"
            )
            if ord_id is not None and ord_id is not False:
                break
            retry_order_count += 1
            logging.info(f"Order confirm failed - retrying...{retry_order_count}")
        else:
            break
    if confirm_order:
        assert ord_id is not None and ord_id is not False, f"Unable to confirm order from events after retries"
        return ord_ref, ord_id
    else:
        return ord_ref


def Market_Order_Submit(context, market, size, side, trader, tforce):
    pubkey = context["walletsPubKeys"][trader]
    ord_ref = f"{pubkey}-{uuid.uuid4()}"

    submission = cmd.OrderSubmission(market_id=market)
    submission.type = orderTypeDict.get("Market")["Val"]
    submission.time_in_force = tifDict.get(tforce)["Val"]
    submission.side = sideDict.get(side)["Val"]
    submission.size = size
    submission.reference = ord_ref
    req = {
        'orderSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    logging.info(f"Submitting market order with ref: {ord_ref} {req}")
    walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    return ord_ref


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
):
    pubkey = context["walletsPubKeys"][trader]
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
        'orderSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Submitted Pegged Order {req} response {wallet_response}")
    return ord_ref


def Exception_Pegged_Order_Submit(context,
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
    pubkey = context["walletsPubKeys"][trader]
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
        'orderSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Submitted Pegged Order {req} response {wallet_response}")
    assert errMsg in wallet_response, f"Unable to find {errMsg} in {wallet_response}"


def Cancel_Order(context, market=None, trader=None, orderId=None):
    assert trader is not None, f"Trader must not be None"
    cancellation = cmd.OrderCancellation()
    if market:
        cancellation.market_id = market
    if orderId:
        cancellation.order_id = orderId
    logging.info(f"Cancelling order {orderId} in market {market}")
    req = {
        'orderCancellation': MessageToDict(cancellation, including_default_value_fields=True)
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.debug(f"{wallet_response}")
    assert 'txHash' in wallet_response, f"unable to sign cancel order via wallet {wallet_response}"
    return wallet_response


def Exception_Order_Cancellation(context, market=None, trader=None, orderId=None, errMsg=None
                                 ):
    cancellation = cmd.OrderCancellation()
    if market:
        cancellation.market_id = market
    if orderId:
        cancellation.order_id = orderId

    req = {
        'orderCancellation': MessageToDict(cancellation, including_default_value_fields=True)
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    assert errMsg in wallet_response, f"Unable to find {errMsg} in wallet response {wallet_response}"


def Limit_Order_Submit_Exception(context, market, size, side, price, trader, tforce, errMsg=None, expireInSecs=None
                                 ):
    if expireInSecs:
        expires_at = str(
            int(grpc_stub_trd_data().GetVegaTime(Empty()).timestamp)
            + int(expireInSecs) * 1000000000
        )  # 120000000000
    else:
        expires_at = ''
    pubkey = context["walletsPubKeys"][trader]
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
    assert "txHash" in err, f"Order submission error {err}"
    assert errMsg in err, f"Exception returned {err} does not contain {errMsg} "


def Market_Order_Submit_Exception(context, market, size, side, tforce, trader, errMsg=None):
    pubkey = context["walletsPubKeys"][trader]
    ord_ref = f"{pubkey}-{uuid.uuid4()}"

    submission = cmd.OrderSubmission(market_id=market)
    submission.type = orderTypeDict.get("Market")["Val"]
    submission.time_in_force = tifDict.get(tforce)["Val"]
    submission.side = sideDict.get(side)["Val"]
    submission.size = size
    submission.reference = ord_ref

    req = {
        'orderSubmission': MessageToDict(submission, including_default_value_fields=True)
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

    req = {
        'orderAmendment': MessageToDict(amend, including_default_value_fields=True)
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    assert "txHash", f"Failed to submit order {wallet_response}"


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
        amendment.pegged_offset.value = pOff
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

    req = {
        'orderAmendment': MessageToDict(amend, including_default_value_fields=True)
    }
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
        errMsg=None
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
        'orderSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    assert errMsg in wallet_response, f"Unable to find {errMsg} in {wallet_response}"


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
        first=True  # set to true for selecting 2nd order with same status i.e. order amendments
):
    if ordRef is None:
        assert False, "Order ref must be supplied"
    if ebusOrdList is None:
        if status is None:
            search_state = None
        else:
            search_state = statusDict.get(status)['Name']
        ebus_evnts = utils.scan_events(
            busEventTypeDict.get("Order")["Name"],
            search_list=[],
            tmout=time.time() + 10,
            ref=ordRef,
            state=search_state,
            OnlyFirstOrder=first
        )
        if len(ebus_evnts) == 0:
            logging.info(f"Failed to find order in stream ref {ordRef}")
            return False

        if not first:
            assert len(ebus_evnts) == 2, f"Expecting two order events but we only found one {ebus_evnts}"

        for ordStream_str in ebus_evnts:
            ordStream = json.loads(ordStream_str, object_hook=lambda d: SimpleNamespace(**d))

            if ordStream.order.reference == ordRef:
                if amendVer:
                    if ordStream.order.version != amendVer:
                        print("Order version not matching")
                        continue
                    assert (
                            ordStream.order.updatedAt != ""
                    ), "Order updatedAt not set"
                if first and status:
                    stat = statusDict.get(status)["Name"]
                    logging.info(f"ordStream.order.status={ordStream.order.status} stat={stat}")
                    assert (
                            ordStream.order.status == stat
                    ), "Order status: Expected: {}," " Received: {} - {}".format(
                        statusDict.get(status)["Name"],
                        ordStream.order.status,
                        ordStream.order,
                    )
                elif status:
                    stat = statusDict.get(status)["Name"]
                    logging.info(f"Checking 2nd order for stat {stat} == {ordStream.order.status}")
                    if ordStream.order.status != stat:
                        # we're looking for a specific status,
                        # not always the first event for this order
                        continue
                    else:
                        # The status matches, just assert true
                        assert True
                if ordtype:
                    assert (
                            ordStream.order.type
                            == orderTypeDict.get(ordtype)["Name"]
                    ), (
                            "Order type mismatch for order: %s"
                            % ordStream.order.id
                    )
                if tforce:
                    assert (
                            ordStream.order.timeInForce
                            == tifDict.get(tforce)["Name"]
                    ), (
                            "Order TiF mismatch for order: %s"
                            % ordStream.order.id
                    )
                if price:
                    assert ordStream.order.price == str(price), (
                            "Order Price mismatch for order: %s"
                            % ordStream.order.id
                    )
                if size:
                    assert ordStream.order.size == str(size), (
                            "Order Size mismatch for order: %s"
                            % ordStream.order.id
                    )
                if side:
                    assert (
                            ordStream.order.side
                            == sideDict.get(side)["Name"]
                    )
                if remaining:
                    assert ordStream.order.remaining == remaining, (
                            "Order remaining mismatch: %s"
                            % ordStream.order.id
                    )
                if reason:
                    assert (
                            ordStream.order.reason
                            == orderErrorDict.get(reason)["Name"]
                    ), (
                            "Order Reason mismatch: %s" % ordStream.order.id
                    )
                if expiresAt:
                    assert ordStream.order.expires_at == expiresAt, (
                            "Order expiresAt mismatch: %s"
                            % ordStream.order.id
                    )
                if pegOrdRef:
                    assert (
                            ordStream.order.pegged_ordStream.order.reference
                            == peggOrdRef.get(pegOrdRef)["Name"]
                    )
                if pegOrdOff:
                    assert (
                            ordStream.order.pegged_ordStream.order.offset == pegOrdOff
                    )
                return ordStream.order.id
        logging.info(f"Couldn't confirm order using events {ebus_evnts} so will get Order by ordRef")
        order = Get_Order_ByRef(ordRef)
        if order:
            if "id" in order:
                logging.info(f"Order found ordRef {ordRef}"
                             f"size {size} price {price} tforce {tforce} status {status} side {side} ordtype {ordtype}")
                if (
                        size
                        and price
                        and tforce
                        and status
                        and side
                        and ordtype
                ):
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
            assert False, "Order ref.: {} not found by reference. This should never happen".format(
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


def OrderStreamCheck(context,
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
        if context["walletsPubKeys"][trader] != order.party_id:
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


def Get_Order_ByRef(ref_id):
    request = trd.OrderByReferenceRequest(reference=str(ref_id))
    retries = 0
    while retries < 10:
        try:
            jsons = to_json(grpc_stub_trd_data().OrderByReference(request))
            return jsons.get("order")
        except grpc.RpcError as e:
            logging.info(f" grpc_stub_trd_data().OrderByReference grpc failure - retry {retries}")
        # jsons = to_json(orders_by_ref(grpc_stub_trd_data, request))
        retries += 1
        time.sleep(1)
    logging.info(f" grpc_stub_trd_data().OrderByReference fails to return response")
    return


def Verify_Order(context,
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
        if partyId in context["walletsPubKeys"]:
            assert order["partyId"] == context["walletsPubKeys"][partyId], (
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
        assert order["updatedAt"] != "", (
                "updatedAt not set for order: %s" % order["id"]
        )


def Get_Order_ById(orderId, ver=0):
    get_order_retry = 0
    jsons = {}
    while get_order_retry < 10:
        try:
            request = trd.OrderByIDRequest(order_id=str(orderId), version=ver)
            response = order_by_id(grpc_stub_trd_data, request)
            jsons = to_json(response)
        except grpc.RpcError as e:
            get_order_retry += 1
            time.sleep(1)
        else:
            break
    assert get_order_retry < 10, f"Unable to retrieve order_by_id within 10 seconds {orderId} {ver}"
    return jsons["order"]


def OrderVersions_ById(orderId):
    request = trd.OrderVersionsByIDRequest(order_id=str(orderId))
    return to_json(order_version_by_id(grpc_stub_trd_data(), request))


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
    request = trd.OrdersByPartyRequest(party_id=context["walletsPubKeys"][party_id])
    return to_json(orders_by_party(grpc_stub_trd_data, request))


def VegaOrder(marketId=None,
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


@pytest.fixture(scope="module")
def EstimateOrderFees(grpc_stub_trd_data):
    def _EstimateFees(order):
        request = trd.EstimateFeeRequest(order=order)
        return to_json(estimate_fee(grpc_stub_trd_data, request))

    return _EstimateFees


@pytest.fixture(scope="module")
def EstimateOrderMargins(grpc_stub_trd_data):
    def _EstimateMargins(order):
        request = trd.EstimateMarginRequest(order=order)
        return to_json(estimate_margin(grpc_stub_trd_data, request))

    return _EstimateMargins


def CheckOrdersAfterAuctionEnd(marketId):
    m_orders = marketsTrading.GetOrdersByMarket(marketId)
    if not m_orders:
        assert False, "Expected orders but got none for: {}".format(marketId)
    for i in range(0, len(m_orders["orders"])):
        if "time_in_force" in m_orders["orders"][i]:
            if (
                    m_orders["orders"][i]["timeInForce"]
                    == tifDict.get("GFA")["Val"]
            ):
                if (
                        m_orders["orders"][i]["status"]
                        != statusDict.get("Cancelled")["Val"]
                        or m_orders["orders"][i]["status"]
                        != statusDict.get("Filled")["Val"]
                ):
                    assert False, "GFA order not Cancelled/Filled: {}".format(
                        m_orders["orders"][i]
                    )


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
        'liquidityProvisionSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Submitted LiqProvisionSubmission with ref: {ref} {req} {wallet_response}")
    assert "txHash" in wallet_response
    return wallet_response


def LiqProvisionCancellation(
        context,
        trader,
        marketId=None
):
    submission = cmd.LiquidityProvisionCancellation(market_id=marketId)
    req = {
        'liquidityProvisionCancellation': MessageToDict(submission, including_default_value_fields=True)
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Submitted LiqProvisionCancellation with ref: {req} {wallet_response}")
    assert "txHash" in wallet_response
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


def ProvideLiquidity(context,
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
    LiqProvisionSubmission(
        context,
        marketId=marketId,
        trader=trader,
        commitAmt=commitment,
        fee=fee,
        sells=sshp,
        buys=bshp,
        ref=ref,
    )


def CancelLiquidity(context,
                    trader,
                    marketId=None,
                    ):
    LiqProvisionCancellation(
        context,
        trader,
        marketId=marketId
    )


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
                            response.get("status")
                            == statusDict[status]["Name"]
                    ), response


def order_version_by_id(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub().OrderVersionsByID(req))


def estimate_fee(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub().EstimateFee(req))


def estimate_margin(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub().EstimateMargin(req))


#
# def prepare_liquidity_provision(grpc_stub, req):
#     return catch_rpc_error(lambda: grpc_stub().PrepareLiquidityProvision(req))

#

# def prepare_liquidity_provision(grpc_stub, req):
#     return catch_rpc_error(lambda: grpc_stub().PrepareLiquidityProvision(req))

#
# def prepare_submit_order(grpc_stub, req):
#     return catch_rpc_error(lambda: grpc_stub().PrepareSubmitOrder(req))
#
#
# def prepare_cancel_order(grpc_stub, req):
#     return catch_rpc_error(lambda: grpc_stub().PrepareCancelOrder(req))
#
#
# def prepare_amend_order(grpc_stub, req):
#     return catch_rpc_error(lambda: grpc_stub().PrepareAmendOrder(req))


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


def EndAuctionPriceAndLiquidity(context, marketId, openBook=False):
    logging.info("Provide market liquidity - submitting orders to cross and remain uncrossed")
    if 'liquidity_traders' not in context:
        _tr = prep_data.traders(context, count=2, trader_type='liquidity_providers', deposit=True)
    else:
        _tr = context['liquidity_providers']
    Limit_Order_Submit(
        context,
        market=marketId,
        size=5,
        price=1000,
        side="Buy",
        trader=_tr[0],
        tforce="GTC",
    )
    Limit_Order_Submit(
        context,
        market=marketId,
        size=5,
        price=1000,
        side="Sell",
        trader=_tr[1],
        tforce="GTC",
    )
    Limit_Order_Submit(
        context,
        market=marketId,
        size=5,
        price=900,
        side="Buy",
        trader=_tr[0],
        tforce="GTC",
    )
    Limit_Order_Submit(
        context,
        market=marketId,
        size=5,
        price=1200,
        side="Sell",
        trader=_tr[1],
        tforce="GTC",
    )
    if not openBook:
        Cancel_Order(context, market=marketId, trader=_tr[0])
        Cancel_Order(context, market=marketId, trader=_tr[1])


def EndAuctionBidAsk(context, marketId, bestBid=100, bestAsk=100100):
    if 'liquidity_providers' not in context:
        _tr = prep_data.traders(context, count=2, trader_type='liquidity_providers', deposit=True)
    else:
        _tr = context['liquidity_providers']
    logging.info(f"Provide market liquidity - bestOffer/Bid")
    Limit_Order_Submit(
        context,
        market=marketId,
        size=1,
        price=bestBid,
        side="Buy",
        trader=_tr[0],
        tforce="GTC",
    )
    Limit_Order_Submit(
        context,
        market=marketId,
        size=1,
        price=bestAsk,
        side="Sell",
        trader=_tr[1],
        tforce="GTC",
    )


def GetOrdersByParty(context, party_id):
    request = trd.OrdersByPartyRequest(party_id=context["walletsPubKeys"][party_id])
    return to_json(orders_by_party(grpc_stub_trd_data, request))


def CancelOrdersResetMarket(context,
                            market,
                            cancel_orders=True,
                            trader_set=None,
                            state_reqd='TRADING_MODE_CONTINUOUS',
                            exclude_traders=None,
                            bestBid=100,
                            bestAsk=100000,
                            submit_liquidity=True):
    if cancel_orders:
        if exclude_traders is None:
            exclude_traders = []

        logging.info(f"Initiating Market Reset to state {state_reqd} {market}")
        if trader_set is None:
            traders = context["traders"]
        else:
            traders = trader_set

        # we want auction so cancel all liquidity orders
        if state_reqd != 'TRADING_MODE_CONTINUOUS':
            traders = traders + context['liquidity_providers']
        time.sleep(3)  # have to wait for datanode to update with order list for cancellation, I see no other way to do this
        m_orders = marketsTrading.GetOrdersByMarket(marketId=market)['orders']
        key_map = {context['walletsPubKeys'][key]:key for key in traders}
        for ord in m_orders:
            if key_map.get(ord['partyId']):
                if not ord['status'] in ["STATUS_EXPIRED",
                                         "STATUS_CANCELLED",
                                         "STATUS_STOPPED",
                                         "STATUS_FILLED",
                                         "STATUS_REJECTED",
                                         "STATUS_PARTIALLY_FILLED",
                                         "STATUS_PARKED"]:
                    Cancel_Order(context, market=market, orderId=ord['id'], trader=key_map.get(ord['partyId']))

    if state_reqd != 'TRADING_MODE_CONTINUOUS':
        return
    if submit_liquidity:
        EndAuctionPriceAndLiquidity(context, market, openBook=True)
        EndAuctionBidAsk(context, market, bestBid, bestAsk)

    marketsTrading.market_check(market, reqd_state=state_reqd)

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

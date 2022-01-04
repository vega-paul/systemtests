import json
import time
import uuid
import logging
import grpc
import pytest
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from google.protobuf.json_format import MessageToDict

from CoreTesting import conftest, exceptionHandler
from vegaapiclient.generated.vega import vega_pb2 as vega
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from vegaapiclient.generated.vega.commands.v1 import commands as cmd
from types import SimpleNamespace

LOGGER = logging.getLogger(__name__)


# @pytest.fixture(scope="module")
# def orders_subscribe_req(grpc_stub_trd_data):
#     def _orders_subscribe_req(market, pubKey):
#         LOGGER.info(f"listening on {pubKey}")
#         orders_sub_req = trd.OrdersSubscribeRequest(party_id=pubKey)
#         ord_subs = grpc_stub_trd_data.OrdersSubscribe(orders_sub_req, timeout=20)
#         return ord_subs
# 
#     return _orders_subscribe_req


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def Generic_Market_Order(grpc_stub_trd, wallet_sign_submit_txn_v2, context):
    async def _Generic_Market_Order(market, size, side, trader, tforce, kind):
        # setup the reference
        pubkey = context["walletsPubKeys"][trader]
        ord_ref = f"{pubkey}-{uuid.uuid4()}"

        submission = cmd.OrderSubmission(market_id=market)
        submission.type = conftest.orderTypeDict.get(kind)["Val"]
        submission.time_in_force = conftest.tifDict.get(tforce)["Val"]
        submission.side = conftest.sideDict.get(side)
        submission.size = size
        submission.reference = ord_ref
        req = {
            'orderSubmission': MessageToDict(submission, including_default_value_fields=True)
        }

        wallet_sign_submit_txn_v2(trader, req)
        return ord_ref

    return _Generic_Market_Order


@pytest.fixture(scope="module")
def Limit_Order_Submit(grpc_stub_trd, grpc_stub_trd_data, wallet_sign_submit_txn_v2, CheckOrderOnStream, context):
    def _Limit_Order_Submit(
            market, size, side, price, trader, tforce, expireInSecs=None, confirm_order=False, status='Active'
    ):
        pubkey = context["walletsPubKeys"][trader]
        ord_id = None
        ord_ref = None
        retry_order_count = 0
        while retry_order_count < 3:
            ord_ref = f"{pubkey}-{uuid.uuid4()}"
            expiresAt = 0
            if expireInSecs:
                if isinstance(expireInSecs, int):
                    expiresAt = (
                            int(grpc_stub_trd_data.GetVegaTime(Empty()).timestamp)
                            + int(expireInSecs) * 1000000000
                    )
                else:
                    expiresAt = int(expireInSecs)
            req = {
                "orderSubmission": {
                    "marketId": market,
                    "price": str(price),
                    "size": size,
                    "side": conftest.sideDict.get(side)["Val"],
                    "timeInForce": conftest.tifDict.get(tforce)["Val"],
                    "expiresAt": expiresAt,
                    "type": conftest.orderTypeDict.get("Limit")["Val"],
                    "reference": ord_ref,
                }
            }
            err = wallet_sign_submit_txn_v2(trader, req)
            LOGGER.info(f"Submitted order with ref: {ord_ref} {req} {err}")
            assert "txHash" in err, f"Order submission error {err}"
            if confirm_order:
                ord_id = CheckOrderOnStream(
                    market=market,
                    trader=trader,
                    size=size,
                    price=str(price),
                    status=status,
                    ordRef=ord_ref,
                    tforce=tforce,
                    ordtype="Limit",
                )
                if ord_id is not None:
                    break
                retry_order_count += 1
                LOGGER.info(f"Order confirm failed - retrying...{retry_order_count}")
            else:
                break
        if confirm_order:
            assert ord_id is not None, f"Unable to confirm order from events after retries"
            return ord_ref, ord_id
        else:
            return ord_ref

    return _Limit_Order_Submit


@pytest.fixture(scope="module")
def Market_Order_Submit(grpc_stub_trd, wallet_sign_submit_txn_v2, context):
    def _Market_Order_Submit(market, size, side, trader, tforce):
        pubkey = context["walletsPubKeys"][trader]
        ord_ref = f"{pubkey}-{uuid.uuid4()}"

        submission = cmd.OrderSubmission(market_id=market)
        submission.type = conftest.orderTypeDict.get("Market")["Val"]
        submission.time_in_force = conftest.tifDict.get(tforce)["Val"]
        submission.side = conftest.sideDict.get(side)["Val"]
        submission.size = size
        submission.reference = ord_ref

        req = {
            'orderSubmission': MessageToDict(submission, including_default_value_fields=True)
        }
        wallet_sign_submit_txn_v2(trader, req)

        return ord_ref

    return _Market_Order_Submit


@pytest.fixture(scope="module")
def Pegged_Order_Submit(grpc_stub_trd, grpc_stub_trd_data, wallet_sign_submit_txn_v2, context):
    def _Pegged_Order_Submit(
            market=None,
            size=None,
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
        submission.type = conftest.orderTypeDict.get("Limit")["Val"]
        submission.time_in_force = conftest.tifDict.get(tforce)["Val"]
        submission.side = conftest.sideDict.get(side)["Val"]
        submission.size = size
        submission.reference = ord_ref
        submission.pegged_order.reference = conftest.peggOrdRef.get(pegRef)["Val"]
        submission.pegged_order.offset = int(pegOffset)

        if expireInSecs:
            if isinstance(expireInSecs, int):
                submission.expires_at = (
                        int(grpc_stub_trd_data.GetVegaTime(Empty()).timestamp)
                        + int(expireInSecs) * 1000000000
                )
                # 120000000000
            else:
                submission.expires_at = int(expireInSecs)

        req = {
            'orderSubmission': MessageToDict(submission, including_default_value_fields=True)
        }
        wallet_response = wallet_sign_submit_txn_v2(trader, req)
        LOGGER.info(f"Submitted Pegged Order {req} response {wallet_response}")
        return ord_ref

    return _Pegged_Order_Submit


@pytest.fixture(scope="module")
def Exception_Pegged_Order_Submit(grpc_stub_trd, grpc_stub_trd_data):
    def _Exception_Pegged_Order_Submit(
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
        request = trd.PrepareSubmitOrderRequest(
            submission=cmd.OrderSubmission(
                market_id=market,
                pegged_order=vega.PeggedOrder(
                    reference=conftest.peggOrdRef.get(pegRef)["Val"],
                    offset=int(pegOffset),
                ),
            )
        )
        if ordType:
            request.submission.type = conftest.orderTypeDict.get(ordType)["Val"]
        if tforce:
            request.submission.time_in_force = conftest.tifDict.get(tforce)["Val"]
        if side:
            request.submission.side = conftest.sideDict.get(side)["Val"]
        if size:
            request.submission.size = size
        if expireInSecs:
            if isinstance(expireInSecs, int):
                request.submission.expires_at = (
                        int(grpc_stub_trd_data.GetVegaTime(Empty()).timestamp)
                        + int(expireInSecs) * 1000000000
                )
                # 120000000000
            else:
                request.submission.expires_at = int(expireInSecs)
        assert_error(errMsg, lambda: prepare_submit_order(grpc_stub_trd, request))

    return _Exception_Pegged_Order_Submit


@pytest.fixture(scope="module")
def Cancel_Order(grpc_stub_trd, wallet_sign_submit_txn_v2):
    def _Cancel_Order(market=None, trader=None, orderId=None):
        cancellation = cmd.OrderCancellation()
        if market:
            cancellation.market_id = market
        if orderId:
            cancellation.order_id = orderId

        req = {
            'orderCancellation': MessageToDict(cancellation, including_default_value_fields=True)
        }
        wallet_sign_submit_txn_v2(trader, req)

    return _Cancel_Order


@pytest.fixture(scope="module")
def Exception_Order_Cancellation(grpc_stub_trd):
    def _Exception_Order_Cancellation(
            market=None, trader=None, orderId=None, errMsg=None
    ):
        request = trd.PrepareCancelOrderRequest(cancellation=cmd.OrderCancellation())
        if market:
            request.cancellation.market_id = market
        if orderId:
            request.cancellation.order_id = orderId
        assert_error(errMsg, lambda: prepare_submit_order(grpc_stub_trd, request))

    return _Exception_Order_Cancellation


@pytest.fixture(scope="module")
def Limit_Order_Submit_Exception(grpc_stub_trd, grpc_stub_trd_data):
    def _Limit_Order_Submit_Exception(
            market, size, side, price, tforce, errMsg=None, expireInSecs=None
    ):
        request = trd.PrepareSubmitOrderRequest(
            submission=cmd.OrderSubmission(market_id=market)
        )
        request.submission.type = conftest.orderTypeDict.get("Limit")["Val"]
        request.submission.time_in_force = conftest.tifDict.get(tforce)["Val"]
        request.submission.side = conftest.sideDict.get(side)["Val"]
        request.submission.size = size
        try:
            request.submission.price = str(price)
        except ValueError as e:
            return str(e)
        if expireInSecs:
            request.submission.expires_at = (
                    int(grpc_stub_trd_data.GetVegaTime(Empty()).timestamp)
                    + int(expireInSecs) * 1000000000
            )  # 120000000000
        assert_error(errMsg, lambda: prepare_submit_order(grpc_stub_trd, request))

    return _Limit_Order_Submit_Exception


@pytest.fixture(scope="module")
def Market_Order_Submit_Exception(grpc_stub_trd, grpc_stub_trd_data):
    def _Market_Order_Submit_Exception(market, size, side, tforce, errMsg=None):
        request = trd.PrepareSubmitOrderRequest(
            submission=cmd.OrderSubmission(market_id=market)
        )
        request.submission.type = conftest.orderTypeDict.get("Market")["Val"]
        request.submission.time_in_force = conftest.tifDict.get(tforce)["Val"]
        request.submission.side = conftest.sideDict.get(side)["Val"]
        request.submission.size = size
        assert_error(errMsg, lambda: prepare_submit_order(grpc_stub_trd, request))

    return _Market_Order_Submit_Exception


@pytest.fixture(scope="module")
def Amend_Order(grpc_stub_trd, Amend_Order_Request, wallet_sign_submit_txn_v2):
    def _Amend_Order(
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
        wallet_response = wallet_sign_submit_txn_v2(trader, req)
        assert "txHash", f"Failed to submit order {wallet_response}"
    return _Amend_Order


@pytest.fixture(scope="module")
def Amend_Order_Request(grpc_stub_trd, grpc_stub_trd_data, AddSubVegaTime):
    def _Amend_Order_Request(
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
            amendment.time_in_force = conftest.tifDict.get(timeInForce)["Val"]
        if expireInSecs:
            amendment.expires_at.value = int(expireInSecs)
        if pOff:
            amendment.pegged_offset.value = pOff
        if pRef:
            amendment.pegged_reference = conftest.peggOrdRef.get(pRef)["Val"]

        return amendment

    return _Amend_Order_Request


@pytest.fixture(scope="module")
def Exception_Amend_Order(grpc_stub_trd, Amend_Order_Request, wallet_sign_tx):
    def _Exception_Amend_Order(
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
        request = Amend_Order_Request(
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
        if isinstance(request, str):
            assert errMsg in request
            return
        assert_error(
            errMsg, lambda: to_json(prepare_amend_order(grpc_stub_trd, request))
        )

    return _Exception_Amend_Order


@pytest.fixture(scope="module")
def PrepSub_Market_Order(grpc_stub_trd):
    def _PrepSub_Market_Order(marketId):
        req = trd.PrepareSubmitOrderRequest(
            submission=cmd.OrderSubmission(market_id=marketId)
        )
        req.submission.type = conftest.orderTypeDict.get("Market")["Val"]
        req.submission.side = conftest.sideDict.get("Buy")["Val"]
        req.submission.time_in_force = conftest.tifDict.get("FOK")["Val"]
        req.submission.size = 10
        response = prepare_submit_order(grpc_stub_trd, req)
        jsons = to_json(response)
        assert jsons["blob"] != ""
        return response

    return _PrepSub_Market_Order


@pytest.fixture(scope="module")
def PrepSub_Args_Order(grpc_stub_trd):
    def _PrepSub_BadArgs_Order(
            marketId=None,
            ordType=None,
            side=None,
            size=None,
            tif=None,
            pegOrdRef=None,
            pegOrdOff=None,
            errMsg=None,
    ):
        req = trd.PrepareSubmitOrderRequest(submission=cmd.OrderSubmission())
        if marketId:
            req.submission.market_id = marketId
        if ordType:
            req.submission.type = conftest.orderTypeDict.get(ordType)["Val"]
        if side:
            req.submission.side = conftest.sideDict.get(side)["Val"]
            # vega_pb2.Side.Buy
        if tif:
            req.submission.time_in_force = conftest.tifDict.get(tif)["Val"]
            # vega_pb2.Order.TimeInForce.FOK
        if size:
            try:
                req.submission.size = size
            except ValueError as e:
                assert errMsg in str(e)
                return
        if pegOrdRef and pegOrdOff:
            peggedOrder = vega.PeggedOrder(
                reference=conftest.peggOrdRef.get(pegOrdRef)["Val"],
                offset=int(pegOrdOff),
            )
            req.submission.pegged_order = peggedOrder
        assert_error(errMsg, lambda: prepare_submit_order(grpc_stub_trd, req))

    return _PrepSub_BadArgs_Order


@pytest.fixture(scope="module")
def CheckOrderOnStream(
        grpc_stub_trd_data,
        Get_Order_ByRef,
        OrderStreamCheck,
        Verify_Order,
        EBusGetAllEvents,
        context
):
    def _CheckOrderOnStream(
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
            ebusOrdList=None,
            first=True
    ):
        if ordRef is None:
            assert False, "Order ref must be supplied"
        if ebusOrdList is None:

            # if ordRef is None:
            now = time.time()
            ebus_evnts = conftest.events_bus_sub(
                conftest.busEventTypeDict.get("Order")["Name"],
                context=context,
                tmout=now + 60,
                ref=ordRef,
                state=status,
                OnlyFirstOrder=first
            )
            if len(ebus_evnts) == 0:
                return False

            if not (first):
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
                        stat = conftest.statusDict.get(status)["Name"]
                        assert (
                                ordStream.order.status == stat
                        ), "Order status: Expected: {}," " Received: {} - {}".format(
                            conftest.statusDict.get(status)["Name"],
                            vega.Order.Status.Name(ordStream.order.status),
                            ordStream.order,
                        )
                    elif status:
                        stat = conftest.statusDict.get(status)["Name"]
                        LOGGER.info(f"Checking 2nd order for stat {stat} == {ordStream.order.status}")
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
                                == conftest.orderTypeDict.get(ordtype)["Name"]
                        ), (
                                "Order type mismatch for order: %s"
                                % ordStream.order.id
                        )
                    if tforce:
                        assert (
                                ordStream.order.timeInForce
                                == conftest.tifDict.get(tforce)["Name"]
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
                                == conftest.sideDict.get(side)["Name"]
                        )
                    if remaining:
                        assert ordStream.order.remaining == remaining, (
                                "Order remaining mismatch: %s"
                                % ordStream.orders.id
                        )
                    if reason:
                        assert (
                                ordStream.order.reason
                                == conftest.orderErrorDict.get(reason)["Name"]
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
                                == conftest.peggOrdRef.get(pegOrdRef)["Name"]
                        )
                    if pegOrdOff:
                        assert (
                                ordStream.order.pegged_ordStream.order.offset == pegOrdOff
                        )
                    return ordStream.order.id
            LOGGER.info(f"Couldn't confirm order using events {ebus_evnts} so will get Order by ordRef")
            order = Get_Order_ByRef(ordRef)
            if order:
                if "id" in order:
                    LOGGER.info(f"Order found ordRef {ordRef}"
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

    return _CheckOrderOnStream


@pytest.fixture(scope="module")
def OrderStreamCheck(context):
    def _OrderStreamCheck(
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
            if conftest.sideDict.get(side)["Val"] != order.side:
                return False
        if remaining:
            if remaining != order.remaining:
                return False
        if reason:
            if conftest.orderErrorDict.get(reason)["Val"] != order.reason:
                return False
        if status:
            if conftest.statusDict.get(status)["Val"] != order.status:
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
            if conftest.peggOrdRef.get(pegOrdRef)["Val"] != order.pegged_order.reference:
                return False
        if amendVer:
            if int(amendVer) != order.version:
                return False
        if tforce:
            if conftest.tifDict.get(tforce)["Val"] != order.time_in_force:
                return False
        if ordtype:
            if conftest.orderTypeDict.get(ordtype)["Val"] != order.type:
                return False
        return True

    return _OrderStreamCheck


@pytest.fixture(scope="module")
def Get_Order_ByRef(grpc_stub_trd_data):
    def _Get_Order_ByRef(ref_id):
        request = trd.OrderByReferenceRequest(reference=str(ref_id))
        retries = 0
        while retries < 10:
            try:
                jsons = to_json(grpc_stub_trd_data.OrderByReference(request))
                return jsons.get("order")
            except grpc.RpcError as e:
                LOGGER.info(f"grpc_stub_trd_data.OrderByReference grpc failure - retry {retries}")
            # jsons = to_json(orders_by_ref(grpc_stub_trd_data, request))
            retries += 1
            time.sleep(1)
        LOGGER.info(f"grpc_stub_trd_data.OrderByReference fails to return response")
        return

    return _Get_Order_ByRef


@pytest.fixture(scope="module")
def Verify_Order(grpc_stub_trd, grpc_stub_trd_data, context):
    def _Verify_Order(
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
            assert order["status"] == conftest.statusDict.get(status)["Name"], (
                    "Status mismatch: %s" % order["id"]
            )
        if reason:
            assert order["reason"] == conftest.orderErrorDict.get(reason)["Name"], (
                f"Order: {order['id']} - "
                f"Reason mismatch: Exp. "
                f"{conftest.orderErrorDict.get(reason)['Name']},"
                f"Rec: {conftest.orderErrorDict.get(order['reason'])['Name']}"
            )
        if tif:
            assert order["timeInForce"] == conftest.tifDict.get(tif)["Name"], (
                    "TiF mismatch: %s" % order["id"]
            )
        if side:
            assert order["side"] == conftest.sideDict.get(side)["Name"], (
                    "Side mismatch: %s" % order["id"]
            )
        if kind:
            assert order["type"] == conftest.orderTypeDict.get(kind)["Name"], (
                    "Type mismatch: %s" % order["id"]
            )
        if version:
            assert order["version"] == str(version), "Version mismatch"
            assert order["updatedAt"] != "", (
                    "updatedAt not set for order: %s" % order["id"]
            )

    return _Verify_Order


@pytest.fixture(scope="module")
def Get_Order_ById(grpc_stub_trd_data):
    def _Get_Order_ById(orderId, ver=0):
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

    return _Get_Order_ById


@pytest.fixture(scope="module")
def OrderVersions_ById(grpc_stub_trd_data):
    def _OrderVersions_ById(orderId):
        request = trd.OrderVersionsByIDRequest(order_id=str(orderId))
        return to_json(order_version_by_id(grpc_stub_trd_data, request))

    return _OrderVersions_ById


@pytest.fixture(scope="module")
def OrderHasAllFields():
    def _OrderHasAllFields(order):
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

    return _OrderHasAllFields


@pytest.fixture(scope="module")
def OrderListHasAllFields():
    def _OrderListHasAllFields(order):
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

    return _OrderListHasAllFields


@pytest.fixture(scope="module")
def GetOrdersByParty(grpc_stub_trd_data, context):
    def _GetOrdsByParty(party_id):
        request = trd.OrdersByPartyRequest(party_id=context["walletsPubKeys"][party_id])
        return to_json(orders_by_party(grpc_stub_trd_data, request))

    return _GetOrdsByParty


@pytest.fixture(scope="module")
def VegaOrder():
    def _VegaOrder(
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
                    reference=conftest.peggOrdRef.get(pegRef)["Val"], offset=int(pegOff)
                )
            )
        else:
            vo = vega.Order()
        if ordType:
            vo.type = conftest.orderTypeDict.get("Limit")["Val"]
        if tif:
            vo.time_in_force = conftest.tifDict.get(tif)["Val"]
        if side:
            vo.side = conftest.sideDict.get(side)["Val"]
        vo.market_id = marketId
        vo.size = size
        if price:
            vo.price = str(price)
        else:
            vo.price = price
        # print(vo)
        return vo

    return _VegaOrder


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


@pytest.fixture(scope="module")
def CheckOrdersAfterAuctionEnd(GetOrdersByMarket):
    def _CheckOrdersAfterAuctionEnd(marketId):
        m_orders = GetOrdersByMarket(marketId)
        if not m_orders:
            assert False, "Expected orders but got none for: {}".format(marketId)
        for i in range(0, len(m_orders["orders"])):
            if "time_in_force" in m_orders["orders"][i]:
                if (
                        m_orders["orders"][i]["timeInForce"]
                        == conftest.tifDict.get("GFA")["Val"]
                ):
                    if (
                            m_orders["orders"][i]["status"]
                            != conftest.statusDict.get("Cancelled")["Val"]
                            or m_orders["orders"][i]["status"]
                            != conftest.statusDict.get("Filled")["Val"]
                    ):
                        assert False, "GFA order not Cancelled/Filled: {}".format(
                            m_orders["orders"][i]
                        )

    return _CheckOrdersAfterAuctionEnd


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def LiqProvisionSubmission(grpc_stub_trd, wallet_sign_submit_txn_v2):
    async def _LiqProvisionSub(
            marketId=None,
            trader=None,
            commitAmt=None,
            fee=None,
            sells=None,
            buys=None,
            ref=None,
    ):
        req = trd.LiquidityProvisions(
            submission=cmd.LiquidityProvisions(
                sells=sells, buys=buys, reference=ref
            )
        )
        if marketId:
            req.submission.market_id = marketId
        if fee:
            req.submission.fee = fee
        if commitAmt:
            req.submission.commitment_amount = str(commitAmt)
        response = prepare_liquidity_provision(grpc_stub_trd, req)
        jsons = to_json(response)
        assert jsons["blob"] != ""
        wallet_sign_submit_txn_v2(trader, req)

    return _LiqProvisionSub


@pytest.fixture(scope="module")
def LiqProOrderShapes(grpc_stub_trd):
    def _LiqProOrder(shapeL=None):
        ordList = []
        if shapeL is None:
            return ordList
        if len(shapeL[0]) > 0:
            for i in range(len(shapeL)):
                lpord = vega.LiquidityOrder(
                    reference=conftest.peggOrdRef.get(shapeL[i][1])["Val"],
                    proportion=int((shapeL[i][0])),
                    offset=int(shapeL[i][2]),
                )
                ordList.append(lpord)
        return ordList

    return _LiqProOrder


@pytest.fixture(scope="module")
def ProvideLiquidity(grpc_stub_trd, LiqProOrderShapes, LiqProvisionSubmission):
    def _ProvideLiquidity(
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
            marketId=marketId,
            trader=trader,
            commitAmt=commitment,
            fee=fee,
            sells=sshp,
            buys=bshp,
            ref=ref,
        )

    return _ProvideLiquidity


@pytest.fixture(scope="module")
def CheckLPOrders(Get_Order_ById):
    def _CheckLPOrders(lpd=None, status=None, sides="both"):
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
                                == conftest.statusDict[status]["Name"]
                        ), response

    return _CheckLPOrders


def order_version_by_id(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub.OrderVersionsByID(req))


def estimate_fee(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub.EstimateFee(req))


def estimate_margin(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub.EstimateMargin(req))


def prepare_liquidity_provision(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub.PrepareLiquidityProvision(req))


def prepare_submit_order(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub.PrepareSubmitOrder(req))


def prepare_cancel_order(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub.PrepareCancelOrder(req))


def prepare_amend_order(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub.PrepareAmendOrder(req))


def order_by_id(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub.OrderByID(req))


def orders_by_party(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub.OrdersByParty(req))


def orders_by_ref(grpc_stub, req):
    return catch_rpc_error(lambda: grpc_stub.OrderByReference(req))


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


def assert_error(msg, func):
    with pytest.raises(ValueError) as e_info:
        func()
    assert msg in str(e_info.value)

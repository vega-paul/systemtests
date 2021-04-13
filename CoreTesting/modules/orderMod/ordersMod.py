import pytest
import grpc
import binascii
import os
import json
import time
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from proto.api import (
    trading as trd
)
from proto import vega_pb2 as vega
from CoreTesting import conftest, exceptionHandler


@pytest.fixture(scope='module')
def orders_subscribe_req(grpc_stub_trd_data):
    def _orders_subscribe_req(market, pubKey):
        orders_sub_req = trd.OrdersSubscribeRequest(
            market_id=market, party_id=pubKey)
        ord_subs = grpc_stub_trd_data.OrdersSubscribe(
            orders_sub_req, timeout=20)
        return ord_subs

    return _orders_subscribe_req


@pytest.fixture(scope='module')
def Generic_Market_Order(grpc_stub_trd, wallet_sign_submit_tnx):
    def _Generic_Market_Order(market, size,
                              side, trader,
                              tforce, kind):
        req = trd.SubmitOrderRequest(
            submission=vega.OrderSubmission(market_id=market))
        req.submission.type = conftest.orderTypeDict.get(kind)['Val']
        req.submission.time_in_force = conftest.tifDict.get(tforce)['Val']
        req.submission.side = conftest.sideDict.get(side)
        req.submission.party_id = conftest.walletsPubKeys[trader]
        req.submission.size = size
        response = grpc_stub_trd.PrepareSubmitOrder(req)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert (jsons['blob'] != '')
        assert jsons['submitId'] != '', \
            'No submitID for order: %s' % jsons
        ord_ref = jsons['submitId']
        wallet_sign_submit_tnx(trader, response)
        return ord_ref

    return _Generic_Market_Order


@pytest.fixture(scope='module')
def Limit_Order_Submit(grpc_stub_trd, grpc_stub_trd_data,
                       wallet_sign_submit_tnx):
    def _Limit_Order_Submit(
            market, size, side, price,
            trader, tforce, expireInSecs=None):
        request = trd.PrepareSubmitOrderRequest(
            submission=vega.OrderSubmission(
                market_id=market))
        request.submission.type = conftest.orderTypeDict.get('Limit')['Val']
        request.submission.time_in_force = conftest.tifDict.get(tforce)['Val']
        request.submission.side = conftest.sideDict.get(side)['Val']
        request.submission.size = size
        request.submission.price = price
        request.submission.party_id = conftest.walletsPubKeys[trader]
        # print(walletsPubKeys[trader])
        if expireInSecs:
            if isinstance(expireInSecs, int):
                request.submission.expires_at = int(
                    grpc_stub_trd_data.GetVegaTime(
                        Empty()).timestamp) + int(expireInSecs) \
                                                * 1000000000
                # 120000000000
            else:
                request.submission.expires_at = int(expireInSecs)
            # print(request.submission.expiresAt)
        response = grpc_stub_trd.PrepareSubmitOrder(request)
        jsons = json.loads(
            MessageToJson(response,
                          including_default_value_fields=True))
        assert (jsons['blob'] != '')
        assert jsons['submitId'] != '', \
            'No submitID for order: %s' % jsons
        ord_ref = jsons['submitId']
        wallet_sign_submit_tnx(trader, response)
        f"Submitted order with ref: {ord_ref}"
        return ord_ref

    return _Limit_Order_Submit


@pytest.fixture(scope='module')
def Market_Order_Submit(grpc_stub_trd, wallet_sign_submit_tnx):
    def _Market_Order_Submit(market, size,
                             side, trader,
                             tforce):
        req = trd.PrepareSubmitOrderRequest(
            submission=vega.OrderSubmission(market_id=market))
        req.submission.type = conftest.orderTypeDict.get('Market')['Val']
        req.submission.time_in_force = conftest.tifDict.get(tforce)['Val']
        req.submission.side = conftest.sideDict.get(side)['Val']
        req.submission.party_id = conftest.walletsPubKeys[trader]
        req.submission.size = size
        response = grpc_stub_trd.PrepareSubmitOrder(req)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert (jsons['blob'] != '')
        assert jsons['submitId'] != '', \
            'No submitID for order: %s' % jsons
        ord_ref = jsons['submitId']
        wallet_sign_submit_tnx(trader, response)
        return ord_ref

    return _Market_Order_Submit


@pytest.fixture(scope='module')
def Pegged_Order_Submit(grpc_stub_trd, grpc_stub_trd_data,
                        wallet_sign_submit_tnx):
    def _Pegged_Order_Submit(
            market=None, size=None, side=None, price=None,
            trader=None, tforce=None,
            expireInSecs=None, pegRef=None, pegOffset=None):
        request = trd.PrepareSubmitOrderRequest(
            submission=vega.OrderSubmission(
                market_id=market,
                pegged_order=vega.PeggedOrder(
                    reference=conftest.peggOrdRef.get(pegRef)['Val'],
                    offset=int(pegOffset))))
        request.submission.type = conftest.orderTypeDict.get('Limit')['Val']
        request.submission.time_in_force = conftest.tifDict.get(tforce)['Val']
        request.submission.side = conftest.sideDict.get(side)['Val']
        request.submission.size = size
        # request.submission.price = price
        request.submission.party_id = conftest.walletsPubKeys[trader]
        # print(walletsPubKeys[trader])
        if expireInSecs:
            if isinstance(expireInSecs, int):
                request.submission.expires_at = int(
                    grpc_stub_trd_data.GetVegaTime(
                        Empty()).timestamp) + int(expireInSecs) \
                                                * 1000000000
                # 120000000000
            else:
                request.submission.expires_at = int(expireInSecs)
        # request.submission.peggedOrder = vega.PeggedOrder()
        # request.submission.peggedOrder.reference =
        # conftest.peggOrdRef.get(pegRef)
        # request.submission.peggedOrder.offset = int(pegOffset)
        try:
            response = grpc_stub_trd.PrepareSubmitOrder(request)
            jsons = json.loads(
                MessageToJson(response,
                              including_default_value_fields=True))
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL or \
                    e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        assert (jsons['blob'] != '')
        assert jsons['submitId'] != '', \
            'No submitID for order: %s' % jsons
        ord_ref = jsons['submitId']
        wallet_sign_submit_tnx(trader, response)
        return ord_ref

    return _Pegged_Order_Submit


@pytest.fixture(scope='module')
def Exception_Pegged_Order_Submit(grpc_stub_trd, grpc_stub_trd_data):
    def _Exception_Pegged_Order_Submit(
            market=None, size=None, side=None,
            trader=None, tforce=None, ordType=None,
            expireInSecs=None, pegRef=None, pegOffset=None,
            errMsg=None):
        request = trd.PrepareSubmitOrderRequest(
            submission=vega.OrderSubmission(
                market_id=market,
                pegged_order=vega.PeggedOrder(
                    reference=conftest.peggOrdRef.get(pegRef)['Val'],
                    offset=int(pegOffset))))
        if ordType:
            request.submission.type = conftest.orderTypeDict.get(
                ordType)['Val']
        if tforce:
            request.submission.time_in_force = conftest.tifDict.get(
                tforce)['Val']
        if side:
            request.submission.side = conftest.sideDict.get(
                side)['Val']
        if size:
            request.submission.size = size
        # request.submission.price = price
        if trader:
            request.submission.party_id = conftest.walletsPubKeys[trader]
        # print(walletsPubKeys[trader])
        if expireInSecs:
            if isinstance(expireInSecs, int):
                request.submission.expires_at = int(
                    grpc_stub_trd_data.GetVegaTime(
                        Empty()).timestamp) + int(expireInSecs) \
                                                * 1000000000
                # 120000000000
            else:
                request.submission.expires_at = int(expireInSecs)
        with pytest.raises(ValueError) as e_info:
            try:
                grpc_stub_trd.PrepareSubmitOrder(request)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL or \
                        e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert errMsg in str(e_info.value)

    return _Exception_Pegged_Order_Submit


@pytest.fixture(scope='module')
def Cancel_Order(grpc_stub_trd, wallet_sign_submit_tnx):
    def _Cancel_Order(market=None,
                      trader=None,
                      orderId=None):
        request = trd.PrepareCancelOrderRequest(
            cancellation=vega.OrderCancellation(
            ))
        if market:
            request.cancellation.market_id = market
        if trader:
            request.cancellation.party_id = conftest.walletsPubKeys[trader]
        if orderId:
            request.cancellation.order_id = orderId
        response = grpc_stub_trd.PrepareCancelOrder(request)
        json.loads(
            MessageToJson(response,
                          including_default_value_fields=True))
        wallet_sign_submit_tnx(trader, response)

    return _Cancel_Order


@pytest.fixture(scope='module')
def Exception_Order_Cancellation(grpc_stub_trd):
    def _Exception_Order_Cancellation(
            market=None, trader=None,
            orderId=None, errMsg=None):
        request = trd.PrepareCancelOrderRequest(
            cancellation=vega.OrderCancellation(
            ))
        if market:
            request.cancellation.market_id = market
        if trader:
            if trader not in conftest.walletsPubKeys:
                request.cancellation.party_id = \
                    binascii.hexlify(os.urandom(32)).decode('utf-8')
                # binascii.b2a_hex(os.urandom(64))
            else:
                request.cancellation.party_id = conftest.walletsPubKeys[trader]
        if orderId:
            request.cancellation.order_id = orderId
        with pytest.raises(ValueError) as e_info:
            try:
                grpc_stub_trd.PrepareCancelOrder(request)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL or \
                        e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert errMsg in str(e_info.value)

    return _Exception_Order_Cancellation


@pytest.fixture(scope='module')
def Limit_Order_Submit_Exception(grpc_stub_trd, grpc_stub_trd_data):
    def _Limit_Order_Submit_Exception(
            market, size, side, price,
            trader, tforce, errMsg=None, expireInSecs=None):
        if trader not in conftest.walletsPubKeys:
            pubKey = binascii.hexlify(os.urandom(32)).decode('utf-8')
        else:
            pubKey = conftest.walletsPubKeys[trader]
        request = trd.PrepareSubmitOrderRequest(
            submission=vega.OrderSubmission(market_id=market))
        request.submission.type = conftest.orderTypeDict.get('Limit')['Val']
        request.submission.time_in_force = conftest.tifDict.get(tforce)['Val']
        request.submission.side = conftest.sideDict.get(side)['Val']
        request.submission.size = size
        try:
            request.submission.price = price
        except ValueError as e:
            return str(e)
        request.submission.party_id = pubKey
        if expireInSecs:
            request.submission.expires_at = int(
                grpc_stub_trd_data.GetVegaTime(Empty()).timestamp) \
                                            + int(expireInSecs) \
                                            * 1000000000  # 120000000000
        if trader not in conftest.walletsPubKeys:
            response = grpc_stub_trd.PrepareSubmitOrder(request)
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            assert jsons['submitId'] != ''
            return jsons['submitId']
        else:
            with pytest.raises(ValueError) as e_info:
                try:
                    grpc_stub_trd.PrepareSubmitOrder(request)
                except grpc.RpcError as e:
                    if e.code() == grpc.StatusCode.INTERNAL or \
                            e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                        exceptionHandler.get_status_metadata(e)
                    else:
                        raise e
                except Exception as e:
                    raise e
            assert errMsg in str(e_info.value)

    return _Limit_Order_Submit_Exception


@pytest.fixture(scope='module')
def Market_Order_Submit_Exception(grpc_stub_trd, grpc_stub_trd_data):
    def _Market_Order_Submit_Exception(
            market, size, side,
            trader, tforce, errMsg=None):
        if trader not in conftest.walletsPubKeys:
            pubKey = binascii.hexlify(os.urandom(32)).decode('utf-8')
        else:
            pubKey = conftest.walletsPubKeys[trader]
        request = trd.PrepareSubmitOrderRequest(
            submission=vega.OrderSubmission(market_id=market))
        request.submission.type = conftest.orderTypeDict.get('Market')['Val']
        request.submission.time_in_force = conftest.tifDict.get(tforce)['Val']
        request.submission.side = conftest.sideDict.get(side)['Val']
        request.submission.size = size
        request.submission.party_if = pubKey
        if trader not in conftest.walletsPubKeys:
            response = grpc_stub_trd.PrepareSubmitOrder(request)
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            assert jsons['submitId'] != ''
            return jsons['submitId']
        else:
            with pytest.raises(ValueError) as e_info:
                try:
                    grpc_stub_trd.PrepareSubmitOrder(request)
                except grpc.RpcError as e:
                    if e.code() == grpc.StatusCode.INTERNAL or \
                            e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                        exceptionHandler.get_status_metadata(e)
                    else:
                        raise e
                except Exception as e:
                    raise e
            assert errMsg in str(e_info.value)

    return _Market_Order_Submit_Exception


@pytest.fixture(scope='module')
def Amend_Order(grpc_stub_trd, Amend_Order_Request,
                wallet_sign_submit_tnx):
    def _Amend_Order(market, trader, orderId, price=None,
                     sizeDelta=None, expireInSecs=None,
                     timeInForce=None, pegOff=None,
                     pegRef=None):
        request = Amend_Order_Request(market=market,
                                      trader=trader,
                                      orderId=orderId,
                                      price=price,
                                      sizeDelta=sizeDelta,
                                      expireInSecs=expireInSecs,
                                      timeInForce=timeInForce,
                                      pOff=pegOff,
                                      pRef=pegRef)
        try:
            response = grpc_stub_trd.PrepareAmendOrder(request)
            json.loads(
                MessageToJson(response,
                              including_default_value_fields=True))
            wallet_sign_submit_tnx(trader, response)
        except ValueError as e:
            return str(e)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL or \
                    e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                exceptionHandler.get_status_metadata(e)

    return _Amend_Order


@pytest.fixture(scope='module')
def Amend_Order_Request(grpc_stub_trd,
                        grpc_stub_trd_data,
                        AddSubVegaTime):
    def _Amend_Order_Request(market, trader,
                             orderId,
                             price=None,
                             sizeDelta=None, expireInSecs=None,
                             timeInForce=None, pOff=None, pRef=None):
        if not orderId:
            assert False, 'Order id must be specified'
        request = trd.PrepareAmendOrderRequest(
            amendment=vega.OrderAmendment(
                party_id=conftest.walletsPubKeys[trader],
                market_id=market,
                order_id=orderId))
        if price:
            try:
                request.amendment.price.value = price
            except ValueError as e:
                return str(e)
        if sizeDelta:
            request.amendment.size_delta = sizeDelta
        if timeInForce:
            request.amendment.time_in_force = conftest.tifDict.get(
                timeInForce)['Val']
        if expireInSecs:
            # if expireInSecs == 0:
            #     request.amendment.expiresAt.value = 0
            # else:
            #     newexpirytime = AddSubVegaTime(expireInSecs)
            #     print(newexpirytime)
            request.amendment.expires_at.value = int(expireInSecs)
        if pOff:
            request.amendment.pegged_offset.value = pOff
        if pRef:
            request.amendment.pegged_reference = \
                conftest.peggOrdRef.get(pRef)['Val']
        return request

    return _Amend_Order_Request


@pytest.fixture(scope='module')
def Exception_Amend_Order(grpc_stub_trd, Amend_Order_Request,
                          wallet_sign_tx):
    def _Exception_Amend_Order(market, trader,
                               orderId,
                               errMsg=None,
                               price=None,
                               sizeDelta=None, expireInSecs=None,
                               timeInForce=None, pegOff=None,
                               pegRef=None):
        request = Amend_Order_Request(market=market,
                                      trader=trader,
                                      orderId=orderId,
                                      price=price,
                                      sizeDelta=sizeDelta,
                                      expireInSecs=expireInSecs,
                                      timeInForce=timeInForce,
                                      pOff=pegOff,
                                      pRef=pegRef)
        if isinstance(request, str):
            assert errMsg in request
            return
        # request.amendment.price.value = price
        with pytest.raises(ValueError) as e_info:
            try:
                response = grpc_stub_trd.PrepareAmendOrder(request)
                json.loads(
                    MessageToJson(response,
                                  including_default_value_fields=True))
                # print(json_resp)
                # assert json_resp == 'abc'
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL or \
                        e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert errMsg in str(e_info.value)

    return _Exception_Amend_Order


@pytest.fixture(scope='module')
def PrepSub_Market_Order(grpc_stub_trd):
    def _PrepSub_Market_Order(marketId, trader):
        req = trd.PrepareSubmitOrderRequest(
            submission=vega.OrderSubmission(market_id=marketId))
        req.submission.type = conftest.orderTypeDict.get('Market')['Val']
        req.submission.side = conftest.sideDict.get('Buy')['Val']
        req.submission.time_in_force = conftest.tifDict.get('FOK')['Val']
        req.submission.party_id = conftest.walletsPubKeys[trader]
        req.submission.size = 10
        response = grpc_stub_trd.PrepareSubmitOrder(req)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert (jsons['blob'] != '')
        return response

    return _PrepSub_Market_Order


@pytest.fixture(scope='module')
def PrepSub_Args_Order(grpc_stub_trd):
    def _PrepSub_BadArgs_Order(marketId=None,
                               trader=None,
                               ordType=None,
                               side=None,
                               size=None,
                               tif=None,
                               pegOrdRef=None,
                               pegOrdOff=None,
                               errMsg=None):
        req = trd.PrepareSubmitOrderRequest(
            submission=vega.OrderSubmission())
        if marketId:
            req.submission.market_id = marketId
        if ordType:
            req.submission.type = conftest.orderTypeDict.get(ordType)['Val']
        if side:
            req.submission.side = conftest.sideDict.get(side)['Val']
            # vega_pb2.Side.Buy
        if tif:
            req.submission.time_in_force = conftest.tifDict.get(tif)['Val']
            # vega_pb2.Order.TimeInForce.FOK
        if trader:
            req.submission.party_id = conftest.walletsPubKeys[trader]
        if size:
            try:
                req.submission.size = size
            except ValueError as e:
                assert errMsg in str(e)
                return
        if pegOrdRef and pegOrdOff:
            peggedOrder = vega.PeggedOrder(
                reference=conftest.peggOrdRef.get(pegOrdRef)['Val'],
                offset=int(pegOrdOff))
            req.submission.pegged_order = peggedOrder
        with pytest.raises(ValueError) as e_info:
            try:
                grpc_stub_trd.PrepareSubmitOrder(req)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL or \
                        e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert errMsg in str(e_info.value)

    return _PrepSub_BadArgs_Order


@pytest.fixture(scope='module')
def CheckOrderOnStream(orders_subscribe_req, grpc_stub_trd_data,
                       Get_Order_ByRef, OrderStreamCheck,
                       Verify_Order, EBusGetAllEvents):
    def _CheckOrderOnStream(market, trader, status=None,
                            tforce=None, ordtype=None,
                            ordRef=None, price=None,
                            size=None, side=None,
                            remaining=None, reason=None,
                            expiresAt=None,
                            amendVer=None,
                            pegOrdRef=None,
                            pegOrdOff=None,
                            ebusOrdList=None):
        if not ordRef:
            assert False, "Order ref must be supplied"
        if ebusOrdList is None:
            try:
                ords_sub = orders_subscribe_req(
                    market, conftest.walletsPubKeys[trader])
                for ordStream in ords_sub:
                    # print(dir(ordStream))
                    for i in range(0, len(ordStream.orders)):
                        # print("Order is: ", ordStream.orders[i])
                        # print("Ref is:", ordRef)
                        if ordStream.orders[i].reference == ordRef:
                            if amendVer:
                                if ordStream.orders[i].version != \
                                        int(amendVer):
                                    print("Order version not matching")
                                    continue
                                assert \
                                    ordStream.orders[i].updated_at != '', \
                                    "Order updatedAt not set"
                            if status:
                                assert \
                                    ordStream.orders[i].status == \
                                    conftest.statusDict.get(status)['Val'], \
                                    "Order status: Expected: {}," \
                                    " Received: {} - {}".format(
                                        conftest.statusDict.get(
                                            status)['Name'],
                                        vega.Order.Status.Name(
                                            ordStream.orders[i].status),
                                        ordStream.orders[i])
                            if ordtype:
                                assert \
                                    ordStream.orders[i].type \
                                    == conftest.orderTypeDict.get(
                                        ordtype)['Val'], \
                                    "Order type mismatch for order: %s" \
                                    % ordStream.orders[i].id
                            if tforce:
                                assert \
                                    ordStream.orders[i].time_in_force \
                                    == conftest.tifDict.get(tforce)['Val'], \
                                    "Order TiF mismatch for order: %s" \
                                    % ordStream.orders[i].id
                            if price:
                                assert ordStream.orders[i].price == price, \
                                    "Order Price mismatch for order: %s" \
                                    % ordStream.orders[i].id
                            if size:
                                assert ordStream.orders[i].size == size, \
                                    "Order Size mismatch for order: %s" \
                                    % ordStream.orders[i].id
                            if side:
                                assert ordStream.orders[i].side == \
                                       conftest.sideDict.get(side)['Val']
                            if remaining:
                                assert \
                                    ordStream.orders[i].remaining \
                                    == remaining, \
                                    "Order remaining mismatch: %s" \
                                    % ordStream.orders[i].id
                            if reason:
                                assert \
                                    ordStream.orders[i].reason == \
                                    conftest.orderErrorDict.get(
                                        reason)['Val'], \
                                    "Order Reason mismatch: %s" \
                                    % ordStream.orders[i].id
                            if expiresAt:
                                assert \
                                    ordStream.orders[i].expires_at == \
                                    expiresAt, \
                                    "Order expiresAt mismatch: %s" \
                                    % ordStream.orders[i].id
                            if pegOrdRef:
                                assert \
                                    ordStream.orders[i]. \
                                    pegged_order.reference \
                                    == conftest.peggOrdRef.get(
                                        pegOrdRef)['Val']
                            if pegOrdOff:
                                assert ordStream.orders[i].pegged_order. \
                                           offset == pegOrdOff
                            return ordStream.orders[i].id
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                    order = Get_Order_ByRef(ordRef)
                    if order:
                        if 'id' in order:
                            if size and price and tforce and status \
                                    and side and ordtype:
                                Verify_Order(order, id=order['id'],
                                             marketId=market,
                                             partyId=trader,
                                             size=str(size),
                                             price=str(price),
                                             remaining=remaining,
                                             version=amendVer,
                                             tif=tforce,
                                             status=status,
                                             side=side,
                                             kind=ordtype)
                                return order['id']
                            assert False, "Order {} not as expected".format(
                                order)
                    else:
                        assert False, \
                            "Order ref.: {} not found by reference".format(
                                ordRef)
        else:
            for i in range(0, len(ebusOrdList)):
                print(ebusOrdList[i].order)
                if ebusOrdList[i].order.reference == ordRef:
                    if OrderStreamCheck(
                            ebusOrdList[i].order, market, trader,
                            status=None,
                            tforce=None, ordtype=None,
                            price=None,
                            size=None, side=None,
                            remaining=None, reason=None,
                            expiresAt=None,
                            amendVer=None,
                            pegOrdRef=None,
                            pegOrdOff=None):
                        return ebusOrdList[i].order.id
            return None
        # break
        # assert False,\
        #     "Order ref.: {} not found on the stream".format(ordRef)
        # break

        return None

    return _CheckOrderOnStream


@pytest.fixture(scope='module')
def OrderStreamCheck():
    def _OrderStreamCheck(order,
                          market, trader,
                          status=None,
                          tforce=None, ordtype=None,
                          price=None,
                          size=None, side=None,
                          remaining=None, reason=None,
                          expiresAt=None,
                          amendVer=None,
                          pegOrdRef=None,
                          pegOrdOff=None):
        if market:
            if market != order.market_id:
                return False
        if trader:
            if conftest.walletsPubKeys[trader] != order.party_id:
                return False
        if price:
            if price != order.price:
                return False
        if size:
            if size != order.size:
                return False
        if side:
            if conftest.sideDict.get(side)['Val'] != order.side:
                return False
        if remaining:
            if remaining != order.remaining:
                return False
        if reason:
            if conftest.orderErrorDict.get(reason)['Val'] != order.reason:
                return False
        if status:
            if conftest.statusDict.get(status)['Name'] != order.status:
                return False
        if price:
            if price != order.price:
                return False
        if expiresAt:
            if expiresAt != order.expires_at:
                return False
        if pegOrdOff:
            if pegOrdOff != order.pegged_order.offset:
                return False
        if pegOrdRef:
            if pegOrdRef != conftest.peggOrdRef.get(
                    pegOrdRef)['Val']:
                return False
        if amendVer:
            if int(amendVer) != order.version:
                return False
        if tforce:
            if conftest.tifDict.get(tforce)['Val'] != order.time_in_force:
                return False
        if ordtype:
            if conftest.orderTypeDict.get(
                    ordtype)['Val'] != order.type:
                return False
        return True

    return _OrderStreamCheck


@pytest.fixture(scope='module')
def Get_Order_ByRef(grpc_stub_trd_data):
    def _Get_Order_ByRef(ref_id, errMsg=None):
        request = trd.OrderByReferenceRequest(
            reference=str(ref_id))
        try:
            response = grpc_stub_trd_data.OrderByReference(request)
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            # print(jsons)
            return jsons.get('order')
        except grpc.RpcError as e:
            with pytest.raises(ValueError) as e_info:
                if e.code() == grpc.StatusCode.INTERNAL or \
                        e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
                assert errMsg in str(e_info.value)

    return _Get_Order_ByRef


@pytest.fixture(scope='module')
def Verify_Order(grpc_stub_trd, grpc_stub_trd_data):
    def _Verify_Order(order, id=None, marketId=None,
                      partyId=None,
                      size=None,
                      price=None,
                      status=None,
                      remaining=None,
                      side=None,
                      tif=None,
                      kind=None,
                      reason=None,
                      version=None):
        # order = orderDict['order']
        if 'order' in order:
            order = order['order']
        # print(order)
        if id:
            assert order['id'] == id, 'Order ID mismatch'
        if marketId:
            assert order['marketId'] == marketId, \
                'Market ID mismatch: %s' % order['id']
        if partyId:
            if partyId in conftest.walletsPubKeys:
                assert order['partyId'] == conftest.walletsPubKeys[partyId], \
                    'PartyId mismatch: %s' % order['id']
            else:
                assert order['partyId'] == partyId, \
                    'PartyId mismatch: %s' % order['id']
        if size:
            assert order['size'] == str(size), \
                'Size mismatch: %s' % order['id']
        if price:
            assert order['price'] == str(price), \
                'Price mismatch: %s' % order['id']
        if remaining:
            assert order['remaining'] == str(remaining), \
                'Remaining mismatch: %s' % order['id']
        if status:
            assert order['status'] == conftest.statusDict.get(
                status)['Name'], \
                'Status mismatch: %s' % order['id']
        if reason:
            assert order['reason'] == conftest.orderErrorDict.get(
                reason)['Name'], \
                f"Order: {order['id']} - " \
                f"Reason mismatch: Exp. " \
                f"{conftest.orderErrorDict.get(reason)['Name']}," \
                f"Rec: {conftest.orderErrorDict.get(order['reason'])['Name']}"
        if tif:
            assert order['timeInForce'] == conftest.tifDict.get(
                tif)['Name'], \
                'TiF mismatch: %s' % order['id']
        if side:
            assert order['side'] == conftest.sideDict.get(side)['Name'], \
                'Side mismatch: %s' % order['id']
        if kind:
            assert order['type'] == conftest.orderTypeDict.get(kind)['Name'], \
                'Type mismatch: %s' % order['id']
        if version:
            assert order['version'] == str(version), \
                'Version mismatch'
            assert order['updatedAt'] != '', \
                'updatedAt not set for order: %s' % order['id']

    return _Verify_Order


@pytest.fixture(scope='module')
def Get_Order_ById(grpc_stub_trd_data):
    def _Get_Order_ById(orderId, ver=0):
        request = trd.OrderByIDRequest(
            order_id=str(orderId),
            version=ver)
        try:
            response = grpc_stub_trd_data.OrderByID(request)
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            # print(jsons)
            return jsons['order']
        except grpc.RpcError as e:
            return str(e)

    return _Get_Order_ById


@pytest.fixture(scope='module')
def OrderVersions_ById(grpc_stub_trd_data):
    def _OrderVersions_ById(orderId):
        request = trd.OrderVersionsByIDRequest(
            order_id=str(orderId))
        try:
            response = grpc_stub_trd_data.OrderVersionsByID(request)
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            # print(jsons)
            return jsons
        except grpc.RpcError as e:
            return str(e)

    return _OrderVersions_ById


@pytest.fixture(scope='module')
def OrderHasAllFields():
    def _OrderHasAllFields(order):
        # print(order)
        assert order['order'].get('id'), 'No Order ID'
        assert order['order'].get('marketId'), 'No MarketId in Order'
        assert order['order'].get('partyId'), 'No PartyId in order'
        assert order['order'].get('size'), 'No Size in Order'
        assert order['order'].get('price'), 'No Price in Order'
        assert order['order'].get('remaining'), 'No Remaining in Order'
        assert order['order'].get('status'), 'No Status in Order'
        assert order['order'].get('reason'), 'No Reason in Order'
        assert order['order'].get('timeInForce'), 'No TimeInForce in Order'
        assert order['order'].get('side'), 'No Side in Order'
        assert order['order'].get('type'), 'No Type in Order'
        assert order['order'].get('version'), 'No Version in Order'
        assert order['order'].get('updatedAt'), 'No UpdatedAt in Order'

    return _OrderHasAllFields


@pytest.fixture(scope='module')
def OrderListHasAllFields():
    def _OrderListHasAllFields(order):
        # print(order)
        assert 'id' in order, 'No Order ID'
        assert 'marketId' in order, 'No MarketId in Order'
        assert 'partyId' in order, 'No PartyId in order'
        assert 'size' in order, 'No Size in Order'
        assert 'price' in order, 'No Price in Order'
        assert 'remaining' in order, 'No Remaining in Order'
        assert 'status' in order, 'No Status in Order'
        assert 'reason' in order, 'No Reason in Order'
        assert 'timeInForce' in order, 'No TimeInForce in Order'
        assert 'side' in order, 'No Side in Order'
        assert 'type' in order, 'No Type in Order'
        assert 'version' in order, 'No Version in Order'
        assert 'updatedAt' in order, 'No UpdatedAt in Order'

    return _OrderListHasAllFields


@pytest.fixture(scope='module')
def GetOrdersByParty(grpc_stub_trd_data):
    def _GetOrdsByParty(party_id):
        request = trd.OrdersByPartyRequest(
            party_id=conftest.walletsPubKeys[party_id])
        response = grpc_stub_trd_data.OrdersByParty(request)
        jsons = json.loads(
            MessageToJson(
                response, including_default_value_fields=True))
        return jsons

    return _GetOrdsByParty


@pytest.fixture(scope='module')
def VegaOrder():
    def _VegaOrder(marketId=None,
                   price=None, size=None,
                   side=None, ordType=None,
                   tif=None,
                   pegRef=None,
                   pegOff=None):
        if pegRef and pegOff:
            vo = vega.Order(pegged_order=vega.PeggedOrder(
                reference=conftest.peggOrdRef.get(pegRef)['Val'],
                offset=int(pegOff)))
        else:
            vo = vega.Order()
        if ordType:
            vo.type = conftest.orderTypeDict.get('Limit')['Val']
        if tif:
            vo.time_in_force = conftest.tifDict.get(tif)['Val']
        if side:
            vo.side = conftest.sideDict.get(side)['Val']
        vo.market_id = marketId
        vo.size = size
        vo.price = price
        # print(vo)
        return vo

    return _VegaOrder


@pytest.fixture(scope='module')
def EstimateOrderFees(grpc_stub_trd_data):
    def _EstimateFees(order):
        request = trd.EstimateFeeRequest(order=order)
        try:
            response = grpc_stub_trd_data.EstimateFee(request)
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            print(jsons)
            return jsons
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL or \
                    e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e

    return _EstimateFees


@pytest.fixture(scope='module')
def EstimateOrderMargins(grpc_stub_trd_data):
    def _EstimateMargins(order):
        request = trd.EstimateMarginRequest(order=order)
        try:
            response = grpc_stub_trd_data.EstimateMargin(request)
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            # print(jsons)
            return jsons
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL or \
                    e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e

    return _EstimateMargins


@pytest.fixture(scope='module')
def CheckOrdersAfterAuctionEnd(GetOrdersByMarket):
    def _CheckOrdersAfterAuctionEnd(marketId):
        m_orders = GetOrdersByMarket(marketId)
        if not m_orders:
            assert False, "Expected orders but got none for: {}".format(
                marketId)
        for i in range(0, len(m_orders['orders'])):
            if 'time_in_force' in m_orders['orders'][i]:
                if m_orders['orders'][i]['timeInForce'] == \
                        conftest.tifDict.get('GFA')['Val']:
                    if m_orders['orders'][i]['status'] != \
                            conftest.statusDict.get(
                                'Cancelled')['Val'] or \
                            m_orders['orders'][i]['status'] != \
                            conftest.statusDict.get('Filled')['Val']:
                        assert False, \
                            "GFA order not Cancelled/Filled: {}".format(
                                m_orders['orders'][i]
                            )

    return _CheckOrdersAfterAuctionEnd


@pytest.fixture(scope='module')
def LiqProvisionSubmission(grpc_stub_trd, wallet_sign_submit_tnx):
    def _LiqProvisionSub(marketId=None,
                         trader=None,
                         commitAmt=None, fee=None,
                         sells=None, buys=None, ref=None
                         ):
        req = trd.PrepareLiquidityProvisionRequest(
            submission=vega.LiquidityProvisionSubmission(
                sells=sells,
                buys=buys,
                reference=ref
            ))
        if marketId:
            req.submission.market_id = marketId
        if fee:
            req.submission.fee = fee
        if commitAmt:
            req.submission.commitment_amount = commitAmt
        try:
            response = grpc_stub_trd.PrepareLiquidityProvision(req)
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL or \
                    e.code() == grpc.StatusCode.INVALID_ARGUMENT:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        assert (jsons['blob'] != '')
        # print(jsons)
        # assert jsons['submitID'] != '', \
        #    'No submitID for order: %s' % jsons
        # ord_ref = jsons['submitID']
        wallet_sign_submit_tnx(trader, response)

    return _LiqProvisionSub


@pytest.fixture(scope='module')
def LiqProOrderShapes(grpc_stub_trd):
    def _LiqProOrder(shapeL=None):
        ordList = []
        if shapeL is None:
            return ordList
        if len(shapeL[0]) > 0:
            for i in range(len(shapeL)):
                lpord = vega.LiquidityOrder(
                    reference=conftest.peggOrdRef.get(shapeL[i][1])['Val'],
                    proportion=int((shapeL[i][0])),
                    offset=int(shapeL[i][2]))
                ordList.append(lpord)
        return ordList

    return _LiqProOrder


@pytest.fixture(scope='module')
def ProvideLiquidity(grpc_stub_trd,
                     LiqProOrderShapes,
                     LiqProvisionSubmission):
    def _ProvideLiquidity(marketId=None, trader=None,
                          commitment=None, fee=None,
                          buyshape=None, sellshape=None, ref=''):
        bshp = LiqProOrderShapes(buyshape)
        sshp = LiqProOrderShapes(sellshape)
        LiqProvisionSubmission(marketId=marketId, trader=trader,
                               commitAmt=commitment,
                               fee=fee, sells=sshp,
                               buys=bshp, ref=ref)

    return _ProvideLiquidity


@pytest.fixture(scope='module')
def CheckLPOrders(Get_Order_ById):
    def _CheckLPOrders(lpd=None, status=None, sides='both'):
        bsList = ['buys', 'sells']
        if sides != 'both':
            bsList = [sides]
        for bs in bsList:
            for ordId in lpd.get(bs):
                if ordId != '':
                    try:
                        response = Get_Order_ById(ordId)
                    except grpc.RpcError:
                        time.sleep(4)
                        response = Get_Order_ById(ordId)
                    if isinstance(response, dict):
                        assert response.get('status') == \
                               conftest.statusDict[status]['Name'], response
                    else:
                        assert False, f"{response} for order: {ordId}"

    return _CheckLPOrders

import json
import os
import sys
import time
import conftest
import pytest
from google.protobuf.json_format import MessageToJson
import vega_pb2

sys.path.append(os.path.abspath('grpc'))
sys.path.append(os.path.abspath('grpc/generated'))
from trading_pb2 import NotifyTraderAccountRequest

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                traders=['amo_1', 'amo_2']):
    for trader in traders:
        token = wallet_create_auth(trader, conftest.good_pass)
        req = NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(traderID=token,
                                               amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert str(response).rstrip('\n') == "submitted: true"
        conftest.tradersTokenDict[trader] = token


def test_AmendPriceGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                            Amend_Order,
                            Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='amo_1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=21,
                                price=22, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=20,
                )
    response = Get_Order_ById(ord_id)
    print(response)


@pytest.mark.xfail(reason="Issue #92")
def test_AmendSizeAddGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Amend_Order,
                              Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='amo_1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=21,
                                price=22, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=22,
                timeInForce=vega_pb2.Order.TimeInForce.GTC,
                expiresAt=0,
                sizeDelta=5)
    response = Get_Order_ById(ord_id)
    print(response)


@pytest.mark.zeropriceamend
def test_AmendSizeReduceGTCOrder(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 Amend_Order,
                                 Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=10,
                                price=30, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=10,
                timeInForce=vega_pb2.Order.TimeInForce.GTC,
                expiresAt=0,
                sizeDelta=-5)
    response = Get_Order_ById(ord_id)
    print(response)

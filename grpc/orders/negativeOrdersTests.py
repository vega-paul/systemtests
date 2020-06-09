import json
import pytest
import time

from google.protobuf.json_format import MessageToJson

import conftest
from proto import vega
from proto.api import trading as trd

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
MarketID_1 = 'LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU'


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd, wallet_create_auth,
                                traders=['test_trader_8', 'test_trader_9']):
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega.NotifyTraderAccount
            (traderID=pubKey, amount=100000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert response.submitted
        conftest.walletsPubKeys[trader] = pubKey
        print(trader, " - ", pubKey)
    pubKey = wallet_create_auth('nf_1_trader', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=pubKey, amount=1)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert response.submitted
    conftest.walletsPubKeys['nf_1_trader'] = pubKey
    print('nf_1_trader', " - ", pubKey)


# def test_AultiOrdsSameBuySellTraderGTTOrder(Limit_Order_Submit,
#                                             CheckOrderOnStream):
#     ord_ref_1 = Limit_Order_Submit(market=MarketID, size=15,
#                                    price=55, side=vega.Side.SIDE_SELL,
#                                    trader='test_trader_8',
#                                    tforce=vega.Order.TimeInForce.TIF_GTT,
#                                    expireInSecs=120)
#     # assert CheckOrderOnStream(market=MarketID,
#     # trader='test_trader_8', size=5,
#     #                            price=40,
#     # status=vega.Order.Status.STATUS_ACTIVE,
#     # ordRef=ord_ref_1,
#     #                            tforce=vega.Order.TimeInForce.TIF_GTT,
#     #                            ordtype=vega.Order.Type.TYPE_LIMIT)
#     # is not None
#     ord_ref_2 = Limit_Order_Submit(market=MarketID, size=15,
#                                    price=53, side=vega.Side.SIDE_SELL,
#                                    trader='test_trader_9',
#                                    tforce=vega.Order.TimeInForce.TIF_GTT,
#                                    expireInSecs=120)
#     ord_ref_3 = Limit_Order_Submit(market=MarketID,
#                                    size=30,
#                                    price=60, side=vega.Side.SIDE_BUY,
#                                    trader='test_trader_8',
#                                    tforce=vega.Order.TimeInForce.TIF_GTT,
#                                    expireInSecs=120)
#     time.sleep(2)
#     assert CheckOrderOnStream(market=MarketID,
#                               trader='test_trader_8',
#                               size=15,
#                               price=50,
#                               status=vega.Order.Status.STATUS_PARTIALLY_FILLED,
#                               ordRef=ord_ref_3,
#                               tforce=vega.Order.TimeInForce.TIF_GTT,
#                               ordtype=vega.Order.Type.TYPE_LIMIT) is not None
#
#     assert CheckOrderOnStream(market=MarketID, trader='test_trader_9',
#                               size=15,
#                               price=38,
#                               status=vega.Order.Status.STATUS_FILLED,
#                               ordRef=ord_ref_2,
#                               tforce=vega.Order.TimeInForce.TIF_GTT,
#                               ordtype=vega.Order.Type.TYPE_LIMIT) is not None


def test_SubmitInvalidGTCOrder(Limit_Order_Submit_Exception):
    Limit_Order_Submit_Exception(market=MarketID, size=21,
                                 price=22, side=vega.Side.SIDE_BUY,
                                 trader='test_trader_8',
                                 tforce=vega.Order.TimeInForce.TIF_GTC,
                                 expireInSecs=120,
                                 errMsg="non GTT order with expiry")


def test_SubmitZeroPriceGTCOrder(Limit_Order_Submit_Exception):
    Limit_Order_Submit_Exception(
        market=MarketID,
        size=21,
        price=0, side=vega.Side.SIDE_BUY,
        trader='test_trader_8',
        tforce=vega.Order.TimeInForce.TIF_GTC,
        errMsg="invalid limit order (missing required price")


def test_SubmitZeroSizeGTCOrder(Limit_Order_Submit_Exception):
    Limit_Order_Submit_Exception(market=MarketID, size=0,
                                 price=100, side=vega.Side.SIDE_BUY,
                                 trader='test_trader_8',
                                 tforce=vega.Order.TimeInForce.TIF_GTC,
                                 errMsg="order validation failed")


def test_SubmitZeroExpireGTTOrder(Limit_Order_Submit_Exception):
    Limit_Order_Submit_Exception(market=MarketID, size=10,
                                 price=38,
                                 side=vega.Side.SIDE_BUY,
                                 trader='test_trader_8',
                                 tforce=vega.Order.TimeInForce.TIF_GTT,
                                 expireInSecs=0,
                                 errMsg="invalid expiration datetime")


def test_SubmitDistantFutureGTTOrder(Limit_Order_Submit,
                                     CheckOrderOnStream):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38,
                                   side=vega.Side.SIDE_BUY,
                                   trader='test_trader_8',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=1000000000)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                              size=10,
                              price=38,
                              status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None


# @pytest.mark.xfail(reason="Issue #809")
# def test_InvalidPartyGTCOrder(grpc_stub_trd, grpc_stub_trd_data,
#                               Limit_Order_Submit_Exception,
#                               CheckOrderOnStream):
#     ord_ref = Limit_Order_Submit_Exception(
#         market=MarketID,
#         size=10,
#         price=10,
#         side=vega.Side.SIDE_BUY,
#         trader='anon',
#         tforce=vega.Order.TimeInForce.TIF_GTC)
#     request = trd.OrderByReferenceRequest()
#     request.reference = str(ord_ref)
#     # time.sleep(5)
#     # with pytest.raises(ValueError) as e_info:
#     #     try:
#     #         grpc_stub_trd_data.OrderByReference(request)
#     #     except grpc.RpcError as e:
#     #         if e.code() == grpc.StatusCode.INTERNAL:
#     #             st, metadata = exceptionHandler.get_status_metadata(e)
#     #         else:
#     #             raise e
#     #     except Exception as e:
#     #         raise e
#     # assert "abc" in str(e_info.value)
#     print(request.reference)
#     response = grpc_stub_trd_data.OrderByReference(request)
#     jsons = json.loads(MessageToJson(response,
#                                      including_default_value_fields=True))
#     assert jsons['order']['status'] == 'STATUS_REJECTED', \
#         'Invalid PartyId order not Rejected'
#     assert jsons['order']['reason'] == 'INVALID_PARTY_ID'


def test_WashGTTOrder(Limit_Order_Submit,
                      CheckOrderOnStream):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38,
                                   side=vega.Side.SIDE_BUY,
                                   trader='test_trader_8',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                              size=10,
                              price=38,
                              status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    ord_ref_2 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38, side=vega.Side.SIDE_SELL,
                                   trader='test_trader_8',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                              size=10,
                              price=38,
                              status=vega.Order.Status.STATUS_STOPPED,
                              ordRef=ord_ref_2,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None


def test_InvalidPartyIdNotFilledGTTOrder(Limit_Order_Submit,
                                         Limit_Order_Submit_Exception,
                                         CheckOrderOnStream):
    Limit_Order_Submit_Exception(market=MarketID,
                                 size=10,
                                 price=30,
                                 side=vega.Side.SIDE_SELL,
                                 trader='anon',
                                 tforce=vega.Order.TimeInForce.TIF_GTC)
    ord_ref = Limit_Order_Submit(market=MarketID, size=10,
                                 price=30,
                                 side=vega.Side.SIDE_BUY,
                                 trader='test_trader_8',
                                 tforce=vega.Order.TimeInForce.TIF_GTT,
                                 expireInSecs=4)
    time.sleep(3)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_8',
                              size=10,
                              price=30,
                              status=vega.Order.Status.STATUS_EXPIRED,
                              ordRef=ord_ref,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None


# @pytest.mark.xfail(reason="Issue #809")
# def test_NoFundsSubmitGTCOrder(grpc_stub_trd_data,
#                                Limit_Order_Submit):
#     ord_ref = Limit_Order_Submit(market=MarketID,
#                                  size=10,
#                                  price=10,
#                                  side=vega.Side.SIDE_BUY,
#                                  trader='nf_1_trader',
#                                  tforce=vega.Order.TimeInForce.TIF_GTC)
#     request = trd.OrderByReferenceRequest()
#     request.reference = str(ord_ref)
#     # time.sleep(5)
#     # with pytest.raises(ValueError) as e_info:
#     #     try:
#     #         grpc_stub_trd_data.OrderByReference(request)
#     #     except grpc.RpcError as e:
#     #         if e.code() == grpc.StatusCode.INTERNAL:
#     #             st, metadata = exceptionHandler.get_status_metadata(e)
#     #         else:
#     #             raise e
#     #     except Exception as e:
#     #         raise e
#     # assert "abc" in str(e_info.value)
#     # print(request.reference)
#     # print(conftest.tradersTokenDict['nf_1_trader'])
#     response = grpc_stub_trd_data.OrderByReference(request)
#     jsons = json.loads(MessageToJson(response,
#                                      including_default_value_fields=True))
#     assert \
#         jsons['order']['status'] \
#         == 'STATUS_REJECTED', 'Invalid PartyId order not Rejected'
#     assert \
#         jsons['order']['reason'] == 'MARGIN_CHECK_FAILED'
#


def test_NoFundsSubmitGTTOrderAddFunds(grpc_stub_trd,
                                       grpc_stub_trd_data,
                                       wallet_create_auth,
                                       Limit_Order_Submit,
                                       CheckOrderOnStream):
    ordRef = Limit_Order_Submit(market=MarketID, size=10,
                                price=30,
                                side=vega.Side.SIDE_BUY,
                                trader='nf_1_trader',
                                tforce=vega.Order.TimeInForce.TIF_GTT,
                                expireInSecs=10)
    token = wallet_create_auth('nf_1_trader',
                               conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=token, amount=10000000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert response.submitted
    conftest.walletsPubKeys['nf_1_trader'] = token

    request = trd.OrderByReferenceRequest()
    request.reference = ordRef
    time.sleep(2)
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert jsons['order']['status'] == 'STATUS_REJECTED', \
        'Insufficient Funds order not Rejected'
    assert jsons['order']['reason'] == 'MARGIN_CHECK_FAILED'
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10, price=30,
                                   side=vega.Side.SIDE_BUY,
                                   trader='nf_1_trader',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='nf_1_trader',
                              size=10,
                              price=30, status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None


def test_SubmitNegativePriceLimitOrder(Limit_Order_Submit_Exception):
    assert "Value out of range: -1" == \
           Limit_Order_Submit_Exception(market=MarketID,
                                        size=21, price=-1, side=vega.Side.SIDE_BUY,
                                        trader='test_trader_8',
                                        tforce=vega.Order.TimeInForce.TIF_GTC
                                        )


def test_AmendZeroPriceGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                Exception_Amend_Order):
    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=10,
                                 price=5,
                                 side=vega.Side.SIDE_BUY,
                                 trader='test_trader_8',
                                 tforce=vega.Order.TimeInForce.TIF_GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='test_trader_8',
                                size=10,
                                price=5,
                                status=vega.Order.Status.STATUS_ACTIVE,
                                ordRef=ord_ref,
                                tforce=vega.Order.TimeInForce.TIF_GTC,
                                ordtype=vega.Order.Type.TYPE_LIMIT)
    Exception_Amend_Order(market=MarketID,
                          trader='test_trader_8',
                          errMsg="no amended fields have been provided",
                          orderId=ord_id,
                          price=0)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_8',
                              size=10,
                              price=5,
                              status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref,
                              tforce=vega.Order.TimeInForce.TIF_GTC,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is None


def test_AmendNegPriceGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                               Exception_Amend_Order,
                               Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=15,
                                   side=vega.Side.SIDE_BUY,
                                   trader='test_trader_8',
                                   tforce=vega.Order.TimeInForce.TIF_GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='test_trader_8',
                                size=10,
                                price=15, status=vega.Order.Status.STATUS_ACTIVE,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.TIF_GTC,
                                ordtype=vega.Order.Type.TYPE_LIMIT)
    Exception_Amend_Order(market=MarketID,
                          trader='test_trader_8',
                          errMsg="Value out of range: -1",
                          orderId=ord_id,
                          price=-1)
    response = Get_Order_ById(ord_id)
    print(response)


'''
Trader submits Limit order that soon expires.
After expiry, trader attempts to amend the order price.
Order is not amended.
'''


def test_AmendExpiredGTTOrder(CheckOrderOnStream,
                              Limit_Order_Submit,
                              Amend_Order,
                              Get_Order_ById,
                              Verify_Order):
    ord_ref = Limit_Order_Submit(market=MarketID, size=300, price=40,
                                 side=vega.Side.SIDE_SELL,
                                 trader='test_trader_8',
                                 tforce=vega.Order.TimeInForce.TIF_GTT,
                                 expireInSecs=4)
    time.sleep(3)
    ord_id = CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                                size=300,
                                price=40,
                                status=vega.Order.Status.STATUS_EXPIRED,
                                ordRef=ord_ref,
                                tforce=vega.Order.TimeInForce.TIF_GTT,
                                ordtype=vega.Order.Type.TYPE_LIMIT)
    Amend_Order(market=MarketID,
                trader='test_trader_8',
                orderId=ord_id,
                price=10,
                sizeDelta=20
                )
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_8',
                              size=320,
                              price=10,
                              status=vega.Order.Status.STATUS_EXPIRED,
                              ordRef=ord_ref,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='test_trader_8',
                 size='300',
                 price='40',
                 remaining='300',
                 tif='TIF_GTT',
                 status='STATUS_EXPIRED',
                 side=vega.Side.SIDE_SELL,
                 kind='TYPE_LIMIT')


'''
Trader submits Limit order.
Another Market order is submitted which is PartiallyFilled
with Limit order.
Trader attempts to amend PartiallyFilled order
and it fails.
'''


def test_AmendSizePartiallyFilledIOCOrder(CheckOrderOnStream,
                                          Limit_Order_Submit,
                                          Market_Order_Submit,
                                          Get_Order_ById,
                                          Amend_Order,
                                          Verify_Order):
    Limit_Order_Submit(market=MarketID, size=5, price=21,
                       side=vega.Side.SIDE_BUY,
                       trader='test_trader_8',
                       tforce=vega.Order.TimeInForce.TIF_GTC)

    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=300,
                                  side=vega.Side.SIDE_SELL,
                                  trader='test_trader_9',
                                  tforce=vega.Order.TimeInForce.TIF_IOC)
    ord_id = CheckOrderOnStream(market=MarketID, trader='test_trader_9',
                                status=vega.Order.Status.STATUS_PARTIALLY_FILLED,
                                tforce=vega.Order.TimeInForce.TIF_IOC,
                                ordtype=vega.Order.Type.TYPE_MARKET,
                                ordRef=ord_ref, size=300)
    Amend_Order(market=MarketID,
                trader='test_trader_9',
                orderId=ord_id,
                price=20
                )
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_9',
                              size=0,
                              price=0,
                              status=vega.Order.Status.STATUS_PARTIALLY_FILLED,
                              remaining=295,
                              ordRef=ord_ref,
                              tforce=vega.Order.TimeInForce.TIF_IOC,
                              ordtype=vega.Order.Type.TYPE_MARKET) is None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='test_trader_9',
                 size='300',
                 price='0',
                 remaining='245',
                 tif='TIF_IOC',
                 status='STATUS_PARTIALLY_FILLED',
                 side=vega.Side.SIDE_SELL,
                 kind='TYPE_MARKET')


@pytest.mark.skip(reason="validation")
def test_PrepSubMrktOrder_NoMarketId(
        PrepSub_Args_Order):
    PrepSub_Args_Order(marketId=None,
                       size=10,
                       side=vega.Side.SIDE_BUY,
                       trader='test_trader_9',
                       ordType=vega.Order.Type.TYPE_MARKET,
                       tif=vega.Order.TimeInForce.TIF_FOK,
                       errMsg="invalid field MarketID:"
                              " value '' must not be an empty string")


@pytest.mark.skip(reason="validation")
def test_PrepSubMrktOrder_NoSize(
        PrepSub_Args_Order):
    PrepSub_Args_Order(marketId=MarketID,
                       size=None,
                       side=vega.Side.SIDE_BUY,
                       trader='test_trader_9',
                       ordType=vega.Order.Type.TYPE_MARKET,
                       tif=vega.Order.TimeInForce.TIF_FOK,
                       errMsg="order validation failed:"
                              " invalid field Size_:"
                              " value '0' must be greater than '0'")


def test_PrepSubMrktOrder_NegSize(
        PrepSub_Args_Order):
    PrepSub_Args_Order(marketId=MarketID,
                       size=-5,
                       side=vega.Side.SIDE_BUY,
                       trader='test_trader_9',
                       ordType=vega.Order.Type.TYPE_MARKET,
                       tif=vega.Order.TimeInForce.TIF_FOK,
                       errMsg="Value out of range: -5")


def test_PrepSubMrktOrder_NoTrader(
        PrepSub_Args_Order):
    PrepSub_Args_Order(marketId=MarketID,
                       size=10,
                       side=vega.Side.SIDE_BUY,
                       trader=None,
                       ordType=vega.Order.Type.TYPE_MARKET,
                       tif=vega.Order.TimeInForce.TIF_FOK,
                       errMsg="invalid field PartyID:"
                              " value '' must not be an empty string")


# @pytest.mark.nomrkt
# def test_PrepSubMrktOrder_NoSide(
#         PrepSub_Args_Order):
#     PrepSub_Args_Order(marketId=MarketID,
#                        size=10,
#                        side=None,
#                        trader='test_trader_9',
#                        ordType=vega.Order.Type.TYPE_MARKET,
#                        tif=vega.Order.TimeInForce.TIF_FOK,
#                        errMsg="invalid field PartyID:"
#                               " value '' must not be an empty string")


# def test_PrepSubMrktOrder_NoOrdType(
#         PrepSub_Args_Order):
#     PrepSub_Args_Order(marketId=MarketID,
#                        size=10,
#                        side=vega.Side.SIDE_BUY,
#                        trader='test_trader_9',
#                        ordType=None,
#                        tif=vega.Order.TimeInForce.TIF_FOK,
#                        errMsg="invalid field PartyID:"
#                               " value '' must not be an empty string")


def test_PrepSubMrktOrder_NoTiF(
        PrepSub_Args_Order):
    PrepSub_Args_Order(marketId=MarketID,
                       size=10,
                       side=vega.Side.SIDE_BUY,
                       trader='test_trader_9',
                       ordType=vega.Order.Type.TYPE_MARKET,
                       tif=None,
                       errMsg="no value has been set for the time in force")


@pytest.mark.testsize
def test_PrepSubMrktOrder_InvalidTiF(
        PrepSub_Args_Order):
    PrepSub_Args_Order(marketId=MarketID,
                       size=10,
                       side=vega.Side.SIDE_BUY,
                       trader='test_trader_9',
                       ordType=vega.Order.Type.TYPE_MARKET,
                       tif=vega.Order.TimeInForce.TIF_GTC,
                       errMsg="invalid time in force for market order")


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1634")
def test_WashGTTOrdChangeKey(Limit_Order_Submit,
                             CheckOrderOnStream,
                             GenNewKeyAddFunds):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38,
                                   side=vega.Side.SIDE_BUY,
                                   trader='test_trader_8',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                              size=10,
                              price=38,
                              status=vega.Order.Status.STATUS_ACTIVE,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None
    GenNewKeyAddFunds('test_trader_8', 1000000)
    ord_ref_2 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38, side=vega.Side.SIDE_SELL,
                                   trader='test_trader_8',
                                   tforce=vega.Order.TimeInForce.TIF_GTT,
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                              size=10,
                              price=38,
                              status=vega.Order.Status.STATUS_STOPPED,
                              ordRef=ord_ref_2,
                              tforce=vega.Order.TimeInForce.TIF_GTT,
                              ordtype=vega.Order.Type.TYPE_LIMIT) is not None


'''
Limit GTC order has been submitted.
Order is PartiallyFilled by a Market Order.
User amends the price of the PartiallyFilled
order. Order is successfully amended.
'''


# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1744")
def test_AmendSizePartiallyFilledGTCOrder(CheckOrderOnStream,
                                          Limit_Order_Submit,
                                          Market_Order_Submit,
                                          Get_Order_ById,
                                          Amend_Order,
                                          Verify_Order):
    ord_ref = Limit_Order_Submit(market=MarketID, size=20, price=5,
                                 side=vega.Side.SIDE_BUY,
                                 trader='test_trader_8',
                                 tforce=vega.Order.TimeInForce.TIF_GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='test_trader_8',
                                size=20,
                                price=5, status=vega.Order.Status.STATUS_ACTIVE,
                                ordRef=ord_ref,
                                tforce=vega.Order.TimeInForce.TIF_GTC,
                                ordtype=vega.Order.Type.TYPE_LIMIT)
    Market_Order_Submit(market=MarketID,
                        size=10,
                        side=vega.Side.SIDE_SELL,
                        trader='test_trader_9',
                        tforce=vega.Order.TimeInForce.TIF_IOC)
    Amend_Order(market=MarketID,
                trader='test_trader_8',
                orderId=ord_id,
                price=20
                )
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_8',
                              size=20,
                              price=5,
                              status=vega.Order.Status.STATUS_ACTIVE,
                              remaining=10,
                              ordRef=ord_ref,
                              tforce=vega.Order.TimeInForce.TIF_GTC,
                              ordtype=vega.Order.Type.TYPE_LIMIT)
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='test_trader_8',
                 size='20',
                 price='20',
                 remaining='10',
                 tif='TIF_GTC',
                 status='STATUS_ACTIVE',
                 side=vega.Side.SIDE_BUY,
                 kind='TYPE_LIMIT')

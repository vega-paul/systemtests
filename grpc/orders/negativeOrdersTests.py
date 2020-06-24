import pytest
import time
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
#                                    price=55, side='Sell',
#                                    trader='test_trader_8',
#                                    tforce='GTT',
#                                    expireInSecs=120)
#     # assert CheckOrderOnStream(market=MarketID,
#     # trader='test_trader_8', size=5,
#     #                            price=40,
#     # status='Active',
#     # ordRef=ord_ref_1,
#     #                            tforce='GTT',
#     #                            ordtype='Limit')
#     # is not None
#     ord_ref_2 = Limit_Order_Submit(market=MarketID, size=15,
#                                    price=53, side='Sell',
#                                    trader='test_trader_9',
#                                    tforce='GTT',
#                                    expireInSecs=120)
#     ord_ref_3 = Limit_Order_Submit(market=MarketID,
#                                    size=30,
#                                    price=60, side='Buy',
#                                    trader='test_trader_8',
#                                    tforce='GTT',
#                                    expireInSecs=120)
#     time.sleep(2)
#     assert CheckOrderOnStream(market=MarketID,
#                               trader='test_trader_8',
#                               size=15,
#                               price=50,
#                               status='PartiallyFilled',
#                               ordRef=ord_ref_3,
#                               tforce='GTT',
#                               ordtype='Limit') is not None
#
#     assert CheckOrderOnStream(market=MarketID, trader='test_trader_9',
#                               size=15,
#                               price=38,
#                               status='Filled',
#                               ordRef=ord_ref_2,
#                               tforce='GTT',
#                               ordtype='Limit') is not None


'''
Order fails to submit when
expiresAt is specified for GTC order.
'''


def test_SubmitInvalidGTCOrder(Limit_Order_Submit_Exception):
    Limit_Order_Submit_Exception(market=MarketID, size=21,
                                 price=22, side='Buy',
                                 trader='test_trader_8',
                                 tforce='GTC',
                                 expireInSecs=120,
                                 errMsg="non GTT order with expiry")


'''
Order fails to submit when
price is 0 for GTC orders
'''


def test_SubmitZeroPriceGTCOrder(Limit_Order_Submit_Exception):
    Limit_Order_Submit_Exception(
        market=MarketID,
        size=21,
        price=0, side='Buy',
        trader='test_trader_8',
        tforce='GTC',
        errMsg="invalid limit order (missing required price")


'''
Order fails to submit when
size is 0 for GTC orders
'''


def test_SubmitZeroSizeGTCOrder(Limit_Order_Submit_Exception):
    Limit_Order_Submit_Exception(market=MarketID, size=0,
                                 price=100, side='Buy',
                                 trader='test_trader_8',
                                 tforce='GTC',
                                 errMsg="order validation failed")


'''
Order fails to submit when
expiresAt 0 for GTT orders
'''


def test_SubmitZeroExpireGTTOrder(Limit_Order_Submit_Exception):
    Limit_Order_Submit_Exception(market=MarketID, size=10,
                                 price=38,
                                 side='Buy',
                                 trader='test_trader_8',
                                 tforce='GTT',
                                 expireInSecs=0,
                                 errMsg="invalid expiration datetime")


'''
Order is submitted for an invalid Market Id.
Order is rejected due to Invalid Market Id.
There is no balance on the traders Margin
account balance.
'''


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1782")
def test_SubmitInvalidMarketIdOrder(Limit_Order_Submit,
                                    CheckOrderOnStream,
                                    Get_Order_ByRef,
                                    Verify_Order,
                                    CheckTransfers,
                                    CheckTraderAcctBal):
    mId = conftest.stringRand(15)
    ord_ref = Limit_Order_Submit(market=mId, size=5000,
                                 price=70,
                                 side='Sell',
                                 trader='test_trader_8',
                                 tforce='GTT',
                                 expireInSecs=60)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                              size=10,
                              price=38,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GTT',
                              ordtype='Limit') is None
    order = Get_Order_ByRef(ord_ref)
    print(order)
    Verify_Order(order,
                 status='Rejected',
                 reason='InvalidMarketId')
    CheckTraderAcctBal('test_trader_8', 'VUSD',
                       'Margin', 0)


'''
Limit order is submitted where expiresAt
is set to couple of years
'''


def test_SubmitDistantFutureGTTOrder(Limit_Order_Submit,
                                     CheckOrderOnStream):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38,
                                   side='Buy',
                                   trader='test_trader_8',
                                   tforce='GTT',
                                   expireInSecs=1000000000)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                              size=10,
                              price=38,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None


# @pytest.mark.xfail(reason="Issue #809")
# def test_InvalidPartyGTCOrder(grpc_stub_trd, grpc_stub_trd_data,
#                               Limit_Order_Submit_Exception,
#                               CheckOrderOnStream):
#     ord_ref = Limit_Order_Submit_Exception(
#         market=MarketID,
#         size=10,
#         price=10,
#         side='Buy',
#         trader='anon',
#         tforce='GTC')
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
#     assert jsons['order']['status'] == 'Rejected', \
#         'Invalid PartyId order not Rejected'
#     assert jsons['order']['reason'] == 'INVALID_PARTY_ID'


'''
Trader submits both Buy and Sell order
trying to create a Wash Trade.
Second Sell order is Stopped.
'''


def test_WashGTTOrder(Limit_Order_Submit,
                      CheckOrderOnStream,
                      Get_Order_ByRef,
                      Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38,
                                   side='Buy',
                                   trader='test_trader_8',
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                              size=10,
                              price=38,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    ord_ref_2 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38, side='Sell',
                                   trader='test_trader_8',
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                              size=10,
                              price=38,
                              status='Rejected',
                              ordRef=ord_ref_2,
                              tforce='GTT',
                              ordtype='Limit') is not None
    order = Get_Order_ByRef(ord_ref_1)
    print(order)
    Verify_Order(order,
                 marketId=MarketID,
                 partyId='test_trader_8',
                 size='10',
                 price='38',
                 remaining='10',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')


'''

'''

# def test_InvalidPartyIdExpiredGTTOrder(Limit_Order_Submit,
#                                        Limit_Order_Submit_Exception,
#                                        CheckOrderOnStream):
#     ord_ref = Limit_Order_Submit(market=MarketID, size=10,
#                                  price=30,
#                                  side='Buy',
#                                  trader='test_trader_8',
#                                  tforce='GTT',
#                                  expireInSecs=4)
#     time.sleep(3)
#     assert CheckOrderOnStream(market=MarketID,
#                               trader='test_trader_8',
#                               size=10,
#                               price=30,
#                               status='Expired',
#                               ordRef=ord_ref,
#                               tforce='GTT',
#                               ordtype='Limit') is None


# @pytest.mark.xfail(reason="Issue #809")
# def test_NoFundsSubmitGTCOrder(grpc_stub_trd_data,
#                                Limit_Order_Submit):
#     ord_ref = Limit_Order_Submit(market=MarketID,
#                                  size=10,
#                                  price=10,
#                                  side='Buy',
#                                  trader='nf_1_trader',
#                                  tforce='GTC')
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
#         == 'Rejected', 'Invalid PartyId order not Rejected'
#     assert \
#         jsons['order']['reason'] == 'MARGIN_CHECK_FAILED'
#


'''
Trader has no funds in the wallet and submits
an order. Order is Rejected.
Trader adds funds to the wallet.
Order remains Rejected.
'''


def test_NoFundsSubmitGTTOrderAddFunds(grpc_stub_trd,
                                       grpc_stub_trd_data,
                                       wallet_create_auth,
                                       Limit_Order_Submit,
                                       CheckOrderOnStream,
                                       Get_Order_ByRef,
                                       Verify_Order):
    ordRef = Limit_Order_Submit(market=MarketID, size=10,
                                price=30,
                                side='Buy',
                                trader='nf_1_trader',
                                tforce='GTT',
                                expireInSecs=10)
    token = wallet_create_auth('nf_1_trader',
                               conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=token, amount=10000000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert response.submitted
    conftest.walletsPubKeys['nf_1_trader'] = token
    time.sleep(2)
    order = Get_Order_ByRef(ordRef)
    print(order)
    Verify_Order(order,
                 marketId=MarketID,
                 partyId='nf_1_trader',
                 size='10',
                 price='30',
                 remaining='10',
                 tif='GTT',
                 status='Rejected',
                 side='Buy',
                 kind='Limit')
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10, price=30,
                                   side='Buy',
                                   trader='nf_1_trader',
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='nf_1_trader',
                              size=10,
                              price=30, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None


'''
Limit Order has failed to submit with
the negative price.
'''


@pytest.mark.parametrize("param_req", ['Buy',
                                       'Sell'])
def test_SubmitNegativePriceLimitOrder(Limit_Order_Submit_Exception,
                                       param_req):
    assert "Value out of range: -1" == \
           Limit_Order_Submit_Exception(market=MarketID,
                                        size=21, price=-1,
                                        side=param_req,
                                        trader='test_trader_8',
                                        tforce='GTC'
                                        )


def test_AmendZeroPriceGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                Exception_Amend_Order):
    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=10,
                                 price=5,
                                 side='Buy',
                                 trader='test_trader_8',
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='test_trader_8',
                                size=10,
                                price=5,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    Exception_Amend_Order(market=MarketID,
                          trader='test_trader_8',
                          errMsg="no amended fields have been provided",
                          orderId=ord_id,
                          price=0)
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_8',
                              size=10,
                              price=5,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GTC',
                              ordtype='Limit') is None


'''
Trader attempts to amend order using negative price.
Order is not amended.
'''


def test_AmendNegPriceGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                               Exception_Amend_Order,
                               Get_Order_ById,
                               Verify_Order
                               ):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=15,
                                   side='Buy',
                                   trader='test_trader_8',
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='test_trader_8',
                                size=10,
                                price=15, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Exception_Amend_Order(market=MarketID,
                          trader='test_trader_8',
                          errMsg="Value out of range: -1",
                          orderId=ord_id,
                          price=-1)
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='test_trader_8',
                 size='10',
                 price='15',
                 remaining='10',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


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
                                 side='Sell',
                                 trader='test_trader_8',
                                 tforce='GTT',
                                 expireInSecs=4)
    time.sleep(3)
    ord_id = CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                                size=300,
                                price=40,
                                status='Expired',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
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
                              status='Expired',
                              ordRef=ord_ref,
                              tforce='GTT',
                              ordtype='Limit') is None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='test_trader_8',
                 size='300',
                 price='40',
                 remaining='300',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit')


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
                       side='Buy',
                       trader='test_trader_8',
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=300,
                                  side='Sell',
                                  trader='test_trader_9',
                                  tforce='IOC')
    ord_id = CheckOrderOnStream(market=MarketID, trader='test_trader_9',
                                status='PartiallyFilled',
                                tforce='IOC',
                                ordtype='Market',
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
                              status='PartiallyFilled',
                              remaining=295,
                              ordRef=ord_ref,
                              tforce='IOC',
                              ordtype='Market') is None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='test_trader_9',
                 size='300',
                 price='0',
                 # remaining='255',
                 tif='IOC',
                 status='PartiallyFilled',
                 side='Sell',
                 kind='Market')


'''
Submitting an order with no MarketID
specified
'''


def test_PrepSubMrktOrder_NoMarketId(
        PrepSub_Args_Order):
    PrepSub_Args_Order(marketId=None,
                       size=10,
                       side='Buy',
                       trader='test_trader_9',
                       ordType='Market',
                       tif='FOK',
                       errMsg="invalid field MarketID:"
                              " value '' must not be an empty string")


'''
Submitting a Market order where size is 0
'''


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'
                                       ],
                         indirect=True)
def test_PrepSubMrktOrder_NoSize(
        PrepSub_Args_Order, param_req):
    PrepSub_Args_Order(marketId=MarketID,
                       size=None,
                       side='Buy',
                       trader='test_trader_9',
                       ordType='Market',
                       tif=param_req,
                       errMsg="order validation failed:"
                              " invalid field Size_:"
                              " value '0' must be greater than '0'")


'''
Submitting an order with negative size
'''


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'
                                       ],
                         indirect=True)
def test_PrepSubMrktOrder_NegSize(
        PrepSub_Args_Order, param_req):
    PrepSub_Args_Order(marketId=MarketID,
                       size=-5,
                       side='Buy',
                       trader='test_trader_9',
                       ordType='Market',
                       tif=param_req,
                       errMsg="Value out of range: -5")


'''
Submitting a Market order with no Trader
'''


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'
                                       ],
                         indirect=True)
def test_PrepSubMrktOrder_NoTrader(
        PrepSub_Args_Order, param_req):
    PrepSub_Args_Order(marketId=MarketID,
                       size=10,
                       side='Buy',
                       trader=None,
                       ordType='Market',
                       tif=param_req,
                       errMsg="invalid field PartyID:"
                              " value '' must not be an empty string")


'''
Submitting an order where TimeInForce
is not specified
'''


@pytest.mark.parametrize("param_req", ['Market',
                                       'Limit'
                                       ],
                         indirect=True)
def test_PrepSubOrder_NoTiF(
        PrepSub_Args_Order, param_req):
    PrepSub_Args_Order(marketId=MarketID,
                       size=10,
                       side='Buy',
                       trader='test_trader_9',
                       ordType=param_req,
                       tif=None,
                       errMsg="no value has been set for the time in force")


'''
Submitting an order where TimeInForce
for Market order is incorrectly specified
'''


@pytest.mark.parametrize("param_req", ['GTC',
                                       'GTT'
                                       ],
                         indirect=True)
def test_PrepSubMrktOrder_InvalidTiF(
        PrepSub_Args_Order, param_req):
    PrepSub_Args_Order(marketId=MarketID,
                       size=10,
                       side='Buy',
                       trader='test_trader_9',
                       ordType='Market',
                       tif=param_req,
                       errMsg="invalid")


'''
Submitting an order where TimeInForce
is Unspecified
'''


@pytest.mark.parametrize("param_req", ['Market',
                                       'Limit'
                                       ],
                         indirect=True)
def test_PrepSubMrktOrder_UnspecifiedTiF(
        PrepSub_Args_Order, param_req):
    PrepSub_Args_Order(marketId=MarketID,
                       size=10,
                       side='Buy',
                       trader='test_trader_9',
                       ordType=param_req,
                       tif='Unspecified',
                       errMsg="no value")


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1634")
def test_WashGTTOrdChangeKey(Limit_Order_Submit,
                             CheckOrderOnStream,
                             GenNewKeyAddFunds):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38,
                                   side='Buy',
                                   trader='test_trader_8',
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                              size=10,
                              price=38,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    GenNewKeyAddFunds('test_trader_8', 1000000)
    ord_ref_2 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38, side='Sell',
                                   trader='test_trader_8',
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                              size=10,
                              price=38,
                              status='Stopped',
                              ordRef=ord_ref_2,
                              tforce='GTT',
                              ordtype='Limit') is not None


'''
Limit GTC order has been submitted.
Order is PartiallyFilled by a Market Order.
User amends the price of the PartiallyFilled
order. Order is successfully amended.
'''


def test_AmendSizePartiallyFilledGTCOrder(CheckOrderOnStream,
                                          Limit_Order_Submit,
                                          Market_Order_Submit,
                                          Get_Order_ById,
                                          Amend_Order,
                                          Verify_Order):
    ord_ref = Limit_Order_Submit(market=MarketID, size=20, price=5,
                                 side='Buy',
                                 trader='test_trader_8',
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='test_trader_8',
                                size=20,
                                price=5, status='Active',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    Market_Order_Submit(market=MarketID,
                        size=10,
                        side='Sell',
                        trader='test_trader_9',
                        tforce='IOC')
    Amend_Order(market=MarketID,
                trader='test_trader_8',
                orderId=ord_id,
                price=20
                )
    assert CheckOrderOnStream(market=MarketID,
                              trader='test_trader_8',
                              size=20,
                              price=5,
                              status='Active',
                              remaining=10,
                              ordRef=ord_ref,
                              tforce='GTC',
                              ordtype='Limit')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='test_trader_8',
                 size='20',
                 price='20',
                 remaining='10',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


'''
User submits an order where Type is unspecified
Order is rejected
'''


@pytest.mark.parametrize("param_req", ['GTC',
                                       'GTT',
                                       ],
                         indirect=True)
def test_SubmitInvalidOrderType(PrepSub_Args_Order, param_req):
    PrepSub_Args_Order(marketId=MarketID, size=20,
                       side='Buy',
                       trader='test_trader_8',
                       tif=param_req,
                       ordType='Unspecified',
                       errMsg='no value has been set for the type')


'''
User submits an order where Side is unspecified
Order is rejected
'''


@pytest.mark.parametrize("param_req", ['GTC',
                                       'GTT',
                                       ],
                         indirect=True)
def test_SubmitInvalidSideType(PrepSub_Args_Order, param_req):
    PrepSub_Args_Order(marketId=MarketID, size=20,
                       side='Unspecified',
                       trader='test_trader_8',
                       tif=param_req,
                       ordType='Market',
                       errMsg='no value has been set for the side')


'''
User submits an order where Type is Network
Order is rejected
'''


def test_SubmitNetworkOrderType(PrepSub_Args_Order):
    PrepSub_Args_Order(marketId=MarketID, size=20,
                       side='Buy',
                       trader='test_trader_8',
                       tif='GTC',
                       ordType='Network',
                       errMsg='unauthorized order type')


'''
User submits an order where few args are invalid.
Order is rejected
'''


@pytest.mark.net
def test_SubmitManyInvalidArgs(PrepSub_Args_Order):
    PrepSub_Args_Order(marketId=MarketID, size=20,
                       side='Unspecified',
                       trader='test_trader_8',
                       tif='Unspecified',
                       ordType='Network',
                       errMsg='no value has been set for the side')


'''
User submits an order where Side is not specified.
Order is rejected
'''


def test_SubmitOrderNoSide(PrepSub_Args_Order):
    PrepSub_Args_Order(marketId=MarketID, size=20,
                       trader='test_trader_8',
                       tif='GTC',
                       ordType='Limit',
                       errMsg='no value has been set for the side')

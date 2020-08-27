import pytest
import time
from grpcTesting import conftest

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
MarketID_1 = 'LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU'


def pytest_namespace():
    return {'VUSD_ID': None}


traders = []
for n in range(2):
    traders.append(conftest.stringRand(10))


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd, wallet_create_auth,
                                DepositAsset, FindAssetId):
    pytest.VUSD_ID = FindAssetId('VUSD')
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)
        print(trader, " - ", pubKey)
    pubKey = wallet_create_auth('nf_1_trader', conftest.good_pass)
    conftest.walletsPubKeys['nf_1_trader'] = pubKey
    DepositAsset(partyId='nf_1_trader',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=1)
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


@pytest.mark.must_pass_dev
def test_SubmitInvalidGTCOrder(Limit_Order_Submit_Exception):
    """
    Order fails to submit when
    expiresAt is specified for GTC order.
    """
    Limit_Order_Submit_Exception(market=MarketID, size=21,
                                 price=22, side='Buy',
                                 trader=traders[0],
                                 tforce='GTC',
                                 expireInSecs=120,
                                 errMsg="non GTT order with expiry")


@pytest.mark.parametrize("param_req", ['Buy',
                                       'Sell'
                                       ],
                         indirect=True)
def test_SubmitZeroPriceGTCOrder(Limit_Order_Submit_Exception, param_req):
    """
    Order fails to submit when
    price is 0 for GTC orders
    """
    Limit_Order_Submit_Exception(
        market=MarketID,
        size=21,
        price=0, side=param_req,
        trader=traders[0],
        tforce='GTC',
        errMsg="invalid limit order (missing required price")


@pytest.mark.parametrize("param_req", ['Buy',
                                       'Sell',
                                       'Unspecified'
                                       ],
                         indirect=True)
def test_SubmitZeroSizeGTCOrder(Limit_Order_Submit_Exception, param_req):
    """
    Order fails to submit when
    size is 0 for GTC orders
    """
    Limit_Order_Submit_Exception(market=MarketID, size=0,
                                 price=100, side=param_req,
                                 trader=traders[0],
                                 tforce='GTC',
                                 errMsg="order validation failed")


@pytest.mark.parametrize("param_req", ['Buy',
                                       'Sell'
                                       ],
                         indirect=True)
def test_SubmitZeroExpireGTTOrder(Limit_Order_Submit_Exception, param_req):
    """
    Order fails to submit when
    expiresAt 0 for GTT orders
    """
    Limit_Order_Submit_Exception(market=MarketID, size=10,
                                 price=38,
                                 side=param_req,
                                 trader=traders[0],
                                 tforce='GTT',
                                 expireInSecs=0,
                                 errMsg="invalid expiration datetime")


@pytest.mark.must_pass_dev
def test_SubmitInvalidMarketIdOrder(Limit_Order_Submit,
                                    CheckOrderOnStream,
                                    Get_Order_ByRef,
                                    Verify_Order,
                                    GetPartyAccountBal):
    """
    Order is submitted for an invalid Market Id.
    Order is rejected due to Invalid Market Id.
    There is no balance on the traders Margin
    account balance.
    """
    mId = conftest.stringRand(15)
    ord_ref = Limit_Order_Submit(market=mId, size=5000,
                                 price=70,
                                 side='Sell',
                                 trader=traders[0],
                                 tforce='GTT',
                                 expireInSecs=60)
    Get_Order_ByRef(ord_ref, errMsg='order does not exist for reference')
    assert GetPartyAccountBal(traders[0], pytest.VUSD_ID,
                              'Margin') is None


@pytest.mark.must_pass_dev
def test_WashGTTOrder(Limit_Order_Submit,
                      GetMarkPrice, CheckOrderOnStream,
                      GetInfraAccountBal, Get_Order_ByRef,
                      CheckMarketData, Verify_Order):
    """
    Trader submits both Buy and Sell order
    trying to create a Wash Trade.
    Second Sell order is Stopped.
    """
    mprice = GetMarkPrice(MarketID)
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=5,
                                   price=10000,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=traders[0],
                              size=5,
                              price=10000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    ord_ref_2 = Limit_Order_Submit(market=MarketID, size=5,
                                   price=10000, side='Sell',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=traders[0],
                              size=5,
                              price=10000,
                              status='Rejected',
                              ordRef=ord_ref_2,
                              tforce='GTT',
                              ordtype='Limit') is not None
    order = Get_Order_ByRef(ord_ref_1)
    print(order)
    Verify_Order(order,
                 marketId=MarketID,
                 partyId=traders[0],
                 size='5',
                 price='10000',
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    CheckMarketData(marketId=MarketID,
                    markPrice=mprice,
                    openInterest=0)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(0), \
        "InfrafeeAcc Bal. expected: 0 Got: {}".format(infrBal)


@pytest.mark.parametrize(
    'order_param',
    (['Buy', traders[0], 'Active'], ['Sell', traders[1], 'Filled']),
    indirect=True
)
def test_SubmitDistantFutureGTTOrder(Limit_Order_Submit,
                                     CheckOrderOnStream,
                                     order_param):
    """
    Limit order is submitted where expiresAt
    is set to couple of years
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=1,
                                   price=1,
                                   side=order_param[0],
                                   trader=order_param[1],
                                   tforce='GTT',
                                   expireInSecs=1000000000)
    assert CheckOrderOnStream(market=MarketID, trader=order_param[1],
                              size=1,
                              price=1,
                              status=order_param[2],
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


# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1876")
def test_NoFundsSubmitGTTOrderAddFunds(grpc_stub_trd,
                                       grpc_stub_trd_data,
                                       wallet_create_auth,
                                       Limit_Order_Submit,
                                       AddWalletFunds,
                                       Get_Order_ByRef,
                                       CheckOrderOnStream,
                                       Verify_Order,
                                       DepositAsset):
    """
    Trader has no funds in the wallet and submits
    an order. Order is Rejected.
    Trader adds funds to the wallet.
    Order remains Rejected.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=5,
                                   price=200,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=traders[0],
                              size=5,
                              price=200,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    ord_ref_2 = Limit_Order_Submit(market=MarketID, size=5,
                                   price=200, side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=traders[1],
                              size=5,
                              price=200,
                              status='Filled',
                              ordRef=ord_ref_2,
                              tforce='GTT',
                              ordtype='Limit') is not None
    ordRef = Limit_Order_Submit(market=MarketID, size=5,
                                price=100000,
                                side='Buy',
                                trader='nf_1_trader',
                                tforce='GTT',
                                expireInSecs=60)
    time.sleep(25)
    DepositAsset(partyId='nf_1_trader',
                 pubKey=conftest.walletsPubKeys['nf_1_trader'],
                 assetId=pytest.VUSD_ID,
                 amount=1000)
    time.sleep(2)
    order = Get_Order_ByRef(ordRef)
    print(order)
    Verify_Order(order,
                 marketId=MarketID,
                 partyId='nf_1_trader',
                 size='5',
                 price='100000',
                 remaining='5',
                 tif='GTT',
                 status='Rejected',
                 side='Buy',
                 kind='Limit')
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=3, price=100,
                                   side='Buy',
                                   trader='nf_1_trader',
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='nf_1_trader',
                              size=3,
                              price=100, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None


@pytest.mark.parametrize("param_req", ['Buy',
                                       'Sell'])
def test_SubmitNegativePriceLimitOrder(Limit_Order_Submit_Exception,
                                       param_req):
    """
    Limit Order has failed to submit with
    the negative price.
    """
    assert "Value out of range: -1" == \
           Limit_Order_Submit_Exception(market=MarketID,
                                        size=21, price=-1,
                                        side=param_req,
                                        trader=traders[0],
                                        tforce='GTC'
                                        )


@pytest.mark.parametrize(
    'order_param',
    (['Buy', traders[0], 'Active'], ['Sell', traders[1], 'Filled']),
    indirect=True
)
@pytest.mark.skip(reason="Disabled Amends")
def test_AmendZeroPriceGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                Exception_Amend_Order,
                                order_param,
                                Get_Order_ById,
                                Verify_Order):
    """
    Trader tries to amend order by setting price to 0.
    Order cannot be amended.
    """
    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=1,
                                 price=1,
                                 side=order_param[0],
                                 trader=order_param[1],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader=order_param[1],
                                size=1,
                                price=1,
                                status=order_param[2],
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    Exception_Amend_Order(market=MarketID,
                          trader=order_param[1],
                          errMsg="no amended fields have been provided",
                          orderId=ord_id,
                          price=0)
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId=order_param[1],
                 size='1',
                 price='1',
                 tif='GTC',
                 status=order_param[2],
                 side=order_param[0],
                 kind='Limit')


@pytest.mark.parametrize("param_req", ['Buy',
                                       'Sell'])
@pytest.mark.skip(reason="Disabled Amends")
def test_AmendNegPriceGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                               Exception_Amend_Order,
                               Get_Order_ById,
                               Verify_Order,
                               param_req
                               ):
    """
    Trader attempts to amend order using negative price.
    Order is not amended.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=1,
                                   price=1,
                                   side=param_req,
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader=traders[0],
                                size=1,
                                price=1,
                                # status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Exception_Amend_Order(market=MarketID,
                          trader=traders[0],
                          errMsg="Value out of range: -1",
                          orderId=ord_id,
                          price=-1)
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId=traders[0],
                 size='1',
                 price='1',
                 remaining='1',
                 tif='GTC',
                 side=param_req,
                 kind='Limit')


@pytest.mark.skip(reason="Disabled Amends")
def test_AmendExpiredGTTOrder(CheckOrderOnStream,
                              Limit_Order_Submit,
                              Amend_Order,
                              Get_Order_ById,
                              Verify_Order):
    """
    Trader submits Limit order that soon expires.
    After expiry, trader attempts to amend the order price.
    Order is not amended.
    """
    ord_ref = Limit_Order_Submit(market=MarketID, size=300, price=40,
                                 side='Sell',
                                 trader=traders[0],
                                 tforce='GTT',
                                 expireInSecs=4)
    time.sleep(3)
    ord_id = CheckOrderOnStream(market=MarketID, trader=traders[0],
                                size=300,
                                price=40,
                                status='Expired',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=MarketID,
                trader=traders[0],
                orderId=ord_id,
                price=10,
                sizeDelta=20
                )
    # assert CheckOrderOnStream(market=MarketID,
    #                           trader='test_trader_8',
    #                           size=320,
    #                           price=10,
    #                           status='Expired',
    #                           ordRef=ord_ref,
    #                           tforce='GTT',
    #                           ordtype='Limit') is None
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId=traders[0],
                 size='300',
                 price='40',
                 remaining='300',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit')


@pytest.mark.skip(reason="Disabled Amends")
def test_AmendSizePartiallyFilledIOCOrder(CheckOrderOnStream,
                                          Limit_Order_Submit,
                                          Market_Order_Submit,
                                          Get_Order_ById,
                                          Amend_Order,
                                          Verify_Order):
    """
    Trader submits Limit order.
    Another Market order is submitted which is PartiallyFilled
    with Limit order.
    Trader attempts to amend PartiallyFilled order
    and it fails.
    """
    Limit_Order_Submit(market=MarketID, size=5, price=21,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=300,
                                  side='Sell',
                                  trader=traders[1],
                                  tforce='IOC')
    ord_id = CheckOrderOnStream(market=MarketID, trader=traders[1],
                                status='PartiallyFilled',
                                tforce='IOC',
                                ordtype='Market',
                                ordRef=ord_ref, size=300)
    Amend_Order(market=MarketID,
                trader=traders[1],
                orderId=ord_id,
                price=20
                )
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId=traders[1],
                 size='300',
                 price='0',
                 # remaining='255',
                 tif='IOC',
                 status='PartiallyFilled',
                 side='Sell',
                 kind='Market')


@pytest.mark.must_pass_dev
def test_PrepSubMrktOrder_NoMarketId(
        PrepSub_Args_Order):
    """
    Submitting an order with no MarketID
    specified
    """
    PrepSub_Args_Order(marketId=None,
                       size=10,
                       side='Buy',
                       trader=traders[1],
                       ordType='Market',
                       tif='FOK',
                       errMsg="invalid field MarketID:"
                              " value '' must not be an empty string")


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'
                                       ],
                         indirect=True)
def test_PrepSubMrktOrder_NoSize(
        PrepSub_Args_Order, param_req):
    """
    Submitting a Market order where size is 0
    """
    PrepSub_Args_Order(marketId=MarketID,
                       size=None,
                       side='Buy',
                       trader=traders[1],
                       ordType='Market',
                       tif=param_req,
                       errMsg="order validation failed:"
                              " invalid field Size_:"
                              " value '0' must be greater than '0'")


@pytest.mark.must_pass_dev
@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'
                                       ],
                         indirect=True)
def test_PrepSubMrktOrder_NegSize(
        PrepSub_Args_Order, param_req):
    """
    Submitting an order with negative size
    """
    PrepSub_Args_Order(marketId=MarketID,
                       size=-5,
                       side='Buy',
                       trader=traders[1],
                       ordType='Market',
                       tif=param_req,
                       errMsg="Value out of range: -5")


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'
                                       ],
                         indirect=True)
def test_PrepSubMrktOrder_NoTrader(
        PrepSub_Args_Order, param_req):
    """
    Submitting a Market order with no Trader
    """
    PrepSub_Args_Order(marketId=MarketID,
                       size=10,
                       side='Buy',
                       trader=None,
                       ordType='Market',
                       tif=param_req,
                       errMsg="invalid field PartyID:"
                              " value '' must not be an empty string")


@pytest.mark.parametrize("param_req", ['Market',
                                       'Limit'
                                       ],
                         indirect=True)
def test_PrepSubOrder_NoTiF(
        PrepSub_Args_Order, param_req):
    """
    Submitting an order where TimeInForce
    is not specified
    """
    PrepSub_Args_Order(marketId=MarketID,
                       size=10,
                       side='Buy',
                       trader=traders[1],
                       ordType=param_req,
                       tif=None,
                       errMsg="no value has been set for the time in force")


@pytest.mark.parametrize("param_req", ['GTC',
                                       'GTT'
                                       ],
                         indirect=True)
def test_PrepSubMrktOrder_InvalidTiF(
        PrepSub_Args_Order, param_req):
    """
    Submitting an order where TimeInForce
    for Market order is incorrectly specified
    """
    PrepSub_Args_Order(marketId=MarketID,
                       size=10,
                       side='Buy',
                       trader=traders[1],
                       ordType='Market',
                       tif=param_req,
                       errMsg="invalid")


@pytest.mark.parametrize("param_req", ['Market',
                                       'Limit'
                                       ],
                         indirect=True)
def test_PrepSubMrktOrder_UnspecifiedTiF(
        PrepSub_Args_Order, param_req):
    """
    Submitting an order where TimeInForce
    is Unspecified
    """
    PrepSub_Args_Order(marketId=MarketID,
                       size=10,
                       side='Buy',
                       trader=traders[1],
                       ordType=param_req,
                       tif='Unspecified',
                       errMsg="no value")


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1634")
def test_WashGTTOrdChangeKey(Limit_Order_Submit,
                             CheckOrderOnStream,
                             DepositAsset,
                             GenNewWalletKey):
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='test_trader_8',
                              size=10,
                              price=38,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    newpubKey = GenNewWalletKey(traders[0])
    DepositAsset(partyId=traders[0],
                 pubKey=newpubKey,
                 assetId=pytest.VUSD_ID,
                 amount=1000000)
    ord_ref_2 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=38, side='Sell',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=traders[0],
                              size=10,
                              price=38,
                              status='Stopped',
                              ordRef=ord_ref_2,
                              tforce='GTT',
                              ordtype='Limit') is not None


@pytest.mark.must_pass_dev
@pytest.mark.parametrize("param_req", ['GTC',
                                       'GTT',
                                       ],
                         indirect=True)
def test_SubmitInvalidOrderType(PrepSub_Args_Order, param_req):
    """
    User submits an order where Type is unspecified
    Order is rejected
    """
    PrepSub_Args_Order(marketId=MarketID, size=20,
                       side='Buy',
                       trader=traders[0],
                       tif=param_req,
                       ordType='Unspecified',
                       errMsg='no value has been set for the type')


@pytest.mark.parametrize("param_req", ['GTC',
                                       'GTT',
                                       ],
                         indirect=True)
def test_SubmitInvalidSideType(PrepSub_Args_Order, param_req):
    """
    User submits an order where Side is unspecified
    Order is rejected
    """
    PrepSub_Args_Order(marketId=MarketID, size=20,
                       side='Unspecified',
                       trader=traders[0],
                       tif=param_req,
                       ordType='Market',
                       errMsg='no value has been set for the side')


@pytest.mark.must_pass_dev
def test_SubmitNetworkOrderType(PrepSub_Args_Order):
    """
    User submits an order where Type is Network
    Order is rejected
    """
    PrepSub_Args_Order(marketId=MarketID, size=20,
                       side='Buy',
                       trader=traders[0],
                       tif='GTC',
                       ordType='Network',
                       errMsg='unauthorized order type')


@pytest.mark.must_pass_dev
def test_SubmitManyInvalidArgs(PrepSub_Args_Order):
    """
    User submits an order where few args are invalid.
    Order is rejected
    """
    PrepSub_Args_Order(marketId=MarketID, size=20,
                       side='Unspecified',
                       trader=traders[0],
                       tif='Unspecified',
                       ordType='Network',
                       errMsg='no value has been set for the side')


@pytest.mark.must_pass_dev
def test_SubmitOrderNoSide(PrepSub_Args_Order):
    """
    User submits an order where Side is not specified.
    Order is rejected
    """
    PrepSub_Args_Order(marketId=MarketID, size=20,
                       trader=traders[0],
                       tif='GTC',
                       ordType='Limit',
                       errMsg='no value has been set for the side')

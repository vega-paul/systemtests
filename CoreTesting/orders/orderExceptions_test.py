import pytest
import time
import datetime
import asyncio
from proto.api import trading as trd
from CoreTesting import conftest
from concurrent.futures import ThreadPoolExecutor

_executor = ThreadPoolExecutor(20)


def pytest_configure():
    pytest.AssetID_Enacted = None,
    pytest.MrktID_Enacted = None,
    pytest.MrktID_1_Enacted = None


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=50)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=10)


traders = []
for n in range(4):
    traders.append(conftest.stringRand(10))


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(
        rp_logger, grpc_stub_trd_data,
        NewAsset, NewMarket, CheckMarketData,
        grpc_stub_trd, wallet_create_auth,
        DepositAsset, Limit_Order_Submit,
        Vote_Proposal_Chain_Submission,
        Vote_Registered_Proposal,
        NewMarket_Proposal_Chain_Submission,
        CheckFinalProposalState, EBusCheckAuctionEnd):
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        print(trader, "- ", pubKey)
        # ENACTED Asset
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    # ENACTED Market
    pytest.MrktID_Enacted = await NewMarket(
        proposer=traders[0], voter=traders[1],
        assetId=pytest.AssetID_Enacted)
    pytest.MrktID_1_Enacted = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted)
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        if trader != traders[-1]:
            DepositAsset(partyId=trader,
                         pubKey=pubKey,
                         assetId=pytest.AssetID_Enacted,
                         amount=10000000)
        print(trader, " - ", pubKey)
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=6)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=1000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=1000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=1,
                       price=900,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=1,
                       price=2500,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(ebus, marketId=pytest.MrktID_Enacted) is True
    CheckMarketData(marketId=pytest.MrktID_Enacted, state='Continuous')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=1,
                       price=900,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=1,
                       price=2500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')


@pytest.mark.parametrize("param_req", ([['Buy', 'GTC'],
                                        ['Sell', 'GTC'],
                                        ['Buy', 'GFN'],
                                        ['Sell', 'GFN']
                                        ]),
                         indirect=True)
def test_SubmitInvalidGTCOrder(Limit_Order_Submit_Exception,
                               param_req):
    """
    Order fails to submit when
    expiresAt is specified for GTC/GFN order.
    """
    Limit_Order_Submit_Exception(market=pytest.MrktID_Enacted, size=21,
                                 price=22, side=param_req[0],
                                 trader=traders[0],
                                 tforce=param_req[1],
                                 expireInSecs=120,
                                 errMsg="non GTT order with expiry")


@pytest.mark.parametrize("param_req", ([['Buy', 'GTC'],
                                        ['Sell', 'GTC'],
                                        ['Buy', 'GFN'],
                                        ['Sell', 'GFN']
                                        ]),
                         indirect=True)
def test_SubmitZeroPriceGTCOrder(Limit_Order_Submit_Exception,
                                 param_req):
    """
    Order fails to submit when
    price is 0 for GTC/GFN orders
    """
    Limit_Order_Submit_Exception(
        market=pytest.MrktID_Enacted,
        size=21,
        price=0, side=param_req[0],
        trader=traders[0],
        tforce=param_req[1],
        errMsg="invalid limit order (missing required price")


@pytest.mark.parametrize("param_req",
                         ([['Buy', 'GTC'],
                           ['Sell', 'GTC'],
                           ['Buy', 'GFN'],
                           ['Sell', 'GFN']
                           ]),
                         indirect=True)
def test_SubmitZeroSizeGTCOrder(Limit_Order_Submit_Exception,
                                param_req):
    """
    Order fails to submit when
    size is 0 for GTC/GFN orders
    """
    Limit_Order_Submit_Exception(market=pytest.MrktID_Enacted, size=0,
                                 price=100, side=param_req[0],
                                 trader=traders[0],
                                 tforce=param_req[1],
                                 errMsg="order validation failed")


@pytest.mark.parametrize("param_req", ['Buy',
                                       'Sell'
                                       ],
                         indirect=True)
def test_SubmitZeroExpireGTTOrder(Limit_Order_Submit_Exception,
                                  param_req):
    """
    Order fails to submit when
    expiresAt 0 for GTT orders
    """
    Limit_Order_Submit_Exception(market=pytest.MrktID_Enacted, size=10,
                                 price=38,
                                 side=param_req,
                                 trader=traders[0],
                                 tforce='GTT',
                                 expireInSecs=0,
                                 errMsg="invalid expiration datetime")


def test_SubmitInvalidMarketIdOrder(Limit_Order_Submit,
                                    wallet_create_auth, Get_Order_ByRef,
                                    GetPartyAccountBal, DepositAsset):
    """
    Order is submitted for an invalid Market Id.
    Order is rejected due to Invalid Market Id.
    There is no balance on the traders Margin
    account balance.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000)
    mId = conftest.stringRand(15)
    ord_ref = Limit_Order_Submit(market=mId, size=5000,
                                 price=70,
                                 side='Sell',
                                 trader=ruser,
                                 tforce='GTT',
                                 expireInSecs=60)
    Get_Order_ByRef(ord_ref, errMsg='order does not exist for reference')
    assert GetPartyAccountBal(ruser, 'Margin',
                              pytest.AssetID_Enacted) is None


def test_WashGTTOrder(Limit_Order_Submit, CheckMarketAcctBal,
                      GetMarkPrice, CheckOrderOnStream,
                      GetInfraAccountBal, Get_Order_ByRef,
                      CheckMarketData, Verify_Order):
    """
    Trader submits both Buy and Sell order
    trying to create a Wash Trade.
    Second Sell order is Stopped.
    """
    # mprice = GetMarkPrice(pytest.MrktID_Enacted)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=5,
                                   price=10000,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=5,
                              price=10000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    ord_ref_2 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                                   price=10000, side='Sell',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=5,
                              price=10000,
                              status='Stopped',
                              ordRef=ord_ref_2,
                              tforce='GTT',
                              ordtype='Limit') is not None
    order = Get_Order_ByRef(ord_ref_1)
    print(order)
    Verify_Order(order,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='5',
                 price='10000',
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    # CheckMarketData(marketId=pytest.MrktID_Enacted,
    #                 markPrice=mprice,
    #                 openInterest=0)
    # infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    # assert infrBal == str(0), \
    #     "InfrafeeAcc Bal. expected: 0 Got: {}".format(infrBal)
    # CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
    #                    acctype='Liquidity',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance=0)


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
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                                   price=1,
                                   side=order_param[0],
                                   trader=order_param[1],
                                   tforce='GTT',
                                   expireInSecs=1000000000)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[1],
                              size=1,
                              price=1,
                              status=order_param[2],
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None


def test_NoFundsSubmitGTTOrder(
        wallet_create_auth,
        Limit_Order_Submit,
        Get_Order_ByRef,
        CheckOrderOnStream,
        Verify_Order,
        DepositAsset):
    """
    Trader has no funds in the wallet and submits
    an order. Order is Rejected.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=5,
                                   price=200,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=5,
                              price=200,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit')
    ord_ref_2 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=5,
                                   price=200, side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=5,
                              price=200,
                              status='Filled',
                              ordRef=ord_ref_2,
                              tforce='GTT',
                              ordtype='Limit')
    ordRef = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                size=5,
                                price=100000,
                                side='Buy',
                                trader=ruser,
                                tforce='GTT',
                                expireInSecs=60)
    time.sleep(4)
    order = Get_Order_ByRef(ordRef)
    if order is None:
        assert False, "Not found order with ref: {}".format(ordRef)
    print(order)

    Verify_Order(order,
                 marketId=pytest.MrktID_Enacted,
                 partyId=ruser,
                 size='5',
                 price='100000',
                 remaining='5',
                 tif='GTT',
                 status='Rejected',
                 side='Buy',
                 kind='Limit')


@pytest.mark.parametrize("param_req", ['Buy',
                                       'Sell'])
def test_SubmitNegativePriceLimitOrder(Limit_Order_Submit_Exception,
                                       param_req):
    """
    Limit Order has failed to submit with
    the negative price.
    """
    assert "Value out of range: -1" == \
           Limit_Order_Submit_Exception(market=pytest.MrktID_Enacted,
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
def test_AmendZeroPriceGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                Exception_Amend_Order,
                                order_param,
                                Get_Order_ById,
                                Verify_Order):
    """
    Trader tries to amend order by setting price to 0.
    Order cannot be amended.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=1,
                                 price=1,
                                 side=order_param[0],
                                 trader=order_param[1],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[1],
                                size=1,
                                price=1,
                                status=order_param[2],
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    Exception_Amend_Order(market=pytest.MrktID_Enacted,
                          trader=order_param[1],
                          errMsg="no amended fields have been provided",
                          orderId=ord_id,
                          price=0)
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=order_param[1],
                 size='1',
                 price='1',
                 tif='GTC',
                 status=order_param[2],
                 side=order_param[0],
                 kind='Limit')


@pytest.mark.parametrize("param_req", ['Buy',
                                       'Sell'])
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
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=1,
                                   price=1,
                                   side=param_req,
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=1,
                                price=1,
                                # status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Exception_Amend_Order(market=pytest.MrktID_Enacted,
                          trader=traders[0],
                          errMsg="Value out of range: -1",
                          orderId=ord_id,
                          price=-1)
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='1',
                 price='1',
                 remaining='1',
                 tif='GTC',
                 side=param_req,
                 kind='Limit')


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
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=300, price=40,
                                 side='Sell',
                                 trader=traders[1],
                                 tforce='GTT',
                                 expireInSecs=4)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=300,
                                price=40,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=300,
                              price=40,
                              status='Expired',
                              ordRef=ord_ref,
                              tforce='GTT',
                              ordtype='Limit') is not None
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=10,
                sizeDelta=20
                )
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='300',
                 price='40',
                 remaining='297',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit')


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
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5, price=21,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=300,
                                  side='Sell',
                                  trader=traders[1],
                                  tforce='IOC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                status='PartiallyFilled',
                                tforce='IOC',
                                ordtype='Market',
                                ordRef=ord_ref, size=300)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=20
                )
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='300',
                 price='0',
                 # remaining='255',
                 tif='IOC',
                 status='PartiallyFilled',
                 side='Sell',
                 kind='Market')


def test_PrepSubMrktOrder_NoMarketId(
        PrepSub_Args_Order):
    """
    Submitting an order with no pytest.MrktID_Enacted
    specified
    """
    PrepSub_Args_Order(marketId=None,
                       size=10,
                       side='Buy',
                       trader=traders[1],
                       ordType='Market',
                       tif='FOK',
                       errMsg=" value '' must not be an empty string")


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'
                                       ],
                         indirect=True)
def test_PrepSubMrktOrder_NoSize(
        PrepSub_Args_Order, param_req):
    """
    Submitting a Market order where size is 0
    """
    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted,
                       size=None,
                       side='Buy',
                       trader=traders[1],
                       ordType='Market',
                       tif=param_req,
                       errMsg="order validation failed:"
                              " invalid field Size_:"
                              " value '0' must be greater than '0'")


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'
                                       ],
                         indirect=True)
def test_PrepSubMrktOrder_NegSize(
        PrepSub_Args_Order, param_req):
    """
    Submitting an order with negative size
    """
    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted,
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
    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted,
                       size=10,
                       side='Buy',
                       trader=None,
                       ordType='Market',
                       tif=param_req,
                       errMsg="invalid field PartyId:"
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
    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted,
                       size=10,
                       side='Buy',
                       trader=traders[1],
                       ordType=param_req,
                       tif=None,
                       errMsg="no value has been set for the time in force")


@pytest.mark.parametrize("param_req", ['GTC', 'GTT', 'GFN', 'GFA'],
                         indirect=True)
def test_PrepSubMrktOrder_InvalidTiF(
        PrepSub_Args_Order, param_req):
    """
    Submitting an order where TimeInForce
    for Market order is incorrectly specified
    """
    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted,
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
def test_PrepSubOrder_UnspecifiedTiF(
        PrepSub_Args_Order, param_req):
    """
    Submitting an order where TimeInForce
    is Unspecified
    """
    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted,
                       size=10,
                       side='Buy',
                       trader=traders[1],
                       ordType=param_req,
                       tif='Unspecified',
                       errMsg="no value")


@pytest.mark.parametrize("param_req", ['GTC',
                                       'GTT',
                                       ],
                         indirect=True)
def test_SubmitInvalidOrderType(PrepSub_Args_Order, param_req):
    """
    User submits an order where Type is unspecified
    Order is rejected
    """
    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted, size=20,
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
    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted, size=20,
                       side='Unspecified',
                       trader=traders[0],
                       tif=param_req,
                       ordType='Market',
                       errMsg='no value has been set for the side')


def test_SubmitNetworkOrderType(PrepSub_Args_Order):
    """
    User submits an order where Type is Network
    Order is rejected
    """
    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted, size=20,
                       side='Buy',
                       trader=traders[0],
                       tif='GTC',
                       ordType='Network',
                       errMsg='unauthorized order type')


def test_SubmitManyInvalidArgs(PrepSub_Args_Order):
    """
    User submits an order where few args are invalid.
    Order is rejected
    """
    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted, size=20,
                       side='Unspecified',
                       trader=traders[0],
                       tif='Unspecified',
                       ordType='Network',
                       errMsg='no value has been set for the side')


def test_SubmitOrderNoSide(PrepSub_Args_Order):
    """
    User submits an order where Side is not specified.
    Order is rejected
    """
    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted, size=20,
                       trader=traders[0],
                       tif='GTC',
                       ordType='Limit',
                       errMsg='no value has been set for the side')


def test_InvalidTimestampGTT(
        wallet_create_auth,
        Limit_Order_Submit,
        Get_Order_ById,
        CheckOrderOnStream,
        AddSubVegaTime, Verify_Order,
        DepositAsset):
    """
    GTT order is sent with invalid format of
    the timestamp. Order is Rejected.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000)
    time.sleep(4)
    for tst in ['tsformat', 'negts', 'hrfmt']:
        if tst == 'tsformat':
            expireAt = str((datetime.datetime.now() + datetime.timedelta(
                0, 100)).strftime("%Y%m%d%H%M%S"))
        elif tst == 'negts':
            expireAt = str(AddSubVegaTime(-60))
        elif tst == 'hrfmt':
            expireAt = str((datetime.datetime.now() + datetime.timedelta(
                0, 100)).strftime("%H%M%S"))
        oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                                  price=200,
                                  side='Buy',
                                  trader=ruser,
                                  tforce='GTT',
                                  expireInSecs=expireAt)
        ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                    trader=ruser,
                                    size=5,
                                    price=200,
                                    status='Rejected',
                                    ordRef=oref,
                                    tforce='GTT',
                                    ordtype='Limit')
        order = Get_Order_ById(ord_id)
        Verify_Order(order, id=ord_id,
                     marketId=pytest.MrktID_Enacted,
                     partyId=ruser,
                     size='5',
                     price='200',
                     remaining='5',
                     tif='GTT',
                     status='Rejected',
                     reason='InvalidExpiryDateTime',
                     side='Buy',
                     kind='Limit')


def test_NoWash_DifferentMarkets(Limit_Order_Submit,
                                 CheckOrderOnStream,
                                 Get_Order_ByRef,
                                 Verify_Order):
    """
    Trader submits Buy order on one market
    and Sell order on another market.
    Both orders are Active (no Wash Trade).
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=5,
                                   price=100,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=5,
                              price=100,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    ord_ref_2 = Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                                   size=5,
                                   price=100, side='Sell',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_1_Enacted,
                              trader=traders[0],
                              size=5,
                              price=100,
                              status='Active',
                              ordRef=ord_ref_2,
                              tforce='GTT',
                              ordtype='Limit') is not None
    order = Get_Order_ByRef(ord_ref_1)
    Verify_Order(order,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='5',
                 price='100',
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    order = Get_Order_ByRef(ord_ref_2)
    Verify_Order(order,
                 marketId=pytest.MrktID_1_Enacted,
                 partyId=traders[0],
                 size='5',
                 price='100',
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit')


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'])
def test_AmendGTC_IOC_FOK_Order(
        CheckOrderOnStream, Limit_Order_Submit,
        Amend_Order,
        Get_Order_ById,
        Verify_Order,
        param_req
):
    """
    Trader attempts to amend order from GTC->IOC/FOK.
    Orders cannot be amended.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=1,
                                   price=1,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=1,
                                price=1,
                                # status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                timeInForce=param_req)
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='1',
                 price='1',
                 remaining='1',
                 tif='GTC',
                 side='Buy',
                 kind='Limit')


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'])
def test_AmendGTT_IOC_FOK_Order(
        CheckOrderOnStream, Limit_Order_Submit,
        Amend_Order,
        Get_Order_ById,
        Verify_Order,
        param_req
):
    """
    Trader amend order timeInForce GTT->IOC/FOK.
    Order is not amended.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=1,
                                   price=1,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=1,
                                price=1,
                                # status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                timeInForce=param_req)
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='1',
                 price='1',
                 remaining='1',
                 tif='GTT',
                 side='Buy',
                 kind='Limit')


@pytest.mark.asyncio
async def test_OpenAuction_InvalidGTTOrders(
        GetTradesForMarket,
        Limit_Order_Submit_Exception,
        NewMarket,
        CheckMarketData,
):
    """
    Orders from OpenAuction are not valid orders.
    There are no trades on Uncrossing.
    """
    newMarketId = await NewMarket(proposer=traders[1], voter=traders[2],
                                  assetId=pytest.AssetID_Enacted,
                                  enactTimeOffset=20, state='Passed'
                                  )
    CheckMarketData(marketId=newMarketId, state='OpenAuction')

    Limit_Order_Submit_Exception(market=newMarketId,
                                 size=5,
                                 price=22000, side='Buy',
                                 trader=traders[0],
                                 tforce='GFA',
                                 expireInSecs=120,
                                 errMsg="non GTT order with expiry")
    Limit_Order_Submit_Exception(market=newMarketId,
                                 size=5,
                                 price=22000, side='Buy',
                                 trader=traders[0],
                                 tforce='GFN',
                                 expireInSecs=120,
                                 errMsg="non GTT order with expiry")
    Limit_Order_Submit_Exception(market=newMarketId,
                                 size=5,
                                 price=22000, side='Buy',
                                 trader=traders[0],
                                 tforce='IOC',
                                 expireInSecs=120,
                                 errMsg="non GTT order with expiry")
    Limit_Order_Submit_Exception(market=newMarketId,
                                 size=5,
                                 price=22000, side='Buy',
                                 trader=traders[0],
                                 tforce='FOK',
                                 expireInSecs=120,
                                 errMsg="non GTT order with expiry")
    # time.sleep(10)
    # CheckMarketData(marketId=newMarketId, state='Continuous')
    # trades = GetTradesForMarket(newMarketId)
    # assert len(trades) == 0, \
    #     "There should be no trades for market: {}".format(newMarketId)


@pytest.mark.parametrize(
    'order_param',
    ([2, 'Buy', traders[0], 'GTC', 'midPrice', 10,
      'pegged order offset must be < 0'],
     [6, 'Buy', traders[1], 'GTC', 'bestBidPrice', 20,
      'pegged order offset must be <= 0'],
     [2, 'Sell', traders[2], 'GTT', 'bestOfferPrice', -50,
      'pegged order offset must be >= 0'],
     [20, 'Buy', traders[2], 'GTT', 'bestOfferPrice', 50,
      'pegged buy order cannot reference best ask'],
     [20, 'Sell', traders[2], 'GTT', 'bestBidPrice', -50,
      'pegged sell order cannot reference best bid'],
     [10, 'Sell', traders[2], 'FOK', 'bestOfferPrice', 50,
      'pegged orders must be limit orders', 'Market'],
     [5, 'Sell', traders[2], 'IOC', 'bestOfferPrice', 1005,
      'pegged orders must be GTT or GTC orders'],
     [15, 'Buy', traders[2], 'FOK', 'bestBidPrice', -1500,
      'pegged orders must be GTT or GTC orders'],
     [25, 'Buy', traders[2], 'GFN', 'bestBidPrice', -1500,
      'pegged orders must be GTT or GTC orders'],
     [15, 'Sell', traders[2], 'GFA', 'bestOfferPrice', 1500,
      'pegged orders must be GTT or GTC orders'],
     [15, 'Sell', traders[-1], 'Unspecified', 'bestOfferPrice', 1500,
      'no value has been set for the time in force']
     ),
    indirect=True
)
def test_SubmitInvalidPreparePeggedOrders(
        Exception_Pegged_Order_Submit,
        CheckOrderOnStream,
        order_param, GetMarketData):
    """
    Submits different types of Pegged orders that
    cannot be accepted.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    otype = 'Limit'
    if 'Market' in order_param:
        otype = 'Market'
    Exception_Pegged_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=order_param[0],
        side=order_param[1],
        trader=order_param[2],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
        ordType=otype,
        errMsg=order_param[6])


@pytest.mark.parametrize(
    'order_param',
    ([[2, 'Buy', traders[-1], 'GTC', 'midPrice', -500],
      [2, 'Buy', traders[-1], 'GTT', 'bestBidPrice', -500]]),
    indirect=True
)
def test_SubmitPeggedInsuffAssets(
        Pegged_Order_Submit, CheckOrderOnStream,
        order_param, GetMarketData):
    """
    Submits Pegged orders where user doesn't have
    enough assets to place the order.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              price=0,
                              status='Rejected',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              reason='InsufficientAssets',
                              pegOrdRef=order_param[4],
                              pegOrdOff=order_param[5]) is not None


@pytest.mark.parametrize(
    'order_param',
    ([[20, 1000, 'Buy', traders[-1], 'GTC'],
      [25, 5000, 'Buy', traders[-1], 'GTT'],
      [25, 5000, 'Buy', traders[-1], 'IOC'],
      [25, 5000, 'Buy', traders[-1], 'FOK'],
      ]),
    indirect=True
)
def test_SubmitLimitInsuffAssets(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 order_param,
                                 ):
    """
    Submit Limit orders where the trader has no sufficient funds.
    """
    expireAt = None
    if order_param[4] == 'GTT':
        expireAt = 60
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=order_param[0],
                              price=order_param[1],
                              side=order_param[2],
                              trader=order_param[3],
                              tforce=order_param[4],
                              expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[3],
                              size=order_param[0],
                              price=order_param[1],
                              status='Rejected',
                              ordRef=oref,
                              tforce=order_param[4],
                              ordtype='Limit',
                              reason='InsufficientAssets'
                              ) is not None


@pytest.mark.parametrize(
    'order_param',
    ([
        [25, 'Buy', traders[-1], 'IOC'],
        [25, 'Buy', traders[-1], 'FOK']]),
    indirect=True
)
def test_SubmitMarketInsuffAssets(CheckOrderOnStream,
                                  Market_Order_Submit,
                                  order_param,
                                  ):
    """
    Submit Market orders where the trader has no sufficient funds.
    """
    oref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              status='Rejected',
                              ordRef=oref,
                              ordtype='Market',
                              reason='InsufficientAssets'
                              ) is not None


def test_PartiallyFilledGFNOrder(rp_logger, CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 AssertMarkPrice, GetMarkPrice):
    """
    User submits a GFN order.
    Order is PartiallyFilled with another order.
    """
    rp_logger.info("Step1. Submit Limit Order of type GFN")
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=11500,
                       side='Buy',
                       trader=traders[1],
                       tforce='GFN')
    rp_logger.info("Step2. Check order received on stream")
    # assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
    #                           trader=traders[1],
    #                           size=5,
    #                           price=11500,
    #                           status='Active',
    #                           ordRef=ord_ref,
    #                           tforce='GFN',
    #                           ordtype='Limit') is not None

    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=25,
                       price=12000,
                       side='Sell',
                       trader=traders[2],
                       tforce='GFN')
    time.sleep(5)
    rp_logger.info("Step3. Check order received on stream")
    # assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
    #                           trader=traders[1],
    #                           size=25,
    #                           price=11500,
    #                           status='PartiallyFilled',
    #                           ordRef=ord_ref,
    #                           tforce='GFN',
    #                           ordtype='Limit') is not None


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[3], 'GTT', 'bestBidPrice', -10,
     'bestStaticBidPrice'),
    (100, 'Sell', traders[3], 'GTT', 'bestOfferPrice',
     10, 'bestStaticOfferPrice'),
    (100, 'Buy', traders[3], 'GTT', 'midPrice', -15, 'staticMidPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Submit_Pegged_InsuffBal_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    User submits Pegged order.
    As user has no funds the order will be Rejected.
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price=0, status='Rejected',
                              reason='InsufficientAssets',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit') is not None


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[2], 'GTT', 'midPrice', -15,
     'staticMidPrice', 'FOK'),
    (100, 'Sell', traders[1], 'GTT', 'bestOfferPrice',
     10, 'bestStaticOfferPrice', 'IOC'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_InvalidTForce_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders is Active.
    User Amends the timeInForce from GTT to an invalid TiF.
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[4] == 'midPrice' or order_param[4] == 'bestBidPrice':
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=1000 + order_param[5],
                               side=order_param[1],
                               trader=traders[1],
                               tforce='GTC',
                               )
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=1000 - order_param[5],
                               side='Sell',
                               trader=traders[2],
                               tforce='GTC',
                               )
        time.sleep(2)
        ref = int(GetMarketData(pytest.MrktID_Enacted,
                                marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[2],
                                size=order_param[0],
                                side=order_param[1],
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                timeInForce=order_param[7]
                )
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0],
                 side=order_param[1],
                 price=expectedPrice,
                 status='Active',
                 tif=order_param[3],
                 kind='Limit',
                 )


@pytest.mark.parametrize(
    'order_param',
    ([[2, 'Buy', traders[1], 'GTC', 'midPrice', 'staticMidPrice'],
      [2, 'Buy', traders[1], 'GTC', 'bestBidPrice', 'bestStaticBidPrice'],
      ]),
    indirect=True
)
def test_SubmitPeggedZeroPrices(
        Pegged_Order_Submit, CheckOrderOnStream,
        order_param, GetMarketData):
    """
    Submits Pegged orders where offset brings the price to zero.
    Orders are Parked.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[5]))
    if order_param[5] == 'staticMidPrice':
        pegPrice = -ref
    elif order_param[5] == 'bestStaticBidPrice':
        pegPrice = ref * -1
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=pegPrice,
                               expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              price=0,
                              status='Parked',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              pegOrdRef=order_param[4],
                              pegOrdOff=pegPrice) is not None


@pytest.mark.parametrize("order_param", [
    (300, 'Sell', traders[0], 'GFN', 'bestOfferPrice',
     1000),
    (100, 'Buy', traders[2], 'GTT', 'midPrice', -1500,
     ),
    (100, 'Buy', traders[1], 'GTC', 'bestBidPrice', -1500,
     ),
    (100, 'Sell', traders[0], 'GTC', 'Unspecified', 1500,
     ),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_To_Pegged(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Active Persistent order fail to amend to Pegged.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=order_param[0],
                                 price=8500 + order_param[5],
                                 side=order_param[1],
                                 trader=order_param[2],
                                 tforce=order_param[3],
                                 expireInSecs=expireAt)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[2],
                                size=order_param[0],
                                price=8500 + order_param[5],
                                status='Active',
                                ordRef=ord_ref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                pegRef=order_param[4],
                pegOff=order_param[5]
                )
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0],
                 side=order_param[1],
                 price=8500 + order_param[5],
                 status='Active',
                 tif=order_param[3],
                 kind='Limit',
                 )


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[2], 'GTT', 'midPrice', -15,
     'staticMidPrice'),
    (100, 'Sell', traders[1], 'GTT', 'bestOfferPrice',
     10, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_InvalidExpiry_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders is Active.
    User Amends expiryAt field so that the order
    is Expired.
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[4] == 'midPrice' or order_param[4] == 'bestBidPrice':
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=1000 + order_param[5],
                               side=order_param[1],
                               trader=traders[1],
                               tforce='GTC',
                               )
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=1000 - order_param[5],
                               side='Sell',
                               trader=traders[2],
                               tforce='GTC',
                               )
        time.sleep(2)
        ref = int(GetMarketData(pytest.MrktID_Enacted,
                                marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[2],
                                size=order_param[0],
                                side=order_param[1],
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(8)
    newExpireTime = AddSubVegaTime(-5)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                expireInSecs=newExpireTime
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price=expectedPrice,
                              status='Expired',
                              ordRef=oref,
                              tforce=order_param[3],
                              pegOrdRef=order_param[4],
                              pegOrdOff=order_param[5],
                              ordtype='Limit',
                              ) is not None


def test_GetNonExistOrderVersion(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 Market_Order_Submit,
                                 Get_Order_ById,
                                 Amend_Order,
                                 Verify_Order):
    """
    Trader submits Limit order.
    Trader requests order by version id which does not exist.
    """
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5, price=15,
                              side='Buy',
                              trader=traders[0],
                              tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=5,
                                side='Buy',
                                price=15, status='Active',
                                ordRef=oref,
                                tforce='GTC',
                                ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=10
                )
    time.sleep(2)
    order = Get_Order_ById(orderId=ord_id, ver=5)
    assert 'order not found' in order


# @pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2900")
@pytest.mark.crash
@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[2], 'GTC', 'midPrice', -15,
     'staticMidPrice')
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_FailPrice_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders is Active.
    User attempts to amend price, size and TiF of the order.
    Order cannot be amended.
    """

    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[4] == 'midPrice' or order_param[4] == 'bestBidPrice':
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=1000 + order_param[5],
                               side=order_param[1],
                               trader=traders[1],
                               tforce='GTC',
                               )
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=1000 - order_param[5],
                               side='Sell',
                               trader=traders[2],
                               tforce='GTC',
                               )
        time.sleep(2)
        ref = int(GetMarketData(pytest.MrktID_Enacted,
                                marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    # oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
    #                            size=100,
    #                            side=order_param[1],
    #                            trader=traders[2],
    #                            tforce='GTT',
    #                            pegRef=order_param[4],
    #                            expireInSecs=60,
    #                            pegOffset=-15,
    #                            )
    # ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
    #                             trader=traders[2],
    #                             size=100,
    #                             side=order_param[1],
    #                             price=expectedPrice, status='Active',
    #                             ordRef=oref,
    #                             tforce='GTT',
    #                             ordtype='Limit')
    # time.sleep(8)
    # newExpireTime = AddSubVegaTime(-5)
    # Amend_Order(market=pytest.MrktID_Enacted,
    #             trader=traders[2],
    #             orderId=ord_id,
    #             expireInSecs=newExpireTime
    #             )
    # oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
    #                            size=100,
    #                            side='Sell',
    #                            trader=traders[1],
    #                            tforce='GTT',
    #                            pegRef='bestOfferPrice',
    #                            expireInSecs=60,
    #                            pegOffset=10,
    #                            )
    # ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
    #                             trader=traders[1],
    #                             size=100,
    #                             side='Sell',
    #                             price=1025, status='Active',
    #                             ordRef=oref,
    #                             tforce='GTT',
    #                             ordtype='Limit')
    # time.sleep(8)
    # newExpireTime = AddSubVegaTime(-5)
    # Amend_Order(market=pytest.MrktID_Enacted,
    #             trader=traders[1],
    #             orderId=ord_id,
    #             expireInSecs=newExpireTime
    #             )
    # time.sleep(3)
    ######
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               )
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[2],
                                size=order_param[0],
                                side=order_param[1],
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                sizeDelta=20,
                price=1000,
                timeInForce='GTT',
                expireInSecs=60
                )
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0],
                 side=order_param[1],
                 price=expectedPrice,
                 status='Active',
                 tif=order_param[3],
                 kind='Limit',
                 )

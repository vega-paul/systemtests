import pytest
import time
import datetime
import asyncio
from proto.api import trading as trd
from grpcTesting import conftest
from concurrent.futures import ThreadPoolExecutor

_executor = ThreadPoolExecutor(20)


def pytest_namespace():
    return {'AssetID_Enacted': None,
            'MrktID_Enacted': None,
            'MrktID_1_Enacted': None,
            'ProposalID_Enacted': None
            }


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
for n in range(3):
    traders.append(conftest.stringRand(10))


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(
        rp_logger, grpc_stub_trd_data,
        NewBuiltInAsset_Proposal_Chain_Submission,
        grpc_stub_trd, wallet_create_auth,
        DepositAsset, GetIdAssertProposal,
        Vote_Proposal_Chain_Submission,
        Vote_Registered_Proposal,
        NewMarket_Proposal_Chain_Submission,
        CheckFinalProposalState):
    # pytest.AssetID_Enacted = FindAssetId('VUSD')
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        print(trader, "- ", pubKey)
    # ENACTED Asset
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTK'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    rp_logger.info("Step1. Propose New Builtin Asset - GTK")
    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=traders[0],
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name='George Token',
        sym=sym,
        totalSupply='100000000000',
        decimals=5,
        maxDeposit=100000000
    )

    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId=traders[0])

    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys[traders[1]],
                         grpc_stub_trd_data)
    rp_logger.info("Step2. Vote Y on proposed Asset - GTK")
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[1],
                                          propID=prop_id,
                                          voteYN='Y')
    rp_logger.info("Step3. Vote another Y on proposed Asset - GTK")
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[1],
                                    propID=prop_id,
                                    voteYN='Y')
    rp_logger.info("Step4. Check Asset Enacted after voting closed")
    asset_id = GetIdAssertProposal(stream=pprops,
                                   ref=ref,
                                   state='Enacted',
                                   partyId=traders[0])
    print(asset_id)
    pytest.AssetID_Enacted = asset_id

    # Enacted Market
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        trader=traders[0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=6,
        enactTimeOffSec=6,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId=traders[0])

    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys[traders[1]],
                         grpc_stub_trd_data)

    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[2],
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[2],
                                    propID=prop_id,
                                    voteYN='Y')
    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId=traders[0]) is not None
    pytest.MrktID_Enacted = prop_id
    pytest.ProposalID_Enacted = prop_id

    time.sleep(10)
    # Enacted Market 1
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[1]],
                        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader=traders[1],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=6,
        enactTimeOffSec=6,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId=traders[1])

    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys[traders[1]],
                         grpc_stub_trd_data)

    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[2],
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[2],
                                    propID=prop_id,
                                    voteYN='Y')
    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId=traders[1]) is not None
    pytest.MrktID_1_Enacted = prop_id
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=10000000)
        print(trader, " - ", pubKey)


# def test_AultiOrdsSameBuySellTraderGTTOrder(Limit_Order_Submit,
#                                             CheckOrderOnStream):
#     ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=15,
#                                    price=55, side='Sell',
#                                    trader='test_trader_8',
#                                    tforce='GTT',
#                                    expireInSecs=120)
#     # assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
#     # trader='test_trader_8', size=5,
#     #                            price=40,
#     # status='Active',
#     # ordRef=ord_ref_1,
#     #                            tforce='GTT',
#     #                            ordtype='Limit')
#     # is not None
#     ord_ref_2 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=15,
#                                    price=53, side='Sell',
#                                    trader='test_trader_9',
#                                    tforce='GTT',
#                                    expireInSecs=120)
#     ord_ref_3 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
#                                    size=30,
#                                    price=60, side='Buy',
#                                    trader='test_trader_8',
#                                    tforce='GTT',
#                                    expireInSecs=120)
#     time.sleep(2)
#     assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
#                               trader='test_trader_8',
#                               size=15,
#                               price=50,
#                               status='PartiallyFilled',
#                               ordRef=ord_ref_3,
#                               tforce='GTT',
#                               ordtype='Limit') is not None
#
#     assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
#     trader='test_trader_9',
#                               size=15,
#                               price=38,
#                               status='Filled',
#                               ordRef=ord_ref_2,
#                               tforce='GTT',
#                               ordtype='Limit') is not None


def test_SubmitInvalidGTCOrder(Limit_Order_Submit_Exception):
    """
    Order fails to submit when
    expiresAt is specified for GTC order.
    """
    Limit_Order_Submit_Exception(market=pytest.MrktID_Enacted, size=21,
                                 price=22, side='Buy',
                                 trader=traders[0],
                                 tforce='GTC',
                                 expireInSecs=120,
                                 errMsg="non GTT order with expiry")


@pytest.mark.parametrize("param_req", ['Buy',
                                       'Sell'
                                       ],
                         indirect=True)
def test_SubmitZeroPriceGTCOrder(Limit_Order_Submit_Exception,
                                 param_req):
    """
    Order fails to submit when
    price is 0 for GTC orders
    """
    Limit_Order_Submit_Exception(
        market=pytest.MrktID_Enacted,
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
def test_SubmitZeroSizeGTCOrder(Limit_Order_Submit_Exception,
                                param_req):
    """
    Order fails to submit when
    size is 0 for GTC orders
    """
    Limit_Order_Submit_Exception(market=pytest.MrktID_Enacted, size=0,
                                 price=100, side=param_req,
                                 trader=traders[0],
                                 tforce='GTC',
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
                                    Get_Order_ByRef,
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
    assert GetPartyAccountBal(traders[0], pytest.AssetID_Enacted,
                              'Margin') is None


def test_WashGTTOrder(Limit_Order_Submit, CheckMarketAcctBal,
                      GetMarkPrice, CheckOrderOnStream,
                      GetInfraAccountBal, Get_Order_ByRef,
                      CheckMarketData, Verify_Order):
    """
    Trader submits both Buy and Sell order
    trying to create a Wash Trade.
    Second Sell order is Stopped.
    """
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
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
                              status='Rejected',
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
    CheckMarketData(marketId=pytest.MrktID_Enacted,
                    markPrice=mprice,
                    openInterest=0)
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == str(0), \
        "InfrafeeAcc Bal. expected: 0 Got: {}".format(infrBal)
    CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance=0)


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
    time.sleep(3)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=300,
                                price=40,
                                status='Expired',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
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
    PrepSub_Args_Order(marketId=pytest.MrktID_Enacted,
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
def test_PrepSubMrktOrder_UnspecifiedTiF(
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
    # mprice = GetMarkPrice(pytest.MrktID_Enacted)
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
    print(order)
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
    print(order)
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


@pytest.mark.skip("WIP")
@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'])
def test_AmendGTC_IOC_FOK_Order(
        CheckOrderOnStream, Limit_Order_Submit,
        Exception_Amend_Order,
        Get_Order_ById,
        Verify_Order,
        param_req
):
    """
    Trader attempts to amend order from GTC->IOC/FOK.
    Order is not amended.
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
    Exception_Amend_Order(market=pytest.MrktID_Enacted,
                          trader=traders[0],
                          errMsg="Value out of range: -1",
                          orderId=ord_id,
                          tforce=param_req)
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


@pytest.mark.skip("WIP")
@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'])
def test_AmendGTT_IOC_FOK_Order(
        CheckOrderOnStream, Limit_Order_Submit,
        Exception_Amend_Order,
        Get_Order_ById,
        Verify_Order,
        param_req
):
    """
    Trader attempts to amend order timeInForce GTT->IOC/FOK.
    Order is not amended.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=1,
                                   price=1,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expiresAt=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=1,
                                price=1,
                                # status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    Exception_Amend_Order(market=pytest.MrktID_Enacted,
                          trader=traders[0],
                          errMsg="Value out of range: -1",
                          orderId=ord_id,
                          tforce=param_req)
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

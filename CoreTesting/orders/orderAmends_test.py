import base64
import pytest
from CoreTesting import conftest
from CoreTesting.modules.walletMod import walletsMod as Wallet
import time
import math
import asyncio
from proto import vega
from proto.api import trading as trd
from concurrent.futures import ThreadPoolExecutor

_executor = ThreadPoolExecutor(20)

traders = []
for n in range(6):
    traders.append(conftest.stringRand(10))


def pytest_configure():
    pytest.MrktID_Enacted = None,
    pytest.ProposalID_Enacted = None,
    pytest.AssetID_Enacted = None,
    pytest.Mfee = None,
    pytest.Lfee = None,
    pytest.Ifee = None


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(
        rp_logger, grpc_stub_trd_data, grpc_stub_trd,
        NewMarket_Proposal_Chain_Submission,
        wallet_create_auth, NewAsset, CheckMarketData,
        NewMarket, GetFeeFactorForMarket,
        Vote_Registered_Proposal, GenNewWalletKey,
        DepositAsset, Limit_Order_Submit,
        EndOpenAuction, EndAuction,
        CheckFinalProposalState, EBusCheckAuctionEnd
):
    tradersDict = {}
    for trader in traders[:3]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId='VOTE',
                 amount=1000)
    # ENACTED Asset
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    for trader in traders:
        if trader not in tradersDict:
            pubKey = wallet_create_auth(trader, conftest.good_pass)
            tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 750000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -10],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 10],
                            ]
    # Enacted Market
    pytest.MrktID_Enacted = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, enactTimeOffset=20,
        state='Passed', liqProv=liqProvDict)
    EndOpenAuction(pytest.MrktID_Enacted, traders)

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    traders.append(ruser)

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=200000)
    traders.append(ruser)


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[3], 'GTT', 'bestBidPrice', -300,
     'bestStaticBidPrice', 'midPrice', -400, 'staticMidPrice'),
],
                         indirect=True)
def test_AmendNonOwnerParkedPegged(
        CheckOrderOnStream,
        Limit_Order_Submit, Cancel_Order,
        GetMarketData, Verify_Order,
        Amend_Order, order_param, Get_Order_ById,
        Pegged_Order_Submit):
    """
    Trader submits Parked Pegged order.
    Different Trader tries to amends order price.
    Result: Order is not amended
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
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[2],
                                size=order_param[0],
                                side=order_param[1],
                                price=0, status='Parked',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                sizeDelta=10)
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0],
                 side=order_param[1],
                 price='0',
                 status='Parked',
                 tif=order_param[3],
                 kind='Limit'
                 )
    Cancel_Order(market=pytest.MrktID_Enacted, trader=order_param[2],
                 orderId=ord_id)


@pytest.mark.parametrize("param_req", [('GTC', 10, 5000, 53),
                                       ('GTT', 10, 6000, 113)
                                       ],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Persistent_CheckFees(
        grpc_stub_trd_data,
        Amend_Order, param_req, GetFeeFactorForMarket,
        EBusGetAllEvents, CheckOrderOnStream,
        Limit_Order_Submit, FindTradeInEventBus,
        GetAccBalListFromEBus, GetMarkPrice,
        CheckMarketData):
    """
    GTC order is amended so that it trades.
    Correct Fees are generated on the trade.
    """
    expireAt = None
    if param_req[0] == 'GTT':
        expireAt = 60
    evtBusTypeList = [conftest.busEventTypeDict.get('Trade')['Val'],
                      conftest.busEventTypeDict.get('Account')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=param_req[1],
                       price=param_req[2],
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    mprice = int(GetMarkPrice(marketId=pytest.MrktID_Enacted))
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=param_req[1],
                                   price=mprice,
                                   side='Buy',
                                   trader=traders[2],
                                   tforce=param_req[0],
                                   expireInSecs=expireAt)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[2],
                                size=param_req[1],
                                price=mprice, status='Active',
                                ordRef=ord_ref_1,
                                tforce=param_req[0],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[2],
                orderId=ord_id,
                price=param_req[2],
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[2],
                              size=param_req[1],
                              price=param_req[2],
                              status='Filled',
                              remaining=0,
                              ordRef=ord_ref_1,
                              tforce=param_req[0],
                              ordtype='Limit',
                              amendVer='2') is not None
    tradeEvents = EBusGetAllEvents(ebus)
    # print(tradeEvents)
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = \
        GetFeeFactorForMarket(pytest.MrktID_Enacted)
    bmkrFee = math.ceil(float(pytest.Mfee * param_req[1] * param_req[2]))
    binfraFee = math.ceil(float(pytest.Ifee * param_req[1] * param_req[2]))
    bliqFee = math.ceil(float(pytest.Lfee * param_req[1] * param_req[2]))
    assert FindTradeInEventBus(
        tradeEvents, bOrdId=ord_id, buyer=traders[2],
        seller=traders[1],
        price=param_req[2], size=param_req[1],
        bmkrFee=bmkrFee, binfraFee=binfraFee, bliqFee=bliqFee)
    balList = GetAccBalListFromEBus(tradeEvents, asset=pytest.AssetID_Enacted,
                                    accType='Infra'
                                    )
    assert param_req[3] in balList
    CheckMarketData(marketId=pytest.MrktID_Enacted,
                    markPrice=param_req[2])


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10,
     'bestStaticBidPrice'),
    (120, 'Buy', traders[1], 'GTT', 'midPrice', -10,
     'midPrice'),
    (120, 'Sell', traders[1], 'GTT', 'bestOfferPrice',
     10, 'bestStaticOfferPrice')
],
                         indirect=True)
@pytest.mark.asyncio
async def test_AmendSize_Pegged_Parked(
        grpc_stub_trd_data,
        Amend_Order, order_param, Market_Order_Submit,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, FindTradeInEventBus,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData, Cancel_Order):
    """
    Pegged orders are Parked.
    User Amends the size of the order.
    Order is successfully amended.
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
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[2],
                                size=order_param[0],
                                price=0, status='Parked',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    expiresAt = AddSubVegaTime(120)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                sizeDelta=15,
                timeInForce=order_param[3],
                expireInSecs=expiresAt
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=int(order_param[0]) + 15,
                              status='Parked',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              amendVer='2') is not None
    Cancel_Order(market=pytest.MrktID_Enacted, trader=order_param[2],
                 orderId=ord_id)


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10,
     'bestStaticBidPrice'),
    (120, 'Sell', traders[1], 'GTT', 'bestOfferPrice',
     10, 'bestStaticOfferPrice')
],
                         indirect=True)
@pytest.mark.asyncio
async def test_AmendSizeToZero_Pegged_Parked(
        grpc_stub_trd_data,
        Amend_Order, order_param, Market_Order_Submit,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, FindTradeInEventBus,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders are Parked.
    User Amends the size of the orders so that the
    order size is 0.
    Order is Cancelled.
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
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[2],
                                size=order_param[0],
                                price=0, status='Parked',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    expiresAt = AddSubVegaTime(120)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                sizeDelta=-order_param[0],
                timeInForce=order_param[3],
                expireInSecs=expiresAt
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              remaining=order_param[0],
                              price=0,
                              status='Cancelled',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              ) is not None


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice',
     -10, 'bestStaticBidPrice'),
    (120, 'Buy', traders[1], 'GTT', 'midPrice', -10,
     'midPrice'),
    (120, 'Sell', traders[1], 'GTT', 'bestOfferPrice',
     10, 'bestStaticOfferPrice')
],
                         indirect=True)
@pytest.mark.asyncio
async def test_AmendPrice_Pegged_Parked(
        grpc_stub_trd_data,
        Amend_Order, order_param, Market_Order_Submit,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, FindTradeInEventBus,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData, Cancel_Order):
    """
    Pegged orders are Parked.
    User fails to Amend the price of the orders.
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
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[2],
                                size=order_param[0],
                                price=0, status='Parked',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                price=2000
                )
    time.sleep(3)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price='0',
                              status='Parked',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              amendVer='1'
                              ) is not None
    Cancel_Order(market=pytest.MrktID_Enacted, trader=order_param[2],
                 orderId=ord_id)


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10,
     'bestStaticBidPrice'),
    (120, 'Buy', traders[1], 'GTT', 'midPrice',
     -10, 'midPrice'),
    (120, 'Sell', traders[1], 'GTT', 'bestOfferPrice',
     10, 'bestStaticOfferPrice')
],
                         indirect=True)
@pytest.mark.asyncio
async def test_AmendPriceSize_Reject_Pegged_Parked(
        grpc_stub_trd_data,
        Amend_Order, order_param,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, FindTradeInEventBus,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData, Cancel_Order):
    """
    Pegged orders are Parked.
    User Amends the size and the price of the order.
    The order is not amended.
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
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[2],
                                size=order_param[0],
                                price=0, status='Parked',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    expiresAt = AddSubVegaTime(120)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                sizeDelta=15,
                price=10000,
                timeInForce=order_param[3],
                expireInSecs=expiresAt
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              side=order_param[1],
                              price='0',
                              size=int(order_param[0]),
                              status='Parked',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              ) is not None
    Cancel_Order(market=pytest.MrktID_Enacted, trader=order_param[2],
                 orderId=ord_id)


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10,
     'bestStaticBidPrice', 'GTC'),
    (100, 'Sell', traders[2], 'GTT', 'bestOfferPrice', 10,
     'bestStaticOfferPrice', 'GTC'),
    (100, 'Buy', traders[3], 'GTT', 'midPrice', -15,
     'staticMidPrice', 'GTC'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_TForce_Parked(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData, Cancel_Order):
    """
    Pegged orders is Parked.
    User Amends the timeInForce from GTT->GTC.
    """
    if order_param[3] == 'GTT':
        expireAt = 15
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    if ref != 0:
        assert False, " {} must be 0".format(order_param[6])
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
                                price=0, status='Parked',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                timeInForce=order_param[7]
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price=0, status='Parked',
                              ordRef=oref,
                              tforce=order_param[7],
                              ordtype='Limit',
                              amendVer='2'
                              ) is not None
    time.sleep(6)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0],
                 side=order_param[1],
                 price=0,
                 status='Parked',
                 tif=order_param[7],
                 kind='Limit',
                 )
    Cancel_Order(market=pytest.MrktID_Enacted, trader=order_param[2],
                 orderId=ord_id)


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[3], 'GTT', 'bestBidPrice', -300,
     'bestStaticBidPrice', 'midPrice', -400, 'staticMidPrice'),
    (90, 'Buy', traders[3], 'GTT', 'midPrice', -250,
     'staticMidPrice', 'bestBidPrice', -500, 'bestStaticBidPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_RefOffset_Parked(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData, Cancel_Order):
    """
    Pegged order is Parked.
    User Amends the reference and offset with the valid values.
    Order is amended with the new reference/offset.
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
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[2],
                                size=order_param[0],
                                price=0, status='Parked',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                pegRef=order_param[7],
                pegOff=order_param[8]
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price=0,
                              status='Parked',
                              ordRef=oref,
                              tforce=order_param[3],
                              pegOrdRef=order_param[7],
                              pegOrdOff=order_param[8],
                              ordtype='Limit',
                              amendVer='2') is not None
    Cancel_Order(market=pytest.MrktID_Enacted, trader=order_param[2],
                 orderId=ord_id)


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[3], 'GTT', 'bestBidPrice', -300,
     'bestStaticBidPrice', 'bestOfferPrice', 400),
    (90, 'Buy', traders[3], 'GTT', 'midPrice', -250,
     'staticMidPrice', 'bestOfferPrice', -500),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_InvalidRefOffset_Parked(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData, Cancel_Order):
    """
    Pegged order is Parked.
    User Amends the reference and offset with the invalid values.
    Order is not amended with the invalid reference/offset.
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
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=order_param[2],
                                size=order_param[0],
                                price=0, status='Parked',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                pegRef=order_param[7],
                pegOff=order_param[8]
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price='0',
                              status='Parked',
                              ordRef=oref,
                              tforce=order_param[3],
                              pegOrdRef=order_param[4],
                              pegOrdOff=order_param[5],
                              ordtype='Limit',
                              ) is not None
    Cancel_Order(market=pytest.MrktID_Enacted, trader=order_param[2],
                 orderId=ord_id)


@pytest.mark.parametrize("order_param", [
    (105, 'Sell', traders[1], 'GTC', 'bestOfferPrice', 100,
     'bestStaticOfferPrice'),
],
                         indirect=True)
def test_AmendExpPeristParkPeggedOrder(
        CheckOrderOnStream, Cancel_Order,
        Limit_Order_Submit,
        Amend_Order,
        Get_Order_ById, order_param,
        Pegged_Order_Submit, Verify_Order):
    """
    Trader submits a Limit order.
    Trader submits a Pegged order that references Limit.
    Trader updates size of the persistent order so that it's 0.
    Limit Order is Cancelled and Pegged order is Parked.
    """
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=1,
                       price=1,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=4550,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=4550, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               )
    ordId_1 = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                 trader=order_param[2],
                                 size=order_param[0],
                                 side=order_param[1],
                                 price=4550 + order_param[5],
                                 status='Active',
                                 ordRef=oref,
                                 tforce=order_param[3],
                                 ordtype='Limit',
                                 pegOrdRef=order_param[4],
                                 pegOrdOff=order_param[5])
    time.sleep(5)
    # expireAt = AddSubVegaTime(-3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                sizeDelta=-10)
    # timeInForce='GTT',
    # expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              side='Sell',
                              price=4550,
                              status='Cancelled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='1') is not None
    time.sleep(3)
    order = Get_Order_ById(ordId_1)
    Verify_Order(order, id=ordId_1,
                 marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0],
                 price='0',
                 remaining=order_param[0],
                 tif=order_param[3],
                 status='Parked',
                 side=order_param[1],
                 kind='Limit',
                 version='1')
    Cancel_Order(market=pytest.MrktID_Enacted, trader=order_param[2],
                 orderId=ordId_1)


@pytest.mark.parametrize("param_req", [('GTC', 10, 5000, 59),
                                       ('GTT', 10, 6000, 119)
                                       ],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Persistent_CheckFees(
        grpc_stub_trd_data,
        Amend_Order, param_req, GetFeeFactorForMarket,
        EBusGetAllEvents, CheckOrderOnStream,
        Limit_Order_Submit, FindTradeInEventBus,
        GetAccBalListFromEBus, GetMarkPrice,
        CheckMarketData, EndAuction):
    """
    GTC order is amended so that it trades.
    Correct Fees are generated on the trade.
    """
    EndAuction(pytest.MrktID_Enacted, traders)
    expireAt = None
    if param_req[0] == 'GTT':
        expireAt = 60
    evtBusTypeList = [conftest.busEventTypeDict.get('Trade')['Val'],
                      conftest.busEventTypeDict.get('Account')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=25)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=param_req[1],
                       price=param_req[2],
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    mprice = int(GetMarkPrice(marketId=pytest.MrktID_Enacted))
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=param_req[1],
                                   price=mprice,
                                   side='Buy',
                                   trader=traders[2],
                                   tforce=param_req[0],
                                   expireInSecs=expireAt)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[2],
                                size=param_req[1],
                                price=mprice, status='Active',
                                ordRef=ord_ref_1,
                                tforce=param_req[0],
                                ordtype='Limit')
    time.sleep(3)
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get('Order')['Val']],
        tmout=5)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[2],
                orderId=ord_id,
                price=param_req[2],
                timeInForce='Unspecified'
                )
    ordEvts = EBusGetAllEvents(ebus_ord)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[2],
                              size=param_req[1],
                              price=param_req[2],
                              status='Filled',
                              remaining=0,
                              ordRef=ord_ref_1,
                              tforce=param_req[0],
                              ordtype='Limit',
                              amendVer='2',
                              ebusOrdList=ordEvts) is not None
    tradeEvents = EBusGetAllEvents(ebus)
    # print(tradeEvents)
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = \
        GetFeeFactorForMarket(pytest.MrktID_Enacted)
    bmkrFee = math.ceil(float(pytest.Mfee * param_req[1] * param_req[2]))
    binfraFee = math.ceil(float(pytest.Ifee * param_req[1] * param_req[2]))
    bliqFee = math.ceil(float(pytest.Lfee * param_req[1] * param_req[2]))
    assert FindTradeInEventBus(
        tradeEvents, bOrdId=ord_id, buyer=traders[2],
        seller=traders[1],
        price=param_req[2], size=param_req[1],
        bmkrFee=bmkrFee, binfraFee=binfraFee, bliqFee=bliqFee)
    balList = GetAccBalListFromEBus(tradeEvents, asset=pytest.AssetID_Enacted,
                                    accType='Infra'
                                    )
    assert param_req[3] in balList
    CheckMarketData(marketId=pytest.MrktID_Enacted,
                    markPrice=param_req[2])


def test_AmendInsuffFees(CheckOrderOnStream, EndAuction,
                         Limit_Order_Submit, DepositAsset,
                         Amend_Order, wallet_create_auth,
                         Get_Order_ById, GetPartyAccountBal,
                         Verify_Order, WithdrawAsset):
    """
    User places an Active order.
    User Amends the order which if traded will
    fail due to Insufficient fees.
    """
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=10,
                              price=100, side='Sell',
                              trader=traders[0],
                              tforce='GTT',
                              expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              side='Sell',
                              size=10,
                              price=100,
                              status='Active',
                              ordRef=oref,
                              tforce='GTT',
                              ordtype='Limit') is not None
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=10,
                              price=100, side='Buy',
                              trader=traders[1],
                              tforce='GTT',
                              expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              side='Buy',
                              size=10,
                              price=100,
                              status='Filled',
                              ordRef=oref,
                              tforce='GTT',
                              ordtype='Limit') is not None
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=578)
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=20,
                                 price=100,
                                 side='Buy',
                                 trader=traders[1],
                                 expireInSecs=600,
                                 tforce='GTT')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              side='Buy',
                              size=20,
                              price=100,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GTT',
                              ordtype='Limit') is not None
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=120, side='Sell',
                                   trader=ruser,
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=ruser,
                                side='Sell',
                                size=10,
                                price=120,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=ruser,
                orderId=ord_id,
                sizeDelta=9,
                price=100)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=19,
                              price=100,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              reason='InsufficientFeeFunds',
                              amendVer='2'
                              ) is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=100, side='Sell',
                       trader=traders[0],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendPricePartiallyFilledGTCOrder(CheckOrderOnStream,
                                           Limit_Order_Submit,
                                           Market_Order_Submit,
                                           Get_Order_ById,
                                           Amend_Order,
                                           Verify_Order,
                                           GetMarkPrice,
                                           grpc_stub_trd_data):
    """
    Limit GTC order has been submitted.
    Order is PartiallyFilled by a Limit Order.
    User amends the price of the PartiallyFilled
    order. Order is successfully amended.
    """

    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=15,
                                 price=20,
                                 side='Buy',
                                 trader=traders[4],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[4],
                                size=15,
                                price=20,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       price=20,
                       side='Sell',
                       trader=traders[5],
                       tforce='GTC')
    # time.sleep(3)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[4],
                              size=15,
                              price=20,
                              status='Active',
                              remaining=5,
                              ordRef=ord_ref,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[4],
                orderId=ord_id,
                price=21
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[4],
                              size=15,
                              price=21,
                              status='Active',
                              remaining=5,
                              ordRef=ord_ref,
                              tforce='GTC',
                              ordtype='Limit')
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[4],
                 size='15',
                 price=21,
                 remaining='5',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=21,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[4],
                              size=15,
                              price=21,
                              status='Filled',
                              remaining=0,
                              ordRef=ord_ref,
                              tforce='GTC',
                              ordtype='Limit')


def test_AmendPartFillMarketGTCGTT(CheckOrderOnStream,
                                   Limit_Order_Submit,
                                   Get_Order_ById,
                                   Amend_Order, AddSubVegaTime,
                                   Verify_Order, GetMarketData,
                                   GetMarkPrice, Market_Order_Submit,
                                   grpc_stub_trd_data):
    """
    Limit GTC Buy order has been submitted.
    Order is PartiallyFilled by a Market Order.
    User amends the price of the PartiallyFilled
    order and tforce to GTT. Order is successfully amended.
    Sell order for the remaining size is placed
    which Fills with the Buy order.
    """

    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=100,
                                 price=500,
                                 side='Buy',
                                 trader=traders[4],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[4],
                                size=100,
                                price=500,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=50,
                        side='Sell',
                        trader=traders[5],
                        tforce='IOC')
    time.sleep(3)
    expiresAt = AddSubVegaTime(120)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[4],
                orderId=ord_id,
                price=550,
                timeInForce='GTT',
                expireInSecs=expiresAt
                )
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[4],
                 size='100',
                 price=550,
                 remaining='50',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=50,
                        side='Sell',
                        trader=traders[5],
                        tforce='IOC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[4],
                              size=100,
                              side='Buy',
                              price=550,
                              status='Filled',
                              ordRef=ord_ref,
                              tforce='GTT',
                              ordtype='Limit') is not None
    # time.sleep(3)
    # order = Get_Order_ById(ord_id)
    # print(order)
    # Verify_Order(order, id=ord_id,
    #              marketId=pytest.MrktID_Enacted,
    #              partyId=traders[4],
    #              size='100',
    #              price=550,
    #              remaining='0',
    #              tif='GTC',
    #              status='Filled',
    #              side='Buy',
    #              kind='Limit')


def test_AmendMarketOrderFail(CheckOrderOnStream,
                              Market_Order_Submit,
                              Amend_Order,
                              Get_Order_ById,
                              Verify_Order):
    """
    Trader has submitted Market Order.
    Trader attempts to Amend the order and it fails.
    Order remains the same.
    """
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=15,
                                  side='Buy',
                                  trader=traders[1],
                                  tforce='IOC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                ordRef=ord_ref, size=15,
                                status='Stopped',
                                tforce='IOC',
                                ordtype='Market'
                                )
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[6],
                orderId=ord_id,
                sizeDelta=10,
                price=5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='15',
                 price='0',
                 remaining='15',
                 tif='IOC',
                 status='Stopped',
                 side='Buy',
                 kind='Market')


@pytest.mark.parametrize("param_req", [60,
                                       90])
def test_AmendSubExpireTimeGTTOrder(CheckOrderOnStream,
                                    Limit_Order_Submit,
                                    Amend_Order,
                                    Get_Order_ById,
                                    AddSubVegaTime,
                                    Verify_Order,
                                    param_req):
    """
    Submit Limit GTT order.
    Amend expiresAt field.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=3000,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=3000, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    newExpireTime = AddSubVegaTime(param_req)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='GTT',
                expireInSecs=newExpireTime)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=3000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              expiresAt=newExpireTime,
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='3000',
                 remaining='10',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       price=3000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendPastExpireNoTIFGTTOrder(CheckOrderOnStream,
                                      Limit_Order_Submit,
                                      Amend_Order, AddSubVegaTime,
                                      Get_Order_ById,
                                      Verify_Order
                                      ):
    """
    Amends a GTT order setting the expiresAt to current
    time - 5 seconds:
    Result: Order Status will be set to Expired
    """

    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=15,
                                   price=3500,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=600)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=15,
                                price=3500, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(8)
    expireAt = AddSubVegaTime(-5)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=15,
                              price=3500,
                              status='Expired',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2',
                              ) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='15',
                 price='3500',
                 remaining='15',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit')


def test_AmendPriceGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                            Amend_Order,
                            Get_Order_ById,
                            Verify_Order):
    """
    Trader submits Buy GTC order.
    The order's price is being amended.
    Result: Order has a new Price
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=21,
                                price=22, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=2000
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=21,
                              price=2000, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='21',
                 price='2000',
                 remaining='21',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=21,
                       price=2000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendSizeIncreaseGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                   Amend_Order,
                                   Get_Order_ById,
                                   Verify_Order):
    """
    Trader submits Buy GTC order.
    Trader amends order by increasing its size.
    Result: Order has a new bigger Size
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=21,
                                   price=2200,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=21,
                                price=2200, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                sizeDelta=5)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=26,
                              price=2200, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='26',
                 price='2200',
                 remaining='26',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=26,
                       price=2200,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendSizeReduceGTCOrder(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 Amend_Order,
                                 Get_Order_ById,
                                 Verify_Order):
    """
    Trader submits Buy GTC order.
    Trader amends order by decreasing its size.
    Result: Order has a new smaller Size
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=3400,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=10,
                                price=3400, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                timeInForce='GTC',
                sizeDelta=-5)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=5,
                              price=3400, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='5',
                 price='3400',
                 remaining='5',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=3400,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendInvSizeGTCOrder(CheckOrderOnStream,
                              Limit_Order_Submit,
                              Amend_Order,
                              Get_Order_ById,
                              Verify_Order):
    """
    Trader submits Buy GTC order.
    Trader amends order by decreasing its size
    below the original size.
    Result: Order is Cancelled
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=3100,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=10,
                                price=3100, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                timeInForce='GTC',
                sizeDelta=-15)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=10,
                              price=3100, status='Cancelled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='1') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='10',
                 price='3100',
                 remaining='10',
                 tif='GTC',
                 status='Cancelled',
                 side='Sell',
                 kind='Limit')


def test_AmendSizeToZeroOrder(CheckOrderOnStream,
                              Limit_Order_Submit,
                              Amend_Order,
                              Get_Order_ById,
                              Verify_Order):
    """
    Trader submits Buy GTC order.
    Trader amends order by decreasing its size to 0.
    Result: Order is Cancelled
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=3600,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=10,
                                price=3600, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=3750,
                timeInForce='GTC',
                sizeDelta=-10)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=10,
                              price=3600, status='Cancelled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='1') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='10',
                 price='3600',
                 remaining='10',
                 tif='GTC',
                 status='Cancelled',
                 side='Sell',
                 kind='Limit')


def test_AmendNonOwnerLimit(
        CheckOrderOnStream,
        Limit_Order_Submit,
        Amend_Order,
        Get_Order_ById,
        Verify_Order):
    """
    Trader submits Sell GTC order.
    Different Trader tries to amends order price.
    Result: Order is not amended
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=3350,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=10,
                                price=3350, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=3150)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='10',
                 price='3350',
                 remaining='10',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       price=3350,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendGTCToGTTOrder(CheckOrderOnStream,
                            Limit_Order_Submit,
                            AddSubVegaTime, Amend_Order,
                            Get_Order_ById,
                            Verify_Order):
    """
    Trader submits Sell GTC order.
    Trader amends order to GTT.
    Result: Order becomes GTT order
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=3800,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=10,
                                price=3800, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    expireAt = AddSubVegaTime(60)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                timeInForce='GTT',
                expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=10,
                              price=3800,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='10',
                 price='3800',
                 remaining='10',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       price=3800,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendPriceDifferentPubKey(CheckOrderOnStream,
                                   Limit_Order_Submit,
                                   Amend_Order,
                                   GenNewWalletKey,
                                   Get_Order_ById,
                                   DepositAsset,
                                   Verify_Order):
    """
    Trader submits Limit GTC order.
    Trader generates new key and add funds.
    Attempt to amend GTC order fails.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=17,
                                   price=2200,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=17,
                                price=2200, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    pubkey = conftest.walletsPubKeys[traders[0]]
    newpubKey = GenNewWalletKey(traders[0])
    DepositAsset(partyId=traders[0],
                 pubKey=newpubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=3000)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=pubkey,
                 size='17',
                 price='2200',
                 remaining='17',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=17,
                       price=2200,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendPriceTaintedKey(CheckOrderOnStream,
                              Limit_Order_Submit,
                              grpc_stub_trd,
                              Get_Order_ById):
    """
    After submitting an order,
    the trader's public key is tainted.
    Trader attempts to amend the order
    and fails.
    """
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login(traders[0], conftest.good_pass)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                size=21,
                                price=22,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    assert isinstance(ord_id, str)
    wcli.taintkey(conftest.walletsPubKeys[traders[0]],
                  conftest.good_pass)
    request = trd.PrepareAmendOrderRequest(
        amendment=vega.OrderAmendment(
            party_id=conftest.walletsPubKeys[traders[0]],
            market_id=pytest.MrktID_Enacted,
            order_id=ord_id))
    request.amendment.price.value = 15
    response = grpc_stub_trd.PrepareAmendOrder(request)
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.walletsPubKeys[traders[0]])
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted","details":null}'
    # response = Get_Order_ById(ord_id)
    # print(response)


def test_AmendGTCMarginCheckFail(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 Amend_Order,
                                 Get_Order_ById,
                                 Verify_Order):
    """
    Limit GTC order is submitted.
    User amends order with new price and size that causes
    margin check to fail.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=5,
                                   price=1500,
                                   side='Buy',
                                   trader=traders[7],
                                   tforce='GTC',
                                   )
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[7],
                                size=5,
                                price=1500, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[7],
                orderId=ord_id,
                sizeDelta=32000000)
    # price=500000)
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[7],
                 size='5',
                 price='1500',
                 remaining='5',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=1500,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)


# Can fail due to bug: https://github.com/vegaprotocol/vega/issues/1811

def test_AmendPastExpireTIFGTTOrder(CheckOrderOnStream,
                                    Limit_Order_Submit,
                                    AddSubVegaTime, Amend_Order,
                                    Get_Order_ById,
                                    Verify_Order):
    """
    Amends a GTT order setting the expiresAt to current
    time - 60 seconds and setting the TiF to GTT during
    the amend request:
    Result: Order Status will be set to Expired
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=40000,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=600)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=40000, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(10)
    expireAt = AddSubVegaTime(-7)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='GTT',
                expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=40000,
                              status='Expired',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2'
                              )
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='40000',
                 remaining='10',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit',
                 version='2')


def test_AmendOrderGTT_ToGTC(CheckOrderOnStream,
                             Limit_Order_Submit,
                             Amend_Order,
                             Get_Order_ById,
                             Verify_Order):
    """
    Amends a GTT order setting it TiF to GTC:
    Result: Order Status will be set to GTC
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=4500,
                                 side='Sell',
                                 trader=traders[1],
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=4500,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(5)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=4500,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='4500',
                 remaining='10',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='2')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       price=4500,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendGTCToGTTExpireOrder(CheckOrderOnStream,
                                  Limit_Order_Submit,
                                  AddSubVegaTime, Amend_Order,
                                  Get_Order_ById,
                                  Verify_Order):
    """
    Trader submits a GTC order.
    Trader updates order to a GTT and expiresAt in the past.
    Order is Expired.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=4550,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=4550, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    time.sleep(5)
    expireAt = AddSubVegaTime(-3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='GTT',
                expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=4550,
                              status='Expired',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='4550',
                 remaining='10',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit',
                 version='2')


def test_AmendSizeGTTOrder(CheckOrderOnStream,
                           Limit_Order_Submit,
                           Amend_Order,
                           Get_Order_ById,
                           Verify_Order):
    """
    Original GTT order has been submitted.
    sizeDelta has been modified.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=5000,
                                 side='Sell',
                                 trader=traders[1],
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=5000,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='Unspecified',
                sizeDelta=-9)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=1,
                              price=5000,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GTT',
                              remaining=1,
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='1',
                 price='5000',
                 remaining='1',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='2')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=1,
                       price=5000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendGTTOrderToZero(CheckOrderOnStream,
                             Limit_Order_Submit,
                             Amend_Order,
                             Get_Order_ById,
                             Verify_Order):
    """
    Amend GTT order size to 0.
    Order is Cancelled.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=5500,
                                 side='Sell',
                                 trader=traders[1],
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=5500,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='Unspecified',
                sizeDelta=-10)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=5500,
                              status='Cancelled',
                              ordRef=ord_ref,
                              tforce='GTT',
                              remaining=10,
                              ordtype='Limit',
                              amendVer='1') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='5500',
                 remaining='10',
                 tif='GTT',
                 status='Cancelled',
                 side='Sell',
                 kind='Limit',
                 version='1')


def test_AmendPriceThenSizeGTTOrder(CheckOrderOnStream,
                                    Limit_Order_Submit,
                                    Amend_Order,
                                    Get_Order_ById,
                                    Verify_Order):
    """
    Submit Limit GTT order.
    Amend order price as first amend.
    Amend order size as the second amend.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=6000,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=6000, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=6100,
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=6100,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2') is not None

    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                sizeDelta=10,
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=20,
                              price=6100,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='3') is not None
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='20',
                 price='6100',
                 remaining='20',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='3')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=6100,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendBothPriceSizeGTTOrder(CheckOrderOnStream,
                                    Limit_Order_Submit,
                                    Amend_Order,
                                    Get_Order_ById,
                                    Verify_Order):
    """
    Submit Limit GTT order.
    Amend order price and sizeDelta.
    Amend order size as the second amend.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=6200,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=6200, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=6200,
                sizeDelta=-5,
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=5,
                              price=6200,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='5',
                 price='6200',
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='2')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       price=6200,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendFilledGTTOrder(CheckOrderOnStream,
                             Limit_Order_Submit,
                             Amend_Order,
                             Get_Order_ById,
                             Verify_Order):
    """
    Submit Limit GTT order.
    Order gets Filled immediately.
    Amend order price.
    Amend order fails.
    """
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=1,
                       price=5050,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=1,
                                   price=5050,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[3],
                                size=1,
                                price=5050, status='Filled',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit',
                                amendVer='1')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[3],
                orderId=ord_id,
                sizeDelta=2,
                timeInForce='Unspecified'
                )
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[3],
                 size='1',
                 price='5050',
                 remaining='0',
                 tif='GTT',
                 status='Filled',
                 side='Buy',
                 kind='Limit',
                 version='1')


def test_AmendFilledGTC(CheckOrderOnStream,
                        Limit_Order_Submit,
                        Market_Order_Submit,
                        Amend_Order,
                        Get_Order_ById,
                        Verify_Order):
    """
    Limit GTC order is submitted.
    Order is immediately Filled.
    User attempts to amend order
    and it fails.
    """
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=6250,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=5,
                                   price=6250,
                                   side='Buy',
                                   trader=traders[2],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[2],
                                size=5,
                                price=6250, status='Filled',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit',
                                amendVer='1')
    # Market_Order_Submit(market=pytest.MrktID_Enacted,
    #                     size=5,
    #                     side='Sell',
    #                     trader=traders[1],
    #                     tforce='IOC')

    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[2],
                orderId=ord_id,
                sizeDelta=2)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[2],
                 size='5',
                 price='6250',
                 remaining='0',
                 tif='GTC',
                 status='Filled',
                 side='Buy',
                 kind='Limit')


def test_AmendCancelledGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                Amend_Order,
                                Get_Order_ById,
                                Verify_Order,
                                Cancel_Order):
    """
    Trader submits Buy GTC order.
    Trader Cancels the order.
    Trader tries to amend the size delta of the order.
    Result: Order is not amended and stays as is.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=21,
                                   price=2250,
                                   side='Buy',
                                   trader=traders[2],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[2],
                                size=21,
                                price=2250, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Cancel_Order(
        market=pytest.MrktID_Enacted, trader=traders[2], orderId=ord_id)
    time.sleep(4)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[2],
                orderId=ord_id,
                price=2220,
                sizeDelta=5)
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[2],
                 size='21',
                 price='2250',
                 remaining='21',
                 tif='GTC',
                 status='Cancelled',
                 side='Buy',
                 kind='Limit')


def test_AmendCancelledGTTOrder(CheckOrderOnStream,
                                Limit_Order_Submit,
                                Amend_Order,
                                Get_Order_ById,
                                Verify_Order,
                                Cancel_Order,
                                GetMarkPrice):
    """
    User submits GTT order.
    User Cancels the order.
    User attempts to Amend the order and fails.
    """
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
    print(mprice)
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=200,
                                 price=20,
                                 side='Buy',
                                 trader=traders[1],
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=200,
                                price=20,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[1], orderId=ord_id)
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='Unspecified',
                sizeDelta=-9)
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='200',
                 price='20',
                 remaining='200',
                 tif='GTT',
                 status='Cancelled',
                 side='Buy',
                 kind='Limit',
                 version='1')


def test_AmendGTT_GTC_PriceSize(CheckOrderOnStream,
                                Limit_Order_Submit,
                                Amend_Order,
                                Get_Order_ById,
                                AddSubVegaTime,
                                Verify_Order):
    """
    Submit Limit GTT order.
    Amend all available fields
    at once (sizeDelta,price,TiF).
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=1000,
                                   side='Buy',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=1000, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=1100,
                sizeDelta=5,
                timeInForce='GTC'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=15,
                              price=1100,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='15',
                 price='1100',
                 remaining='15',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit',
                 version='2')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=15,
                       price=1100,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTT',
                       expireInSecs=120)


@pytest.mark.asyncio
async def test_AmendGTTMarginCheckFail(grpc_stub_trd_data,
                                       CheckOrderOnStream,
                                       Limit_Order_Submit,
                                       Amend_Order,
                                       Get_Order_ById,
                                       Verify_Order,
                                       CheckSubMarginLevels,
                                       GetMarkPrice):
    """
    Limit GTT order is submitted.
    User amends order with new price and size that causes
    margin check to fail.
    """
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
    print(mprice)
    # mlevs = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     marginlevs_sub,
    #                     pytest.MrktID_Enacted,
    #                     conftest.walletsPubKeys[traders[7]],
    #                     grpc_stub_trd_data)
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=2,
                              price=10,
                              side='Buy',
                              trader=traders[7],
                              tforce='GTT',
                              expireInSecs=120)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[7],
                                size=2,
                                price=10, status='Active',
                                ordRef=oref,
                                tforce='GTT',
                                ordtype='Limit')
    # CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted, maintMargin=7,
    #                      initMargin=8, searchLev=7, collRelLev=9)

    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[7],
                orderId=ord_id,
                sizeDelta=1500000,
                price=5000)
    # CheckSubMarginLevels(mlevs, asset='VUSD', maintMargin=48951,
    #                     initMargin=58741, searchLev=53846, collRelLev=68531)
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[7],
                 size='2',
                 price='10',
                 remaining='2',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=2,
                       price=10,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTT',
                       expireInSecs=120)


def test_AmendGTC_GTTAllFields(CheckOrderOnStream,
                               Limit_Order_Submit,
                               AddSubVegaTime, Amend_Order,
                               Get_Order_ById,
                               Verify_Order,
                               ):
    """
    Trader submits a GTC order.
    Trader updates order to a GTT with price,sizeDelta,
    expiresAt in the past.
    Order is Amended.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=2500,
                                   side='Buy',
                                   trader=traders[1],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=2500, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    time.sleep(5)
    expireAt = AddSubVegaTime(120)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=1500,
                timeInForce='GTT',
                sizeDelta=-5,
                expireInSecs=expireAt)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=5,
                              price=1500,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2') is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='5',
                 price='1500',
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=1500,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTT',
                       expireInSecs=120)


orders_batch_1 = [[2, 20000, 'Sell', traders[3], 'GTC'],
                  [6, 2, 'Buy', traders[1], 'GTC'],
                  [2, 20000, 'Sell', traders[2], 'GTC'],
                  [8, 4, 'Buy', traders[3], 'GTC'],
                  [6, 20000, 'Sell', traders[5], 'GTC'],
                  [4, 2, 'Buy', traders[1], 'GTC'],
                  [3, 20000, 'Sell', traders[5], 'GTC'],
                  [1, 3, 'Buy', traders[2], 'GTC']
                  ]


def test_AmendMultiGTCtoGTT(Limit_Order_Submit,
                            AddSubVegaTime, Amend_Order,
                            CheckOrderOnStream, Market_Order_Submit
                            ):
    """
    Amends multiple GTC orders to GTT
    """
    order_batch = orders_batch_1
    expireAt = AddSubVegaTime(150)
    for i in range(len(order_batch)):
        ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                       size=order_batch[i][0],
                                       price=order_batch[i][1],
                                       side=order_batch[i][2],
                                       trader=order_batch[i][3],
                                       tforce=order_batch[i][4])
        ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                    trader=order_batch[i][3],
                                    size=order_batch[i][0],
                                    price=order_batch[i][1],
                                    status='Active',
                                    ordRef=ord_ref_1,
                                    tforce=order_batch[i][4],
                                    ordtype='Limit')
        Amend_Order(market=pytest.MrktID_Enacted,
                    trader=order_batch[i][3],
                    orderId=ord_id,
                    sizeDelta=2,
                    timeInForce='GTT',
                    expireInSecs=expireAt
                    )
        assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                  trader=order_batch[i][3],
                                  size=order_batch[i][0] + 2,
                                  price=order_batch[i][1],
                                  remaining=order_batch[i][0] + 2,
                                  status='Active',
                                  ordRef=ord_ref_1,
                                  tforce='GTT',
                                  ordtype='Limit') is not None
        # time.sleep(5)
        # order = Get_Order_ById(ord_id)
        # Verify_Order(order, id=ord_id,
        #              marketId=pytest.MrktID_Enacted,
        #              partyId=order_batch[i][3],
        #              size=str(order_batch[i][0] + 2),
        #              price=str(order_batch[i][1]),
        #              remaining=str(order_batch[i][0] + 2),
        #              tif='GTT',
        #              status='Active',
        #              side=order_batch[i][2],
        #              kind='Limit')
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=19,
                        side='Sell',
                        trader=traders[4],
                        tforce='IOC',
                        )
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=13,
                        side='Sell',
                        trader=traders[4],
                        tforce='IOC',
                        )


def test_NoAmendGTT_to_GFA(CheckOrderOnStream,
                           Limit_Order_Submit,
                           Exception_Amend_Order,
                           Get_Order_ById,
                           Verify_Order):
    """
    Original GTT order has been submitted.
    Order cannot be modified with invalid TiF - GFA
    as market trading period is not in Auction.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=5000,
                                 side='Sell',
                                 trader=traders[4],
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[4],
                                size=10,
                                price=5000,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(2)
    Exception_Amend_Order(market=pytest.MrktID_Enacted,
                          trader=traders[4],
                          orderId=ord_id,
                          sizeDelta=-5,
                          timeInForce='GFA',
                          errMsg="cannot amend to time in force GFA",
                          )
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[4],
                 size='10',
                 price='5000',
                 remaining='10',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='1',
                 )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=5000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC',
                       )


def test_NoAmendGTT_to_GFN(CheckOrderOnStream,
                           Limit_Order_Submit,
                           AddSubVegaTime, Exception_Amend_Order,
                           Get_Order_ById,
                           Verify_Order):
    """
    Original GTT order cannot be amended to GFN.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=5055,
                                 side='Sell',
                                 trader=traders[2],
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[2],
                                size=10,
                                price=5055,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(2)
    expireAt = AddSubVegaTime(60)
    Exception_Amend_Order(market=pytest.MrktID_Enacted,
                          trader=traders[2],
                          orderId=ord_id,
                          sizeDelta=-5,
                          timeInForce='GFN',
                          errMsg="cannot amend to time in force GFN",
                          expireInSecs=expireAt
                          )
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[2],
                 size='10',
                 price='5055',
                 remaining='10',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='1',
                 )
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=10,
                       price=5055,
                       side='Buy',
                       trader=traders[3],
                       tforce='GTC')


def test_NoAmendGTC_to_GFN(CheckOrderOnStream,
                           Limit_Order_Submit,
                           Exception_Amend_Order,
                           Get_Order_ById,
                           Verify_Order):
    """
    Trader submits a GTC order.
    The order cannot be amended
    to the GFN order.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=6,
                                   price=1010,
                                   side='Buy',
                                   trader=traders[2],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[2],
                                size=6,
                                price=1010, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    Exception_Amend_Order(market=pytest.MrktID_Enacted,
                          trader=traders[2],
                          orderId=ord_id,
                          price=100,
                          errMsg="cannot amend to time in force GFN",
                          timeInForce='GFN'
                          )
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[2],
                 size='6',
                 price='1010',
                 remaining='6',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=6,
                       price=1010,
                       side='Sell',
                       trader=traders[4],
                       tforce='GTC')


def test_NoAmendGFN_to_GTT(CheckOrderOnStream,
                           Limit_Order_Submit,
                           AddSubVegaTime, Amend_Order,
                           Get_Order_ById,
                           Verify_Order):
    """
    Original GFN order cannot be amended to GTT.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=5,
                                 side='Buy',
                                 trader=traders[1],
                                 tforce='GFN')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=5,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GFN',
                                ordtype='Limit')
    time.sleep(2)
    expireAt = AddSubVegaTime(60)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                sizeDelta=-5,
                timeInForce='GTT',
                expireInSecs=expireAt
                )
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='10',
                 price='5',
                 remaining='10',
                 tif='GFN',
                 status='Active',
                 side='Buy',
                 kind='Limit',
                 version='1',
                 )


def test_NoAmendGFN_to_GTC(CheckOrderOnStream,
                           Limit_Order_Submit,
                           Amend_Order,
                           Get_Order_ById,
                           Verify_Order):
    """
    Trader submits a GFN order.
    The order cannot be amended
    to the GTC order.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=6,
                                   price=10,
                                   side='Buy',
                                   trader=traders[2],
                                   tforce='GFN')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[2],
                                size=6,
                                price=10, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GFN',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[2],
                orderId=ord_id,
                price=100,
                timeInForce='GTC'
                )
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[2],
                 size='6',
                 price='10',
                 remaining='6',
                 tif='GFN',
                 status='Active',
                 side='Buy',
                 kind='Limit')


def test_AmendLimitManyTimes(CheckOrderOnStream,
                             Limit_Order_Submit,
                             Amend_Order, Get_Order_ById,
                             GetMarkPrice, Verify_Order,
                             OrderVersions_ById):
    """
    Submit Limit GTT order.
    Amend order price and sizeDelta.
    Amend order size as the second amend.
    """
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
    print(mprice)
    newPrice = int(mprice) + int('1'.ljust(len(mprice), '0'))
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=newPrice,
                                   side='Sell',
                                   trader=traders[1],
                                   tforce='GTT',
                                   expireInSecs=30)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1],
                                size=10,
                                price=newPrice, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=newPrice,
                sizeDelta=-5,
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=5,
                              price=newPrice,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='2') is not None

    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=newPrice,
                sizeDelta=5,
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=newPrice,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='3') is not None
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                price=newPrice,
                sizeDelta=5,
                timeInForce='Unspecified'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=15,
                              price=newPrice,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              amendVer='4') is not None
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                timeInForce='GTC'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=15,
                              price=newPrice,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='5') is not None
    assert len(OrderVersions_ById(ord_id)['orders']) == 5
    time.sleep(8)
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size='15',
                 price=str(newPrice),
                 remaining='15',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=15,
                       price=newPrice,
                       side='Buy',
                       trader=traders[3],
                       tforce='GTC',
                       )


def test_CheckAmendsUpdatedAt(GetOrdersByMarket):
    """
    Checks that all of the amended trades have
    field updatedAt value set.
    """
    jsons = GetOrdersByMarket(pytest.MrktID_Enacted)
    if not jsons['orders']:
        assert False, "No orders for market: {}".format(pytest.MrktID_Enacted)
    for i in range(0, len(jsons['orders'])):
        if jsons['orders'][i]['version'] != '1':
            assert jsons['orders'][i]['updatedAt'] != '', \
                'updatedAt not set for order: %s' % jsons['orders'][i]['id']


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10,
     'bestStaticBidPrice'),
    (110, 'Sell', traders[2], 'GTT', 'bestOfferPrice',
     10, 'bestStaticOfferPrice'),
    (120, 'Buy', traders[3], 'GTT', 'midPrice',
     -15, 'staticMidPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_AmendGTTSize_Pegged_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, FindTradeInEventBus,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged GTT orders are Active.
    User Amends the size of the orders.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted,
                            marketData=order_param[6]))
    if ref < 20:
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=20,
                           price=1000 + order_param[5],
                           side=order_param[1],
                           trader=traders[1],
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
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    expiresAt = AddSubVegaTime(120)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                sizeDelta=-5,
                timeInForce=order_param[3],
                expireInSecs=expiresAt
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=int(order_param[0]) - 5,
                              price=expectedPrice,
                              status='Active',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              amendVer='2') is not None


# @pytest.mark.am
# def test_Fill_GFN_To_GFN(
#         grpc_stub_trd_data,
#         CheckTrade, CheckOrderOnStream,
#         Limit_Order_Submit,
#         GetMarkPrice
# ):
#     """
#     GFN order is submitted and it trades
#     with another GFN order.
#     Correct Fees are generated on the trade.
#     """
#     Limit_Order_Submit(market=pytest.MrktID_Enacted,
#                        size=1,
#                        price=6000,
#                        side='Buy',
#                        trader=traders[1],
#                        tforce='GFN')
#     Limit_Order_Submit(market=pytest.MrktID_Enacted,
#                        size=1,
#                        price=6000,
#                        side='Sell',
#                        trader=traders[2],
#                        tforce='GFN')
#     Limit_Order_Submit(market=pytest.MrktID_Enacted,
#                        size=4,
#                        price=6000,
#                        side='Buy',
#                        trader=traders[1],
#                        tforce='GFN')
#     Limit_Order_Submit(market=pytest.MrktID_Enacted,
#                        size=15,
#                        price=7000,
#                        side='Sell',
#                        trader=traders[2],
#                        tforce='GFN')
#     time.sleep(3)


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10,
     'bestStaticBidPrice', -5),
    (100, 'Sell', traders[2], 'GTT', 'bestOfferPrice',
     10, 'bestStaticOfferPrice', 5),
    (100, 'Buy', traders[3], 'GTT', 'midPrice', -15, 'staticMidPrice', -5),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_Offset_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders is Active.
    User Amends the reference price offset.
    Order is repriced using new offset.
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    if ref < 20:
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=20,
                           price=1000 + order_param[5],
                           side=order_param[1],
                           trader=traders[1],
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
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                pegOff=order_param[7]
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              price=ref + order_param[7],
                              status='Active',
                              ordRef=oref,
                              tforce=order_param[3],
                              pegOrdOff=order_param[7],
                              ordtype='Limit') is not None


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10,
     'bestStaticBidPrice', 'bestOfferPrice', 30, 'bestStaticOfferPrice'),
    (100, 'Sell', traders[2], 'GTT', 'bestOfferPrice',
     10, 'bestStaticOfferPrice', 'bestBidPrice', -30, 'bestStaticBidPrice'),
    (100, 'Buy', traders[3], 'GTT', 'midPrice',
     -15, 'staticMidPrice', 'bestOfferPrice', 20, 'bestStaticOfferPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_InvalidRefOffset_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders is Active.
    User Amends the reference and offset with the invalid values.
    Order is not amended with the new reference/offset.
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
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
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                pegRef=order_param[7],
                pegOff=order_param[8]
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price=expectedPrice,
                              status='Active',
                              ordRef=oref,
                              tforce=order_param[3],
                              pegOrdRef=order_param[4],
                              pegOrdOff=order_param[5],
                              ordtype='Limit',
                              amendVer='1') is not None


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10, 'bestStaticBidPrice'),
    (100, 'Buy', traders[3], 'GTT', 'midPrice', -15, 'staticMidPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_OffsetZero_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders is Active.
    User Amends the reference price offset so that
    order price is Zero.
    Order is Parked and price is 0.
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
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
    if order_param[6] == 'staticMidPrice':
        amendPrice = -ref
    elif order_param[6] == 'bestStaticBidPrice':
        amendPrice = ref * -1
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
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                pegOff=amendPrice
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price=0,
                              remaining=order_param[0],
                              status='Parked',
                              ordRef=oref,
                              tforce=order_param[3],
                              pegOrdOff=amendPrice,
                              ordtype='Limit',
                              amendVer='2') is not None


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', 'GTT', 'bestBidPrice', -100, 'bestStaticBidPrice'),
    (100, 'Sell', 'GTT', 'bestOfferPrice', 100, 'bestStaticOfferPrice', 5),
    (100, 'Buy', 'GTT', 'midPrice', -150, 'staticMidPrice', -5),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_AmendMarginCheckFail_Pegged_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders are Active.
    User Amends the size of the orders causing margin check fail.
    User Amends the size of the order so that margin is not
    breached.
    """
    if order_param[2] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[5]))
    print(ref)
    if ref < 20:
        if order_param[3] == 'midPrice' or order_param[3] == 'bestBidPrice':
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=1000 + order_param[4],
                               side=order_param[1],
                               trader=traders[1],
                               tforce='GTC',
                               )
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=20,
                           price=1000 - order_param[4],
                           side='Sell',
                           trader=traders[2],
                           tforce='GTC',
                           )
        time.sleep(2)
        ref = int(GetMarketData(pytest.MrktID_Enacted,
                                marketData=order_param[5]))
    expectedPrice = ref + order_param[4]
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=traders[7],
                               tforce=order_param[2],
                               pegRef=order_param[3],
                               pegOffset=order_param[4],
                               expireInSecs=expireAt)
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[7],
                                side=order_param[1],
                                size=order_param[0],
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[2],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[7],
                orderId=ord_id,
                sizeDelta=1000000000,
                timeInForce='GTC'
                )
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=traders[7],
                 size=order_param[0],
                 side=order_param[1],
                 price=expectedPrice,
                 status='Active',
                 tif=order_param[2],
                 kind='Limit',
                 )
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[7],
                orderId=ord_id,
                sizeDelta=20,
                timeInForce='GTC'
                )
    time.sleep(5)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=traders[7],
                 size=order_param[0] + 20,
                 side=order_param[1],
                 price=expectedPrice,
                 status='Active',
                 tif='GTC',
                 kind='Limit',
                 version='2'
                 )


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10,
     'bestStaticBidPrice', 'GTC'),
    (100, 'Sell', traders[2], 'GTT', 'bestOfferPrice', 10,
     'bestStaticOfferPrice', 'GTC'),
    (100, 'Buy', traders[3], 'GTT', 'midPrice', -15,
     'staticMidPrice', 'GTC'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_TForce_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders is Active.
    User Amends the timeInForce from GTT->GTC.
    """
    if order_param[3] == 'GTT':
        expireAt = 25
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    if ref < 20:
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=20,
                           price=1000 + order_param[5],
                           side=order_param[1],
                           trader=traders[1],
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
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price=expectedPrice, status='Active',
                              ordRef=oref,
                              tforce=order_param[7],
                              ordtype='Limit',
                              amendVer='2'
                              ) is not None
    time.sleep(6)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0],
                 side=order_param[1],
                 price=expectedPrice,
                 status='Active',
                 tif=order_param[7],
                 kind='Limit',
                 )


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[3], 'GTT', 'bestBidPrice', -300,
     'bestStaticBidPrice', 'midPrice', -400, 'staticMidPrice'),
    (90, 'Buy', traders[3], 'GTT', 'midPrice', -250,
     'staticMidPrice', 'bestBidPrice', -500, 'bestStaticBidPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_RefOffset_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders is Active.
    User Amends the reference and offset with the valid values.
    Order is amended with the new reference/offset.
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[7] == 'midPrice' or order_param[7] == 'bestBidPrice':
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
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                pegRef=order_param[7],
                pegOff=order_param[8]
                )
    ref = int(GetMarketData(pytest.MrktID_Enacted,
                            marketData=order_param[9]))
    expectedPrice = ref + int(order_param[8])
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price=expectedPrice,
                              status='Active',
                              ordRef=oref,
                              tforce=order_param[3],
                              pegOrdRef=order_param[7],
                              pegOrdOff=order_param[8],
                              ordtype='Limit',
                              amendVer='2') is not None


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10,
     'bestStaticBidPrice', 30),
    (100, 'Sell', traders[2], 'GTT', 'bestOfferPrice',
     10, 'bestStaticOfferPrice', -30,),
    (100, 'Buy', traders[3], 'GTT', 'midPrice',
     -15, 'staticMidPrice', 20),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_InvalidOffset_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders is Active.
    User Amends the offset with the invalid values.
    Order is not amended with the invalid offset.
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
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
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                pegOff=order_param[7]
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price=expectedPrice,
                              status='Active',
                              ordRef=oref,
                              tforce=order_param[3],
                              pegOrdRef=order_param[4],
                              pegOrdOff=order_param[5],
                              ordtype='Limit',
                              amendVer='1') is not None


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10, 'bestStaticBidPrice'),
    (100, 'Buy', traders[3], 'GTT', 'midPrice', -15, 'staticMidPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_SizeRefUnspecified_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Amend Pegged order to new size and reference to Unspecified.
    Order is successfully amended.
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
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
    if order_param[6] == 'staticMidPrice' or \
            order_param[6] == 'bestStaticBidPrice':
        amendPrice = -ref + 500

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
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                sizeDelta=5,
                pegRef='Unspecified',
                pegOff=amendPrice
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0] + 5,
                              side=order_param[1],
                              price=ref + amendPrice,
                              remaining=order_param[0] + 5,
                              status='Active',
                              ordRef=oref,
                              tforce=order_param[3],
                              pegOrdRef=order_param[4],
                              pegOrdOff=amendPrice,
                              ordtype='Limit',
                              amendVer='2') is not None


@pytest.mark.parametrize("order_param", [
    (105, 'Buy', traders[1], 'GTT', 'bestBidPrice', -10,
     'bestStaticBidPrice', 'midPrice', -100, 'staticMidPrice', 30),
    (110, 'Sell', traders[2], 'GTT', 'bestOfferPrice',
     10, 'bestStaticOfferPrice', 'bestOfferPrice', 30,
     'bestStaticOfferPrice', 45)
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_Pegged_Expiry_Active(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData):
    """
    Pegged orders is Active.
    User Amends reference/offset and the expiresAt with the new values.
    Order is successfully amended.
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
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
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    ref = int(GetMarketData(pytest.MrktID_Enacted,
                            marketData=order_param[9]))
    expectedPrice = ref + order_param[8]
    newExpireTime = AddSubVegaTime(order_param[10])
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                pegRef=order_param[7],
                pegOff=order_param[8],
                expireInSecs=newExpireTime
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              price=expectedPrice,
                              status='Active',
                              ordRef=oref,
                              expiresAt=newExpireTime,
                              tforce=order_param[3],
                              pegOrdRef=order_param[7],
                              pegOrdOff=order_param[8],
                              ordtype='Limit',
                              amendVer='2') is not None


def test_Amend_RetryMarginCheckFail(CheckOrderOnStream, Get_Order_ById,
                                    Amend_Order, Verify_Order,
                                    Limit_Order_Submit):
    """
    User submits a GTC order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    User tries to amend the order with the valid margin.
    and fails.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=500000000000,
                                   price=220000, side='Buy',
                                   trader=traders[1],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[1],
                               size=500000000000,
                               price=220000,
                               status='Rejected',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit',
                               reason='MarginCheckFailed'
                               )
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ordId,
                sizeDelta=-499999999999
                )
    time.sleep(3)
    order = Get_Order_ById(ordId)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=traders[1],
                 size=500000000000,
                 side='Buy',
                 price=220000,
                 status='Rejected',
                 tif='GTC',
                 kind='Limit',
                 )


@pytest.mark.parametrize(
    'order_param',
    (
            [[55, 'Buy', traders[3], 'GTC', 'midPrice', -1, 'staticMidPrice',
              45, 999, 'Sell', traders[5], 'GTC', 'Buy', 1000, traders[5]]]
    ),
    indirect=True
)
@pytest.mark.asyncio
async def test_AmendPartiallyFilledPeggedOrder(
        rp_logger, grpc_stub_trd_data, CheckOrderOnStream,
        Limit_Order_Submit, Pegged_Order_Submit,
        AssertMarkPrice, EBusGetAllEvents, GetMarketData,
        order_param, Amend_Order, Verify_Order, Get_Order_ById):
    """
    Pegged Orders are (Active) PartiallyFilled with Persistent orders.
    User amends the size of the Pegged order.
    """

    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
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
    print(expectedPrice)
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=order_param[2],
                               size=order_param[0],
                               price=expectedPrice,
                               status='Active',
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               pegOrdRef=order_param[4],
                               pegOrdOff=order_param[5])

    rp_logger.info("Step1. Submit Limit order that PartiallyFills with Pegged")
    expireAt = None
    if order_param[4] == 'GTT':
        expireAt = 60

    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=order_param[7],
                              price=order_param[8],
                              side=order_param[9],
                              trader=order_param[10],
                              tforce=order_param[11],
                              expireInSecs=expireAt)
    time.sleep(2)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[10],
                              size=order_param[7],
                              side=order_param[9],
                              price=order_param[8],
                              status='Filled',
                              ordRef=oref,
                              tforce=order_param[11],
                              ordtype='Limit',
                              ) is not None

    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[7],
                       price=order_param[13],
                       side=order_param[12],
                       trader=order_param[14],
                       tforce=order_param[11],
                       expireInSecs=expireAt)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ordId,
                sizeDelta=5
                )
    time.sleep(4)
    order = Get_Order_ById(ordId)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0] + 5,
                 side='Buy',
                 remaining='15',
                 price=expectedPrice,
                 status='Active',
                 tif='GTC',
                 kind='Limit',
                 version='2'
                 )


@pytest.mark.parametrize(
    'order_param',
    (
            [[55, 'Buy', traders[3], 'GTC', 'midPrice', -1, 'staticMidPrice',
              45, 999, 'Sell', traders[5], 'GTC', 'Buy', 1000, traders[5],
              'bestBidPrice', -2, 'bestStaticBidPrice']]
    ),
    indirect=True
)
@pytest.mark.asyncio
async def test_AmendPartFilledRefOffsetPeggedOrder(
        rp_logger, grpc_stub_trd_data, CheckOrderOnStream,
        Limit_Order_Submit, Pegged_Order_Submit,
        AssertMarkPrice, EBusGetAllEvents, GetMarketData,
        order_param, Amend_Order, Verify_Order, Get_Order_ById):
    """
    Pegged Orders are (Active) PartiallyFilled with Persistent orders.
    User amends size reference and offset of the Pegged order.
    Order is successfully amended.
    """

    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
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
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=order_param[2],
                               size=order_param[0],
                               price=expectedPrice,
                               status='Active',
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               pegOrdRef=order_param[4],
                               pegOrdOff=order_param[5])

    rp_logger.info("Step1. Submit Limit order that PartiallyFills with Pegged")
    expireAt = None
    if order_param[4] == 'GTT':
        expireAt = 60

    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=order_param[7],
                              price=order_param[8],
                              side=order_param[9],
                              trader=order_param[10],
                              tforce=order_param[11],
                              expireInSecs=expireAt)
    time.sleep(2)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[10],
                              size=order_param[7],
                              side=order_param[9],
                              price=order_param[8],
                              status='Filled',
                              ordRef=oref,
                              tforce=order_param[11],
                              ordtype='Limit',
                              ) is not None

    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[7],
                       price=order_param[13],
                       side=order_param[12],
                       trader=order_param[14],
                       tforce=order_param[11],
                       expireInSecs=expireAt)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ordId,
                sizeDelta=5,
                pegRef=order_param[15],
                pegOff=order_param[16]
                )
    time.sleep(3)
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[17]))
    order = Get_Order_ById(ordId)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0] + 5,
                 side='Buy',
                 remaining='30',
                 price=ref + order_param[16],
                 status='Active',
                 tif='GTC',
                 kind='Limit',
                 version='2'
                 )


def test_AmendAfterWithdraw(CheckOrderOnStream, Cancel_Order,
                            Limit_Order_Submit, DepositAsset,
                            Amend_Order, wallet_create_auth,
                            Get_Order_ById, GetPartyAccountBal,
                            Verify_Order, WithdrawAsset):
    """
    User places an Active order.
    User withdraws all the funds immediately after.
    User attempts to Amend the order and it fails.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=10,
                                 price=6000,
                                 side='Sell',
                                 trader=ruser,
                                 expireInSecs=600,
                                 tforce='GTT')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=ruser,
                                side='Sell',
                                size=10,
                                price=6000,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTT',
                                ordtype='Limit')
    accbal = int(GetPartyAccountBal(trader=ruser, accType='General',
                                    asset=pytest.AssetID_Enacted))
    if accbal > 0:
        WithdrawAsset(trader=ruser,
                      assetId=pytest.AssetID_Enacted,
                      amount=accbal)
    time.sleep(3)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=ruser,
                orderId=ord_id,
                sizeDelta=10000)
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MrktID_Enacted,
                 partyId=ruser,
                 size='10',
                 price='6000',
                 remaining='10',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='Limit',
                 version='1')
    Cancel_Order(market=pytest.MrktID_Enacted, trader=ruser,
                 orderId=ord_id)
    # Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                    size=10,
    #                    price=6000,
    #                    side='Buy',
    #                    trader=traders[5],
    #                    tforce='GTT',
    #                    expireInSecs=120)
    # ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                              size=10,
    #                              price=6000,
    #                              side='Sell',
    #                              trader=traders[4],
    #                              expireInSecs=600,
    #                              tforce='GTT')
    # assert CheckOrderOnStream(
    #     market=pytest.MrktID_Enacted,
    #     trader=traders[4],
    #     side='Sell',
    #     size=10,
    #     price=6000,
    #     status='Active',
    #     ordRef=ord_ref,
    #     tforce='GTT',
    #     ordtype='Limit') is not None


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[3], 'GTT', 'bestBidPrice', -300,
     'bestStaticBidPrice', 'midPrice', -400, 'staticMidPrice'),
    (90, 'Buy', traders[3], 'GTT', 'midPrice', -250,
     'staticMidPrice', 'bestBidPrice', -500, 'bestStaticBidPrice'),
],
                         indirect=True)
@pytest.mark.asyncio
async def test_Amend_ActivePegged_ManyTimes(
        grpc_stub_trd_data,
        Amend_Order, order_param, Get_Order_ById,
        EBusGetAllEvents, Pegged_Order_Submit, CheckOrderOnStream,
        Limit_Order_Submit, Verify_Order,
        GetAccBalListFromEBus, AddSubVegaTime, GetMarketData,
        CheckMarketData, OrderVersions_ById):
    """
    Pegged Active order is amended mutliple times.
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[7] == 'midPrice' or order_param[7] == 'bestBidPrice':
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
                                status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    time.sleep(3)
    # amend offset and reference
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                pegRef=order_param[7],
                pegOff=order_param[8]
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              status='Active',
                              ordRef=oref,
                              tforce=order_param[3],
                              pegOrdRef=order_param[7],
                              pegOrdOff=order_param[8],
                              ordtype='Limit',
                              amendVer='2') is not None
    time.sleep(3)
    # amend size
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                sizeDelta=5
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0] + 5,
                              side=order_param[1],
                              status='Active',
                              ordRef=oref,
                              tforce=order_param[3],
                              pegOrdRef=order_param[7],
                              pegOrdOff=order_param[8],
                              ordtype='Limit',
                              amendVer='3') is not None
    # amend timeInForce
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=order_param[2],
                orderId=ord_id,
                timeInForce='GTC'
                )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0] + 5,
                              side=order_param[1],
                              status='Active',
                              ordRef=oref,
                              tforce='GTC',
                              pegOrdRef=order_param[7],
                              pegOrdOff=order_param[8],
                              ordtype='Limit',
                              amendVer='4') is not None
    assert len(OrderVersions_ById(ord_id)['orders']) == 4


@pytest.mark.parametrize("order_param", [
    (100, 'Buy', traders[3], 'GTT', 'bestBidPrice', -300,
     'bestStaticBidPrice', 'midPrice', -400, 'staticMidPrice'),
],
                         indirect=True)
def test_AmendNonOwnerActivePegged(
        CheckOrderOnStream,
        Limit_Order_Submit,
        GetMarketData, Verify_Order,
        Amend_Order, order_param, Get_Order_ById,
        Pegged_Order_Submit):
    """
    Trader submits Active Pegged order.
    Different Trader tries to amends order size.
    Result: Order is not amended
    """
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[7] == 'midPrice' or order_param[7] == 'bestBidPrice':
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
                                price=expectedPrice, status='Active',
                                ordRef=oref,
                                tforce=order_param[3],
                                ordtype='Limit')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id,
                sizeDelta=10)
    time.sleep(3)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0],
                 side=order_param[1],
                 price=expectedPrice,
                 status='Active',
                 tif=order_param[3],
                 kind='Limit'
                 )

import asyncio
import pytest
import time
from CoreTesting import conftest
from proto.api import trading as trd
from concurrent.futures import ThreadPoolExecutor
import json
from google.protobuf.json_format import MessageToJson

_executor = ThreadPoolExecutor(20)


def pytest_configure():
    pytest.AssetID_Enacted = None,
    pytest.MrktID_Enacted = None,
    pytest.MrktID_1_Enacted = None,
    pytest.ProposalID_Enacted = None,
    pytest.Mfee = None,
    pytest.Lfee = None,
    pytest.Ifee = None


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()


traders = []
for n in range(10):
    traders.append(conftest.stringRand(10))

global mdstream


@pytest.mark.asyncio
@pytest.fixture(scope='module', autouse=True)
async def createWallets_topUpAccounts(
        rp_logger, grpc_stub_trd,
        wallet_create_auth, Limit_Order_Submit,
        NewAsset, NewMarket, EBusCheckAuctionEnd,
        grpc_stub_trd_data, DepositAsset,
        EndOpenAuction):
    global mdstream
    tradersDict = {}
    for trader in traders[:3]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId='VOTE',
                 amount=1000)
    # ENACTED Asset
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=90000000)
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 5000000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -10],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 10],
                            ]
    # Enacted Market
    pytest.MrktID_Enacted = await NewMarket(
        proposer=traders[0], voter=traders[1],
        assetId=pytest.AssetID_Enacted,
        liqProv=liqProvDict)

    # Enacted Market 1
    pytest.MrktID_1_Enacted = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted,
        liqProv=liqProvDict)

    for trader in traders[:9]:
        if trader not in tradersDict:
            pubKey = wallet_create_auth(trader, conftest.good_pass)
            tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    pubKey = wallet_create_auth(traders[9], conftest.good_pass)
    conftest.walletsPubKeys[traders[9]] = pubKey
    print(traders[9], ' - ', pubKey)
    DepositAsset(partyId=traders[9],
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000)
    users = []
    for m in range(2):
        users.append(conftest.stringRand(10))
    for trader in users:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        print(trader, ' - ', pubKey)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=10000000)
    EndOpenAuction(pytest.MrktID_Enacted, traders)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=1,
                       price=800,
                       side='Sell',
                       trader=users[1],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=1,
                       price=2600,
                       side='Buy',
                       trader=users[0],
                       tforce='GTC')
    mdstream = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.mdata_sub,
                        pytest.MrktID_Enacted,
                        grpc_stub_trd_data)


def test_NoMarginAcctsIfNoOrders(grpc_stub_trd_data):
    """
    Tests that the newly created accounts do not
    have Margin accounts if no orders.
    """
    for pubKey in conftest.walletsPubKeys:
        request = trd.PartyAccountsRequest(party_id=pubKey)
        response = grpc_stub_trd_data.PartyAccounts(request)
        if response:
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            i = 0
            for i in range(0, len(jsons['accounts'])):
                print(jsons['accounts'])
                assert (jsons['accounts'][i]['owner'] == pubKey)
                assert ('asset' in jsons['accounts'][i])
                assert ('type' in jsons['accounts'][i])
                assert \
                    jsons['accounts'][i]['type'] != \
                    conftest.accTypeDict.get('Margin')['Name'], \
                    "There should be no Margin account if no orders placed"
        else:
            assert False


def test_MarginLevels(grpc_stub_trd_data):
    """
    Tests that margin levels are empty for the
    newly created accounts if no orders.
    """
    for pubKey in conftest.walletsPubKeys:
        request = trd.MarginLevelsRequest(party_id=pubKey)
        response = grpc_stub_trd_data.MarginLevels(request)
        if response:
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            assert (jsons['marginLevels'] == [])
        else:
            assert False


@pytest.mark.asyncio
async def test_ReleaseMarginOnZeroPosSubmit(
        wallet_create_auth, grpc_stub_trd_data,
        DepositAsset, CheckOrderOnStream,
        GetPartyPosition, Limit_Order_Submit,
        GetPartyAccountBal, EBusGetAllEvents,
        GetSubStreamAcc, EndLiqMonAuct):
    """
    Trader has position of +20.
    Trader Submits an order which trades and brings the
    position to 0.
    Margin acc balance should be 0.
    """
    EndLiqMonAuct(pytest.MrktID_Enacted, traders)
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                                   price=1410000, side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser, size=1,
                              price=1410000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit')
    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val']]
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList,
        tmout=5)
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                              price=1410000, side='Sell',
                              trader=traders[1],
                              tforce='GTC')
    ordEvts = EBusGetAllEvents(ebus_ord)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=1,
                              price=1410000,
                              status='Filled',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit',
                              ebusOrdList=ordEvts) is not None

    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                              side='Sell',
                              trader=ruser,
                              price=1410000,
                              tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              ordRef=oref,
                              size=1,
                              status='Active',
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                       price=1410000, side='Buy',
                       trader=traders[1],
                       tforce='GTC')
    time.sleep(4)
    accbal = int(GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted))
    i = 0
    while accbal != 0:
        time.sleep(2)
        i += 1
        accbal = int(GetPartyAccountBal(
            ruser, 'Margin', pytest.AssetID_Enacted,
        ))
        if i > 15:
            assert False, f"Margin acc bal: {accbal}, Exp: 0"
    assert GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted) == '99575590'
    assert GetPartyPosition(trader=ruser, posFld='openVolume') == '0'


@pytest.mark.asyncio
async def test_ReleaseMarginOnZeroPosAmend(
        wallet_create_auth, grpc_stub_trd_data,
        DepositAsset, CheckOrderOnStream,
        GetPartyPosition, Limit_Order_Submit,
        GetPartyAccountBal,
        GetSubStreamAcc, EBusGetAllEvents,
        Amend_Order, EndLiqMonAuct):
    """
    Trader has position of +20.
    Trader Amends an order which trades and brings the
    position to 0.
    Margin acc balance should be 0.
    """

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=19,
                                   price=25, side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser, size=19,
                              price=25,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val']]
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList,
        tmout=5)
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=19,
                              price=25, side='Sell',
                              trader=traders[1],
                              tforce='GTC')
    ordEvts = EBusGetAllEvents(ebus_ord)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=19,
                              price=25,
                              status='Filled',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit',
                              ebusOrdList=ordEvts) is not None
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=19,
                              side='Sell',
                              trader=ruser,
                              price=300,
                              tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=ruser,
                               ordRef=oref,
                               size=19,
                               status='Active',
                               tforce='GTC',
                               ordtype='Limit')
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=19,
                       price=200, side='Buy',
                       trader=traders[1],
                       tforce='GTC')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=ruser,
                orderId=ordId,
                price=200
                )
    EndLiqMonAuct(pytest.MrktID_Enacted, traders)
    print(conftest.walletsPubKeys[ruser])
    ppos = int(GetPartyPosition(trader=ruser, posFld='openVolume'))
    i = 0
    while ppos != 0:
        time.sleep(2)
        i += 1
        ppos = int(GetPartyPosition(trader=ruser,
                                    posFld='openVolume'))
        if i > 15:
            assert False, f"Position: {ppos}, Exp: 0"
    accbal = int(GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted))
    i = 0
    while accbal != 0:
        time.sleep(2)
        i += 1
        accbal = int(GetPartyAccountBal(
            ruser, 'Margin', pytest.AssetID_Enacted,
        ))
        if i > 15:
            assert False, f"Margin acc bal: {accbal}, Exp: 0"


@pytest.mark.asyncio
async def test_MarginCheckFailOnExistingPos(
        wallet_create_auth, grpc_stub_trd_data,
        DepositAsset, CheckOrderOnStream,
        GetPartyPosition, Limit_Order_Submit,
        GetPartyAccountBal, EndLiqMonAuct, Market_Order_Submit,
        GetSubStreamAcc, EBusGetAllEvents):
    """
    Trader has position.
    Trader Submits an order which fails due to
    margin check failure.
    Margin acc balance remain the same.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    print(pubKey)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                                   price=141000, side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser, size=1,
                              price=141000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit')
    # Limit_Order_Submit(market=pytest.MrktID_Enacted, size=19,
    #                    price=25, side='Sell',
    #                    trader=traders[1],
    #                    tforce='GTC')
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get('Order')['Val']],
        tmout=5)
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=1,
                              price=141000, side='Sell',
                              trader=traders[1],
                              tforce='GTC')
    ordEvts = EBusGetAllEvents(ebus_ord)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=1,
                              price=141000,
                              status='Filled',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit',
                              ebusOrdList=ordEvts)
    maccbal = int(GetPartyAccountBal(ruser, 'Margin', pytest.AssetID_Enacted))
    gaccbal = int(GetPartyAccountBal(ruser, 'General', pytest.AssetID_Enacted))

    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=10000000,
                              side='Sell',
                              trader=ruser,
                              price=141000000,
                              tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              ordRef=oref,
                              size=10000000,
                              status='Rejected',
                              tforce='GTC',
                              ordtype='Limit',
                              reason='MarginCheckFailed'
                              ) is not None
    # assert GetSubStreamAcc(accs, pytest.AssetID_Enacted, 'Margin', 0), \
    #     "Margin acc bal not set to 0"
    # time.sleep(2)
    # ov = GetPartyPosition(trader=ruser, posFld='openVolume')
    # print(ov)
    accbal = int(GetPartyAccountBal(
        ruser, 'Margin', pytest.AssetID_Enacted))
    i = 0
    while accbal != maccbal:
        time.sleep(2)
        i += 1
        accbal = int(GetPartyAccountBal(
            ruser, 'Margin', pytest.AssetID_Enacted,
        ))
        if i > 15:
            assert False, f"Margin acc bal: {accbal}, Exp: 0"
    # time.sleep(3)
    # assert int(GetPartyAccountBal(ruser, 'Margin',
    #                               pytest.AssetID_Enacted)) == maccbal
    assert int(GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted)) == gaccbal


@pytest.mark.asyncio
async def test_MarginLev_PartFillGTC(grpc_stub_trd_data,
                                     CheckOrderOnStream,
                                     Limit_Order_Submit,
                                     CheckSubMarginLevels,
                                     AssertMarkPrice, EndLiqMonAuct):
    """
    Tests that on PartiallyFilled(Active) order
    margin is being recalculated.
    """
    EndLiqMonAuct(pytest.MrktID_Enacted, traders)
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.marginlevs_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[3]],
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=4, price=100000,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[3],
                              size=4,
                              price=100000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=3,
                       price=100000,
                       side='Sell',
                       trader=traders[4],
                       tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[3],
                              size=4,
                              price=100000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              remaining=1,
                              ordtype='Limit') is not None
    time.sleep(2)
    AssertMarkPrice(pytest.MrktID_Enacted, '100000')
    CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted,
                         maintMargin=171052,
                         initMargin=205262,
                         searchLev=188157,
                         collRelLev=239472)


@pytest.mark.asyncio
async def test_RemainOne_PartFill_IOC(Market_Order_Submit,
                                      grpc_stub_trd_data,
                                      CheckOrderOnStream,
                                      GetPartyAccountBal, EndLiqMonAuct,
                                      CheckSubMarginLevels):
    """
    Tests that on PartiallyFilled IOC order
    margin is being recalculated.
    """
    EndLiqMonAuct(pytest.MrktID_Enacted, traders)
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.marginlevs_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[6]],
                        grpc_stub_trd_data)

    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=501,
                                  side='Sell',
                                  trader=traders[6],
                                  tforce='IOC')

    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[6],
                              ordRef=ord_ref,
                              size=501,
                              status='PartiallyFilled',
                              remaining=499,
                              tforce='IOC',
                              ordtype='Market') is not None

    CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted,
                         maintMargin=399999,
                         initMargin=479998,
                         searchLev=439998,
                         collRelLev=559998)
    # time.sleep(2)
    # assert GetPartyAccountBal(traders[6], 'Margin',
    #                           pytest.AssetID_Enacted) == '3424408'


@pytest.mark.asyncio
async def test_ReleaseMarginWashGTC(Limit_Order_Submit,
                                    CheckOrderOnStream,
                                    Get_Order_ByRef,
                                    grpc_stub_trd_data,
                                    CheckSubMarginLevels,
                                    GetPartyAccountBal,
                                    GetSubStreamAcc, Cancel_Order,
                                    Verify_Order, EndLiqMonAuct):
    """
    Trader submits both Buy and Sell order
    which create a Wash Trade.
    Second Sell order is Stopped.
    Trader cancels Buy order and margin is released.
    """
    EndLiqMonAuct(pytest.MrktID_Enacted, traders)
    # mlevs = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     conftest.marginlevs_sub,
    #                     pytest.MrktID_Enacted,
    #                     conftest.walletsPubKeys[traders[7]],
    #                     grpc_stub_trd_data)
    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.acct_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[7]],
                        pytest.AssetID_Enacted,
                        'Margin',
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=38,
                                   side='Buy',
                                   trader=traders[7],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[7],
                               size=10,
                               price=38,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    # CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted,
    #                      maintMargin=52629,
    #                      initMargin=63154,
    #                      searchLev=57891,
    #                      collRelLev=73680)
    ord_ref_2 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=38, side='Sell',
                                   trader=traders[7],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[7],
                              size=10,
                              price=38,
                              status='Stopped',
                              ordRef=ord_ref_2,
                              tforce='GTT',
                              ordtype='Limit') is not None
    order = Get_Order_ByRef(ord_ref_2)
    Verify_Order(order,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[7],
                 size='10',
                 price='38',
                 remaining='10',
                 tif='GTT',
                 status='Stopped',
                 side='Sell',
                 reason='SelfTrading',
                 kind='Limit')
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[7],
                 orderId=ordId)
    time.sleep(3)
    assert GetSubStreamAcc(accs, pytest.AssetID_Enacted, 'Margin', 0), \
        "Margin acc bal not set to 0"
    assert GetPartyAccountBal(traders[7], 'Margin',
                              pytest.AssetID_Enacted) == '0'


@pytest.mark.skip
@pytest.mark.asyncio
async def test_MultiMarketTradeMargin(grpc_stub_trd_data,
                                      CheckOrderOnStream,
                                      Limit_Order_Submit,
                                      CheckSubMarginLevels, EndLiqMonAuct):
    """
    Tests that margin is correctly updated when
    trader is trading across different markets.
    """
    EndLiqMonAuct(pytest.MrktID_Enacted, traders)
    EndLiqMonAuct(pytest.MrktID_1_Enacted, traders)
    # mlevs = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     conftest.marginlevs_sub,
    #                     pytest.MrktID_Enacted,
    #                     conftest.walletsPubKeys[traders[8]],
    #                     grpc_stub_trd_data)
    mlevs_1 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.marginlevs_sub,
                        pytest.MrktID_1_Enacted,
                        conftest.walletsPubKeys[traders[8]],
                        grpc_stub_trd_data)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=4, price=1000,
                                   side='Buy',
                                   trader=traders[8],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[8],
                              size=4,
                              price=1000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    ord_ref_2 = Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                                   size=1, price=1300000,
                                   side='Sell',
                                   trader=traders[8],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_1_Enacted,
                              trader=traders[8],
                              side='Sell',
                              size=1,
                              price=1300000,
                              status='Active',
                              ordRef=ord_ref_2,
                              tforce='GTC',
                              remaining=1,
                              ordtype='Limit') is not None
    time.sleep(2)
    # AssertMarkPrice(pytest.MrktID_Enacted, '100000')
    # CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted,
    #                      maintMargin=43,
    #                      initMargin=51,
    #                      searchLev=47,
    #                      collRelLev=60)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=4, price=1000,
                       side='Sell',
                       trader=traders[6],
                       tforce='GTC')
    CheckSubMarginLevels(mlevs_1, asset=pytest.AssetID_Enacted,
                         maintMargin=43,
                         initMargin=51,
                         searchLev=47,
                         collRelLev=60)


def test_StoppedFOK_NonMatch(Market_Order_Submit, CheckOrderOnStream):
    """
    User submits FOK Market order which is not matched
    immediately. Order is Stopped.
    """
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=50,
                                  side='Buy',
                                  trader=traders[0],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=50,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None


def test_RejectedFOK_MarginCheckFail(Market_Order_Submit,
                                     CheckOrderOnStream):
    """
    User submits FOK Market order which is too big in size.
    Margin check fails and order is Rejected.
    """
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=2500000000,
                                  side='Buy',
                                  trader=traders[0],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=2500000000,
                              status='Rejected',
                              tforce='FOK',
                              ordtype='Market',
                              reason='MarginCheckFailed'
                              ) is not None


@pytest.mark.asyncio
async def test_FilledFOKOrder(Market_Order_Submit, Limit_Order_Submit,
                              grpc_stub_trd_data, CheckOrderOnStream,
                              AssertPositions, CheckSubMarginLevels,
                              CheckMrktDataStream):
    """
    User submits FOK Market order which is matched
    immediately. Order is Filled.
    Trader position is updated and markPrice.
    """
    global mdstream
    # mlevs = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     conftest.marginlevs_sub,
    #                     pytest.MrktID_Enacted,
    #                     conftest.walletsPubKeys[traders[5]],
    #                     grpc_stub_trd_data)
    pos_sub_1 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.party_positions_sub,
                        conftest.walletsPubKeys[traders[5]],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                       price=10000,
                       side='Buy',
                       trader=traders[5],
                       tforce='GTC')
    # CheckSubMarginLevels(mlevs, asset=pytest.AssetID_Enacted,
    #                      initMargin=31578)
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                                  side='Sell',
                                  trader=traders[0],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=5,
                              status='Filled',
                              tforce='FOK',
                              ordtype='Market') is not None
    AssertPositions(pos_sub_1,
                    partyId=traders[5],
                    openVol=5,
                    avgEntryPrc=10000,
                    )
    # CheckMrktDataStream(mdstream, markPrice=100, openInt=9)


def test_StoppedFOK_MatchPartially(Market_Order_Submit,
                                   Limit_Order_Submit,
                                   CheckOrderOnStream,
                                   GetMarketData):
    """
    User submits FOK Market order which is matched
    partially by another order. Order is Stopped.
    """
    mpriceBef = int(GetMarketData(pytest.MrktID_Enacted,
                                  marketData='markPrice'))
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=15,
                       price=11000,
                       side='Buy',
                       trader=traders[5],
                       tforce='GTC')
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=800,
                                  side='Sell',
                                  trader=traders[3],
                                  tforce='FOK')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[3],
                              ordRef=ord_ref,
                              size=800,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None
    mpriceAft = int(GetMarketData(pytest.MrktID_Enacted,
                                  marketData='markPrice'))
    assert mpriceBef == mpriceAft, "markPrice"
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=15,
                       price=11000,
                       side='Sell',
                       trader=traders[4],
                       tforce='GTC')
    time.sleep(2)
    # AssertMarkPrice(pytest.MrktID_Enacted, '10000')


@pytest.mark.skip("no longer needed")
def test_StoppedIOC_NonMatch(CheckOrderOnStream,
                             Market_Order_Submit,
                             GetMarketData):
    """
    User submits IOC Market order which is not matched
    by another order. Order is Stopped.
    """
    mpriceBef = int(GetMarketData(pytest.MrktID_Enacted,
                                  marketData='markPrice'))
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=100,
                                  side='Sell',
                                  trader=traders[2],
                                  tforce='IOC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[2],
                              ordRef=ord_ref,
                              size=100,
                              status='Stopped',
                              tforce='IOC',
                              ordtype='Market') is not None
    mpriceAft = int(GetMarketData(pytest.MrktID_Enacted,
                                  marketData='markPrice'))
    assert mpriceBef == mpriceAft, "markPrice"
    # AssertMarkPrice(pytest.MrktID_Enacted, '10000')


def test_IOC_PartialFill(CheckOrderOnStream, Market_Order_Submit,
                         GetMarketData, EndLiqMonAuct):
    """
    User submits IOC Market order which is partially matched
    by another order. Order is Partially filled.
    markPrice is updated.
    """
    EndLiqMonAuct(pytest.MrktID_Enacted, traders)
    mpriceBef = int(GetMarketData(pytest.MrktID_Enacted,
                                  marketData='markPrice'))
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=100,
                                  side='Buy',
                                  trader=traders[2],
                                  tforce='IOC')
    # Market_Order_Submit(market=pytest.MrktID_Enacted, size=14,
    #                     side='Sell',
    #                     trader=traders[0],
    #                     tforce='FOK')

    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[2],
                              ordRef=ord_ref,
                              size=100,
                              status='PartiallyFilled',
                              tforce='IOC',
                              ordtype='Market') is not None
    mpriceAft = int(GetMarketData(pytest.MrktID_Enacted,
                                  marketData='markPrice'))
    assert mpriceBef != mpriceAft, "markPrice"
    EndLiqMonAuct(pytest.MrktID_Enacted, traders)
    # conftest.orders[traders[1]].append(ord_ref)
    # AssertMarkPrice(pytest.MrktID_Enacted, '100')


def test_RejectedIOC_MarginCheckFail(CheckOrderOnStream,
                                     Market_Order_Submit,
                                     GetMarketData):
    """
    User submits IOC Market order which is Rejected
    as it fails Margin check. markPrice is not updated.
    """
    mpriceBef = int(GetMarketData(pytest.MrktID_Enacted,
                                  marketData='markPrice'))
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=100000000000,
                                  side='Buy',
                                  trader=traders[1],
                                  tforce='IOC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              ordRef=ord_ref, size=100000000000,
                              status='Rejected',
                              tforce='IOC',
                              ordtype='Market',
                              reason='MarginCheckFailed'
                              ) is not None
    mpriceAft = int(GetMarketData(pytest.MrktID_Enacted,
                                  marketData='markPrice'))
    assert mpriceBef == mpriceAft, "markPrice"
    # AssertMarkPrice(pytest.MrktID_Enacted, '11000')


def test_FilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Market_Order_Submit, EndLiqMonAuct, AssertMarkPrice):
    """
    User submits IOC Market order which is matched
    immediately. Order is immediately Filled.
    """
    EndLiqMonAuct(pytest.MrktID_Enacted, traders)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                       price=15000,
                       side='Buy',
                       trader=traders[5],
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=5,
                                  side='Sell',
                                  trader=traders[0],
                                  tforce='IOC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              side='Sell',
                              status='Filled',
                              tforce='IOC',
                              ordtype='Market',
                              ordRef=ord_ref, size=5) is not None
    time.sleep(3)
    AssertMarkPrice(pytest.MrktID_Enacted, '15000')


@pytest.mark.insuff
@pytest.mark.asyncio
async def test_InsuffMarginUnParkedPegged(
        Limit_Order_Submit, Pegged_Order_Submit,
        CheckOrderOnStream,
        GetMarketData, GetPartyAccountBal,
        Get_Order_ByRef, Market_Order_Submit,
        grpc_stub_trd_data, DepositAsset,
        CheckSubMarginLevels, wallet_create_auth,
        GetSubStreamAcc, Cancel_Order,
        Verify_Order):
    """
    Trader submits both Buy and Sell Pegged orders.
    Orders are Parked and no margin is taken.
    Another set of orders are placed and orders become Active.
    User does not have sufficient funds for the margin.
    """
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=1,
                        side='Buy',
                        trader=traders[0],
                        tforce='IOC')
    Market_Order_Submit(market=pytest.MrktID_Enacted,
                        size=1,
                        side='Sell',
                        trader=traders[1],
                        tforce='IOC')

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    print(pubKey)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000)
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=100,
                               side='Sell',
                               trader=ruser,
                               tforce='GTC',
                               pegRef='bestOfferPrice',
                               pegOffset=1000,
                               )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=100,
                              status='Parked',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit',
                              pegOrdRef='bestOfferPrice',
                              pegOrdOff=1000) is not None
    maccbal_bef = int(GetPartyAccountBal(ruser, 'Margin',
                                         pytest.AssetID_Enacted))
    gaccbal_bef = int(GetPartyAccountBal(ruser, 'General',
                                         pytest.AssetID_Enacted))
    oref_1 = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=150,
                                 side='Buy',
                                 trader=ruser,
                                 tforce='GTC',
                                 pegRef='bestBidPrice',
                                 pegOffset=-1000,
                                 )
    CheckOrderOnStream(market=pytest.MrktID_Enacted,
                       trader=ruser,
                       size=150,
                       status='Parked',
                       ordRef=oref_1,
                       tforce='GTC',
                       ordtype='Limit',
                       pegOrdRef='bestBidPrice',
                       pegOrdOff=-1000)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                       price=920000,
                       side='Buy',
                       trader=traders[5],
                       tforce='GTT',
                       expireInSecs=60)

    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       side='Sell',
                       price=930000,
                       trader=traders[0],
                       tforce='GTT',
                       expireInSecs=60)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=100,
                              price=931000,
                              side='Sell',
                              status='Rejected',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit',
                              reason='MarginCheckFailed',
                              pegOrdRef='bestOfferPrice',
                              pegOrdOff=1000)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=150,
                              price=919000,
                              side='Buy',
                              status='Rejected',
                              ordRef=oref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              reason='MarginCheckFailed',
                              pegOrdRef='bestBidPrice',
                              pegOrdOff=-1000)
    time.sleep(3)
    maccbal = int(GetPartyAccountBal(ruser, 'Margin',
                                     pytest.AssetID_Enacted))
    gaccbal = int(GetPartyAccountBal(ruser, 'General',
                                     pytest.AssetID_Enacted))
    assert maccbal_bef == maccbal, "Margin acc. bal. should be the same"
    assert gaccbal_bef == gaccbal, "General acc. bal. should be the same"


@pytest.mark.skip
def test_ActivePeggedMargin(CheckOrderOnStream, DepositAsset,
                            Amend_Order, GetPartyAccountBal,
                            Pegged_Order_Submit,
                            wallet_create_auth,
                            Limit_Order_Submit):
    """
    Margin is correctly updated on the Active Pegged
    order.
    """

    ruser_a = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_a,
                                conftest.good_pass)
    DepositAsset(partyId=ruser_a,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000)
    oref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                size=6,
                                price=1001, side='Buy',
                                trader=ruser_a,
                                tforce='GTT',
                                expireInSecs=60)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=ruser_a,
                               size=6,
                               price=1001,
                               side='Buy',
                               status='Active',
                               ordRef=oref_1,
                               tforce='GTT',
                               ordtype='Limit')
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=578)
    bal = GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted)
    print(bal)
    Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                        size=3,
                        side='Sell',
                        trader=ruser,
                        tforce='GTC',
                        pegRef='bestOfferPrice',
                        pegOffset=1,
                        )
    ruser_b = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_b,
                                conftest.good_pass)
    print(pubKey)
    DepositAsset(partyId=ruser_b,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=3,
                       price=1002,
                       side='Sell',
                       trader=ruser_b,
                       tforce='GTC')
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=ruser_a,
                orderId=ordId,
                price=1002,
                )
    time.sleep(2)
    maccbal = int(GetPartyAccountBal(ruser, 'Margin',
                                     pytest.AssetID_Enacted))
    print(maccbal)
    gaccbal = int(GetPartyAccountBal(ruser, 'General',
                                     pytest.AssetID_Enacted))
    print(gaccbal)

    # assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
    #                           trader=ruser_a,
    #                           size=2,
    #                           price=1000,
    #                           side='Buy',
    #                           status='Active',
    #                           ordRef=ord_ref_1,
    #                           tforce='GTT',
    #                           ordtype='Limit'
    #                           ) is not None

    # ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
    #                                size=19,
    #                                price=100, side='Sell',
    #                                trader=ruser,
    #                                tforce='GTT',
    #                                expireInSecs=120)
    # assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
    #                           trader=ruser_a,
    #                           size=19,
    #                           price=100,
    #                           status='Rejected',
    #                           side='Sell',
    #                           ordRef=ord_ref_1,
    #                           tforce='GTT',
    #                           ordtype='Limit',
    #                           reason='InsufficientFeeFunds'
    #                           ) is not None


# @pytest.mark.marg
# def test_PartiallyFilledGFNMargin(rp_logger, CheckOrderOnStream,
#                                  Limit_Order_Submit,
#                                  AssertMarkPrice, GetMarkPrice):
#     """
#     User submits a GFN order.
#     Order is PartiallyFilled with another order.
#     """
#     rp_logger.info("Step1. Submit Limit Order of type GFN")
#     Limit_Order_Submit(market=pytest.MrktID_Enacted,
#                        size=1,
#                        price=215000,
#                        side='Buy',
#                        trader=traders[3],
#                        tforce='GFN')
#     rp_logger.info("Step2. Check order received on stream")
#     # assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
#     #                           trader=traders[1],
#     #                           size=5,
#     #                           price=11500,
#     #                           status='Active',
#     #                           ordRef=ord_ref,
#     #                           tforce='GFN',
#     #                           ordtype='Limit') is not None
#
#     Limit_Order_Submit(market=pytest.MrktID_Enacted,
#                        size=1,
#                        price=220000,
#                        side='Sell',
#                        trader=traders[4],
#                        tforce='GFN')
#     time.sleep(2)


@pytest.mark.parametrize(
    'order_param',
    ([[2000000, 'Buy', traders[9], 'GTC',
       'bestBidPrice', 'bestStaticBidPrice'],
      [4000000000, 'Sell', traders[9], 'GTC',
       'bestOfferPrice', 'bestStaticOfferPrice'],
      [20000000, 'Buy', traders[9], 'GTC',
       'midPrice', 'staticMidPrice']
      ]),
    indirect=True
)
@pytest.mark.asyncio
async def test_MarginCheckFailOnActivePeggedOrder(
        Limit_Order_Submit, Pegged_Order_Submit,
        CheckOrderOnStream,
        GetMarketData,
        Get_Order_ByRef,
        grpc_stub_trd_data,
        CheckSubMarginLevels, order_param,
        GetSubStreamAcc, Cancel_Order,
        Verify_Order):
    """
    Trader submits both bestBid/Offer and midPrice Pegged orders.
    Orders are Rejected as the margin check fails.
    """

    ref = int(GetMarketData(pytest.MrktID_Enacted,
                            marketData=order_param[5]))
    if ref < 20:
        if order_param[4] == 'midPrice' or order_param[4] == 'bestBidPrice':
            addon = 5000
        elif order_param[4] == 'bestOfferPrice':
            addon = -5000
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=20,
                           price=100000 - addon,
                           side=order_param[1],
                           trader=traders[1],
                           tforce='GTC',
                           )
        if order_param[4] == 'midPrice':
            Limit_Order_Submit(market=pytest.MrktID_Enacted,
                               size=20,
                               price=100000 + addon,
                               side='Sell',
                               trader=traders[2],
                               tforce='GTC',
                               )

        time.sleep(3)
        ref = int(GetMarketData(pytest.MrktID_Enacted,
                                marketData=order_param[5]))
        print(ref)
    if order_param[4] == 'midPrice' or order_param[4] == 'bestBidPrice':
        pegOff = round(ref * (-0.5))
    elif order_param[4] == 'bestOfferPrice':
        pegOff = round(ref * 0.5)

    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=pegOff,
                               )
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              status='Rejected',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              reason='MarginCheckFailed',
                              pegOrdRef=order_param[4],
                              pegOrdOff=pegOff)


@pytest.mark.parametrize(
    'order_param',
    ([20, 'Buy', traders[9], 'GTC', 'midPrice', -1200000],
     [60, 'Buy', traders[9], 'GTC', 'bestBidPrice', -1200000]
     ),
    indirect=True
)
def test_NoMarginOnParkedPeggedOrder(
        Limit_Order_Submit, Pegged_Order_Submit,
        CheckOrderOnStream, order_param,
        GetMarketData, GetPartyAccountBal,
        Get_Order_ByRef,
        Cancel_Order,
        Verify_Order, EndAuction):
    """
    Trader submits bestBid/Offer/mid Price Pegged orders.
    Orders are Parked.
    There is no Margin being taken.
    """

    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    EndAuction(pytest.MrktID_Enacted, traders)
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    CheckOrderOnStream(market=pytest.MrktID_Enacted,
                       trader=order_param[2],
                       size=order_param[0],
                       price=0,
                       side=order_param[1],
                       status='Parked',
                       ordRef=oref,
                       tforce=order_param[3],
                       ordtype='Limit',
                       pegOrdRef=order_param[4],
                       pegOrdOff=order_param[5])
    time.sleep(3)
    assert GetPartyAccountBal(order_param[2], 'Margin',
                              pytest.AssetID_Enacted) == '0'


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/2878")
@pytest.mark.asyncio
async def test_PosCloseNoCollateral(
        wallet_create_auth, grpc_stub_trd_data,
        DepositAsset, CheckOrderOnStream,
        GetPartyPosition, Limit_Order_Submit,
        GetPartyAccountBal, Market_Order_Submit,
        GetSubStreamAcc,
):
    """
    Trader has position that he wants to close.
    Trader does not have sufficient funds in the margin
    or general account.
    Trader should be able to close the position.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=17000)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10,
                                   price=2500, side='Buy',
                                   trader=ruser,
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser, size=10,
                              price=2500,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=10,
                              price=2500, side='Sell',
                              trader=traders[1],
                              tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=2500,
                              status='Filled',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit') is not None
    ov = int(GetPartyPosition(trader=ruser, posFld='openVolume'))
    assert ov == 10, f"Expected Open Vol: {ov}"
    print(ov)
    time.sleep(3)
    ord_ref_1 = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                    size=ov,
                                    side='Sell',
                                    trader=ruser,
                                    tforce='IOC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=ruser,
                              size=ov,
                              status='Filled',
                              ordRef=ord_ref_1,
                              tforce='IOC',
                              ordtype='Market',
                              ) is not None
    time.sleep(2)
    ov = int(GetPartyPosition(trader=ruser, posFld='openVolume'))
    assert ov == 0, f"Expected Open Vol: {ov}"

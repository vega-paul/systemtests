from concurrent.futures import ThreadPoolExecutor
from CoreTesting import conftest
from proto.api import trading as trd
import grpc
import asyncio
from google.protobuf.empty_pb2 import Empty
from CoreTesting import exceptionHandler
import json
import pytest
import time
import math
from google.protobuf.json_format import MessageToJson

_executor = ThreadPoolExecutor(2)
traders = []
for n in range(3):
    traders.append(conftest.stringRand(10))


def pytest_configure():
    pytest.AssetID_Declined = None
    pytest.AssetID_Open = None
    pytest.AssetID_Passed = None
    pytest.AssetID_Rejected = None


def get_test_asset_id(state):
    if state == 'Declined':
        return pytest.AssetID_Declined
    if state == 'Open':
        return pytest.AssetID_Open
    if state == 'Passed':
        return pytest.AssetID_Passed
    if state == 'Rejected':
        pytest.AssetID_Rejected
    return None


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def setup_BuiltIn_Asset_Market_Proposal(
        rp_logger, GetActiveNetworkOrder,
        grpc_stub_trd_data, DepositAsset,
        NewAsset, NewMarket,
        EndOpenAuction, EndAuction,
        wallet_create_auth, CheckMarketData,
        NewMarket_Proposal_Chain_Submission,
        GetFeeFactorForMarket, EBusGetAllEvents
):

    tradersDict = {}
    for trader in traders:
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
    evtBusTypeList = [
        # conftest.busEventTypeDict.get('Auction')['Val'],
        # conftest.busEventTypeDict.get('Account')['Val'],
        # conftest.busEventTypeDict.get('Order')['Val'],
        # conftest.busEventTypeDict.get('RiskFactor')['Val'],
        # conftest.busEventTypeDict.get('MarketData')['Val'],
        # conftest.busEventTypeDict.get('MarketCreated')['Val'],
        conftest.busEventTypeDict.get(
            'LiqProvision')['Val'],
        conftest.busEventTypeDict.get('Txfer')['Val']]
    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 390500
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -1],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 1],
                            ]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    # Enacted Market
    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[0], voter=traders[1],
        assetId=pytest.AssetID_Enacted, enactTimeOffset=20,
        state='Passed', liqProv=liqProvDict)
    EndOpenAuction(pytest.MarketID_Enacted, traders)
    EndAuction(pytest.MarketID_Enacted, traders, bestBid=50000, bestAsk=100100)
    allEvts = EBusGetAllEvents(ebus)
    print(allEvts)

    time.sleep(2)
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    yield
    assert GetActiveNetworkOrder() is None


def test_Markets(rp_logger, grpc_stub_trd_data):
    """
    Gets all the markets and checks that
    data structure is as expected.
    """
    rp_logger.info("Step1. Get list of all Markets")
    try:
        response = grpc_stub_trd_data.Markets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        rp_logger.info("Step2. Iterate through the Markets and validate"
                       "data structure")
        for i in range(0, len(jsons['markets'])):
            print(jsons['markets'][i])
            assert ('id' in jsons['markets'][i])
            assert ('tradableInstrument' in
                    jsons['markets'][i])
            assert ('instrument' in
                    jsons['markets'][i]['tradableInstrument'])
            assert ('id' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('code' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('name' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('metadata' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('future' in
                    jsons['markets'][i]['tradableInstrument']['instrument'])
            assert ('maturity' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('settlementAsset' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('oracleSpec' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('id' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['oracleSpec'])
            assert ('pubKeys' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['oracleSpec'])
            assert ('filters' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['oracleSpec'])
            assert ('conditions' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['oracleSpec']['filters'][0])
            assert ('key' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['oracleSpec']['filters'][0])
            assert ('oracleSpecBinding' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future'])
            assert ('settlementPriceProperty' in
                    jsons['markets'][i]['tradableInstrument']
                    ['instrument']['future']['oracleSpecBinding'])
            assert ('marginCalculator' in
                    jsons['markets'][i]['tradableInstrument'])
            assert ('scalingFactors' in
                    jsons['markets'][i]['tradableInstrument']
                    ['marginCalculator'])
            assert ('searchLevel' in
                    jsons['markets'][i]['tradableInstrument']
                    ['marginCalculator']
                    ['scalingFactors'])
            assert (int(
                jsons['markets'][i]['tradableInstrument']
                ['marginCalculator']['scalingFactors']
                ['initialMargin']) > 0)
            assert (int(jsons['markets'][i]['tradableInstrument']
                        ['marginCalculator']['scalingFactors']
                        ['collateralRelease']) > 0)
            assert ('logNormalRiskModel' in
                    jsons['markets'][i]['tradableInstrument'])
            assert ('riskAversionParameter' in
                    jsons['markets'][i]['tradableInstrument']
                    ['logNormalRiskModel'])
            assert ('tau' in
                    jsons['markets'][i]['tradableInstrument']
                    ['logNormalRiskModel'])
            assert ('params' in
                    jsons['markets'][i]['tradableInstrument']
                    ['logNormalRiskModel'])
            assert ('decimalPlaces' in
                    jsons['markets'][i])
            assert ('fees' in
                    jsons['markets'][i])
            assert ('factors' in
                    jsons['markets'][i]['fees'])
            assert ('makerFee' in
                    jsons['markets'][i]['fees']['factors'])
            assert ('infrastructureFee' in
                    jsons['markets'][i]['fees']['factors'])
            assert ('liquidityFee' in
                    jsons['markets'][i]['fees']['factors'])
            assert ('tickSize' in
                    jsons['markets'][i]['continuous'])

    else:
        assert False, "No response for Markets()"


@pytest.mark.asyncio
async def test_Withdraw_Enacted_BuiltIn_Asset(
        grpc_stub_trd_data, rp_logger, wallet_create_auth,
        WithdrawAsset,
        GetPartyAccountBal,
        DepositAsset):
    """
    Withdraw funds of the newly created (Enacted) Asset
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    rp_logger.info("Step1. Deposit 200 for the Enacted Asset - GTK")
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=200)
    rp_logger.info("Step2. Withdraw 100 for the Enacted Asset - GTK")
    WithdrawAsset(trader=ruser,
                  assetId=pytest.AssetID_Enacted,
                  amount=100)
    rp_logger.info("Step2. Check asset balance = 100")
    accbal = int(GetPartyAccountBal(
        ruser, 'General', pytest.AssetID_Enacted))
    i = 0
    while accbal != 100:
        time.sleep(1)
        i += 1
        accbal = int((GetPartyAccountBal(
            ruser, 'General', pytest.AssetID_Enacted)))
        if i > 15:
            assert False, f"General acc bal: {accbal}, Exp: 100"


@pytest.mark.asyncio
async def test_CheckFeesAggressiveSell(
        rp_logger, grpc_stub_trd_data,
        CheckOrderOnStream, GetFeeFactorForMarket,
        Limit_Order_Submit, CheckMarketAcctBal,
        GetTxfrBalListFromEBus, GetMarketData,
        CheckTrade, EBusGetAllEvents, EndLiqMonAuct,
        GetMarketAcctBal, FindTradeInEventBus,
        CheckMarketData, GetInfraAccountBal,
        CheckBalTransfers):
    """
    Aggressive Sell order trade causes Seller to pay Fees.
    """
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = GetFeeFactorForMarket(
        pytest.MarketID_Enacted)
    rp_logger.info("Step0. Calculate expected fees for the market/order")
    smkrFee = math.ceil(float(pytest.Mfee * 100000 * 5))
    sinfraFee = math.ceil(float(pytest.Ifee * 100000 * 5))
    sliqFee = math.ceil(float(pytest.Lfee * 100000 * 5))
    evtBusTypeList = [conftest.busEventTypeDict.get('Txfer')['Val'],
                      conftest.busEventTypeDict.get('Trade')['Val'],
                      conftest.busEventTypeDict.get('Trade')['Val'],
                      conftest.busEventTypeDict.get('MarketData')['Val'],
                      conftest.busEventTypeDict.get('Account')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15)
    rp_logger.info("Step1. Place Limit Buy order 5@100000 on the "
                   "newly Enacted market")
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=100000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    rp_logger.info("Step2. Place Limit Sell order 5@100000 on the "
                   "newly Enacted market in Cont. trading mode")
    infraFeeAccBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    evtBusTypeList = [conftest.busEventTypeDict.get('Order')['Val']]
    ebus_ord = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList,
        tmout=5)
    ord_ref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                 size=5,
                                 price=100000,
                                 side='Sell',
                                 trader=traders[1],
                                 tforce='GTC')
    rp_logger.info("Step3. Check the orders are matched")
    ordEvts = EBusGetAllEvents(ebus_ord)
    ord_id = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                                trader=traders[1], size=5,
                                price=100000,
                                status='Filled',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit',
                                ebusOrdList=ordEvts)
    assert ord_id is not None
    allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    rp_logger.info("Step4. Check MakerFee amt paid into account via stream")
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[1]],
        toAcct=conftest.walletsPubKeys[traders[1]])
    assert ((conftest.txferTypeDict.get('PayMakerFee')['Name'],
             smkrFee) in txfrList)
    rp_logger.info("Step5. Check MakerFee amt received into "
                   "account via stream")
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[0]],
        toAcct=conftest.walletsPubKeys[traders[0]])
    assert ((conftest.txferTypeDict.get('RecMakerFee')['Name'],
             smkrFee) in txfrList)
    rp_logger.info("Step6. Check trade/fees are for the Aggressive Sell order")
    assert FindTradeInEventBus(
        allEvents, sOrdId=ord_id, buyer=traders[0],
        seller=traders[1],
        price=100000, size=5, smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee)
    rp_logger.info("Step7. Check Infrastructure acc bal updated")
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    infraFeeAccBal += sinfraFee
    assert infrBal == infraFeeAccBal, \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infraFeeAccBal, infrBal)
    rp_logger.info("Step8. Check Liquidity acc bal updated")
    # liqFeeAccBal += sliqFee
    CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance=150000)
    lpPartyList = GetMarketData(pytest.MarketID_Enacted, 'liqProviderParties')
    assert lpPartyList != [], \
        f"No LP party for market: {pytest.MarketID_Enacted}"
    # txfrList = GetTxfrBalListFromEBus(
    #     allEvents,
    #     toAcct=lpPartyList[0])
    # lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'],
    #                  sliqFee)]
    # txfrFList = [x in txfrList for x in lfeedistList]
    # assert any(txfrFList), f"No liq. fee distrib for party: {lpPartyList[0]}"
    rp_logger.info("Step9. Check markPrice and openInterest updated")
    CheckMarketData(marketId=pytest.MarketID_Enacted,
                    markPrice=100000,
                    openInterest=10)


@pytest.mark.asyncio
async def test_CheckFeesAggressiveBuy(rp_logger, grpc_stub_trd_data,
                                      CheckBalTransfers, CheckOrderOnStream,
                                      Limit_Order_Submit, GetMarketAcctBal,
                                      GetTxfrBalListFromEBus, GetMarketData,
                                      GetFeeFactorForMarket, EBusGetAllEvents,
                                      GetInfraAccountBal, FindTradeInEventBus,
                                      CheckMarketAcctBal, CheckMarketData,
                                      ):
    """
    Aggressive Buy order trade causes Buyer to pay Fees.
    """
    infraFeeAccBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    # oi = GetMarketData(pytest.MarketID_Enacted, 'openInterest')
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = GetFeeFactorForMarket(
        pytest.MarketID_Enacted)
    rp_logger.info("Step0. Calculate expected fees for the market/order")
    bmkrFee = math.ceil(float(pytest.Mfee * 75000 * 6))
    binfraFee = math.ceil(float(pytest.Ifee * 75000 * 6))
    bliqFee = math.ceil(float(pytest.Lfee * 75000 * 6))
    evtBusTypeList = [conftest.busEventTypeDict.get('Txfer')['Val'],
                      conftest.busEventTypeDict.get('Trade')['Val'],
                      conftest.busEventTypeDict.get('Account')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15)

    rp_logger.info("Step1. Place Limit Sell order 6@75000 on the "
                   "newly Enacted market")
    ord_ref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                 size=6,
                                 price=75000,
                                 side='Sell',
                                 trader=traders[1],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                                trader=traders[1], size=6,
                                price=75000,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    assert ord_id is not None
    rp_logger.info("Step2. Place Limit Buy order 6@75000 on the "
                   "newly Enacted market")
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=6,
                       price=75000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC')
    allEvents = EBusGetAllEvents(ebus)
    rp_logger.info("Step3. Check MakerFee amt paid into account via stream")
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[2]],
        toAcct=conftest.walletsPubKeys[traders[2]])
    assert ((conftest.txferTypeDict.get('PayMakerFee')['Name'],
             bmkrFee) in txfrList)
    rp_logger.info("Step4. Check MakerFee amt received into "
                   "account via stream")
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[1]],
        toAcct=conftest.walletsPubKeys[traders[1]])
    assert ((conftest.txferTypeDict.get('RecMakerFee')['Name'],
             bmkrFee) in txfrList)
    rp_logger.info("Step5. Check trade/fees are for the Aggressive Buy order")
    assert FindTradeInEventBus(
        allEvents, sOrdId=ord_id, buyer=traders[2],
        seller=traders[1],
        price=75000, size=6, bmkrFee=bmkrFee,
        binfraFee=binfraFee,
        bliqFee=bliqFee)
    infraFeeAccBal += binfraFee
    rp_logger.info("Step6. Check Infrastructure acc bal updated")
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == infraFeeAccBal, \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(
            infraFeeAccBal, infrBal)
    rp_logger.info("Step7. Check Liquidity acc bal updated")
    CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance=285000)
    lpPartyList = GetMarketData(pytest.MarketID_Enacted, 'liqProviderParties')
    assert lpPartyList != [], \
        f"No LP party for market: {pytest.MarketID_Enacted}"
    # txfrList = GetTxfrBalListFromEBus(
    #     allEvents,
    #     toAcct=lpPartyList[0])
    # lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'],
    #                  bliqFee)]
    # if txfrList:
    #     txfrFList = [x in txfrList for x in lfeedistList]
    #     assert any(txfrFList),
    #     f"No liq. fee distrib for party: {lpPartyList[0]}"
    # else:
    #     assert False, f'No txfers for: {lpPartyList[0]}'
    rp_logger.info("Step8. Check markPrice and openInterest updated")
    CheckMarketData(marketId=pytest.MarketID_Enacted,
                    markPrice=75000, openInterest=16)


@pytest.mark.asyncio
async def test_MultiCloseOutTradersBuy(rp_logger, Limit_Order_Submit,
                                       Market_Order_Submit,
                                       DepositAsset,
                                       CheckTradesForParty,
                                       CheckPositionsForParty,
                                       CheckTraderAcctBal,
                                       AssertMarkPrice, EBusGetAllEvents,
                                       AssertLastTrade, grpc_stub_trd_data,
                                       wallet_create_auth, CheckMarketAcctBal,
                                       CheckNetworkOrder):
    """
    Two traders has a Long orders position.
    Other traders trade and the mark price goes below
    traders orders price. Traders must be closed out.
    """
    ruser_4 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_4, conftest.good_pass)
    conftest.walletsPubKeys[ruser_4] = pubKey
    DepositAsset(partyId=ruser_4,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    ruser_5 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_5, conftest.good_pass)
    conftest.walletsPubKeys[ruser_5] = pubKey
    DepositAsset(partyId=ruser_5,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)
    ruser_x = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_x, conftest.good_pass)
    conftest.walletsPubKeys[ruser_x] = pubKey
    DepositAsset(partyId=ruser_x,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)
    ruser_6 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_6, conftest.good_pass)
    conftest.walletsPubKeys[ruser_6] = pubKey
    DepositAsset(partyId=ruser_6,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_y = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_y, conftest.good_pass)
    conftest.walletsPubKeys[ruser_y] = pubKey
    DepositAsset(partyId=ruser_y,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_10 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_10, conftest.good_pass)
    conftest.walletsPubKeys[ruser_10] = pubKey
    DepositAsset(partyId=ruser_10,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    ruser_11 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_11, conftest.good_pass)
    conftest.walletsPubKeys[ruser_11] = pubKey
    DepositAsset(partyId=ruser_11,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)

    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=100,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted,
        size=5,
        price=100,
        side='Sell',
        trader=ruser_11,
        tforce='GTT',
        expireInSecs=120)
    time.sleep(3)
    rp_logger.info("Step1. Trade orders at markPrice 150")
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_4,
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_5,
                           tforce='GTC')
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=2,
                           price=150,
                           side='Sell',
                           trader=ruser_6,
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=2,
                           price=150,
                           side='Buy',
                           trader=ruser_x,
                           tforce='GTC')
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=2,
                           price=150,
                           side='Sell',
                           trader=ruser_y,
                           tforce='GTC')
    time.sleep(3)
    rp_logger.info("Step2. Trade orders at markPrice 120 "
                   "creating volume for traders closeout")
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=33,
                       price=120,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTC')
    Market_Order_Submit(market=pytest.MarketID_Enacted,
                        size=25,
                        side='Sell',
                        trader=ruser_11,
                        tforce='FOK')
    # allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    time.sleep(5)
    rp_logger.info("Step3. Check trade for a Liquidity sourcing trader")
    assert CheckTradesForParty(partyId=ruser_10,
                               direction='seller',
                               nettradeType='CloseOutGood'
                               ) == 1
    rp_logger.info("Step4. Check trade for a distressed trader")
    assert CheckTradesForParty(partyId=ruser_5,
                               direction='buyer',
                               nettradeType='CloseOutBad'
                               ) == 1
    rp_logger.info("Step5. Check closeout network trade")
    assert CheckNetworkOrder(partyId=ruser_5, side='Sell') == 1
    rp_logger.info("Step6. Check trade for another distressed trader")
    assert CheckTradesForParty(partyId=ruser_x,
                               direction='buyer',
                               nettradeType='CloseOutBad'
                               ) == 1
    rp_logger.info("Step7. Check another closeout network trade")
    assert CheckNetworkOrder(partyId=ruser_x, side='Sell') == 1
    rp_logger.info("Step8. Check closed out party positions are 0"
                   " and negative PnL")
    CheckPositionsForParty(ruser_5, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-104, averageEntryPrice=0)
    rp_logger.info("Step9. Check General acc bal = 0")
    CheckTraderAcctBal(ruser_5, pytest.AssetID_Enacted,
                       'General', 0)
    rp_logger.info("Step10. Check another closed out party positions are 0"
                   " and negative PnL")
    CheckPositionsForParty(ruser_x, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-104, averageEntryPrice=0)
    rp_logger.info("Step11. Check other closed out trader General acc bal = 0")
    CheckTraderAcctBal(ruser_x, pytest.AssetID_Enacted,
                       'General', 0)
    rp_logger.info("Step12. Check Insurance acc bal = 0")
    CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    rp_logger.info("Step13. Check markPrice updated")
    AssertMarkPrice(pytest.MarketID_Enacted, '120')
    rp_logger.info("Step14. Check last trade is distressed trader "
                   " closeout")
    AssertLastTrade(marketId=pytest.MarketID_Enacted,
                    price='120',
                    buyer='network',
                    seller=ruser_x,
                    size='4')


def test_RejectedGTT_InsufficientFees(CheckOrderOnStream,
                                      DepositAsset,
                                      GetPartyAccountBal,
                                      wallet_create_auth,
                                      Limit_Order_Submit):
    """
    User submits a GTT order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    """

    ruser_a = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_a,
                                conftest.good_pass)
    DepositAsset(partyId=ruser_a,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000)
    # bal = GetPartyAccountBal(
    #     ruser_a, 'General',
    #     pytest.AssetID_Enacted)
    # time.sleep(10)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=20,
                                   price=100, side='Buy',
                                   trader=ruser_a,
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=ruser_a,
                              size=20,
                              price=100,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit'
                              ) is not None

    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=578)
    # bal = GetPartyAccountBal(
    #     ruser, 'General', pytest.AssetID_Enacted)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=19,
                                   price=100, side='Sell',
                                   trader=ruser,
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=ruser,
                              size=19,
                              price=100,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              reason='InsufficientFeeFunds'
                              ) is not None


def test_PartiallyFilledGTC(rp_logger,
                            CheckOrderOnStream,
                            Limit_Order_Submit,
                            AssertMarkPrice):
    """
    Submits a GTC order which get PartiallyFilled(Active).
    markPrice is being updated.
    """
    rp_logger.info("Step1. Submit order: Buy 3@3000")
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=3,
                                   price=3000,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=3,
                              price=3000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    rp_logger.info("Step2. Submit order: Sell 2@3000")
    Limit_Order_Submit(market=pytest.MarketID_Enacted, size=2, price=3000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=3,
                              price=3000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    time.sleep(4)
    rp_logger.info("Step3. Check markPrice = 3000")
    AssertMarkPrice(pytest.MarketID_Enacted, '3000')


def test_ExpiredGTTOrder(rp_logger, CheckOrderOnStream, Limit_Order_Submit,
                         AssertMarkPrice, Get_Order_ById, Verify_Order):
    """
    Submit GTT order which Expires without
    being fully Filled. markPrice is not updated.
    """
    rp_logger.info("Step1. Submit GTT 5 sec order: Sell 30@3500")
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=30, price=3500,
                                   side='Sell',
                                   trader=traders[2],
                                   tforce='GTT',
                                   expireInSecs=5)
    ord_id = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                                trader=traders[2],
                                size=30,
                                price=3500,
                                status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTT',
                                ordtype='Limit')
    time.sleep(5)
    rp_logger.info("Step2. After 5 secs "
                   " order expires check markPrice remains 3000")
    AssertMarkPrice(pytest.MarketID_Enacted, '3000')
    rp_logger.info("Step3. Check the state of the Expired order"
                   "and that it hasn't traded any volume")
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[2],
                 size='30',
                 price='3500',
                 remaining='30',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='Limit')


def test_RejectedGTT_MarginCheckFail(rp_logger, CheckOrderOnStream,
                                     Limit_Order_Submit):
    """
    User submits a GTT order where size and price
    are too big causing Margin Check Failure.
    Order status is set to Rejected.
    """
    rp_logger.info("Step1. Submit Order with huge price and size")
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=500000000000,
                                   price=220000, side='Buy',
                                   trader=traders[2],
                                   tforce='GTT',
                                   expireInSecs=120)
    rp_logger.info("Step2. Check Order is Rejected"
                   " with Margin Check Failire")
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[2],
                              size=500000000000,
                              price=220000,
                              status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit',
                              reason='MarginCheckFailed'
                              ) is not None


@pytest.mark.parametrize(
    'order_param',
    ([2, 150, 'Buy', traders[0], 'IOC'],
     [6, 170, 'Buy', traders[1], 'GTC'],
     [2, 160, 'Buy', traders[2], 'FOK']),
    indirect=True
)
def test_GetOrderByMarketAndId(rp_logger,
                               Limit_Order_Submit,
                               grpc_stub_trd_data,
                               CheckOrderOnStream,
                               order_param,
                               OrderHasAllFields):
    """
    Submit GTC order.
    Retrieve order using OrderByMarketID
    and check fields and values.
    """

    rp_logger.info("Step1. Submit a Limit Order")
    ord_ref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4])
    rp_logger.info("Step2. Check Order received on stream")
    ord_id = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                                trader=order_param[3],
                                size=order_param[0],
                                price=order_param[1],
                                ordRef=ord_ref,
                                tforce=order_param[4],
                                ordtype='Limit')
    rp_logger.info("Step3. Fetch Order by Market and ID Request")
    request = trd.OrderByMarketAndIDRequest(
        market_id=pytest.MarketID_Enacted,
        order_id=ord_id)
    response = grpc_stub_trd_data.OrderByMarketAndID(request)
    order = json.loads(
        MessageToJson(response,
                      including_default_value_fields=True))
    rp_logger.info("Step4. Check all order fields present in response")
    OrderHasAllFields(order)


def test_OrdersByMarket(rp_logger,
                        grpc_stub_trd,
                        grpc_stub_trd_data,
                        OrderListHasAllFields):
    """
    Retrieves all the orders for the Market.
    Checks that all of the order fields are
    present.
    """
    rp_logger.info("Step1. Call OrdersByMarketRequest for single market")
    request = trd.OrdersByMarketRequest(market_id=pytest.MarketID_Enacted)
    response = grpc_stub_trd_data.OrdersByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    rp_logger.info(
        "Step2. Go through the list of all orders, check all fields present")
    assert len(jsons['orders']) > 0
    for i in range(0, len(jsons['orders'])):
        OrderListHasAllFields(jsons['orders'][i])


@pytest.mark.parametrize(
    'order_param',
    ([2, 120, 'Buy', traders[0], 'IOC'],
     [6, 130, 'Buy', traders[1], 'GTC'],
     [2, 140, 'Buy', traders[2], 'FOK']),
    indirect=True
)
def test_OrdersByPartyId(rp_logger, Limit_Order_Submit,
                         grpc_stub_trd_data,
                         order_param,
                         OrderListHasAllFields):
    """
    Check that orders belong to the given
    PartyId using OrdersByParty.
    """
    rp_logger.info("Step1. Submit Limit order")
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    rp_logger.info("Step2. Retrieve the order by party")
    request = trd.OrdersByPartyRequest(
        party_id=conftest.walletsPubKeys[order_param[3]])
    response = grpc_stub_trd_data.OrdersByParty(request)
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    rp_logger.info("Step3. Check data structure of the orders")
    assert len(jsons['orders']) > 0
    for i in range(0, len(jsons['orders'])):
        OrderListHasAllFields(jsons['orders'][i])


def test_StoppedFOK_NonMatch(
        rp_logger, Market_Order_Submit, CheckOrderOnStream):
    """
    User submits FOK Market order which is not matched
    immediately. Order is Stopped.
    """
    rp_logger.info("Step1. Submit Market FOK order")
    ord_ref = Market_Order_Submit(market=pytest.MarketID_Enacted, size=50,
                                  side='Buy',
                                  trader=traders[0],
                                  tforce='FOK')
    rp_logger.info("Step2. Order doesn't Fills and it's Stopped")
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              ordRef=ord_ref,
                              size=50,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None


def test_StoppedFOK_MatchPartially(
        rp_logger, Market_Order_Submit, Limit_Order_Submit,
        CheckOrderOnStream, GetMarkPrice, AssertMarkPrice):
    """
    User submits FOK Market order which is matched
    partially by another order. Order is Stopped.
    """
    mprice = GetMarkPrice(pytest.MarketID_Enacted)
    rp_logger.info("Step1. Submit Limit Buy GTC order")
    Limit_Order_Submit(market=pytest.MarketID_Enacted, size=15,
                       price=11,
                       side='Buy',
                       trader=traders[2],
                       tforce='GTC')
    rp_logger.info("Step2. Submit Market Sell FOK order")
    ord_ref = Market_Order_Submit(market=pytest.MarketID_Enacted, size=800,
                                  side='Sell',
                                  trader=traders[1],
                                  tforce='FOK')
    rp_logger.info("Step3. Check Market Sell FOK order is Stopped")
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[1],
                              ordRef=ord_ref,
                              size=800,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None
    time.sleep(3)
    rp_logger.info("Step4. Check markPrice is unchanged")
    AssertMarkPrice(pytest.MarketID_Enacted, mprice)


def test_FilledIOCOrder(rp_logger, CheckOrderOnStream, Limit_Order_Submit,
                        CheckTradeByOrderId, AssertMarkPrice):
    """
    User submits IOC Market order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """
    rp_logger.info("Step1. Submit Market Sell IOC order")
    ord_ref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                 size=1,
                                 price=3000, side='Sell',
                                 trader=traders[2],
                                 tforce='IOC')
    rp_logger.info("Step2. Check IOC order is Filled")
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=traders[2],
                               status='Filled',
                               tforce='IOC',
                               ordtype='Limit',
                               ordRef=ord_ref, size=1)
    rp_logger.info("Step3. Check IOC order has traded")
    time.sleep(2)
    assert CheckTradeByOrderId(
        direction='sell',
        orderId=ordId,
        buyer=traders[0],
        seller=traders[2],
        price='3000',
        size='1'
    ) is not None
    rp_logger.info("Step4. Check markPrice is updated")
    AssertMarkPrice(pytest.MarketID_Enacted, '3000')


def test_CancelGTCOrder(rp_logger, Limit_Order_Submit, CheckOrderOnStream,
                        Cancel_Order):
    """
    User Submits a GTC order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    rp_logger.info("Step1. Submit Limit Buy GTC order")
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=traders[0],
                               size=19,
                               price=25, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    rp_logger.info("Step2. Cancel GTC order")
    Cancel_Order(market=pytest.MarketID_Enacted,
                 trader=traders[0], orderId=ordId)
    rp_logger.info("Step3. Check status = Cancelled for the GTC order")
    CheckOrderOnStream(market=pytest.MarketID_Enacted,
                       trader=traders[0],
                       size=19,
                       price=25,
                       status='Cancelled',
                       ordRef=ord_ref_1,
                       tforce='GTC',
                       ordtype='Limit',
                       )


# def test_CancelGTTOrder(rp_logger, CheckOrderOnStream, Limit_Order_Submit,
#                         Cancel_Order):
#     """
#     User Submits a GTT order.
#     Order is Active before being Cancelled.
#     Order status is set to Cancelled.
#     """
#     rp_logger.info("Step1. Submit GTT order")
#     ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=10,
#                                    price=400, side='Sell',
#                                    trader=traders[2],
#                                    tforce='GTT',
#                                    expireInSecs=120)
#     ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
#                                trader=traders[2],
#                                size=10,
#                                price=400, status='Active',
#                                ordRef=ord_ref_1,
#                                tforce='GTT',
#                                ordtype='Limit')
#     assert isinstance(ordId, str)
#     time.sleep(2)
#     rp_logger.info("Step2. Cancel GTT order")
#     Cancel_Order(market=pytest.MarketID_Enacted,
#                  trader=traders[2], orderId=ordId)
#     rp_logger.info("Step3. Check status = Cancelled for the GTT order")
#     assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
#                               trader=traders[2],
#                               size=10,
#                               price=400, status='Cancelled',
#                               ordRef=ord_ref_1,
#                               tforce='GTT',
#                               ordtype='Limit')


def test_WashGTTOrder(rp_logger, Limit_Order_Submit,
                      CheckOrderOnStream,
                      Get_Order_ByRef,
                      Verify_Order):
    """
    Trader submits both Buy and Sell order
    trying to create a Wash Trade.
    Second Sell order is Stopped.
    """
    rp_logger.info("Step1. Trader A submits Buy Order 5@10000")
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=5,
                                   price=10000,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=5,
                              price=10000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    rp_logger.info("Step2. Trader A submits Sell Order 5@10000 - wash trade")
    ord_ref_2 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=5,
                                   price=10000, side='Sell',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    rp_logger.info("Step3. Checks Sell order is Rejected for SelfTrading")
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=5,
                              price=10000,
                              status='Stopped',
                              ordRef=ord_ref_2,
                              reason='SelfTrading',
                              tforce='GTT',
                              ordtype='Limit') is not None
    rp_logger.info("Step3. Checks Buy order is still Active")
    order = Get_Order_ByRef(ord_ref_1)
    print(order)
    Verify_Order(order,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[0],
                 size='5',
                 price='10000',
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')


def test_AmendSizeIncreaseGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                   rp_logger, Amend_Order,
                                   Get_Order_ById,
                                   Verify_Order):
    """
    Trader submits Buy GTC order.
    Trader amends order by increasing its size.
    Result: Order has a new bigger Size
    """
    rp_logger.info("Step1. Trader submits Buy Order 21@22")
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                                trader=traders[0],
                                size=21,
                                price=22, status='Active',
                                ordRef=ord_ref_1,
                                tforce='GTC',
                                ordtype='Limit')
    rp_logger.info("Step2. Trader amends the order by increasing"
                   "the order size by 5")
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                sizeDelta=5)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=26,
                              price=22, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit',
                              amendVer='2') is not None
    rp_logger.info("Step3. Order is stored with the new size")
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[0],
                 size='26',
                 price='22',
                 remaining='26',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


@pytest.mark.asyncio
async def test_OpenAuction_Trade(
        grpc_stub_trd_data, EBusGetAllEvents,
        CheckOrderOnStream, rp_logger,
        Limit_Order_Submit, FindTradeInEventBus,
        GetMarkPrice, NewMarket,
        CheckMarketAcctBal,
        CheckOrdersAfterAuctionEnd,
        GetInfraAccountBal, CalcAssertTargetStakeForMarket):
    """
    Orders during the Opening Auctions that have
    uncrossed generate the trades
    """
    rp_logger.info("Step1. Check Infra account balance ")
    infrabal = GetInfraAccountBal(pytest.AssetID_Enacted)
    rp_logger.info("Step2. Create new market")
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        enactTimeOffset=30, state='Passed',
        assetId=pytest.AssetID_Enacted)
    evtBusTypeList = [conftest.busEventTypeDict.get('Trade')['Val'],
                      conftest.busEventTypeDict.get('RiskFactor')['Val'],
                      conftest.busEventTypeDict.get('MarketData')['Val']
                      ]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=32)
    rp_logger.info("Step3. Get markPrice")
    oref = Limit_Order_Submit(market=marketId,
                              size=5,
                              price=9000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    assert CheckOrderOnStream(market=marketId,
                              trader=traders[0],
                              size=5,
                              price=9000,
                              status='Active',
                              ordRef=oref,
                              tforce='GFA',
                              ordtype='Limit') is not None
    Limit_Order_Submit(
        market=marketId, size=5, side='Sell',
        price=9000,
        trader=traders[1],
        tforce='GFA')

    oref = Limit_Order_Submit(market=marketId,
                              size=4,
                              price=8000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id_1 = CheckOrderOnStream(market=marketId,
                                  trader=traders[0],
                                  size=4,
                                  price=8000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')
    oref_1 = Limit_Order_Submit(
        market=marketId, size=4, side='Sell',
        price=8000,
        trader=traders[1],
        tforce='GFA')
    ord_id_2 = CheckOrderOnStream(market=marketId,
                                  trader=traders[1],
                                  size=4,
                                  price=8000,
                                  status='Active',
                                  ordRef=oref_1,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(market=marketId,
                       size=4, price=3000,
                       side='Buy',
                       trader=traders[2],
                       tforce='GFA',
                       )

    oref = Limit_Order_Submit(market=marketId,
                              size=3,
                              price=3000,
                              side='Sell',
                              trader=traders[1],
                              tforce='GFA')
    ord_id_3 = CheckOrderOnStream(market=marketId,
                                  trader=traders[1],
                                  size=3,
                                  price=3000,
                                  status='Active',
                                  ordRef=oref,
                                  tforce='GFA',
                                  ordtype='Limit')
    Limit_Order_Submit(market=marketId,
                       size=10,
                       price=1950,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC',
                       )
    Limit_Order_Submit(market=marketId,
                       size=20,
                       price=15900,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC',
                       )
    allEvents = EBusGetAllEvents(ebus)
    assert FindTradeInEventBus(
        allEvents, sOrdId=ord_id_3, buyer=traders[0],
        seller=traders[1],
        price=8000, size=3)
    assert FindTradeInEventBus(
        allEvents, sOrdId=ord_id_2, buyer=traders[0],
        seller=traders[1],
        price=8000, size=2)
    assert FindTradeInEventBus(
        allEvents, bOrdId=ord_id_1, buyer=traders[0],
        seller=traders[1],
        price=8000, size=2)
    CheckOrdersAfterAuctionEnd(marketId)
    assert GetInfraAccountBal(pytest.AssetID_Enacted) == infrabal
    CheckMarketAcctBal(marketId=marketId,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    CheckMarketAcctBal(marketId=marketId,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='0')
    CalcAssertTargetStakeForMarket(
        busEvents=allEvents,
        marketId=marketId)


def test_SubmitGFNGTTOrder(rp_logger, CheckOrderOnStream, Limit_Order_Submit,
                           AssertMarkPrice, GetMarkPrice):
    """
    User submits a GFN and GTT orders that will not match.
    """
    rp_logger.info("Step1. Submit Limit Order of type GFN")
    ord_ref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                 size=5,
                                 price=12500,
                                 side='Buy',
                                 trader=traders[0],
                                 tforce='GFN')
    rp_logger.info("Step2. Check order received on stream")
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=5,
                              price=12500,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GFN',
                              ordtype='Limit') is not None

    ord_ref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                 size=10,
                                 price=13000,
                                 side='Sell',
                                 trader=traders[1],
                                 tforce='GTT',
                                 expireInSecs=150)
    rp_logger.info("Step3. Check order received on stream")
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[1],
                              size=10,
                              price=13000,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GTT',
                              ordtype='Limit') is not None


@pytest.mark.parametrize(
    'order_param',
    ([2, 'Buy', traders[0], 'GTC', 'midPrice', -5, 'midPrice'],
     [6, 'Buy', traders[1], 'GTC', 'bestBidPrice', -2,
      'bestStaticBidPrice'],
     [2, 'Sell', traders[2], 'GTT', 'bestOfferPrice',
      3, 'bestStaticOfferPrice']),
    indirect=True
)
def test_SubmitPeggedOrders(rp_logger,
                            Pegged_Order_Submit, CheckOrderOnStream,
                            order_param, GetMarketData):
    """
    Submits different types of Pegged orders and check that
    they are Active.
    """
    expireAt = None
    if order_param[3] == 'GTT':
        expireAt = 60
    ref = int(GetMarketData(pytest.MarketID_Enacted,
                            marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    rp_logger.info("Step1. Submit {} Pegged Order ".format(order_param[3]))
    oref = Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               expireInSecs=expireAt)
    rp_logger.info("Step1. Check {} Pegged Order is Active".format(
        order_param[3]))
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              price=expectedPrice,
                              status='Active',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              pegOrdRef=order_param[4],
                              pegOrdOff=order_param[5]) is not None


@pytest.mark.asyncio
async def test_LiqProviderSubmission(
        grpc_stub_trd_data,
        DepositAsset, WaitUpdatePartyAccountBal,
        Limit_Order_Submit, GetTxfrBalListFromEBus,
        NewMarket, EndOpenAuction, EndAuction,
        wallet_create_auth, EBusGetAllEvents,
        CalcAssertTargetStakeForMarket, ProvideLiquidity, GetLiqProvOrders,
        GetLPResponseData, GetPartyAccountBal
):
    """
    Liquidity is provided by the party during an
    Opening Auction.
    LP orders are created and submission is Active,
    when market is in Cont. trading.
    """
    # evtBusTypeList = [
    #     conftest.busEventTypeDict.get('Auction')['Val'],
    #     conftest.busEventTypeDict.get('Account')['Val'],
    #     conftest.busEventTypeDict.get('Order')['Val'],
    #     conftest.busEventTypeDict.get('RiskFactor')['Val'],
    #     conftest.busEventTypeDict.get('MarketData')['Val'],
    #     conftest.busEventTypeDict.get('MarketCreated')['Val'],
    #     conftest.busEventTypeDict.get(
    #         'LiqProvision')['Val'],
    #     conftest.busEventTypeDict.get('Txfer')['Val']]
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    conftest.walletsPubKeys[ruser] = pubKey
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=50000000)
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=40)

    liqProvDict = dict()
    liqProvDict['provider'] = ruser
    liqProvDict['commitment'] = 26000
    liqProvDict['fee'] = '0.01'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -5],
                             [7, 'midPrice', -5]]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 5],
                            [5, 'midPrice', 5]]
    newMarketId = await NewMarket(
        proposer=traders[2], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=20.0,
        enactTimeOffset=20, state='Passed',
        liqProv=liqProvDict)
    EndOpenAuction(newMarketId, traders)
    EndAuction(newMarketId, traders, bestBid=100, bestAsk=300)
    # allevts = EBusGetAllEvents(ebus)
    # print(allevts)
    lp = GetLiqProvOrders(partyId=ruser, marketId=newMarketId)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
    assert len(lpdict.get('buys')) == len(lpdict.get('sells')) == 2
    # check marketValue proxy
    # ts = CalcAssertTargetStakeForMarket(
    #     busEvents=allevts,
    #     marketId=newMarketId)
    WaitUpdatePartyAccountBal(party=ruser, accType='Margin',
                              assetId=pytest.AssetID_Enacted,
                              expbal=20956917)
    WaitUpdatePartyAccountBal(party=ruser, accType='General',
                              assetId=pytest.AssetID_Enacted,
                              expbal=29017083)
    assert GetPartyAccountBal(
        ruser, 'Bond', pytest.AssetID_Enacted,
        marketId=newMarketId) == '26000'


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', 'GTC', 'bestBidPrice',
     -20, 'bestStaticBidPrice',
     1, 'Sell', 'GTC', 'bestOfferPrice',
     10, 'bestStaticOfferPrice'),
],
                         indirect=True)
def test_BulkCancelActivePeggedForTrader(
        Pegged_Order_Submit, Verify_Order, GetMarketData,
        Get_Order_ById, CheckOrderOnStream, grpc_stub_trd_data,
        order_param, Limit_Order_Submit, DepositAsset,
        wallet_create_auth, Cancel_Order, GetOrdersByParty):
    """
    Bulk Cancel large number of Active Pegged orders for a
    specific trader.
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=900000)
    ref = int(GetMarketData(pytest.MarketID_Enacted,
                            marketData=order_param[5]))
    if ref < 200:
        if order_param[3] == 'midPrice' or order_param[3] == 'bestBidPrice':
            Limit_Order_Submit(market=pytest.MarketID_Enacted,
                               size=20,
                               price=1000 + order_param[4],
                               side=order_param[1],
                               trader=traders[1],
                               tforce='GTC',
                               )
        Limit_Order_Submit(market=pytest.MarketID_Enacted,
                           size=20,
                           price=1000 - order_param[4],
                           side='Sell',
                           trader=traders[2],
                           tforce='GTC',
                           )
        time.sleep(2)
    for i in range(0, 2):
        oref = Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=order_param[0],
                                   side=order_param[1],
                                   trader=ruser,
                                   tforce=order_param[2],
                                   pegRef=order_param[3],
                                   pegOffset=order_param[4]
                                   )
        CheckOrderOnStream(market=pytest.MarketID_Enacted,
                           trader=ruser,
                           size=order_param[0],
                           side=order_param[1],
                           status='Active',
                           ordRef=oref,
                           tforce=order_param[2],
                           ordtype='Limit',
                           )
        oref = Pegged_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=order_param[6],
                                   side=order_param[7],
                                   trader=ruser,
                                   tforce=order_param[8],
                                   pegRef=order_param[9],
                                   pegOffset=order_param[10]
                                   )
        CheckOrderOnStream(market=pytest.MarketID_Enacted,
                           trader=ruser,
                           size=order_param[6],
                           side=order_param[7],
                           status='Active',
                           ordRef=oref,
                           tforce=order_param[8],
                           ordtype='Limit',
                           )
    Cancel_Order(trader=ruser)
    time.sleep(6)
    jsons = GetOrdersByParty(ruser)
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] == conftest.statusDict.get(
            'Cancelled')['Name'] or jsons['orders'][i]['status'] == \
               conftest.statusDict.get('Stopped')['Name']
    request = trd.PositionsByPartyRequest(
        party_id=pubKey)
    response = grpc_stub_trd_data.PositionsByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    # assert (abs(int(jsons['positions'][0]['openVolume'])) == 0)
    # assert (abs(int(jsons['positions'][0]['unrealisedPnl'])) == 0)
    # assert (abs(int(jsons['positions'][0]['realisedPnl'])) == 0)
    # assert (int(jsons['positions'][0]['averageEntryPrice']) == 0)
    request = trd.PartyAccountsRequest(
        party_id=pubKey)
    response = grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        i = 0
        # print(jsons['accounts'])
        for i in range(0, len(jsons['accounts'])):
            if 'type' in jsons['accounts'][i]:
                if jsons['accounts'][i]['type'] == 'GENERAL' and (
                        jsons['accounts'][i]['asset']
                        == pytest.AssetID_Enacted):
                    assert 900000 == \
                           int(jsons['accounts'][i]['balance'])
                elif jsons['accounts'][i]['type'] == 'MARGIN':
                    assert 0 == int(jsons['accounts'][i]['balance']), \
                        "Margin not set to 0"
    else:
        assert False

import binascii
import json
import os
import pytest
import time
import asyncio
from google.protobuf.json_format import MessageToJson
from concurrent.futures import ThreadPoolExecutor

from CoreTesting import conftest
from proto.api import trading as trd

_executor = ThreadPoolExecutor(20)

tradersBTCBal = {}
traders = []
for n in range(8):
    traders.append(conftest.stringRand(10))


def pytest_configure():
    pytest.AssetID_Enacted = None,
    pytest.MrktID_Enacted = None,
    pytest.MrktID_1_Enacted = None,
    pytest.ProposalID_Enacted = None


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(
        rp_logger, grpc_stub_trd_data,
        grpc_stub_trd,
        wallet_create_auth, NewAsset,
        NewMarket, DepositAsset, CheckMarketData,
        NewBuiltInAsset_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        Vote_Registered_Proposal, EBusCheckAuctionEnd,
        NewMarket_Proposal_Chain_Submission,
        CheckFinalProposalState, Limit_Order_Submit):
    for trader in traders[:3]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        print(trader, "- ", pubKey)
        # ENACTED Asset
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])

    # Enacted Market
    pytest.MrktID_Enacted = await NewMarket(
        proposer=traders[0], voter=traders[1],
        assetId=pytest.AssetID_Enacted)
    # Enacted Market 1
    pytest.MrktID_1_Enacted = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted)
    # pytest.ProposalID_Enacted = prop_id
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        print(trader, ' - ', pubKey)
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
    evtBusTypeList = [
        conftest.busEventTypeDict.get('Auction')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=6)
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=5,
                       price=1000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=5,
                       price=1000,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=1,
                       price=900,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=1,
                       price=2500,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    assert EBusCheckAuctionEnd(ebus, marketId=pytest.MrktID_1_Enacted) is True
    CheckMarketData(marketId=pytest.MrktID_1_Enacted, state='Continuous')
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=1,
                       price=900,
                       side='Sell',
                       trader=traders[1],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=1,
                       price=2500,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    conftest.walletsPubKeys[traders[6]] = \
        binascii.hexlify(os.urandom(32)).decode('utf-8')


def test_CancelGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                        Cancel_Order):
    """
    User Submits a GTC order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=19,
                                   price=25, side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[5],
                               size=19,
                               price=25, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[5], orderId=ordId)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[5],
                              size=19,
                              price=25, status='Cancelled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') == ordId


def test_CancelGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Cancel_Order):
    """
    User Submits a GTT order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=10,
                                   price=40, side='Sell',
                                   trader=traders[5],
                                   tforce='GTT',
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[5],
                               size=10,
                               price=40, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[5], orderId=ordId)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[5],
                              size=10,
                              price=40, status='Cancelled',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') == ordId


def test_CancelCancelledOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById,
                              ):
    """
    User Submits a GTT order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    User Cancels the order for the second time.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=10,
                                   price=40, side='Sell',
                                   trader=traders[5],
                                   tforce='GTT',
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[5],
                               size=10,
                               price=40, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[5], orderId=ordId)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[5],
                              size=10,
                              price=40, status='Cancelled',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') == ordId
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[5], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusDict['Cancelled']['Name']


def test_CancelPartiallyFilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                       Market_Order_Submit, Cancel_Order,
                                       Get_Order_ById):
    """
    User Submits IOC order that is PartiallyFilled.
    User attempts to Cancel IOC order and it fails.
    """
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5, price=41,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted, size=6,
                                  side='Buy', trader=traders[3],
                                  tforce='IOC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[3],
                               ordRef=ord_ref, size=6,
                               status='PartiallyFilled',
                               tforce='IOC',
                               ordtype='Market')
    time.sleep(2)
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[3], orderId=ordId)
    time.sleep(1)
    response = Get_Order_ById(ordId)
    assert response.get('status') == \
           conftest.statusDict['PartiallyFilled']['Name']


def test_CancelPartiallyFilledGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                                       Cancel_Order, Market_Order_Submit,
                                       ):
    """
    User Submits a GTC order.
    Order is PartiallyFilled by another order.
    User successfully cancels GTC order.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=30,
                                 price=25, side='Buy',
                                 trader=traders[0],
                                 tforce='GTC')
    Market_Order_Submit(market=pytest.MrktID_Enacted, size=20, side='Sell',
                        trader=traders[1],
                        tforce='IOC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted, trader=traders[0],
                               size=30,
                               price=25,
                               status='Active',
                               ordRef=ord_ref,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[0], orderId=ordId)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=30,
                              price=25,
                              status='Cancelled',
                              ordRef=ord_ref,
                              tforce='GTC',
                              ordtype='Limit',
                              ) == ordId
    # time.sleep(2)
    # response = Get_Order_ById(ordId)
    # assert response.get('status') == conftest.statusDict['Cancelled']


def test_CancelFilledGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById):
    """
    User Submits a GTC order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=10, price=40,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[3], size=10,
                              price=40,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=21, price=40, side='Sell',
                       trader=traders[4],
                       tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[3],
                               size=10,
                               price=40,
                               status='Filled',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[3], orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusDict['Filled']['Name']


def test_CancelFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById):
    """
    User Submits a GTT order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=41,
                                   price=25,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[3],
                              size=41,
                              price=25, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=41, price=25, side='Sell',
                       trader=traders[4],
                       tforce='GTT',
                       expireInSecs=120)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[3],
                               size=41,
                               price=25, status='Filled',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[3], orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusDict['Filled']['Name']


def test_CancelFilledIOC(CheckOrderOnStream, Limit_Order_Submit,
                         Market_Order_Submit,
                         Cancel_Order, Get_Order_ById):
    """
    User Submits an IOC order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                       price=41,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                  size=5,
                                  side='Buy',
                                  trader=traders[3],
                                  tforce='IOC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[3],
                               ordRef=ord_ref,
                               size=5,
                               status='Filled',
                               tforce='IOC',
                               ordtype='Market')
    assert isinstance(ordId, str)
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[3], orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusDict['Filled']['Name']


def test_CancelFilledFOKOrder(Market_Order_Submit, Limit_Order_Submit,
                              CheckOrderOnStream,
                              Cancel_Order, Get_Order_ById):
    """
    User Submits a FOK order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=50, price=42,
                       side='Buy',
                       trader=traders[3],
                       tforce='GTC')
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted, size=15,
                                  side='Sell', trader=traders[4],
                                  tforce='FOK')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[4],
                               ordRef=ord_ref,
                               size=15,
                               status='Filled',
                               tforce='FOK',
                               ordtype='Market')
    assert isinstance(ordId, str)
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[4], orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusDict['Filled']['Name']


def test_CancelStoppedIOC(CheckOrderOnStream, Market_Order_Submit,
                          Cancel_Order, Get_Order_ById):
    """
    User Submits a IOC order that is not Filled.
    User is unable to Cancel Stopped order.
    """
    ord_ref = Market_Order_Submit(market=pytest.MrktID_Enacted, size=100,
                                  side='Buy',
                                  trader=traders[0],
                                  tforce='IOC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[0],
                               ordRef=ord_ref,
                               size=100,
                               status='Stopped',
                               tforce='IOC',
                               ordtype='Market')
    time.sleep(2)
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[0],
                 orderId=ordId)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusDict['Stopped']['Name']


def test_CancelExpiredGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                               Cancel_Order,
                               Get_Order_ById):
    """
    User Submits a GTT order that expires.
    User is unable to Cancel Expired order.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=300, price=40,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=4)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=300,
                              price=40,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[0],
                               size=300,
                               price=40,
                               status='Expired',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[0], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusDict['Expired']['Name']


def test_CancelInvalidOrderId(Cancel_Order,
                              Get_Order_ById):
    """
    User is unable to Cancel order with Invalid Id.
    """
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[4],
                 orderId="V1234001877-0000000118")
    time.sleep(3)
    response = Get_Order_ById("V1234001877-0000000118")
    assert 'order not found' in str(response)


def test_CancelAllParamsInvalid(Cancel_Order, Get_Order_ById):
    """
    User is unable to Cancel order with Invalid Id and Party Id.
    """
    print(traders[6])
    Cancel_Order(market=conftest.stringRand(10),
                 trader=traders[6],
                 orderId="V1234001877-0000000118",
                 )
    time.sleep(3)
    response = Get_Order_ById("V1234001877-0000000118")
    assert 'order not found' in str(response)


def test_CancelIncorrectMarketId(Limit_Order_Submit,
                                 CheckOrderOnStream,
                                 Cancel_Order, Get_Order_ById):
    """
    User is unable to Cancel order using wrong Market ID.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[0],
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(
        market=pytest.MrktID_1_Enacted, trader=traders[0], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusDict['Active']['Name']


def test_CancelIncorrectPartyId(Limit_Order_Submit,
                                CheckOrderOnStream,
                                Cancel_Order, Get_Order_ById):
    """
    User is unable to Cancel order using different Party ID.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[0],
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[1], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusDict['Active']['Name']


def test_CheckPositionsAccountsForCancelledOrders(grpc_stub_trd_data):
    """
    Checks that the positions and
    """
    request = trd.PositionsByPartyRequest(
        party_id=conftest.walletsPubKeys[traders[5]])
    response = grpc_stub_trd_data.PositionsByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    # print(jsons)
    assert (abs(int(jsons['positions'][0]['openVolume'])) == 0)
    assert (abs(int(jsons['positions'][0]['unrealisedPnl'])) == 0)
    assert (abs(int(jsons['positions'][0]['realisedPnl'])) == 0)
    assert (int(jsons['positions'][0]['averageEntryPrice']) == 0)
    request = trd.PartyAccountsRequest(
        party_id=conftest.walletsPubKeys[traders[5]])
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
                    assert tradersBTCBal[traders[5]] == \
                           int(jsons['accounts'][i]['balance'])
                elif jsons['accounts'][i]['type'] == 'MARGIN':
                    assert 0 == int(jsons['accounts'][i]['balance']), \
                        "Margin not set to 0"
    else:
        assert False


def test_CancelNoPubKey(Limit_Order_Submit,
                        CheckOrderOnStream,
                        Exception_Order_Cancellation):
    """
    Unable to Cancel order if Party ID not specified.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[0],
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(market=pytest.MrktID_Enacted,
                                 trader=None,
                                 orderId=ordId, errMsg="cancel order failure")


def test_CancelNoMarketId(Limit_Order_Submit,
                          CheckOrderOnStream,
                          Exception_Order_Cancellation):
    """
    Unable to Cancel order if Market ID not specified.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[0],
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(market=None,
                                 trader=traders[0],
                                 orderId=ordId, errMsg="cancel order failure")


def test_CancelOrderIdExtra(Limit_Order_Submit,
                            CheckOrderOnStream,
                            Cancel_Order,
                            Get_Order_ById,
                            Verify_Order):
    """
    User submits GTC order.
    User submits order Cancellation
    for OrderID that has extra characters.
    Order is not Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[0],
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[0],
                 orderId=ordId + conftest.stringRand(10))
    time.sleep(3)
    order = Get_Order_ById(ordId)
    Verify_Order(order, id=ordId,
                 marketId=pytest.MrktID_Enacted,
                 partyId=traders[0],
                 size='19',
                 price='25',
                 remaining='19',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


def test_CancelNewPubKey(Limit_Order_Submit,
                         CheckOrderOnStream,
                         Exception_Order_Cancellation,
                         Get_Order_ById,
                         GenNewWalletKey,
                         DepositAsset,
                         Verify_Order):
    """
    User submits GTC order.
    User generates new key and attempts to Cancel
    the order. Order is still Active.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[0],
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    pubKey = conftest.walletsPubKeys[traders[0]]
    newpubKey = GenNewWalletKey(traders[0])
    DepositAsset(partyId=traders[0],
                 pubKey=newpubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)

    Exception_Order_Cancellation(market=None,
                                 trader=traders[0],
                                 orderId=ordId,
                                 errMsg="cancel order failure")
    order = Get_Order_ById(ordId)
    Verify_Order(order, id=ordId,
                 marketId=pytest.MrktID_Enacted,
                 partyId=pubKey,
                 size='19',
                 price='25',
                 remaining='19',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


def test_AmendCancelGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                             Cancel_Order, Get_Order_ById, Amend_Order,
                             Verify_Order):
    """
    User Submits a GTC order.
    User Amends order size.
    User Cancels the order.
    Order status is set to Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=19,
                                   price=25, side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[5],
                               size=19,
                               price=25, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[5],
                orderId=ordId,
                sizeDelta=2)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[5],
                              size=21,
                              price=25, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit')
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[5], orderId=ordId)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[5],
                              size=21,
                              price=25, status='Cancelled',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None


def test_CancelPartiallyFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                                       Cancel_Order,
                                       ):
    """
    User Submits a GTT order.
    Order is Partially Filled by another order.
    User successfully cancels the order.
    """
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted, size=10,
                                 price=10000,
                                 side='Buy',
                                 trader=traders[3],
                                 tforce='GTT',
                                 expireInSecs=120)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[3],
                               size=10,
                               price=10000, status='Active',
                               ordRef=ord_ref,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Limit_Order_Submit(market=pytest.MrktID_Enacted, size=5,
                       price=10000, side='Sell',
                       trader=traders[4],
                       tforce='GTT',
                       expireInSecs=120)
    CheckOrderOnStream(market=pytest.MrktID_Enacted,
                       trader=traders[3],
                       size=10,
                       price=10000,
                       status='Active',
                       remaining=5,
                       ordRef=ord_ref,
                       tforce='GTT',
                       ordtype='Limit',
                       )
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=traders[3], orderId=ordId)
    CheckOrderOnStream(market=pytest.MrktID_Enacted,
                       trader=traders[3],
                       size=10,
                       price=10000,
                       status='Cancelled',
                       remaining=5,
                       ordRef=ord_ref,
                       tforce='GTT',
                       ordtype='Limit',
                       )


@pytest.mark.parametrize(
    'order_param',
    ([[19, 10, 'Buy', traders[-1], 'GTC',
       19, 10, 'Buy', traders[-1], 'GTC',
       19, 12, 'Buy', traders[-1], 'GTC',
       19, 12, 'Buy', traders[-1], 'GTC',
       19, 13, 'Buy', traders[-1], 'GFN',
       19, 13, 'Buy', traders[-1], 'GTT']]),
    indirect=True
)
def test_CancelAllForPartyMarket(
        Limit_Order_Submit,
        GetOrdersByParty, order_param,
        Cancel_Order):
    """
    Party submits number of Active orders.
    Party cancels all of the orders for the Market.
    """
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[5],
                       price=order_param[6],
                       side=order_param[7],
                       trader=order_param[8],
                       tforce=order_param[9])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[10],
                       price=order_param[11],
                       side=order_param[12],
                       trader=order_param[13],
                       tforce=order_param[14])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[15],
                       price=order_param[16],
                       side=order_param[17],
                       trader=order_param[18],
                       tforce=order_param[19])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[20],
                       price=order_param[21],
                       side=order_param[22],
                       trader=order_param[23],
                       tforce=order_param[24])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[25],
                       price=order_param[26],
                       side=order_param[27],
                       trader=order_param[28],
                       tforce=order_param[29],
                       expireInSecs=120)
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[-1])
    time.sleep(6)
    jsons = GetOrdersByParty(traders[-1])
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] == conftest.statusDict.get(
            'Cancelled')['Name'], "Order Id not Cancelled: {}".format(
            jsons['orders'][i]['id']
        )


@pytest.mark.parametrize(
    'order_param',
    ([[20, 10, 'Buy', traders[-3], 'GFN',
       25, 10, 'Buy', traders[-3], 'GTC',
       30, 12, 'Buy', traders[-3], 'GTC',
       35, 12, 'Buy', traders[-3], 'GFN',
       2, 'Buy', traders[-3], 'GTC', 'bestBidPrice', -5]]),
    indirect=True
)
def test_CancelAllPartyMultiMarkets(
        Limit_Order_Submit,
        GetOrdersByParty, order_param,
        Cancel_Order, Pegged_Order_Submit):
    """
    Parties submits number of Active orders.
    Party cancels all of the orders for the Market.
    """
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[5],
                       price=order_param[6],
                       side=order_param[7],
                       trader=order_param[8],
                       tforce=order_param[9])
    Limit_Order_Submit(market=pytest.MrktID_1_Enacted,
                       size=order_param[10],
                       price=order_param[11],
                       side=order_param[12],
                       trader=order_param[13],
                       tforce=order_param[14])
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=order_param[15],
                       price=order_param[16],
                       side=order_param[17],
                       trader=order_param[18],
                       tforce=order_param[19])
    Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                        size=order_param[20],
                        side=order_param[21],
                        trader=order_param[22],
                        tforce=order_param[23],
                        pegRef=order_param[24],
                        pegOffset=order_param[25],
                        )
    Cancel_Order(trader=traders[-3])
    time.sleep(6)
    jsons = GetOrdersByParty(traders[-3])
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] == conftest.statusDict.get(
            'Cancelled')['Name']


def test_CancelPartiallyFilledGFNOrder(rp_logger, CheckOrderOnStream,
                                       Limit_Order_Submit, Cancel_Order,
                                       AssertMarkPrice, GetMarkPrice):
    """
    User submits a GFN order.
    Order is PartiallyFilled with another order and then
    Cancelled.
    """
    rp_logger.info("Step1. Submit Limit Order of type GFN")
    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=5,
                                 price=11500,
                                 side='Buy',
                                 trader=traders[1],
                                 tforce='GFN')
    rp_logger.info("Step2. Check order received on stream")
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[1],
                              size=5,
                              price=11500,
                              status='Active',
                              ordRef=ord_ref,
                              tforce='GFN',
                              ordtype='Limit') is not None

    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=25,
                                 price=11000,
                                 side='Sell',
                                 trader=traders[2],
                                 tforce='GFN')
    rp_logger.info("Step3. Check order received on stream")
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[2],
                                size=25,
                                price=11000,
                                remaining=20,
                                status='Active',
                                ordRef=ord_ref,
                                tforce='GFN',
                                ordtype='Limit')
    rp_logger.info("Step4. Cancel the order")
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[2],
                 orderId=ord_id)
    rp_logger.info("Step5. Check order is cancelled")
    CheckOrderOnStream(market=pytest.MrktID_Enacted,
                       trader=traders[2],
                       size=25,
                       status='Cancelled',
                       remaining=20,
                       ordRef=ord_ref,
                       tforce='GFN',
                       ordtype='Limit',
                       )
    rp_logger.info("Step4. Check markPrice has changed")
    AssertMarkPrice(pytest.MrktID_Enacted, '11500')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=11000,
                       side='Buy',
                       trader=traders[1],
                       tforce='GFN')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=11001,
                       side='Sell',
                       trader=traders[2],
                       tforce='GFN')


@pytest.mark.parametrize(
    'order_param',
    ([2, 'Buy', traders[3], 'GTC', 'midPrice', -500],
     [6, 'Buy', traders[4], 'GTC', 'bestBidPrice', -20],
     [2, 'Sell', traders[5], 'GTT', 'bestOfferPrice', 3000],
     ),
    indirect=True
)
def test_CancelActivePeggedOrder(
        Limit_Order_Submit, Pegged_Order_Submit,
        CheckOrderOnStream,
        GetMarketData,
        Get_Order_ByRef,
        Cancel_Order, order_param,
        Verify_Order):
    """
    Trader submits Pegged order.
    Orders are Active.
    Trader cancels all the orders.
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
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=order_param[2],
                               size=order_param[0],
                               status='Active',
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               pegOrdRef=order_param[4],
                               pegOrdOff=order_param[5])
    Cancel_Order(market=pytest.MrktID_Enacted, trader=order_param[2],
                 orderId=ordId)
    CheckOrderOnStream(market=pytest.MrktID_Enacted,
                       trader=order_param[2],
                       size=order_param[0],
                       status='Cancelled',
                       remaining=order_param[0],
                       ordRef=oref,
                       tforce=order_param[3],
                       ordtype='Limit',
                       )


@pytest.mark.parametrize(
    'order_param',
    ([2, 'Buy', traders[3], 'GTC', 'midPrice', -55513],
     [6, 'Buy', traders[4], 'GTC', 'bestBidPrice', -20000]
     ),
    indirect=True
)
def test_CancelParkedPeggedOrder(
        Limit_Order_Submit, Pegged_Order_Submit,
        CheckOrderOnStream, order_param,
        GetMarketData,
        Get_Order_ByRef,
        Cancel_Order,
        Verify_Order):
    """
    Trader submits bestBid/Offer/mid Price Pegged orders.
    Orders are Parked.
    Trader cancels the orders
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
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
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
    Cancel_Order(market=pytest.MrktID_Enacted, trader=order_param[2],
                 orderId=ordId)
    CheckOrderOnStream(market=pytest.MrktID_Enacted,
                       trader=order_param[2],
                       size=order_param[0],
                       side=order_param[1],
                       price=0,
                       status='Cancelled',
                       remaining=order_param[0],
                       ordRef=oref,
                       tforce='GTC',
                       ordtype='Limit',
                       )


@pytest.mark.parametrize(
    'order_param', [['IOC'], ['FOK']],
    indirect=True)
def test_CancelRejectMarketOrd_InsufficientFees(
        CheckOrderOnStream, DepositAsset,
        GetPartyAccountBal, Get_Order_ById,
        Limit_Order_Submit, Cancel_Order,
        wallet_create_auth, order_param,
        GetMarkPrice, Verify_Order, Market_Order_Submit):
    """
    User submits a Market order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    User tries to cancel the Rejected order and fails.
    """

    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=5,
                       price=10,
                       side='Buy',
                       trader=traders[1],
                       tforce='GFN')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=200,
                       price=10,
                       side='Sell',
                       trader=traders[2],
                       tforce='GFN')
    ord_ref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=300,
                                   price=100, side='Buy',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[0],
                              size=300,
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
    ord_ref_1 = Market_Order_Submit(market=pytest.MrktID_Enacted,
                                    size=19,
                                    side='Sell',
                                    trader=ruser,
                                    tforce=order_param[0])
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=ruser,
                               size=19,
                               price=0,
                               side='Sell',
                               status='Rejected',
                               ordRef=ord_ref_1,
                               tforce=order_param[0],
                               ordtype='Market',
                               reason='InsufficientFeeFunds'
                               )
    time.sleep(3)
    Cancel_Order(market=pytest.MrktID_Enacted, trader=ruser,
                 orderId=ordId)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=20,
                       price=100, side='Sell',
                       trader=traders[2],
                       tforce='GTT',
                       expireInSecs=120)
    order = Get_Order_ById(ordId)
    Verify_Order(order, id=ordId,
                 marketId=pytest.MrktID_Enacted,
                 partyId=pubKey,
                 size='19',
                 price='0',
                 remaining='19',
                 tif=order_param[0],
                 status='Rejected',
                 side='Sell',
                 kind='Market')


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-3], 'GTC', 'bestBidPrice',
     -20, 'bestStaticBidPrice',
     1, 'Sell', traders[-3], 'GTC', 'bestOfferPrice',
     10, 'bestStaticOfferPrice'),
],
                         indirect=True)
def test_CancelMultiParkedPeggedForTrader(
        Pegged_Order_Submit, Verify_Order,
        Get_Order_ById, CheckOrderOnStream,
        order_param, Limit_Order_Submit,
        GetMarketData, Cancel_Order, GetOrdersByParty):
    """
    Cancel large number of Pegged Parked orders
    for a specific trader.
    """
    for i in range(0, 10):
        # oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
        #                            size=order_param[0],
        #                            side=order_param[1],
        #                            trader=order_param[2],
        #                            tforce=order_param[3],
        #                            pegRef=order_param[4],
        #                            pegOffset=order_param[5]
        #                            )
        # CheckOrderOnStream(market=pytest.MrktID_Enacted,
        #                    trader=order_param[2],
        #                    size=order_param[0],
        #                    side=order_param[1],
        #                    ordRef=oref,
        #                    tforce=order_param[3],
        #                    ordtype='Limit',
        #                    )
        # Limit_Order_Submit(market=pytest.MrktID_Enacted,
        #                    size=order_param[0],
        #                    price=1250 + (i * 10),
        #                    side=order_param[1],
        #                    trader=order_param[2],
        #                    tforce=order_param[3]
        #                    )
        oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=order_param[7],
                                   side=order_param[8],
                                   trader=order_param[9],
                                   tforce=order_param[10],
                                   pegRef=order_param[11],
                                   pegOffset=order_param[12]
                                   )
        CheckOrderOnStream(market=pytest.MrktID_Enacted,
                           trader=order_param[9],
                           size=order_param[7],
                           side=order_param[8],
                           ordRef=oref,
                           tforce=order_param[10],
                           ordtype='Limit',
                           )
        # Limit_Order_Submit(market=pytest.MrktID_Enacted,
        #                    size=order_param[7],
        #                    price=950 + (i * 10),
        #                    side=order_param[8],
        #                    trader=order_param[9],
        #                    tforce=order_param[10]
        #                    )
    # for i in range(0, 2):
    #     Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                        size=order_param[0],
    #                        price=550 + (i * 10),
    #                        side=order_param[1],
    #                        trader=order_param[2],
    #                        tforce=order_param[3]
    #                        )
    # for i in range(0, 2):
    #     Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                        size=order_param[7],
    #                        price=450 + (i * 10),
    #                        side=order_param[8],
    #                        trader=order_param[9],
    #                        tforce=order_param[10]
    #                        )
    Cancel_Order(trader=traders[-3])
    time.sleep(6)
    jsons = GetOrdersByParty(traders[-3])
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] == conftest.statusDict.get(
            'Cancelled')['Name'] or jsons['orders'][i]['status'] \
               == conftest.statusDict.get('Stopped')['Name']


@pytest.mark.parametrize("order_param", [
    (1, 'Buy', traders[-3], 'GTC', 'bestBidPrice',
     -20, 'bestStaticBidPrice',
     1, 'Sell', traders[-3], 'GTC', 'bestOfferPrice',
     10, 'bestStaticOfferPrice'),
],
                         indirect=True)
def test_CancelMultiActivePeggedForTrader(
        Pegged_Order_Submit, Verify_Order,
        Get_Order_ById, CheckOrderOnStream,
        order_param, Limit_Order_Submit,
        GetMarketData, Cancel_Order, GetOrdersByParty):
    """
    Cancel large number of Active Pegged orders for a
    specific trader.
    """
    ref = int(GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6]))
    print(ref)
    if ref < 200:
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
    for i in range(0, 2):
        oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=order_param[0],
                                   side=order_param[1],
                                   trader=order_param[2],
                                   tforce=order_param[3],
                                   pegRef=order_param[4],
                                   pegOffset=order_param[5]
                                   )
        CheckOrderOnStream(market=pytest.MrktID_Enacted,
                           trader=order_param[2],
                           size=order_param[0],
                           side=order_param[1],
                           status='Active',
                           ordRef=oref,
                           tforce=order_param[3],
                           ordtype='Limit',
                           )
        oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                                   size=order_param[7],
                                   side=order_param[8],
                                   trader=order_param[9],
                                   tforce=order_param[10],
                                   pegRef=order_param[11],
                                   pegOffset=order_param[12]
                                   )
        CheckOrderOnStream(market=pytest.MrktID_Enacted,
                           trader=order_param[9],
                           size=order_param[7],
                           side=order_param[8],
                           status='Active',
                           ordRef=oref,
                           tforce=order_param[10],
                           ordtype='Limit',
                           )
    Cancel_Order(trader=traders[-3])
    time.sleep(6)
    jsons = GetOrdersByParty(traders[-3])
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] == conftest.statusDict.get(
            'Cancelled')['Name'] or jsons['orders'][i]['status'] == \
               conftest.statusDict.get('Stopped')['Name']


@pytest.mark.parametrize(
    'order_param',
    (
            [2, 'Sell', traders[0], 'GTC',
             'bestOfferPrice', 3000, 'bestStaticOfferPrice'],
    ),
    indirect=True
)
def test_ParkActivePeggedRefCancelled(Pegged_Order_Submit, Verify_Order,
                                      Get_Order_ById, CheckOrderOnStream,
                                      order_param, GetMarketData,
                                      Limit_Order_Submit, Cancel_Order):
    """
    Check Active Pegged orders gets Parked when reference
    order is Cancelled.
    """
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=25,
                       price=11000 + order_param[5],
                       side='Buy',
                       trader=traders[1],
                       tforce='GTC',
                       )
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=30,
                              price=25000,
                              side='Sell',
                              trader=traders[2],
                              tforce='GTT',
                              expireInSecs=60)
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=traders[2],
                               size=30,
                               side='Sell',
                               status='Active',
                               ordRef=oref,
                               tforce='GTT',
                               ordtype='Limit',
                               )
    expectedPrice = 25000 + order_param[5]

    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5]
                               )
    ordId_1 = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                 trader=order_param[2],
                                 size=order_param[0],
                                 side=order_param[1],
                                 price=expectedPrice,
                                 status='Active',
                                 ordRef=oref,
                                 tforce=order_param[3],
                                 ordtype='Limit',
                                 )

    time.sleep(3)
    Cancel_Order(market=pytest.MrktID_Enacted, trader=traders[2],
                 orderId=ordId)
    time.sleep(3)
    order = Get_Order_ById(ordId_1)
    Verify_Order(order, marketId=pytest.MrktID_Enacted,
                 partyId=order_param[2],
                 size=order_param[0],
                 side=order_param[1],
                 price=0,
                 status='Parked',
                 tif=order_param[3],
                 kind='Limit',
                 )


@pytest.mark.parametrize(
    'order_param',
    (
            [20, 'Sell', traders[0], 'GTC',
             'bestOfferPrice', 3000, 'bestStaticOfferPrice', 'Active'],
            [20, 'Buy', traders[1], 'GTC',
             'bestBidPrice', -980, 'bestStaticBidPrice', 'Parked'],
    ),
    indirect=True
)
def test_CancelCancelledPegged(CheckOrderOnStream, Pegged_Order_Submit,
                               Cancel_Order, Get_Order_ById, order_param,
                               GetMarketData, Limit_Order_Submit):
    """
    Cancelled Active/Parked Pegged order is cancelled for the second time.
    """
    ref = GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6])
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
                           price=6000 - order_param[5],
                           side='Sell',
                           trader=traders[2],
                           tforce='GTC',
                           )
        time.sleep(2)
        # ref = int(GetMarketData(pytest.MrktID_Enacted,
        #                         marketData=order_param[6]))
    # expectedPrice = int(ref) + order_param[5]
    oref = Pegged_Order_Submit(market=pytest.MrktID_Enacted,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5]
                               )
    ordId = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                               trader=order_param[2],
                               size=order_param[0],
                               side=order_param[1],
                               # price=expectedPrice,
                               status=order_param[7],
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               )
    time.sleep(2)
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=order_param[2], orderId=ordId)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=order_param[2],
                              size=order_param[0],
                              status='Cancelled',
                              remaining=order_param[0],
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit',
                              )
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=order_param[2], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusDict['Cancelled']['Name']


@pytest.mark.parametrize(
    'order_param',
    (
            [28, 'Buy', traders[2], 'GTC',
             'bestBidPrice', -80, 'bestStaticBidPrice'],
    ),
    indirect=True
)
@pytest.mark.asyncio
async def test_CancelFullyFilledPeggedOrder(
        rp_logger, grpc_stub_trd_data, CheckOrderOnStream,
        Limit_Order_Submit, Pegged_Order_Submit,
        AssertMarkPrice, EBusGetAllEvents, GetMarketData,
        order_param, Cancel_Order, Get_Order_ById):
    """
    Pegged Orders are FullyFilled with normal orders.
    Attempt to cancel Pegged Orders fails.
    """
    rp_logger.info("Step1. Submit Limit order that PartiallyFills with Pegged")
    expireAt = None
    if order_param[4] == 'GTT':
        expireAt = 60
    # ref = GetMarketData(pytest.MrktID_Enacted, marketData=order_param[6])
    # if ref < 20:
    #     if order_param[4] == 'midPrice' or order_param[4] == 'bestBidPrice':
    #         Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                            size=20,
    #                            price=1000 + order_param[5],
    #                            side=order_param[1],
    #                            trader=traders[1],
    #                            tforce='GTC',
    #                            )
    #     Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                        size=20,
    #                        price=6000 - order_param[5],
    #                        side='Sell',
    #                        trader=traders[2],
    #                        tforce='GTC',
    #                        )
    #     time.sleep(2)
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
                               status='Active',
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               pegOrdRef=order_param[4],
                               pegOrdOff=order_param[5])

    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=48,
                              price=900,
                              side='Sell',
                              trader=traders[3],
                              tforce='GTC')
    time.sleep(2)
    assert CheckOrderOnStream(market=pytest.MrktID_Enacted,
                              trader=traders[3],
                              size=48,
                              side='Sell',
                              price=900,
                              status='Filled',
                              ordRef=oref,
                              tforce='GTC',
                              ordtype='Limit',
                              ) is not None
    Cancel_Order(market=pytest.MrktID_Enacted,
                 trader=order_param[2], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusDict['Filled']['Name']


def test_CancelPartyMarketNoOrders(
        Limit_Order_Submit,
        GetOrdersByParty,
        Cancel_Order, GetOrdersByMarket):
    """
    Party cancels all of the orders for the Market
    on which it doesn't have any orders.
    """

    Cancel_Order(market=pytest.MrktID_1_Enacted, trader=traders[-1])
    time.sleep(4)
    morders = GetOrdersByMarket(pytest.MrktID_1_Enacted)
    for i in range(len(morders['orders'])):
        assert not morders['orders'][i]['partyId'] == \
            conftest.walletsPubKeys[traders[-1]], \
            f"Not expected but found order: {morders['orders'][i]}" \
            f" for party:" \
            f" {conftest.walletsPubKeys[traders[-1]]}"

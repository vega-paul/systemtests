import binascii
import json
import os
import pytest
import time

from google.protobuf.json_format import MessageToJson

from grpcTesting import conftest
from proto.api import trading as trd

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
MarketID_1 = 'LBXRA65PN4FN5HBWRI2YBCOYDG2PBGYU'

tradersBTCBal = {}
traders = []
for n in range(8):
    traders.append(conftest.stringRand(10))


def pytest_namespace():
    return {'VUSD_ID': None}


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd, GetAccBalance,
                                wallet_create_auth,
                                DepositAsset,
                                FindAssetId):
    pytest.VUSD_ID = FindAssetId('VUSD')
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)
        print(trader, " - ", pubKey)
    conftest.walletsPubKeys[traders[6]] = \
        binascii.hexlify(os.urandom(32)).decode('utf-8')


def test_CancelGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                        Cancel_Order, Get_Order_ById):
    """
    User Submits a GTC order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[5],
                               size=19,
                               price=25, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader=traders[5], orderId=ordId)
    CheckOrderOnStream(market=MarketID, trader=traders[5],
                       size=19,
                       price=25, status='Cancelled',
                       ordRef=ord_ref_1,
                       tforce='GTC',
                       ordtype='Limit')
    # time.sleep(3)
    # response = Get_Order_ById(ordId)
    # assert response.get('status') == conftest.statusStrD['Cancelled']


def test_CancelGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Cancel_Order, Get_Order_ById):
    """
    User Submits a GTT order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=40, side='Sell',
                                   trader=traders[5],
                                   tforce='GTT',
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[5],
                               size=10,
                               price=40, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=MarketID, trader=traders[5], orderId=ordId)
    CheckOrderOnStream(market=MarketID, trader=traders[5],
                       size=10,
                       price=40, status='Cancelled',
                       ordRef=ord_ref_1,
                       tforce='GTT',
                       ordtype='Limit')
    # time.sleep(3)
    # response = Get_Order_ById(ordId)
    # assert response.get('status') == conftest.statusStrD['Cancelled']


def test_CancelCancelledOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById,
                              Exception_Order_Cancellation):
    """
    User Submits a GTT order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    User Cancels the order for the second time.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=40, side='Sell',
                                   trader=traders[5],
                                   tforce='GTT',
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[5],
                               size=10,
                               price=40, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=MarketID, trader=traders[5], orderId=ordId)
    CheckOrderOnStream(market=MarketID, trader=traders[5],
                       size=10,
                       price=40, status='Cancelled',
                       ordRef=ord_ref_1,
                       tforce='GTT',
                       ordtype='Limit')
    Cancel_Order(market=MarketID, trader=traders[5], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Cancelled']


def test_CancelPartiallyFilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                       Market_Order_Submit, Cancel_Order,
                                       Get_Order_ById):
    """
    User Submits IOC order that is PartiallyFilled.
    User attempts to Cancel IOC order and it fails.
    """
    Limit_Order_Submit(market=MarketID, size=5, price=41,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=MarketID, size=6,
                                  side='Buy', trader=traders[3],
                                  tforce='IOC')
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[3],
                               ordRef=ord_ref, size=6,
                               status='PartiallyFilled',
                               tforce='IOC',
                               ordtype='Market')
    time.sleep(2)
    Cancel_Order(market=MarketID, trader=traders[3], orderId=ordId)
    time.sleep(1)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['PartiallyFilled']


def test_CancelPartiallyFilledGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                                       Cancel_Order, Market_Order_Submit,
                                       Get_Order_ById):
    """
    User Submits a GTC order.
    Order is PartiallyFilled by another order.
    User successfully cancels GTC order.
    """
    ord_ref = Limit_Order_Submit(market=MarketID, size=30,
                                 price=25, side='Buy',
                                 trader=traders[0],
                                 tforce='GTC')
    Market_Order_Submit(market=MarketID, size=20, side='Sell',
                        trader=traders[1],
                        tforce='IOC')
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[0],
                               size=30,
                               price=25,
                               status='Active',
                               ordRef=ord_ref,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader=traders[0], orderId=ordId)
    assert CheckOrderOnStream(market=MarketID, trader=traders[0],
                              size=30,
                              price=25,
                              status='Cancelled',
                              ordRef=ord_ref,
                              tforce='GTC',
                              ordtype='Limit',
                              )
    # time.sleep(2)
    # response = Get_Order_ById(ordId)
    # assert response.get('status') == conftest.statusStrD['Cancelled']


def test_CancelFilledGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById):
    """
    User Submits a GTC order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10, price=40,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader=traders[3], size=10,
                              price=40,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=MarketID, size=21, price=40, side='Sell',
                       trader=traders[4],
                       tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[3],
                               size=10,
                               price=40,
                               status='Filled',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader=traders[3], orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Filled']


def test_CancelFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById):
    """
    User Submits a GTT order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=41,
                                   price=25,
                                   side='Buy',
                                   trader=traders[3],
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader=traders[3],
                              size=41,
                              price=25, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=MarketID, size=41, price=25, side='Sell',
                       trader=traders[4],
                       tforce='GTT',
                       expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[3],
                               size=41,
                               price=25, status='Filled',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader=traders[3], orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Filled']


def test_CancelFilledIOC(CheckOrderOnStream, Limit_Order_Submit,
                         Market_Order_Submit,
                         Cancel_Order, Get_Order_ById):
    """
    User Submits an IOC order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    Limit_Order_Submit(market=MarketID, size=5,
                       price=41,
                       side='Sell',
                       trader=traders[2],
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=5,
                                  side='Buy',
                                  trader=traders[3],
                                  tforce='IOC')
    ordId = CheckOrderOnStream(market=MarketID,
                               trader=traders[3],
                               ordRef=ord_ref,
                               size=5,
                               status='Filled',
                               tforce='IOC',
                               ordtype='Market')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader=traders[3], orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Filled']


def test_CancelFilledFOKOrder(Market_Order_Submit, Limit_Order_Submit,
                              CheckOrderOnStream,
                              Cancel_Order, Get_Order_ById):
    """
    User Submits a FOK order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    Limit_Order_Submit(market=MarketID, size=50, price=42,
                       side='Buy',
                       trader=traders[3],
                       tforce='GTC')
    ord_ref = Market_Order_Submit(market=MarketID, size=15,
                                  side='Sell', trader=traders[4],
                                  tforce='FOK')
    ordId = CheckOrderOnStream(market=MarketID,
                               trader=traders[4],
                               ordRef=ord_ref,
                               size=15,
                               status='Filled',
                               tforce='FOK',
                               ordtype='Market')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader=traders[4], orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Filled']


def test_CancelStoppedIOC(CheckOrderOnStream, Market_Order_Submit,
                          Cancel_Order, Get_Order_ById):
    """
    User Submits a IOC order that is not Filled.
    User is unable to Cancel Stopped order.
    """
    ord_ref = Market_Order_Submit(market=MarketID, size=100,
                                  side='Buy',
                                  trader=traders[0],
                                  tforce='IOC')
    ordId = CheckOrderOnStream(market=MarketID,
                               trader=traders[0],
                               ordRef=ord_ref,
                               size=100,
                               status='Stopped',
                               tforce='IOC',
                               ordtype='Market')
    time.sleep(2)
    Cancel_Order(market=MarketID, trader=traders[0],
                 orderId=ordId)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Stopped']


def test_CancelExpiredGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                               Cancel_Order,
                               Get_Order_ById):
    """
    User Submits a GTT order that expires.
    User is unable to Cancel Expired order.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=300, price=40,
                                   side='Sell',
                                   trader=traders[0],
                                   tforce='GTT',
                                   expireInSecs=4)
    time.sleep(3)
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[0],
                               size=300,
                               price=40,
                               status='Expired',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    Cancel_Order(market=MarketID, trader=traders[0], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Expired']


def test_CancelInvalidOrderId(Cancel_Order,
                              Get_Order_ById):
    """
    User is unable to Cancel order with Invalid Id.
    """
    Cancel_Order(market=MarketID,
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
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[0],
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID_1, trader=traders[0], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Active']


def test_CancelIncorrectPartyId(Limit_Order_Submit,
                                CheckOrderOnStream,
                                Cancel_Order, Get_Order_ById):
    """
    User is unable to Cancel order using different Party ID.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[0],
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader=traders[1], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Active']


def test_CheckPositionsAccountsForCancelledOrders(grpc_stub_trd_data):
    request = trd.PositionsByPartyRequest(
        partyID=conftest.walletsPubKeys[traders[5]])
    response = grpc_stub_trd_data.PositionsByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (abs(int(jsons['positions'][0]['openVolume'])) == 0)
    assert (abs(int(jsons['positions'][0]['unrealisedPNL'])) == 0)
    assert (abs(int(jsons['positions'][0]['realisedPNL'])) == 0)
    assert (int(jsons['positions'][0]['averageEntryPrice']) == 0)
    request = trd.PartyAccountsRequest(
        partyID=conftest.walletsPubKeys[traders[5]])
    response = grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        i = 0
        print(jsons['accounts'])
        for i in range(0, len(jsons['accounts'])):
            if 'type' in jsons['accounts'][i]:
                if jsons['accounts'][i]['type'] == 'GENERAL' and (
                        jsons['accounts'][i]['asset'] == 'BTC'
                        or jsons['accounts'][i]['asset'] == 'VUSD'):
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
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[0],
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(market=MarketID,
                                 trader=None,
                                 orderId=ordId, errMsg="cancel order failure")


def test_CancelEmptyMarket(Limit_Order_Submit,
                           CheckOrderOnStream,
                           Exception_Order_Cancellation):
    """
    Unable to Cancel order if Market ID not specified.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[0],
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
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[0],
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader=traders[0],
                 orderId=ordId + conftest.stringRand(10))
    time.sleep(3)
    order = Get_Order_ById(ordId)
    print(order)
    Verify_Order(order, id=ordId,
                 marketId=MarketID,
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
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader=traders[0],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[0],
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
                 assetId=pytest.VUSD_ID,
                 amount=1000000)

    Exception_Order_Cancellation(market=None,
                                 trader=traders[0],
                                 orderId=ordId, errMsg="cancel order failure")
    order = Get_Order_ById(ordId)
    Verify_Order(order, id=ordId,
                 marketId=MarketID,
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
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader=traders[5],
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[5],
                               size=19,
                               price=25, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Amend_Order(market=MarketID,
                trader=traders[5],
                orderId=ordId,
                sizeDelta=2)
    assert CheckOrderOnStream(market=MarketID,
                              trader=traders[5],
                              size=21,
                              price=25, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit')
    Cancel_Order(market=MarketID, trader=traders[5], orderId=ordId)
    time.sleep(3)
    order = Get_Order_ById(ordId)
    Verify_Order(order, id=ordId,
                 marketId=MarketID,
                 partyId=traders[5],
                 size='21',
                 price='25',
                 remaining='21',
                 tif='GTC',
                 status='Cancelled',
                 side='Buy',
                 kind='Limit')


def test_CancelPartiallyFilledGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                                       Cancel_Order,
                                       Get_Order_ById, Verify_Order):
    """
    User Submits a GTT order.
    Order is Partially Filled by another order.
    User successfully cancels the order.
    """
    ord_ref = Limit_Order_Submit(market=MarketID, size=10,
                                 price=41,
                                 side='Buy',
                                 trader=traders[3],
                                 tforce='GTT',
                                 expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader=traders[3],
                               size=10,
                               price=41, status='Active',
                               ordRef=ord_ref,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Limit_Order_Submit(market=MarketID, size=5,
                       price=41, side='Sell',
                       trader=traders[4],
                       tforce='GTT',
                       expireInSecs=120)
    CheckOrderOnStream(market=MarketID, trader=traders[3],
                       size=10,
                       price=41,
                       status='Active',
                       remaining=5,
                       ordRef=ord_ref,
                       tforce='GTT',
                       ordtype='Limit',
                       )
    Cancel_Order(market=MarketID, trader=traders[3], orderId=ordId)
    CheckOrderOnStream(market=MarketID, trader=traders[3],
                       size=10,
                       price=41,
                       status='Cancelled',
                       remaining=5,
                       ordRef=ord_ref,
                       tforce='GTT',
                       ordtype='Limit',
                       )
    # time.sleep(2)
    # order = Get_Order_ById(ordId)
    # Verify_Order(order, id=ordId,
    #              marketId=MarketID,
    #              partyId=traders[3],
    #              size='10',
    #              price='41',
    #              remaining='5',
    #              tif='GTT',
    #              status='Cancelled',
    #              side='Buy',
    #              kind='Limit')


@pytest.mark.parametrize(
    'order_param',
    ([[19, 10, 'Buy', traders[-1], 'GTC',
       19, 10, 'Buy', traders[-1], 'GTC',
       19, 12, 'Buy', traders[-1], 'GTC',
       19, 12, 'Buy', traders[-1], 'GTC']]),
    indirect=True
)
def test_CancelAllForPartyMarket(grpc_stub_trd_data,
                                 Limit_Order_Submit,
                                 GetOrdersByParty, order_param,
                                 Cancel_Order):
    """
    Party submits number of Active orders.
    Party cancels all of the orders for the Market.
    """
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[5],
                       price=order_param[6],
                       side=order_param[7],
                       trader=order_param[8],
                       tforce=order_param[9])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[10],
                       price=order_param[11],
                       side=order_param[12],
                       trader=order_param[13],
                       tforce=order_param[14])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[15],
                       price=order_param[16],
                       side=order_param[17],
                       trader=order_param[18],
                       tforce=order_param[19])
    Cancel_Order(market=MarketID, trader=traders[-1])
    time.sleep(3)
    jsons = GetOrdersByParty(traders[-1])
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        assert jsons['orders'][i]['status'] == conftest.statusStrD.get(
            'Cancelled')


@pytest.mark.parametrize(
    'order_param',
    ([[20, 10, 'Buy', traders[-3], 'GTC',
       25, 10, 'Buy', traders[-3], 'GTC',
       30, 12, 'Buy', traders[-3], 'GTC',
       35, 12, 'Buy', traders[-3], 'GTC',
       40, 25, 'Buy', traders[-3], 'GTC',
       40, 1000, 'Sell', traders[-3], 'GTC',
       40, 1500, 'Buy', traders[-3], 'GTC']]),
    indirect=True
)
def test_CancelAllPartyMultiMarkets(grpc_stub_trd_data,
                                    Limit_Order_Submit,
                                    GetOrdersByParty, order_param,
                                    Cancel_Order):
    """
    Parties submits number of Active orders.
    Party cancels all of the orders for the Market.
    """
    Limit_Order_Submit(market=MarketID_1,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[5],
                       price=order_param[6],
                       side=order_param[7],
                       trader=order_param[8],
                       tforce=order_param[9])
    Limit_Order_Submit(market=MarketID_1,
                       size=order_param[10],
                       price=order_param[11],
                       side=order_param[12],
                       trader=order_param[13],
                       tforce=order_param[14])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[15],
                       price=order_param[16],
                       side=order_param[17],
                       trader=order_param[18],
                       tforce=order_param[19])
    Cancel_Order(trader=traders[-3])
    time.sleep(3)
    jsons = GetOrdersByParty(traders[-3])
    if not jsons['orders']:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons['orders'])):
        # print(jsons['orders'][i])
        assert jsons['orders'][i]['status'] == conftest.statusStrD.get(
            'Cancelled')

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
traders = ['c_ord_tt1', 'c_ord_tt2',
           'c_ord_tt3',
           'c_ord_tt4', 'c_ord_tt5',
           'c_ord_tt6', 'c_ord_tt8']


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
        # req = trd.NotifyTraderAccountRequest(
        #     notif=vega.NotifyTraderAccount(traderID=token, amount=10000000)
        # )
        # response = grpc_stub_trd.NotifyTraderAccount(req)
        # assert response.submitted
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)
        print(trader, " - ", pubKey)
    tradersBTCBal['c_ord_tt6'] = GetAccBalance(
        market='!', trader='c_ord_tt6', asset=pytest.VUSD_ID)
    print(tradersBTCBal['c_ord_tt6'])
    conftest.walletsPubKeys['c_ord_tt7'] = binascii.b2a_hex(os.urandom(64))


def test_CancelGTCOrder(Limit_Order_Submit, CheckOrderOnStream,
                        Cancel_Order, Get_Order_ById):
    """
    User Submits a GTC order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt6',
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt6',
                               size=19,
                               price=25, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Cancelled']


def test_CancelGTTOrder(CheckOrderOnStream, Limit_Order_Submit,
                        Cancel_Order, Get_Order_ById):
    """
    User Submits a GTT order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=40, side='Sell',
                                   trader='c_ord_tt6',
                                   tforce='GTT',
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt6',
                               size=10,
                               price=40, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Cancelled']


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
                                   trader='c_ord_tt6',
                                   tforce='GTT',
                                   expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt6',
                               size=10,
                               price=40, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Cancelled']
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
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
                       trader='c_ord_tt3',
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=MarketID, size=80,
                                  side='Buy', trader='c_ord_tt4',
                                  tforce='IOC')
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                               ordRef=ord_ref, size=80,
                               status='PartiallyFilled',
                               tforce='IOC',
                               ordtype='Market')
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt4', orderId=ordId)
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
    ord_ref = Limit_Order_Submit(market=MarketID, size=50,
                                 price=25, side='Buy',
                                 trader='c_ord_tt1',
                                 tforce='GTC')
    Market_Order_Submit(market=MarketID, size=20, side='Sell',
                        trader='c_ord_tt2',
                        tforce='IOC')
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=50,
                               price=25,
                               status='Active',
                               ordRef=ord_ref,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Cancelled']


def test_CancelFilledGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Cancel_Order, Get_Order_ById):
    """
    User Submits a GTC order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10, price=40,
                                   side='Buy',
                                   trader='c_ord_tt4',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=MarketID, trader='c_ord_tt4', size=10,
                              price=40,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=MarketID, size=10, price=40, side='Sell',
                       trader='c_ord_tt5',
                       tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                               size=10,
                               price=40,
                               status='Filled',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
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
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=10,
                                   price=41,
                                   side='Buy',
                                   trader='c_ord_tt4',
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                              size=10,
                              price=41, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=MarketID, size=10, price=41, side='Sell',
                       trader='c_ord_tt5',
                       tforce='GTT',
                       expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                               size=10,
                               price=41, status='Filled',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(2)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Filled']


def test_CancelFilledIOCOrder(CheckOrderOnStream, Limit_Order_Submit,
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
                       trader='c_ord_tt3',
                       tforce='GTC')

    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=5,
                                  side='Buy',
                                  trader='c_ord_tt4',
                                  tforce='IOC')
    ordId = CheckOrderOnStream(market=MarketID,
                               trader='c_ord_tt4',
                               ordRef=ord_ref,
                               size=5,
                               status='Filled',
                               tforce='IOC',
                               ordtype='Market')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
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
    Limit_Order_Submit(market=MarketID, size=15, price=42,
                       side='Buy',
                       trader='c_ord_tt4',
                       tforce='GTC')
    ord_ref = Market_Order_Submit(market=MarketID, size=15,
                                  side='Sell', trader='c_ord_tt5',
                                  tforce='FOK')
    ordId = CheckOrderOnStream(market=MarketID,
                               trader='c_ord_tt5',
                               ordRef=ord_ref,
                               size=15,
                               status='Filled',
                               tforce='FOK',
                               ordtype='Market')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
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
                                  trader='c_ord_tt1',
                                  tforce='IOC')
    ordId = CheckOrderOnStream(market=MarketID,
                               trader='c_ord_tt1',
                               ordRef=ord_ref,
                               size=100,
                               status='Stopped',
                               tforce='IOC',
                               ordtype='Market')
    time.sleep(2)
    Cancel_Order(market=MarketID, trader='c_ord_tt1',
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
                                   trader='c_ord_tt1',
                                   tforce='GTT',
                                   expireInSecs=4)
    time.sleep(3)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=300,
                               price=40,
                               status='Expired',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    Cancel_Order(market=MarketID, trader='c_ord_tt1', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Expired']


def test_CancelInvalidOrderId(Cancel_Order,
                              Get_Order_ById):
    """
    User is unable to Cancel order with Invalid Id.
    """
    Cancel_Order(market=MarketID,
                 trader='c_ord_tt5',
                 orderId="V1234001877-0000000118")
    time.sleep(3)
    response = Get_Order_ById("V1234001877-0000000118")
    assert 'order not found' in str(response)


def test_CancelAllParamsInvalid(Cancel_Order, Get_Order_ById):
    """
    User is unable to Cancel order with Invalid Id and Party Id.
    """
    Cancel_Order(market=conftest.stringRand(10),
                 trader='c_ord_tt7',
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
                                   trader='c_ord_tt1',
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID_1, trader='c_ord_tt1', orderId=ordId)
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
                                   trader='c_ord_tt1',
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt2', orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusStrD['Active']


def test_CheckPositionsAccountsForCancelledOrders(grpc_stub_trd_data):
    request = trd.PositionsByPartyRequest(
        partyID=conftest.walletsPubKeys['c_ord_tt6'])
    response = grpc_stub_trd_data.PositionsByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (abs(int(jsons['positions'][0]['openVolume'])) == 0)
    assert (abs(int(jsons['positions'][0]['unrealisedPNL'])) == 0)
    assert (abs(int(jsons['positions'][0]['realisedPNL'])) == 0)
    assert (int(jsons['positions'][0]['averageEntryPrice']) == 0)
    request = trd.PartyAccountsRequest(
        partyID=conftest.walletsPubKeys['c_ord_tt6'])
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
                    assert tradersBTCBal['c_ord_tt6'] == \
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
                                   trader='c_ord_tt1',
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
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
                                   trader='c_ord_tt1',
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(market=None,
                                 trader='c_ord_tt1',
                                 orderId=ordId, errMsg="cancel order failure")


def test_CancelNoOrderId(Limit_Order_Submit,
                         CheckOrderOnStream,
                         Exception_Order_Cancellation):
    """
    Unable to Cancel order if Order ID not specified.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=19,
                                   price=25, side='Buy',
                                   trader='c_ord_tt1',
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Exception_Order_Cancellation(market=MarketID,
                                 trader='c_ord_tt1',
                                 orderId=None, errMsg="cancel order failure")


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
                                   trader='c_ord_tt1',
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt1',
                 orderId=ordId + conftest.stringRand(10))
    time.sleep(3)
    order = Get_Order_ById(ordId)
    print(order)
    Verify_Order(order, id=ordId,
                 marketId=MarketID,
                 partyId='c_ord_tt1',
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
                                   trader='c_ord_tt1',
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt1',
                               size=19,
                               price=25,
                               status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    pubKey = conftest.walletsPubKeys['c_ord_tt1']
    newpubKey = GenNewWalletKey('c_ord_tt1')
    DepositAsset(partyId='c_ord_tt1',
                 pubKey=newpubKey,
                 assetId=pytest.VUSD_ID,
                 amount=1000000)

    Exception_Order_Cancellation(market=None,
                                 trader='c_ord_tt1',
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


@pytest.mark.skip(reason="disabledamends")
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
                                   trader='c_ord_tt6',
                                   tforce='GTC')
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt6',
                               size=19,
                               price=25, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTC',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Amend_Order(market=MarketID,
                trader='c_ord_tt6',
                orderId=ordId,
                sizeDelta=2)
    assert CheckOrderOnStream(market=MarketID,
                              trader='c_ord_tt6',
                              size=21,
                              price=25, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit')
    Cancel_Order(market=MarketID, trader='c_ord_tt6', orderId=ordId)
    time.sleep(3)
    order = Get_Order_ById(ordId)
    Verify_Order(order, id=ordId,
                 marketId=MarketID,
                 partyId='c_ord_tt6',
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
    User is unable to Cancel Filled order.
    """
    ord_ref_1 = Limit_Order_Submit(market=MarketID, size=20,
                                   price=41,
                                   side='Buy',
                                   trader='c_ord_tt4',
                                   tforce='GTT',
                                   expireInSecs=120)
    assert CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                              size=20,
                              price=41, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTT',
                              ordtype='Limit') is not None
    Limit_Order_Submit(market=MarketID, size=15, price=41, side='Sell',
                       trader='c_ord_tt5',
                       tforce='GTT',
                       expireInSecs=120)
    ordId = CheckOrderOnStream(market=MarketID, trader='c_ord_tt4',
                               size=20,
                               price=41, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GTT',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    Cancel_Order(market=MarketID, trader='c_ord_tt4', orderId=ordId)
    time.sleep(2)
    order = Get_Order_ById(ordId)
    Verify_Order(order, id=ordId,
                 marketId=MarketID,
                 partyId='c_ord_tt4',
                 size='20',
                 price='41',
                 remaining='5',
                 tif='GTT',
                 status='Cancelled',
                 side='Buy',
                 kind='Limit')


@pytest.mark.parametrize(
    'order_param',
    ([[19, 10, 'Buy', traders[-1], 'GTC',
       19, 10, 'Sell', traders[-1], 'GTC',
       19, 12, 'Buy', traders[-1], 'GTC',
       19, 12, 'Sell', traders[-1], 'GTC']]),
    indirect=True
)
@pytest.mark.skip(reason="NotImplemented")
def test_CancelAllForPartyId(grpc_stub_trd_data,
                             Limit_Order_Submit,
                             order_param,
                             Cancel_Order):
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

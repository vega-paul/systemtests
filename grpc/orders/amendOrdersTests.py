import base64
import pytest
import conftest
import time
from proto import vega
from proto.api import trading as trd

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                GenNewKeyAddFunds,
                                traders=['amo_1', 'amo_2']):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega.NotifyTraderAccount(traderID=pubKey, amount=100000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert response.submitted
        conftest.walletsPubKeys[trader] = pubKey
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(conftest.walletsPubKeys[trader])
        if exist_key.json()["key"].get('tainted'):
            GenNewKeyAddFunds(trader, 100000000)
        print(trader, " - ", conftest.walletsPubKeys[trader])
    pubKey = wallet_create_auth('amo_3', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=pubKey, amount=500000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['amo_3'] = pubKey
    print('amo_3 - ', pubKey)


'''
Trader has submitted Market Order.
Trader attempts to Amend the order and it fails.
Order remains the same.
'''


def test_AmendMarketOrderFail(CheckOrderOnStream,
                              Market_Order_Submit,
                              Amend_Order,
                              Get_Order_ById,
                              Verify_Order):
    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=15,
                                  side='Buy',
                                  trader='amo_2',
                                  tforce=vega.Order.TimeInForce.IOC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_2',
                                ordRef=ord_ref, size=15,
                                status=vega.Order.Status.Stopped,
                                tforce=vega.Order.TimeInForce.IOC,
                                ordtype=vega.Order.Type.MARKET
                                )
    Amend_Order(market=MarketID,
                trader='amo_3',
                orderId=ord_id,
                sizeDelta=10,
                price=5)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_2',
                              ordRef=ord_ref, size=15,
                              status=vega.Order.Status.Stopped,
                              tforce=vega.Order.TimeInForce.IOC,
                              ordtype=vega.Order.Type.MARKET
                              ) is None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_2',
                 size='15',
                 price='0',
                 remaining='15',
                 tif='IOC',
                 status='Stopped',
                 side='Buy',
                 kind='MARKET')


'''
Submit Limit GTT order.
Amend expiresAt field.

'''


@pytest.mark.parametrize("param_req", [60,
                                       90])
def test_AmendSubExpireTimeGTTOrder(CheckOrderOnStream,
                                    Limit_Order_Submit,
                                    Amend_Order,
                                    Get_Order_ById,
                                    AddSubVegaTime,
                                    Verify_Order,
                                    param_req):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_2',
                                   tforce=vega.Order.TimeInForce.GTT,
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_2',
                                size=10,
                                price=30, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTT,
                                ordtype=vega.Order.Type.LIMIT)
    newExpireTime = AddSubVegaTime(param_req)
    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                timeInForce=vega.Order.TimeInForce.GTT,
                expireInSecs=param_req)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_2',
                              size=10,
                              price=30,
                              status=vega.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTT,
                              ordtype=vega.Order.Type.LIMIT,
                              expiresAt=newExpireTime) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_2',
                 size='10',
                 price='30',
                 remaining='10',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='LIMIT')


'''
Amends a GTT order setting the expiresAt to current
time - 60 seconds:
Result: Order Status will be set to Expired
'''


def test_AmendPastExpireNoTIFGTTOrder(CheckOrderOnStream,
                                      Limit_Order_Submit,
                                      Amend_Order,
                                      ):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_2',
                                   tforce=vega.Order.TimeInForce.GTT,
                                   expireInSecs=600)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_2',
                                size=10,
                                price=30, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTT,
                                ordtype=vega.Order.Type.LIMIT)
    time.sleep(5)
    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                expireInSecs=-3)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_2',
                              size=10,
                              price=30,
                              status=vega.Order.Status.Expired,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTT,
                              ordtype=vega.Order.Type.LIMIT,
                              ) is not None


'''
Trader submits Buy GTC order.
The order's price is being amended.
Result: Order has a new Price
'''


def test_AmendPriceGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                            Amend_Order,
                            Get_Order_ById,
                            Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='amo_1',
                                   tforce=vega.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=21,
                                price=22, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTC,
                                ordtype=vega.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=20
                )
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=21,
                              price=20, status=vega.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTC,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_1',
                 size='21',
                 price='20',
                 remaining='21',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='LIMIT')


'''
Trader submits Buy GTC order.
Trader amends order by increasing its size.
Result: Order has a new bigger Size
'''


def test_AmendSizeIncreaseGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                   Amend_Order,
                                   Get_Order_ById,
                                   Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='amo_1',
                                   tforce=vega.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=21,
                                price=22, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTC,
                                ordtype=vega.Order.Type.LIMIT)
    # remove price when validation refactored
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=22,
                sizeDelta=5)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=26,
                              price=22, status=vega.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTC,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_1',
                 size='26',
                 price='22',
                 remaining='26',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='LIMIT')


'''
Trader submits Buy GTC order.
Trader amends order by decreasing its size.
Result: Order has a new smaller Size
'''


def test_AmendSizeReduceGTCOrder(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 Amend_Order,
                                 Get_Order_ById,
                                 Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_1',
                                   tforce=vega.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=10,
                                price=30, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTC,
                                ordtype=vega.Order.Type.LIMIT)
    # remove price when validation refactored
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=30,
                timeInForce=vega.Order.TimeInForce.GTC,
                sizeDelta=-5)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=5,
                              price=30, status=vega.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTC,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_1',
                 size='5',
                 price='30',
                 remaining='5',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='LIMIT')


'''
Trader submits Buy GTC order.
Trader amends order by decreasing its size
below the original size.
Result: Order is Cancelled
'''


def test_AmendInvSizeGTCOrder(CheckOrderOnStream,
                              Limit_Order_Submit,
                              Amend_Order,
                              Get_Order_ById,
                              Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_1',
                                   tforce=vega.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=10,
                                price=30, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTC,
                                ordtype=vega.Order.Type.LIMIT)
    # remove price when validation refactored
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=30,
                timeInForce=vega.Order.TimeInForce.GTC,
                sizeDelta=-15)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=10,
                              price=30, status=vega.Order.Status.Cancelled,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTC,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_1',
                 size='10',
                 price='30',
                 remaining='10',
                 tif='GTC',
                 status='Cancelled',
                 side='Sell',
                 kind='LIMIT')


'''
Trader submits Buy GTC order.
Trader amends order by decreasing its size to 0.
Result: Order is Expired
'''


def test_AmendSizeToZeroGTCOrder(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 Amend_Order,
                                 Get_Order_ById,
                                 Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_1',
                                   tforce=vega.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=10,
                                price=30, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTC,
                                ordtype=vega.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=30,
                timeInForce=vega.Order.TimeInForce.GTC,
                sizeDelta=-10)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=10,
                              price=30, status=vega.Order.Status.Cancelled,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTC,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_1',
                 size='10',
                 price='30',
                 remaining='10',
                 tif='GTC',
                 status='Cancelled',
                 side='Sell',
                 kind='LIMIT')


'''
Trader submits Sell GTC order.
Different Trader tries to amends order price.
Result: Order is not amended
'''


def test_AmendTraderGTCOrder(CheckOrderOnStream,
                             Limit_Order_Submit,
                             Amend_Order,
                             Get_Order_ById,
                             Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_1',
                                   tforce=vega.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=10,
                                price=30, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTC,
                                ordtype=vega.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                price=30)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=10,
                              price=30, status=vega.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTC,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_1',
                 size='10',
                 price='30',
                 remaining='10',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='LIMIT')


'''
Trader submits Sell GTC order.
Trader amends order to GTT.
Result: Order becomes GTT order
'''


def test_AmendGTCToGTTOrder(CheckOrderOnStream,
                            Limit_Order_Submit,
                            Amend_Order,
                            Get_Order_ById,
                            Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_1',
                                   tforce=vega.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=10,
                                price=30, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTC,
                                ordtype=vega.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                # price=10,
                timeInForce=vega.Order.TimeInForce.GTT,
                expireInSecs=60)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=10,
                              price=30,
                              status=vega.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTT,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_1',
                 size='10',
                 price='30',
                 remaining='10',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='LIMIT')


'''
Trader submits Limit GTC order.
Trader generates new key and add funds.
Attempt to amend GTC order fails.
'''


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1753")
def test_AmendPriceDifferentPubKey(CheckOrderOnStream,
                                   Limit_Order_Submit,
                                   Amend_Order,
                                   GenNewKeyAddFunds,
                                   Get_Order_ById,
                                   Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='amo_1',
                                   tforce=vega.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=21,
                                price=22, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTC,
                                ordtype=vega.Order.Type.LIMIT)
    pubkey = conftest.walletsPubKeys['amo_1']
    GenNewKeyAddFunds('amo_1', 100000000)
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=30)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=21,
                              price=30,
                              status=vega.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTC,
                              ordtype=vega.Order.Type.LIMIT) is None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId=pubkey,
                 size='21',
                 price='22',
                 remaining='22',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='LIMIT')


'''
After submitting an order,
the trader's public key is tainted.
Trader attempts to amend the order
and fails.
'''


def test_AmendPriceTaintedKey(CheckOrderOnStream,
                              Limit_Order_Submit,
                              grpc_stub_trd,
                              Get_Order_ById,
                              GenNewKeyAddFunds):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    wcli.login('amo_1', conftest.good_pass)
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='amo_1',
                                   tforce=vega.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=21,
                                price=22, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTC,
                                ordtype=vega.Order.Type.LIMIT)
    assert isinstance(ord_id, str)
    wcli.taintkey(conftest.walletsPubKeys['amo_1'],
                  conftest.good_pass)
    request = trd.AmendOrderRequest(
        amendment=vega.OrderAmendment(
            partyID=conftest.walletsPubKeys['amo_1'],
            marketID=MarketID,
            orderID=ord_id))
    request.amendment.price.value = 15
    response = grpc_stub_trd.PrepareAmendOrder(request)
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.walletsPubKeys['amo_1'])
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted"}'
    # response = Get_Order_ById(ord_id)
    # print(response)


'''
Limit GTC order is submitted.
User amends order with new price and size that causes
margin check to fail.
'''


def test_AmendPriceMarginCheckFail(CheckOrderOnStream,
                                   Limit_Order_Submit,
                                   Amend_Order,
                                   Get_Order_ById,
                                   Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=5,
                                   price=10,
                                   side='Buy',
                                   trader='amo_3',
                                   tforce=vega.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_3',
                                size=5,
                                price=10, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTC,
                                ordtype=vega.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_3',
                orderId=ord_id,
                sizeDelta=800,
                price=500)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_3',
                              size=5,
                              price=10, status=vega.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTC,
                              ordtype=vega.Order.Type.LIMIT) is None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_3',
                 size='5',
                 price='10',
                 remaining='5',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='LIMIT')


'''
Amends a GTT order setting the expiresAt to current
time - 60 seconds and setting the TiF to GTT during
the amend request:
Result: Order Status will remain Active
'''


def test_AmendPastExpireTIFGTTOrder(CheckOrderOnStream,
                                    Limit_Order_Submit,
                                    Amend_Order,
                                    Get_Order_ById,
                                    Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=40,
                                   side='Sell',
                                   trader='amo_2',
                                   tforce=vega.Order.TimeInForce.GTT,
                                   expireInSecs=600)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_2',
                                size=10,
                                price=40, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTT,
                                ordtype=vega.Order.Type.LIMIT)
    time.sleep(5)
    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                timeInForce=vega.Order.TimeInForce.GTT,
                expireInSecs=-3)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_2',
                              size=10,
                              price=40,
                              status=vega.Order.Status.Expired,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTT,
                              ordtype=vega.Order.Type.LIMIT,
                              )
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_2',
                 size='10',
                 price='40',
                 remaining='10',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='LIMIT')


'''
Amends a GTT order setting it TiF to GTC:
Result: Order Status will be set to GTC
'''


def test_AmendOrderGTT_ToGTC(CheckOrderOnStream,
                             Limit_Order_Submit,
                             Amend_Order,
                             Get_Order_ById,
                             Verify_Order):
    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=10,
                                 price=40,
                                 side='Sell',
                                 trader='amo_2',
                                 expireInSecs=600,
                                 tforce=vega.Order.TimeInForce.GTT)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_2',
                                size=10,
                                price=40,
                                status=vega.Order.Status.Active,
                                ordRef=ord_ref,
                                tforce=vega.Order.TimeInForce.GTT,
                                ordtype=vega.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                timeInForce=vega.Order.TimeInForce.GTC)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_2',
                              size=10,
                              price=40,
                              status=vega.Order.Status.Active,
                              ordRef=ord_ref,
                              tforce=vega.Order.TimeInForce.GTC,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_2',
                 size='10',
                 price='40',
                 remaining='10',
                 tif='GTC',
                 status='Active',
                 side='Sell',
                 kind='LIMIT')


'''
Trader submits a GTC order.
Trader updates order to a GTT and expiresAt in the past.
Order is Expired.
'''


def test_AmendGTCToGTTExpireOrder(CheckOrderOnStream,
                                  Limit_Order_Submit,
                                  Amend_Order,
                                  Get_Order_ById,
                                  Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=45,
                                   side='Sell',
                                   trader='amo_2',
                                   tforce=vega.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_2',
                                size=10,
                                price=45, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTC,
                                ordtype=vega.Order.Type.LIMIT)
    time.sleep(5)
    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                # price=10,
                timeInForce=vega.Order.TimeInForce.GTT,
                expireInSecs=-3)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_2',
                              size=10,
                              price=45,
                              status=vega.Order.Status.Expired,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTT,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_2',
                 size='10',
                 price='45',
                 remaining='10',
                 tif='GTT',
                 status='Expired',
                 side='Sell',
                 kind='LIMIT')


'''
Original GTT order has been submitted.
sizeDelta has been modified.
'''


def test_AmendSizeGTTOrder(CheckOrderOnStream,
                           Limit_Order_Submit,
                           Amend_Order,
                           Get_Order_ById,
                           Verify_Order):
    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=10,
                                 price=50,
                                 side='Sell',
                                 trader='amo_2',
                                 expireInSecs=600,
                                 tforce=vega.Order.TimeInForce.GTT)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_2',
                                size=10,
                                price=50,
                                status=vega.Order.Status.Active,
                                ordRef=ord_ref,
                                tforce=vega.Order.TimeInForce.GTT,
                                ordtype=vega.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                timeInForce=vega.Order.TimeInForce.TIF_UNSPECIFIED,
                sizeDelta=-9)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_2',
                              size=1,
                              price=50,
                              status=vega.Order.Status.Active,
                              ordRef=ord_ref,
                              tforce=vega.Order.TimeInForce.GTT,
                              remaining=1,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_2',
                 size='1',
                 price='50',
                 remaining='1',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='LIMIT')


'''
Amend GTT order size to 0.
Order is Cancelled.
'''


def test_AmendGTTOrderToZero(CheckOrderOnStream,
                             Limit_Order_Submit,
                             Amend_Order,
                             Get_Order_ById,
                             Verify_Order):
    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=10,
                                 price=55,
                                 side='Sell',
                                 trader='amo_2',
                                 expireInSecs=600,
                                 tforce=vega.Order.TimeInForce.GTT)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_2',
                                size=10,
                                price=55,
                                status=vega.Order.Status.Active,
                                ordRef=ord_ref,
                                tforce=vega.Order.TimeInForce.GTT,
                                ordtype=vega.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                timeInForce=vega.Order.TimeInForce.TIF_UNSPECIFIED,
                sizeDelta=-10)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_2',
                              size=10,
                              price=55,
                              status=vega.Order.Status.Cancelled,
                              ordRef=ord_ref,
                              tforce=vega.Order.TimeInForce.GTT,
                              remaining=10,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_2',
                 size='10',
                 price='55',
                 remaining='10',
                 tif='GTT',
                 status='Cancelled',
                 side='Sell',
                 kind='LIMIT')


'''
Submit Limit GTT order.
Amend order price as first amend.
Amend order size as the second amend.
'''


def test_AmendPriceThenSizeGTTOrder(CheckOrderOnStream,
                                    Limit_Order_Submit,
                                    Amend_Order,
                                    Get_Order_ById,
                                    AddSubVegaTime,
                                    Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=60,
                                   side='Sell',
                                   trader='amo_2',
                                   tforce=vega.Order.TimeInForce.GTT,
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_2',
                                size=10,
                                price=60, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTT,
                                ordtype=vega.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                price=61,
                timeInForce=vega.Order.TimeInForce.TIF_UNSPECIFIED
                )
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_2',
                              size=10,
                              price=61,
                              status=vega.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTT,
                              ordtype=vega.Order.Type.LIMIT) is not None

    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                sizeDelta=10,
                timeInForce=vega.Order.TimeInForce.TIF_UNSPECIFIED
                )
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_2',
                              size=20,
                              price=61,
                              status=vega.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTT,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_2',
                 size='20',
                 price='61',
                 remaining='20',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='LIMIT')


'''
Submit Limit GTT order.
Amend order price and sizeDelta.
Amend order size as the second amend.
'''


def test_AmendBothPriceSizeGTTOrder(CheckOrderOnStream,
                                    Limit_Order_Submit,
                                    Amend_Order,
                                    Get_Order_ById,
                                    AddSubVegaTime,
                                    Verify_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=62,
                                   side='Sell',
                                   trader='amo_2',
                                   tforce=vega.Order.TimeInForce.GTT,
                                   expireInSecs=120)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_2',
                                size=10,
                                price=62, status=vega.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega.Order.TimeInForce.GTT,
                                ordtype=vega.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                price=62,
                sizeDelta=-5,
                timeInForce=vega.Order.TimeInForce.TIF_UNSPECIFIED
                )
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_2',
                              size=5,
                              price=62,
                              status=vega.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega.Order.TimeInForce.GTT,
                              ordtype=vega.Order.Type.LIMIT) is not None
    order = Get_Order_ById(ord_id)
    print(order)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId='amo_2',
                 size='5',
                 price='62',
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Sell',
                 kind='LIMIT')

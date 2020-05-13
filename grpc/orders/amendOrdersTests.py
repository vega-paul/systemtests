import conftest
import pytest
import vega_pb2
import trading_pb2 as trd
import base64
from google.protobuf.json_format import MessageToJson
import json

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                GenNewKeyAddFunds,
                                traders=['amo_1', 'amo_2']):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(traderID=pubKey,
                                               amount=100000000)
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
        notif=vega_pb2.NotifyTraderAccount(traderID=pubKey,
                                           amount=500000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['amo_3'] = pubKey
    print('amo_3 - ', pubKey)


# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1588")
def test_AmendPriceGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                            Amend_Order,
                            Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='amo_1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=21,
                                price=22, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=20
                )
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=21,
                              price=20, status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


def test_AmendSizeIncreaseGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                                   Amend_Order,
                                   Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='amo_1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=21,
                                price=22, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    # remove price when validation refactored
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=22,
                sizeDelta=5)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=26,
                              price=22, status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1588")

def test_AmendSizeReduceGTCOrder(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 Amend_Order,
                                 Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=10,
                                price=30, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    # remove price when validation refactored
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=30,
                timeInForce=vega_pb2.Order.TimeInForce.GTC,
                sizeDelta=-5)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=5,
                              price=30, status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


def test_AmendInvSizeGTCOrder(CheckOrderOnStream,
                              Limit_Order_Submit,
                              Amend_Order,
                              ):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=10,
                                price=30, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    # remove price when validation refactored
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=30,
                timeInForce=vega_pb2.Order.TimeInForce.GTC,
                sizeDelta=-15)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=10,
                              price=30, status=vega_pb2.Order.Status.Cancelled,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


# @pytest.mark.skip(reason="Amend rewritten")
def test_AmendSizeToZeroGTCOrder(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 Amend_Order,
                                 ):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=10,
                                price=30, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    # should remove price when validation gets refactored
    # revisit error message whn sizeDelta is 0
    # Exception_Amend_Order(market=MarketID,
    #                       trader='amo_1',
    #                       orderId=ord_id,
    #                       errMsg='no field amended when amending order',
    #                       price=30,
    #                       timeInForce=vega_pb2.Order.TimeInForce.GTC,
    #                       sizeDelta=0)
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=30,
                timeInForce=vega_pb2.Order.TimeInForce.GTC,
                sizeDelta=-10)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=10,
                              price=30, status=vega_pb2.Order.Status.Cancelled,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


def test_AmendTraderGTCOrder(CheckOrderOnStream,
                             Limit_Order_Submit,
                             Amend_Order,
                             Get_Order_ById):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=10,
                                price=30, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    # should remove price when validation gets refactored
    # error message also shows: 'Key not found'
    # Exception_Amend_Order(market=MarketID,
    #                       trader='amo_2',
    #                       orderId=ord_id,
    #                       errMsg='amend order failure',
    #                       price=30)
    #                       #sizeDelta=-5)

    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                price=30)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=10,
                              price=30, status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


def test_AmendGTCToGTTOrder(CheckOrderOnStream,
                            Limit_Order_Submit,
                            Amend_Order,
                            Check_Amend_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=10,
                                   price=30,
                                   side='Sell',
                                   trader='amo_1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=10,
                                price=30, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                # price=10,
                timeInForce=vega_pb2.Order.TimeInForce.GTT,
                expireInSecs=60)
    # Check_Amend_Order(market=MarketID,
    #                   trader='amo_1',
    #                   orderId=ord_id,
    #                   price=10,
    #                   size=10,
    #                   side='Sell',
    #                   timeInForce=vega_pb2.Order.TimeInForce.GTT)

    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=10,
                              price=30,
                              status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTT,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


@pytest.mark.skip(reason="Amend rewritten")
def test_AmendPriceDifferentPubKey(CheckOrderOnStream,
                                   Limit_Order_Submit,
                                   Amend_Order,
                                   GenNewKeyAddFunds):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='amo_1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=21,
                                price=22, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    GenNewKeyAddFunds('amo_1', 100000000)
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=30)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_1',
                              size=21,
                              price=22,
                              status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


@pytest.mark.skip(reason="Amend rewritten")
def test_AmendPriceTaintedKey(CheckOrderOnStream,
                              Limit_Order_Submit,
                              grpc_stub_trd,
                              Get_Order_ById,
                              GenNewKeyAddFunds):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('amo_1', conftest.good_pass)
    # new_key = wcli.getkey(conftest.walletsPubKeys['amo_1'])
    # if new_key.json()["key"].get('tainted'):
    #     GenNewKeyAddFunds('amo_1', 10000000)
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='amo_1',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=21,
                                price=22, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    assert isinstance(ord_id, str)
    wcli.taintkey(conftest.walletsPubKeys['amo_1'],
                  conftest.good_pass)
    request = trd.AmendOrderRequest(
        amendment=vega_pb2.OrderAmendment(
            partyID=conftest.walletsPubKeys['amo_1'],
            marketID=MarketID,
            orderID=ord_id))
    request.amendment.price = 15
    response = grpc_stub_trd.PrepareAmendOrder(request)
    json_resp = json.loads(
        MessageToJson(response,
                      including_default_value_fields=True))
    print(json_resp)
    # assert (json_resp['pendingOrder']['status'] == 'Active')
    r = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
                    conftest.walletsPubKeys['amo_1'])
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted"}'
    response = Get_Order_ById(ord_id)
    print(response)


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1656")
def test_AmendPriceMarginCheckFail(CheckOrderOnStream,
                                   Limit_Order_Submit,
                                   Amend_Order):
    ord_ref_1 = Limit_Order_Submit(market=MarketID,
                                   size=5,
                                   price=10,
                                   side='Buy',
                                   trader='amo_3',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_3',
                                size=5,
                                price=10, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref_1,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    Amend_Order(market=MarketID,
                trader='amo_3',
                orderId=ord_id,
                sizeDelta=800,
                price=500)
    assert CheckOrderOnStream(market=MarketID,
                              trader='amo_3',
                              size=5,
                              price=10, status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None

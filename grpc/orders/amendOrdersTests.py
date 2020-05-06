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
                                               amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert response.submitted
        conftest.tradersTokenDict[trader] = pubKey
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(conftest.tradersTokenDict[trader])
        if exist_key.json()["key"].get('tainted'):
            GenNewKeyAddFunds(trader, 100000000)


@pytest.mark.skip(reason='Amend functionality - WIP')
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
    response = Get_Order_ById(ord_id)
    print(response)


@pytest.mark.skip(reason='Amend functionality - WIP')
def test_AmendSizeAddGTCOrder(CheckOrderOnStream, Limit_Order_Submit,
                              Amend_Order,
                              Get_Order_ById):
    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=21,
                                 price=22,
                                 side='Buy',
                                 trader='amo_1',
                                 tforce=vega_pb2.Order.TimeInForce.GTC)
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='amo_1',
                                size=21,
                                price=22, status=vega_pb2.Order.Status.Active,
                                ordRef=ord_ref,
                                tforce=vega_pb2.Order.TimeInForce.GTC,
                                ordtype=vega_pb2.Order.Type.LIMIT)
    # remove price when validation refactored
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                sizeDelta=5)
    response = Get_Order_ById(ord_id)
    print(response)
    assert response['size'] == '26'


@pytest.mark.skip(reason='Amend functionality - WIP')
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
                price=10,
                timeInForce=vega_pb2.Order.TimeInForce.GTC,
                sizeDelta=-5)
    response = Get_Order_ById(ord_id)
    print(response)
    assert response['size'] == '5'


# @pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1516")
@pytest.mark.skip(reason='Amend functionality - WIP')
def test_AmendInvSizeGTCOrder(CheckOrderOnStream,
                              Limit_Order_Submit,
                              Exception_Amend_Order,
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
    Exception_Amend_Order(market=MarketID,
                          trader='amo_1',
                          orderId=ord_id,
                          errMsg='invalid amendment size delta',
                          price=30,
                          sizeDelta=-15)
    response = Get_Order_ById(ord_id)
    print(response)


# @pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1516")
@pytest.mark.skip(reason='Amend functionality - WIP')
def test_AmendSizeToZeroGTCOrder(CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 Exception_Amend_Order,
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
    # revisit error message whn sizeDelta is 0
    Exception_Amend_Order(market=MarketID,
                          trader='amo_1',
                          orderId=ord_id,
                          errMsg='no field amended when amending order',
                          price=30,
                          timeInForce=vega_pb2.Order.TimeInForce.GTC,
                          sizeDelta=0)
    response = Get_Order_ById(ord_id)
    print(response)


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
    #                       price=30,
    #                       sizeDelta=-5)
    Amend_Order(market=MarketID,
                trader='amo_2',
                orderId=ord_id,
                # price=30,
                sizeDelta=-5)
    response = Get_Order_ById(ord_id)
    print(response)
    assert response['size'] == '10'


def test_AmendGTCToGTTOrder(CheckOrderOnStream,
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
    Amend_Order(market=MarketID,
                trader='amo_1',
                orderId=ord_id,
                price=10,
                timeInForce=vega_pb2.Order.TimeInForce.GTT,
                expireInSecs=60)
    response = Get_Order_ById(ord_id)
    print(response)


@pytest.mark.skip(reason='Amend functionality - WIP')
def test_AmendPriceDifferentPubKey(CheckOrderOnStream,
                                   Limit_Order_Submit,
                                   Exception_Amend_Order,
                                   Get_Order_ById,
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
    GenNewKeyAddFunds('amo_1', 1000000)
    Exception_Amend_Order(market=MarketID,
                          trader='amo_1',
                          orderId=ord_id,
                          errMsg='amend order failure',
                          price=30)
    response = Get_Order_ById(ord_id)
    print(response)


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1516")
def test_AmendPriceTaintedKey(CheckOrderOnStream,
                              Limit_Order_Submit,
                              grpc_stub_trd,
                              Get_Order_ById,
                              GenNewKeyAddFunds):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    wcli.login('amo_1', conftest.good_pass)
    new_key = wcli.getkey(conftest.tradersTokenDict['amo_1'])
    if new_key.json()["key"].get('tainted'):
        GenNewKeyAddFunds('amo_1', 10000000)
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
    wcli.taintkey(conftest.tradersTokenDict['amo_1'],
                  conftest.good_pass)
    request = trd.AmendOrderRequest(
        amendment=vega_pb2.OrderAmendment(
            partyID=conftest.tradersTokenDict['amo_1'],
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
                    conftest.tradersTokenDict['amo_1'])
    assert r.status_code == 403
    assert r.text == '{"error":"public key is tainted"}'
    response = Get_Order_ById(ord_id)
    print(response)

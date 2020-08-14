import json
import pytest
import time
from google.protobuf.json_format import MessageToJson
from grpcTesting import conftest
from proto.api import trading as trd

vt_req = trd.VegaTimeResponse()

# return orders_sub_req
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
marketsList = []

# traders = ['george', 'test_trader_1',
#            'test_trader_2',
#            'test_trader_3', 'test_trader_4',
#            'test_trader_5', 'test_trader_6',
#            'test_trader_7']

traders = []
for n in range(8):
    traders.append(conftest.stringRand(10))


def pytest_namespace():
    return {'VUSD_ID': None}


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                grpc_stub_trd_data,
                                FindAssetId,
                                DepositAsset
                                ):
    pytest.VUSD_ID = FindAssetId('VUSD')
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)
        conftest.orders[trader] = []
        print(trader, " - ", pubKey)
    # response = grpc_stub_trd_data.Markets(Empty())
    # if response:
    #     jsons = json.loads(
    #         MessageToJson(response, including_default_value_fields=True))
    #     for i in range(0, len(jsons['markets'])):
    #         print(jsons['markets'][i])
    #         assert ('id' in jsons['markets'][i])
    # else:
    #     assert False, "Unable to get Markets list"


@pytest.mark.parametrize(
    'order_param',
    ([2, 15, 'Buy', traders[0], 'IOC'],
     [6, 17, 'Buy', traders[1], 'GTC'],
     [2, 15, 'Buy', traders[2], 'FOK']),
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

    rp_logger.info("Step1. Submit GTC Limit Order")
    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4])
    rp_logger.info("Step2. Check Order received on stream")
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader=order_param[3],
                                size=order_param[0],
                                price=order_param[1],
                                ordRef=ord_ref,
                                tforce=order_param[4],
                                ordtype='Limit')
    rp_logger.info("Step3. Fetch Order by Market and ID Request")
    request = trd.OrderByMarketAndIdRequest(
        marketID=MarketID,
        orderID=ord_id)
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
    request = trd.OrdersByMarketRequest(marketID=MarketID)
    response = grpc_stub_trd_data.OrdersByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    rp_logger.info(
        "Step2. Go through the list of all orders and check all fields present")
    for i in range(0, len(jsons['orders'])):
        OrderListHasAllFields(jsons['orders'][i])


@pytest.mark.parametrize(
    'order_param',
    ([2, 15, 'Buy', traders[0], 'IOC'],
     [6, 17, 'Buy', traders[1], 'GTC'],
     [2, 15, 'Buy', traders[2], 'FOK']),
    indirect=True
)
def test_OrdersByPartyId(Limit_Order_Submit,
                         grpc_stub_trd_data,
                         order_param,
                         OrderListHasAllFields):
    """
    Check that orders belong to the given
    PartyId using OrdersByParty.
    """
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    request = trd.OrdersByPartyRequest(
        partyID=conftest.walletsPubKeys[order_param[3]])
    response = grpc_stub_trd_data.OrdersByParty(request)
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    for i in range(0, len(jsons['orders'])):
        OrderListHasAllFields(jsons['orders'][i])


@pytest.mark.parametrize(
    'order_param',
    ([2, 15, 'Buy', traders[0], 'IOC'],
     [6, 17, 'Buy', traders[1], 'GTC'],
     [2, 15, 'Buy', traders[2], 'FOK']),
    indirect=True
)
def test_OrdersByOrderId(grpc_stub_trd_data,
                         Limit_Order_Submit,
                         CheckOrderOnStream,
                         Get_Order_ById,
                         Verify_Order,
                         order_param):
    """
    Check that orders can be retrieved
    with OrdersByOrderId.
    """
    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4])
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader=order_param[3],
                                size=order_param[0],
                                price=order_param[1],
                                ordRef=ord_ref,
                                tforce=order_param[4],
                                ordtype='Limit')
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=MarketID,
                 partyId=order_param[3],
                 size=str(order_param[0]),
                 price=str(order_param[1]),
                 tif=order_param[4],
                 side=order_param[2],
                 kind='Limit')


@pytest.mark.parametrize(
    'order_param',
    ([2, 15, 'Sell', traders[0], 'IOC'],
     [6, 13, 'Buy', traders[1], 'GTC'],
     [2, 10, 'Buy', traders[2], 'FOK']),
    indirect=True
)
def test_OrderByReference(grpc_stub_trd_data,
                          Limit_Order_Submit,
                          order_param, OrderHasAllFields):
    """
    Check that orders can be retrieved
    with OrdersByReference.
    """
    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4])
    time.sleep(3)
    request = trd.OrderByReferenceRequest(
        reference=str(ord_ref))
    response = grpc_stub_trd_data.OrderByReference(request)
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    OrderHasAllFields(jsons)

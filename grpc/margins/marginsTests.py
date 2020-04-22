import json
import conftest
import pytest
from google.protobuf.json_format import MessageToJson
import vega_pb2
import trading_pb2 as trd

vt_req = trd.VegaTimeResponse()

# return orders_sub_req
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                traders=['margt_1']):
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(traderID=pubKey,
                                               amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert response.submitted
        conftest.tradersTokenDict[trader] = pubKey


def test_MarginLevel_StoppedFOK(Market_Order_Submit, grpc_stub_trd_data,
                                CheckOrderOnStream):
    ord_ref = Market_Order_Submit(market=MarketID, size=50,
                                  side='Buy',
                                  trader='margt_1',
                                  tforce=vega_pb2.Order.TimeInForce.FOK)
    assert CheckOrderOnStream(market=MarketID,
                              trader='margt_1',
                              ordRef=ord_ref,
                              size=50,
                              status=vega_pb2.Order.Status.Stopped,
                              tforce=vega_pb2.Order.TimeInForce.FOK,
                              ordtype=vega_pb2.Order.Type.MARKET) is not None
    request = trd.MarginLevelsRequest(
        partyID=conftest.tradersTokenDict['margt_1'])
    response = grpc_stub_trd_data.MarginLevels(request)
    if response:
        jsons = json.loads(
            MessageToJson(
                response, including_default_value_fields=True))
        print(jsons)
        assert jsons['marginLevels'][0]['marketID'] == MarketID
        assert jsons['marginLevels'][0]
        ['partyID'] == conftest.tradersTokenDict['margt_1']
        assert 'collateralReleaseLevel' in jsons['marginLevels'][0]
        assert 'searchLevel' in jsons['marginLevels'][0]
        assert 'initialMargin' in jsons['marginLevels'][0]
        assert 'maintenanceMargin' in jsons['marginLevels'][0]
        assert 'timestamp' in jsons['marginLevels'][0]

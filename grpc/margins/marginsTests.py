import json
import pytest

from google.protobuf.json_format import MessageToJson

import conftest
from proto import vega
from proto.api import trading as trd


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
            notif=vega.NotifyTraderAccount(traderID=pubKey, amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert response.submitted
        conftest.walletsPubKeys[trader] = pubKey


def test_MarginLevel_StoppedFOK(Market_Order_Submit, grpc_stub_trd_data,
                                CheckOrderOnStream):
    ord_ref = Market_Order_Submit(market=MarketID, size=50,
                                  side=vega.Side.SIDE_BUY,
                                  trader='margt_1',
                                  tforce=vega.Order.TimeInForce.TIF_FOK)
    assert CheckOrderOnStream(market=MarketID,
                              trader='margt_1',
                              ordRef=ord_ref,
                              size=50,
                              status=vega.Order.Status.STATUS_STOPPED,
                              tforce=vega.Order.TimeInForce.TIF_FOK,
                              ordtype=vega.Order.Type.TYPE_MARKET) is not None
    request = trd.MarginLevelsRequest(
        partyID=conftest.walletsPubKeys['margt_1'])
    response = grpc_stub_trd_data.MarginLevels(request)
    if response:
        jsons = json.loads(
            MessageToJson(
                response, including_default_value_fields=True))
        print(jsons)
        assert jsons['marginLevels'][0]['marketID'] == MarketID
        assert jsons['marginLevels'][0]
        ['partyID'] == conftest.walletsPubKeys['margt_1']
        assert 'collateralReleaseLevel' in jsons['marginLevels'][0]
        assert 'searchLevel' in jsons['marginLevels'][0]
        assert 'initialMargin' in jsons['marginLevels'][0]
        assert 'maintenanceMargin' in jsons['marginLevels'][0]
        assert 'timestamp' in jsons['marginLevels'][0]

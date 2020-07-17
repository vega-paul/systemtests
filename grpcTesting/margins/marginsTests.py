import asyncio
import pytest
from grpcTesting import conftest
from proto import vega
from proto.api import trading as trd
from concurrent.futures import ThreadPoolExecutor

vt_req = trd.VegaTimeResponse()

# return orders_sub_req
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'
_executor = ThreadPoolExecutor(20)


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def marginlevs_sub(market, pubKey, grpc_stub_trd_data):
    margins_sub_req = trd.MarginLevelsSubscribeRequest(
        marketID=market, partyID=pubKey)

    return grpc_stub_trd_data.MarginLevelsSubscribe(
        margins_sub_req, timeout=15)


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


@pytest.mark.asyncio
async def test_MarginLevel_StoppedFOK(Market_Order_Submit,
                                      grpc_stub_trd_data,
                                      CheckOrderOnStream,
                                      CheckSubMarginLevels):
    mlevs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        marginlevs_sub,
                        MarketID,
                        conftest.walletsPubKeys['margt_1'],
                        grpc_stub_trd_data)

    ord_ref = Market_Order_Submit(market=MarketID, size=50,
                                  side='Buy',
                                  trader='margt_1',
                                  tforce='FOK')
    assert CheckOrderOnStream(market=MarketID,
                              trader='margt_1',
                              ordRef=ord_ref,
                              size=50,
                              status='Stopped',
                              tforce='FOK',
                              ordtype='Market') is not None
    CheckSubMarginLevels(mlevs, asset='VUSD', maintMargin=3710306,
                         initMargin=4452367, collRelLev=5194428)
    # request = trd.MarginLevelsRequest(
    #     partyID=conftest.walletsPubKeys['margt_1'])
    # response = grpc_stub_trd_data.MarginLevels(request)
    # if response:
    #     jsons = json.loads(
    #         MessageToJson(
    #             response, including_default_value_fields=True))
    #     print(jsons)
    #     assert jsons['marginLevels'][0]['marketID'] == MarketID
    #     assert jsons['marginLevels'][0]
    #     ['partyID'] == conftest.walletsPubKeys['margt_1']
    #     assert 'collateralReleaseLevel' in jsons['marginLevels'][0]
    #     assert 'searchLevel' in jsons['marginLevels'][0]
    #     assert 'initialMargin' in jsons['marginLevels'][0]
    #     assert 'maintenanceMargin' in jsons['marginLevels'][0]
    #     assert 'timestamp' in jsons['marginLevels'][0]

import json
import pytest
from google.protobuf.json_format import MessageToJson
from grpcTesting import conftest
from proto.api import trading as trd

vt_req = trd.VegaTimeResponse()
MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'


def pytest_namespace():
    return {'VUSD_ID': None}


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                FindAssetId,
                                DepositAsset,
                                traders=['pacc_1']):
    pytest.VUSD_ID = FindAssetId('VUSD')
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)


def test_PartyAccountsRequest(grpc_stub_trd_data):
    for pubKey in conftest.walletsPubKeys:
        request = trd.PartyAccountsRequest(partyID=pubKey)
        response = grpc_stub_trd_data.PartyAccounts(request)
        if response:
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            i = 0
            for i in range(0, len(jsons['accounts'])):
                print(jsons['accounts'])
                assert (jsons['accounts'][i]['owner'] == pubKey)
                assert ('asset' in jsons['accounts'][i])
                assert ('type' in jsons['accounts'][i])
                assert \
                    jsons['accounts'][i]['type'] != \
                    conftest.accTypeStrD.get('Margin'), \
                    "There should be no Margin account if no orders placed"
                assert 'balance' in jsons['accounts'][i] == '1000'
        else:
            assert False


def test_MarginLevels(grpc_stub_trd_data):
    for pubKey in conftest.walletsPubKeys:
        request = trd.MarginLevelsRequest(partyID=pubKey)
        response = grpc_stub_trd_data.MarginLevels(request)
        if response:
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            assert (jsons['marginLevels'] == [])
        else:
            assert False

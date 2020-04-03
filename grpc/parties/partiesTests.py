import json
import os
import sys
import conftest
import pytest

sys.path.append(os.path.abspath('grpc'))
sys.path.append(os.path.abspath('grpc/generated'))
from google.protobuf.json_format import MessageToJson
import vega_pb2

from trading_pb2 import NotifyTraderAccountRequest

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'

from trading_pb2 import PartyAccountsRequest


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                traders=['pacc_1']):
    for trader in traders:
        token = wallet_create_auth(trader, conftest.good_pass)
        req = NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(traderID=token, amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert str(response).rstrip('\n') == "submitted: true"
        conftest.tradersTokenDict[trader] = token


def test_PartyAccountsRequest(grpc_stub_trd_data):
    for token in conftest.tradersTokenDict:
        request = PartyAccountsRequest(partyID=token)
        response = grpc_stub_trd_data.PartyAccounts(request)
        if response:
            jsons = json.loads(
                MessageToJson(
                    response, including_default_value_fields=True))
            i = 0
            for i in range(0, len(jsons['accounts'])):
                print(jsons['accounts'])
                assert (jsons['accounts'][i]['owner'] == token)
                assert ('asset' in jsons['accounts'][i])
                assert ('type' in jsons['accounts'][i])
                assert jsons['accounts'][i]['type'] != \
                'MARGIN', "There should be no Margin account if no orders placed"
                assert 'balance' in jsons['accounts'][i] == '1000'
        else:
            assert False

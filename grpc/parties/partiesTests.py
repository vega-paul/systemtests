import json
import os
import sys
import time

import grpc
import pytest
import requests

sys.path.append(os.path.abspath('grpc'))
sys.path.append(os.path.abspath('grpc/generated'))
from google.protobuf.json_format import MessageToJson
import vega_pb2
import exceptionHandler

import conftest

from trading_pb2 import PartyAccountsRequest

@pytest.fixture(scope='module',autouse=True)
def topUp_PartyAccount(grpc_stub_trd):
    from trading_pb2 import NotifyTraderAccountRequest
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="pacc_1", amount=1000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")

def test_PartyAccountsRequest(grpc_stub_trd_data):
    request = PartyAccountsRequest(partyID="pacc_1")
    response = grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        i = 0
        for i in range(0, len(jsons['accounts'])):
            assert (jsons['accounts'][i]['owner'] == 'pacc_1')
            assert ('asset' in jsons['accounts'][i])
            assert ('type' in jsons['accounts'][i])
            assert jsons['accounts'][i]['type'] != 'MARGIN', "There should be no Margin account if no orders placed"
            #if 'type' in jsons['accounts'][i]:
            assert 'balance' in jsons['accounts'][i] == '1000'
    else:
        assert False
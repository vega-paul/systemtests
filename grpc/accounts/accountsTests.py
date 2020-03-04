import pytest
import grpc
import sys
import json
import time
import datetime
import os
sys.path.append(os.path.abspath('generated'))
from google.protobuf.json_format import MessageToJson
import vega_pb2


@pytest.fixture(scope='module')
def grpc_channel():
        channel = grpc.insecure_channel('127.0.0.1:3002')
        try:
            grpc.channel_ready_future(channel).result(timeout=10)
        except grpc.FutureTimeoutError:
             sys.exit('Error connecting to server')
        yield channel

@pytest.fixture(scope='module')
def grpc_stub_trd_data(grpc_channel):
    from trading_pb2_grpc import trading_dataStub
    return trading_dataStub(grpc_channel)

@pytest.fixture(scope='module')
def grpc_stub_trd(grpc_channel):
    from trading_pb2_grpc import tradingStub
    return tradingStub(grpc_channel)

def test_notifyTraderAccount(grpc_stub_trd):
    from trading_pb2 import NotifyTraderAccountRequest
    request = NotifyTraderAccountRequest(notif=vega_pb2.NotifyTraderAccount(traderID="test_account_1",amount=100))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert(str(response).rstrip('\n') == "submitted: true")

def test_PartyAccountsRequest(grpc_stub_trd_data):
    from trading_pb2 import PartyAccountsRequest
    request = PartyAccountsRequest(partyID="george")
    response = grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(MessageToJson(response,including_default_value_fields=True))
        i = 0
        for i in range(0,len(jsons['accounts'])):
           assert(jsons['accounts'][i]['owner'] == 'george')
           assert('asset' in jsons['accounts'][i])
           assert('type' in jsons['accounts'][i])
           if 'type' in jsons['accounts'][i]:
               if jsons['accounts'][i] == 'MARGIN':
                  assert('balance' in jsons['accounts'][i])

    else:
        assert(Fail)

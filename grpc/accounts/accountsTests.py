import pytest
import grpc
import sys
import json
import time
import os
sys.path.append(os.path.abspath('grpc'))
sys.path.append(os.path.abspath('grpc/generated'))
from google.protobuf.json_format import MessageToJson
import vega_pb2
import exceptionHandler

import conftest

from trading_pb2 import WithdrawRequest
from trading_pb2 import PartyAccountsRequest
from trading_pb2 import AccountsSubscribeRequest
from trading_pb2 import NotifyTraderAccountRequest


@pytest.fixture(scope='module',autouse=True)
def setup_Users(grpc_stub_trd,grpc_stub_trd_data):
    request = NotifyTraderAccountRequest(
        notif=vega_pb2.NotifyTraderAccount(traderID="insuff_funds_trader_1", amount=10000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")
    request = NotifyTraderAccountRequest(
        notif=vega_pb2.NotifyTraderAccount(traderID="withdraw_funds_trader_1", amount=10000))
    response = grpc_stub_trd.NotifyTraderAccount(request)
    assert (str(response).rstrip('\n') == "submitted: true")

@pytest.fixture(scope='module')
def accounts_sub_insuff(grpc_stub_trd, grpc_stub_trd_data):
    accounts_sub_req = AccountsSubscribeRequest(marketID='!', partyID='insuff_funds_trader_1',asset="BTC")
    accounts_sub_req.type = vega_pb2.AccountType.GENERAL
    return grpc_stub_trd_data.AccountsSubscribe(accounts_sub_req)


@pytest.fixture(scope='module')
def accounts_sub_wdraw_1 (grpc_stub_trd, grpc_stub_trd_data):
    accounts_sub_req = AccountsSubscribeRequest(marketID='!', partyID='withdraw_funds_trader_1',asset="BTC")
    accounts_sub_req.type = vega_pb2.AccountType.GENERAL
    return grpc_stub_trd_data.AccountsSubscribe(accounts_sub_req)

def test_WithdrawAsset(grpc_stub_trd,grpc_stub_trd_data,accounts_sub_wdraw_1):
    gen_acc_bal = 0
    foundAcc = False
    for accStream in accounts_sub_wdraw_1:
        if accStream.asset == 'BTC' and accStream.type == vega_pb2.AccountType.GENERAL:
            gen_acc_bal = accStream.balance
            foundAcc = True
        if foundAcc:
            break
    request = WithdrawRequest(withdraw=vega_pb2.Withdraw(partyID="withdraw_funds_trader_1",amount=50,asset="BTC"))
    response = grpc_stub_trd.Withdraw(request)
    json.loads(MessageToJson(response, including_default_value_fields=True))
    assert(str(response).rstrip('\n') == "success: true")
    time.sleep(3)
    checked = False
    for accStream in accounts_sub_wdraw_1:
        if accStream.asset == 'BTC' and accStream.type == vega_pb2.AccountType.GENERAL:
            assert (accStream.balance == gen_acc_bal - 50)
            checked = True
        break
    assert checked, "No balance for BTC account"
def test_WithdrawAssetInsufficientFunds(grpc_stub_trd,grpc_stub_trd_data,accounts_sub_insuff):
    gen_acc_bal = 0
    request = PartyAccountsRequest(partyID="insuff_funds_trader_1")
    response = grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        i = 0
        print(jsons['accounts'])
        for i in range(0, len(jsons['accounts'])):
            if 'type' in jsons['accounts'][i]:
                if jsons['accounts'][i]['type'] == 'GENERAL' and jsons['accounts'][i]['asset'] == 'BTC':
                    gen_acc_bal = int(jsons['accounts'][i]['balance'])
    if gen_acc_bal > 0:
        gen_acc_bal = gen_acc_bal + 1000
    request = WithdrawRequest(withdraw=vega_pb2.Withdraw(partyID="insuff_funds_trader_1",amount=gen_acc_bal,asset="BTC"))
    response = grpc_stub_trd.Withdraw(request)
    json.loads(MessageToJson(response, including_default_value_fields=True))
    assert(str(response).rstrip('\n') == "success: true")
    time.sleep(3)
    checked = False
    for accStream in accounts_sub_insuff:
          if accStream.asset == 'BTC' and accStream.type == vega_pb2.AccountType.GENERAL:
              assert accStream.balance == gen_acc_bal - 1000, "Balance should not change for insufficient funds withdrawal"
              checked = True
          break
    # request = PartyAccountsRequest(partyID="insuff_funds_trader_1")
    # checked = False
    # response = grpc_stub_trd_data.PartyAccounts(request)
    # if response:
    #     jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    #     i = 0
    #     print(jsons['accounts'])
    #     for i in range(0, len(jsons['accounts'])):
    #         if 'type' in jsons['accounts'][i]:
    #             if jsons['accounts'][i]['type'] == 'GENERAL' and jsons['accounts'][i]['asset'] == 'BTC':
    #                 assert(gen_acc_bal - 1000 == int(jsons['accounts'][i]['balance']))
    #                 checked = True
    assert(checked)
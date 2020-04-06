import json
import os
import sys
import time
import pytest
from google.protobuf.json_format import MessageToJson

sys.path.append(os.path.abspath('grpc'))
sys.path.append(os.path.abspath('grpc/generated'))
import vega_pb2
import trading_pb2 as trading
import conftest

# from trading_pb2 import WithdrawRequest
# from trading_pb2 import NotifyTraderAccountRequest
#
# from trading_pb2 import VegaTimeResponse

vt_req = trading.VegaTimeResponse()

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'

tradersBTCBal = {}


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth, GetAccBalance,
                                traders=['insuff_funds_trader_1',
                                         'withdraw_funds_trader_1']):
    for trader in traders:
        token = wallet_create_auth(trader, conftest.good_pass)
        req = trading.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(traderID=token,
                                               amount=10000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert (str(response).rstrip('\n') == "submitted: true")
        conftest.tradersTokenDict[trader] = token
        print(trader, "- ", token)
        tradersBTCBal[token] = GetAccBalance(market='!', trader=trader, asset="BTC")


# @pytest.fixture(scope='module')
# def accounts_sub_insuff(grpc_stub_trd, grpc_stub_trd_data):
#     accounts_sub_req = AccountsSubscribeRequest(marketID='!', partyID='insuff_funds_trader_1',asset="BTC")
#     accounts_sub_req.type = vega_pb2.AccountType.GENERAL
#     return grpc_stub_trd_data.AccountsSubscribe(accounts_sub_req)

def test_WithdrawAsset(grpc_stub_trd, GetAccBalance):
    init_acc_bal = tradersBTCBal[conftest.tradersTokenDict['withdraw_funds_trader_1']]
    request = trading.WithdrawRequest(
        withdraw=vega_pb2.Withdraw(
            partyID=conftest.tradersTokenDict['withdraw_funds_trader_1'],
            amount=50,
            asset='BTC'))
    response = grpc_stub_trd.Withdraw(request)
    json.loads(MessageToJson(response, including_default_value_fields=True))
    assert str(response).rstrip('\n') == "success: true"
    # time.sleep(3)
    aft_wdraw_acc_bal = GetAccBalance(
        market='!',
        trader='withdraw_funds_trader_1',
        asset="BTC")
    assert aft_wdraw_acc_bal == init_acc_bal - 50
    tradersBTCBal[conftest.tradersTokenDict['withdraw_funds_trader_1']] = aft_wdraw_acc_bal


@pytest.mark.xfail(reason="Should not clear the balance to 0")
def test_WithdrawAssetInsufficientFunds(grpc_stub_trd, GetAccBalance):
    init_acc_bal = tradersBTCBal[conftest.tradersTokenDict['insuff_funds_trader_1']]
    request = trading.WithdrawRequest(
        withdraw=vega_pb2.Withdraw(
            partyID=conftest.tradersTokenDict['insuff_funds_trader_1'],
            amount=init_acc_bal + 50,
            asset='BTC'))
    response = grpc_stub_trd.Withdraw(request)
    json.loads(MessageToJson(response, including_default_value_fields=True))
    assert str(response).rstrip('\n') == "success: true"
    # time.sleep(3)
    aft_wdraw_acc_bal = GetAccBalance(
        market='!',
        trader='insuff_funds_trader_1',
        asset="BTC")
    assert aft_wdraw_acc_bal == init_acc_bal, \
        "BTC Balance not matching init balance " \
        "after insufficient funds withdrawal attempt "

# def test_InvalidPartyWithdrawal(grpc_stub_trd, GetAccBalance, Exception_Withdrawal):
#     #init_acc_bal = tradersBTCBal[conftest.tradersTokenDict['withdraw_funds_trader_1']]
#     Exception_Withdrawal(trader='non_exist', amt=100, asset='BTC', errMsg="abc")
#     # request = trading.WithdrawRequest(
#     #     withdraw=vega_pb2.Withdraw(
#     #         partyID=conftest.tradersTokenDict['withdraw_funds_trader_1'],
#     #         amount=0,
#     #         asset='BTC'))
#     # response = grpc_stub_trd.Withdraw(request)
#     # json.loads(MessageToJson(response, including_default_value_fields=True))
#     # assert str(response).rstrip('\n') == "success: true"
#     #time.sleep(3)
#     # aft_wdraw_acc_bal = GetAccBalance(
#     #     market='!',
#     #     trader='withdraw_funds_trader_1',
#     #     asset="BTC")
#     # assert aft_wdraw_acc_bal == init_acc_bal
#     # tradersBTCBal[conftest.tradersTokenDict['withdraw_funds_trader_1']] = aft_wdraw_acc_bal

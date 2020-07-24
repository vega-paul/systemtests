# import json
# import pytest
# from google.protobuf.json_format import MessageToJson
# from grpcTesting import conftest
# from proto import vega
# from proto.api import trading as trd
#
#
# vt_req = trd.VegaTimeResponse()
#
# MarketID = "VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67"
#
# tradersBTCBal = {}
#
#
# @pytest.fixture(scope="module", autouse=True)
# def createWallets_topUpAccounts(
#     grpc_stub_trd,
#     wallet_create_auth,
#     GetAccBalance,
#     traders=["insuff_funds_trader_1", "withdraw_funds_trader_1"],
# ):
#     for trader in traders:
#         token = wallet_create_auth(trader, conftest.good_pass)
#         req = trd.NotifyTraderAccountRequest(
#             notif=vega.NotifyTraderAccount(traderID=token, amount=10000)
#         )
#         response = grpc_stub_trd.NotifyTraderAccount(req)
#         assert response.submitted
#         conftest.walletsPubKeys[trader] = token
#         print(trader, "- ", token)
#         tradersBTCBal[token] = GetAccBalance(
#             market="!", trader=trader, asset="BTC"
#         )
#
#
# # def test_MarketAccounts(grpc_stub_trd_data):
# #     response = grpc_stub_trd_data.Markets(Empty())
# #     jsons = json.loads(
# #         MessageToJson(response, including_default_value_fields=True))
# #     for i in range(0, len(jsons['markets'])):
# #         print(jsons['markets'][i])
# #         assert ('id' in jsons['markets'][i])
# #
# #     req = trd.MarketAccountsRequest(marketID=marketId,
# #                                     asset=asset)
# #     response = grpc_stub_trd_data.MarketAccounts(req)
# #     jsons = json.loads(
# #         MessageToJson(response, including_default_value_fields=True))
# #     print(jsons)
#
#
# def test_WithdrawAsset(grpc_stub_trd, GetAccBalance):
#     init_acc_bal = tradersBTCBal[
#         conftest.walletsPubKeys["withdraw_funds_trader_1"]
#     ]
#     request = trd.WithdrawRequest(
#         withdraw=vega.Withdraw(
#             partyID=conftest.walletsPubKeys["withdraw_funds_trader_1"],
#             amount=50,
#             asset="BTC",
#         )
#     )
#     response = grpc_stub_trd.Withdraw(request)
#     json.loads(MessageToJson(response, including_default_value_fields=True))
#     assert str(response).rstrip("\n") == "success: true"
#     # time.sleep(3)
#     aft_wdraw_acc_bal = GetAccBalance(
#         market="!", trader="withdraw_funds_trader_1", asset="BTC"
#     )
#     assert aft_wdraw_acc_bal == init_acc_bal - 50
#     tradersBTCBal[
#         conftest.walletsPubKeys["withdraw_funds_trader_1"]
#     ] = aft_wdraw_acc_bal


# @pytest.mark.xfail(reason="Should not clear the balance to 0")
# def test_WithdrawAssetInsufficientFunds(grpc_stub_trd, GetAccBalance):
#     init_acc_bal \
#         = tradersBTCBal[conftest.walletsPubKeys['insuff_funds_trader_1']]
#     request = trading.WithdrawRequest(
#         withdraw=vega.Withdraw(
#             partyID=conftest.walletsPubKeys['insuff_funds_trader_1'],
#             amount=init_acc_bal + 50,
#             asset='BTC'))
#     response = grpc_stub_trd.Withdraw(request)
#     json.loads(
#         MessageToJson(response, including_default_value_fields=True))
#     assert str(response).rstrip('\n') == "success: true"
#     # time.sleep(3)
#     aft_wdraw_acc_bal = GetAccBalance(
#         market='!',
#         trader='insuff_funds_trader_1',
#         asset="BTC")
#     assert aft_wdraw_acc_bal == init_acc_bal, \
#         "BTC Balance not matching init balance " \
#         "after insufficient funds withdrawal attempt "

# def test_InvalidPartyWithdrawal(grpc_stub_trd,
# GetAccBalance, Exception_Withdrawal):
#     #init_acc_bal =
#     tradersBTCBal[conftest.walletsPubKeys['withdraw_funds_trader_1']]
#     Exception_Withdrawal
#     (trader='non_exist', amt=100, asset='BTC', errMsg="abc")
#     # request = trading.WithdrawRequest(
#     #     withdraw=vega.Withdraw(
#     #         partyID=conftest.walletsPubKeys['withdraw_funds_trader_1'],
#     #         amount=0,
#     #         asset='BTC'))
#     # response = grpc_stub_trd.Withdraw(request)
#     # json.loads(
#     MessageToJson(response, including_default_value_fields=True))
#     # assert str(response).rstrip('\n') == "success: true"
#     #time.sleep(3)
#     # aft_wdraw_acc_bal = GetAccBalance(
#     #     market='!',
#     #     trader='withdraw_funds_trader_1',
#     #     asset="BTC")
#     # assert aft_wdraw_acc_bal == init_acc_bal
#     # tradersBTCBal
#     [conftest.walletsPubKeys['withdraw_funds_trader_1']]
#     = aft_wdraw_acc_bal

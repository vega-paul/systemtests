import time
import pytest
from CoreTesting import conftest
from CoreTesting.modules.smartContractsMod.stakingMod import ContractsClient
from proto.vega import vega_pb2 as vega
import asyncio
import json
from google.protobuf.json_format import MessageToJson
from proto.data_node.api import trading_data as trd
from concurrent.futures import ThreadPoolExecutor
from web3 import Web3, HTTPProvider
w3 = Web3(HTTPProvider("http://localhost:1545"))
#
# traders = []
# for n in range(3):
#     traders.append(conftest.stringRand(10))
# #
# #
# # def pytest_configure():
# #     pytest.AssetID_Declined = None
# #     pytest.AssetID_Open = None
# #     pytest.AssetID_Passed = None
# #     pytest.AssetID_Rejected = None
# #
# #
# # def pytest_configure():
# #     pytest.AssetID_Declined = None
# #     pytest.AssetID_Open = None
# #     pytest.AssetID_Passed = None
# #     pytest.AssetID_Rejected = None
# #
# #
# # def get_test_asset_id(state):
# #     if state == "Declined":
# #         return pytest.AssetID_Declined
# #     if state == "Open":
# #         return pytest.AssetID_Open
# #     if state == "Passed":
# #         return pytest.AssetID_Passed
# #     if state == "Rejected":
# #         pytest.AssetID_Rejected
# #     return None
# #
# #
# # def pytest_namespace():
# #     return {
# #         "AssetID_Enacted": None,
# #         "AssetID_Declined": None,
# #         "AssetID_Open": None,
# #         "AssetID_Passed": None,
# #         "AssetID_Rejected": None,
# #         "MarketID_Enacted": None,
# #         "ProposalID_Enacted": None,
# #     }
# #
# #
# # def trades_subscribe_req(marketId, pubKey, grpc_stub_trd_data):
# #     trd_sub_req = trd.TradesSubscribeRequest(market_id=marketId, party_id=pubKey)
# #     return grpc_stub_trd_data.TradesSubscribe(trd_sub_req, timeout=15)
# #
# #
#
#
# # @pytest.fixture(scope="module", autouse=True)
# @pytest.mark.asyncio
# async def setup_BuiltIn_Asset_Market_Proposal(
#     rp_logger,
#     grpc_stub_trd_data,
#     DepositAsset,
#     NewAsset,
#     NewMarket,
#     wallet_create_auth,
#     Limit_Order_Submit,
#     EndOpenAuction,
# ):
#     tradersDict = {}
#     for trader in traders:
#         pubKey = wallet_create_auth(trader, conftest.good_pass)
#         tradersDict[trader] = pubKey
#     DepositAsset(tDict=tradersDict, assetId="VOTE", amount=1000)
#     # ENACTED Asset
#     pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
#     for trader in traders:
#         if trader not in tradersDict:
#             pubKey = wallet_create_auth(trader, conftest.good_pass)
#             tradersDict[trader] = pubKey
#     DepositAsset(tDict=tradersDict, assetId=pytest.AssetID_Enacted, amount=1000000)
#     liqProvDict = dict()
#     liqProvDict["commitment"] = 26000
#     liqProvDict["fee"] = "0.3"
#     liqProvDict["bshape"] = [
#         [2, "bestBidPrice", -1],
#     ]
#     liqProvDict["shape"] = [
#         [13, "bestOfferPrice", 1],
#     ]
#     # DECLINED
#     pytest.AssetID_Declined = await NewAsset(
#         traders[0], traders[1], voteVal="N", state="Declined"
#     )
#
#     # PASSED
#     pytest.AssetID_Passed = await NewAsset(
#         traders[0], traders[1], enactTimeOffset=35000, voteVal="Y", state="Passed"
#     )
#     #
#     pytest.AssetID_Open = await NewAsset(
#         traders[0],
#         traders[1],
#         closeTimeOffset=35000,
#         enactTimeOffset=36000,
#         voteVal="Y",
#         state="Open",
#     )
#     pytest.MarketID_Enacted = await NewMarket(
#         proposer=traders[0],
#         voter=traders[1],
#         assetId=pytest.AssetID_Enacted,
#         ravp=0.01,
#         sgm=0.09,
#         mu=0.1,
#         liqProv=liqProvDict,
#     )
#     EndOpenAuction(pytest.MarketID_Enacted, traders)

_executor = ThreadPoolExecutor(2)


@pytest.mark.asyncio
async def test_ECR20RoundTrip(grpc_stub_trd_data,
                            EBusGetAllEvents,
                            ECR20Deposit, wallet_create_auth,
                            ContractEventStreamCheck,
                            prepare_submit_wallet_bal,
                            DepositAsset,
                            WithdrawAsset,
                            ECR20Withdrawal):

    """
    ECR20 Deposit - mints ECR20 token if needed and deposits using bridge contact
    to a vega wallet
    Then withdraw token from vega wallet back the ECR20 bridge
    """


    # create vega pubkey to deposit to
    r_user = conftest.stringRand(10)
    wallet_public_key = wallet_create_auth(r_user, conftest.good_pass)
    conftest.walletsPubKeys[r_user] = wallet_public_key
    evtBusTypeList = [conftest.busEventTypeDict.get("Deposit")["Val"]]

    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=40
    )

    # Mint token if needed and approve/deposit of ECR20 token to local vega wallet

    deposit_logs = await ECR20Deposit(
            bridge_contract=('logic_1', 'ECR20_bridge_ABI'),
            token_contract=('tVOTE', 'Base_Faucet_Token_ABI'),
            wallet_public_key=wallet_public_key
    )
    time.sleep(5)
    Evts = EBusGetAllEvents(ebus_evnts)
    open_event = {
                  'status':str(vega.Deposit.STATUS_OPEN), # STATUS_OPEN
                  'party_id':bytearray(deposit_logs['vega_public_key']).hex(),
                  'asset':bytearray(deposit_logs['asset_id']).hex(),
                  'amount':str(deposit_logs['amount']),
                  'tx_hash': '0x' + deposit_logs['txn_hash'],
                  }

    found_open = ContractEventStreamCheck(Evts, 'deposit', open_event)
    assert found_open[0], "unable to match deposit STATUS_OPEN event"

    finalised_event = {
                  'status':str(vega.Deposit.STATUS_FINALIZED),
                  'party_id':bytearray(deposit_logs['vega_public_key']).hex(),
                  'asset':bytearray(deposit_logs['asset_id']).hex(),
                  'amount':str(deposit_logs['amount']),
                  'tx_hash': '0x' + deposit_logs['txn_hash'],
                  }


    found_finalised = ContractEventStreamCheck(Evts, 'deposit', finalised_event)
    assert found_finalised[0], "unable to match deposit STATUS_FINALIZED event"
    time.sleep(10)
    balance_after = json.loads(prepare_submit_wallet_bal(r_user, wallet_public_key))

    #  confirm vega wallet contains the token balance
    assert int(balance_after["data"]["party"]["accounts"][0]["balance"]) == 1

    """
    Withdrawal 
    """

    found = ContractEventStreamCheck(Evts, 'deposit', finalised_event)
    assert found, "unable to match deposit STATUS_FINALIZED event"
    time.sleep(10)
    balance_after = json.loads(prepare_submit_wallet_bal(r_user, wallet_public_key))
    assert int(balance_after["data"]["party"]["accounts"][0]["balance"]) == 1


    # add a balance to vega wallet / confirm
    ecr20_asset_id = "f11862be7fc37c47372439f982a8f09912c4f995434120ff43ff51d9c34ef71a"
    ecr20_asset = 'tVOTE'


    evtBusTypeList = [conftest.busEventTypeDict.get("Withdrawal")["Val"]]
    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20
    )

    # snd withdrawSubmission for partyid/amount with ECR20Withdraw
    withdrawal_amt = 1
    client = ContractsClient(conftest.ENVS[conftest.ENV]["smartcontracts"])
    ecr20_address = client.getAddresses(ecr20_asset)
    accounts = w3.eth.get_accounts()

    WithdrawAsset(trader=r_user, assetId=ecr20_asset_id, amount=withdrawal_amt, ecr20_address=accounts[0])

    time.sleep(10)
    Evts = EBusGetAllEvents(ebus_evnts)

    # chk events contain withdraw event STATUS_OPEN

    open_event = {
                  'status':str(vega.Withdrawal.STATUS_OPEN), # STATUS_OPEN
                  'party_id':wallet_public_key,
                  'asset':ecr20_asset_id,
                  'amount':str(withdrawal_amt)
                  }

    found, match_event = ContractEventStreamCheck(Evts, 'withdrawal', open_event)

    assert found[0], "unable to match deposit STATUS_OPEN event"

    assert found, "unable to match deposit STATUS_OPEN event"

    # check balance is now 0
    # assert GetSubStreamAcc(
    #     accs, "VOTE", "General", 0
    # ), "General acc bal for asset: {} not set to 0".format("VOTE")


    # call API grpc ECR20WithdrawalApproval returns asset_source, etc, signature
    request = trd.ERC20WithdrawalApprovalRequest(withdrawal_id=match_event.withdrawal.id)
    response_ecr20_vega = grpc_stub_trd_data.ERC20WithdrawalApproval(request)

    # call ecr20 bridge withdraw_asset
    withdrawal_logs = await ECR20Withdrawal(
        bridge_contract=('logic_1', 'ECR20_bridge_ABI'),
        token_contract=('tVOTE', 'Base_Faucet_Token_ABI'),
        wallet_public_key=wallet_public_key,
        response_ecr20_vega=response_ecr20_vega
    )


    # chk events contain withdraw event STATUS_FINALISED
    open_event = {
                  'status':str(vega.Withdrawal.STATUS_FINALIZED),
                  'party_id':wallet_public_key,
                  'asset':ecr20_asset_id,
                  'amount':str(withdrawal_amt)
                  }

    found, match_event = ContractEventStreamCheck(Evts, 'withdrawal', open_event)
    assert found[0], "unable to match deposit STATUS_OPEN event"


# chk event for above STATUS_FINALISED
# chk ethereum wallet for balance


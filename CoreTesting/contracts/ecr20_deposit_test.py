
import pytest
from CoreTesting import conftest
from proto.vega import (
    vega_pb2 as vega
)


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


@pytest.mark.asyncio
async def test_ECR20deposit(grpc_stub_trd_data, EBusGetAllEvents, ECR20Deposit, wallet_create_auth, ContractEventStreamCheck):

    # create vega pubkey to deposit to
    r_user = conftest.stringRand(10)
    wallet_public_key = wallet_create_auth(r_user, conftest.good_pass)

    evtBusTypeList = [conftest.busEventTypeDict.get("Deposit")["Val"]]
    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20
    )

    #check wallet balance

    deposit_logs = await ECR20Deposit(
            bridge_contract=('logic_1', 'ECR20_bridge_ABI'),
            token_contract=('tVOTE', 'Base_Faucet_Token_ABI'),
            wallet_public_key=wallet_public_key
    )
    Evts = EBusGetAllEvents(ebus_evnts)

    open_event = {
                  'status':(vega.Deposit.Deposit.ChainStatus.STATUS_OPEN), # STATUS_OPEN
                  'party_id':bytearray(deposit_logs['vega_public_key']).hex(),
                  'asset':bytearray(deposit_logs['asset_id']).hex(),
                  'amount':deposit_logs['amount'],
                  'tx_hash': '0x' + deposit_logs['txn_hash'],
                  }

    found = ContractEventStreamCheck(Evts, 'deposit', open_event)
    assert found, "unable to match deposit STATUS_OPEN event"

    finalised_event = {
                  'status':str(vega.Deposit.ChainStatus.STATUS_FINALIZED),
                  'party_id':bytearray(deposit_logs['vega_public_key']).hex(),
                  'asset':bytearray(deposit_logs['asset_id']).hex(),
                  'amount':str(deposit_logs['amount']),
                  'tx_hash': '0x' + deposit_logs['txn_hash'],
                  }

    found = ContractEventStreamCheck(Evts, 'deposit', finalised_event)
    assert found, "unable to match deposit STATUS_FINALIZED event"

    return


import pytest
import web3
import asyncio
import json
from CoreTesting import conftest
from proto.vega.api import trading as trd
import binascii
import os

from CoreTesting.modules.smartContractsMod import stakingMod


#
traders = []
for n in range(3):
    traders.append(conftest.stringRand(10))
#
#
# def pytest_configure():
#     pytest.AssetID_Declined = None
#     pytest.AssetID_Open = None
#     pytest.AssetID_Passed = None
#     pytest.AssetID_Rejected = None
#
#
# def pytest_configure():
#     pytest.AssetID_Declined = None
#     pytest.AssetID_Open = None
#     pytest.AssetID_Passed = None
#     pytest.AssetID_Rejected = None
#
#
# def get_test_asset_id(state):
#     if state == "Declined":
#         return pytest.AssetID_Declined
#     if state == "Open":
#         return pytest.AssetID_Open
#     if state == "Passed":
#         return pytest.AssetID_Passed
#     if state == "Rejected":
#         pytest.AssetID_Rejected
#     return None
#
#
# def pytest_namespace():
#     return {
#         "AssetID_Enacted": None,
#         "AssetID_Declined": None,
#         "AssetID_Open": None,
#         "AssetID_Passed": None,
#         "AssetID_Rejected": None,
#         "MarketID_Enacted": None,
#         "ProposalID_Enacted": None,
#     }
#
#
# def trades_subscribe_req(marketId, pubKey, grpc_stub_trd_data):
#     trd_sub_req = trd.TradesSubscribeRequest(market_id=marketId, party_id=pubKey)
#     return grpc_stub_trd_data.TradesSubscribe(trd_sub_req, timeout=15)
#
#


# @pytest.fixture(scope="module", autouse=True)
@pytest.mark.asyncio
async def setup_BuiltIn_Asset_Market_Proposal(
    rp_logger,
    grpc_stub_trd_data,
    DepositAsset,
    NewAsset,
    NewMarket,
    wallet_create_auth,
    Limit_Order_Submit,
    EndOpenAuction,
):
    tradersDict = {}
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict, assetId="VOTE", amount=1000)
    # ENACTED Asset
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    for trader in traders:
        if trader not in tradersDict:
            pubKey = wallet_create_auth(trader, conftest.good_pass)
            tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict, assetId=pytest.AssetID_Enacted, amount=1000000)
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -1],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 1],
    ]
    # DECLINED
    pytest.AssetID_Declined = await NewAsset(
        traders[0], traders[1], voteVal="N", state="Declined"
    )

    # PASSED
    pytest.AssetID_Passed = await NewAsset(
        traders[0], traders[1], enactTimeOffset=35000, voteVal="Y", state="Passed"
    )
    #
    pytest.AssetID_Open = await NewAsset(
        traders[0],
        traders[1],
        closeTimeOffset=35000,
        enactTimeOffset=36000,
        voteVal="Y",
        state="Open",
    )
    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[0],
        voter=traders[1],
        assetId=pytest.AssetID_Enacted,
        ravp=0.01,
        sgm=0.09,
        mu=0.1,
        liqProv=liqProvDict,
    )
    EndOpenAuction(pytest.MarketID_Enacted, traders)


# @pytest.fixture(scope="module")
# def ganache():
#     """
#     Return a connection to ganache
#     """
#     ganache_url = conftest.ENVS[conftest.ENV]["ganache_url"]
#     w3 = web3.Web3(web3.Web3.HTTPProvider(ganache_url))
#     ACCOUNTS = w3.eth.get_accounts()
#     if not w3.isConnected():
#         raise Exception(f"failed to connect to {ganache_url}")
#     if w3.isChecksumAddress(ACCOUNTS[0]):
#         w3.eth.defaultAccount = ACCOUNTS[0]
#     else:
#         raise Exception(f"Invalid address: {ACCOUNTS[0]}")
#     return w3


# @pytest.fixture(scope="module")
# def contractlibrary(ganache):
#     """
#     Return a ContractLibrary object
#     """
#     return tmp_smartContracts.ContractLibrary(ganache, tmp_smartContracts.CONTRACT_DIRS, tmp_smartContracts.CONTRACT_ADDRESSES)


def test_ECR20deposit(ECR20Deposit, wallet_create_auth):

    # create vega pubkey to deposit to
    r_user = conftest.stringRand(10)
    trader_public_key = wallet_create_auth(r_user, conftest.good_pass)

    response = ECR20Deposit(
            bridge_contract=('logic_1', 'ECR20_bridge_ABI'),
            token_contract=('tVOTE', 'Base_Faucet_Token_ABI'),
            trader_public_key=trader_public_key
    )
    return

    # multisigcontrol = contractlibrary.get_contract("mc")
    # bridge = contractlibrary.get_contract("logic_1")
    # token_contract = contractlibrary.get_contract(token_name)
    # token_name = token_contract.get_name()
    # set_multisig_control_address(bridge, multisigcontrol)
    # token_vega_asset_id = get_asset_id_from_symbol(trading_data, token_name)
    #
    # # TODO: admin=False
    # try:
    #     allowlist_asset(
    #         bridge, token_contract, token_vega_asset_id, admin=True
    #     )
    # except Exception:
    #     # already allowlisted - no problem for now.
    #     pass
    #
    # # Give the funds to the default account
    # addr = ACCOUNTS[0][0]
    #
    # approve(token_contract, bridge, addr, amount)
    #
    # party_ids = get_all_party_ids(trading_data)[:10]
    # if len(party_ids) < 10:
    #     raise Exception(f"less than 10 parties: {party_ids}")
    # parties_accounts = [(party_id, int(amount / 10)) for party_id in party_ids]
    # deposits_via_bridge_wait_for_vega_acount_balances(
    #     bridge,
    #     token_contract,
    #     trading_data,
    #     parties_accounts,
    #     token_vega_asset_id,
    # )
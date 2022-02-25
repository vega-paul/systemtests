import calendar
import json
import pytest
import requests
import pytz
import datetime
import logging
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from modules.walletMod import walletsMod
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.smartContractsMod import stakingMod
from modules.marketTrad import marketsTrading
from modules import *
from tests import conftest
from settings import *
from modules import exceptionHandler
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from modules.utils import utils
from managers import layer
from decorators import *
from modules.govMod.governMod import Market

prep_data = layer.Prep_data()




# voters = set()
# global testpropMarkets
# testpropMarkets = {}
# tradersTokenBal = {}
# # _executor = ThreadPoolExecutor(200)
# global liqProvDict
# liqProvDict = {}
# liqProvDict["commitment"] = "26000"
# liqProvDict["fee"] = "0.01"
# liqProvDict["bshape"] = [[2, "bestBidPrice", "5"]]
# liqProvDict["shape"] = [[13, "bestOfferPrice", "5"]]
# global liqProvDict_rejected
# liqProvDict_rejected = {}
# liqProvDict_rejected["commitment"] = "26000"
# liqProvDict_rejected["fee"] = "-0.01"
# liqProvDict_rejected["bshape"] = [[2, "bestBidPrice", "5"]]
# liqProvDict_rejected["shape"] = [[13, "bestOfferPrice", "5"]]

# traders = ["pt_1", "pt_2", "pt_3", "pt_4", "pt_5", "pt_6"]

# users = []
# for n in range(5):
#     user = utils.stringRand(10)
#     users.append(user)
#
# traders = ["pt_1", "pt_2", "pt_3", "pt_4", "pt_5", "pt_6"]

# @pytest.fixture(scope="module", autouse=True)
# 
# def setup_propose_new_market(wallet_create_auth,
#                           DepositAsset,
#                           NewAsset):
# logging.info('Setup traders/Create Wallets')
# tradersDict = {}
# for trader in traders:
#     pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
#     tradersDict[trader] = pubKey
#     context["pubkeys"][trader] = pubKey
#
# context["AssetID_Enacted"] = governMod.NewAsset(context,context["valid_proposer_voter"][0], context["valid_proposer_voter"][1])
#
# logging.info('Deposit Asset balance for staked wallets')
# for sh in context["valid_proposer_voter"]:
#     astsMod.DepositAsset(context,
#         partyId=sh, pubKey=context["pubkeys"][sh],
#         assetId=context["AssetID_Enacted"], amount=10000000
#     )

# return

#
# @pytest.fixture(scope="module", autouse=True)
# 
# def createWallets_topUpAccounts(
#         grpc_stub_trd,
#         wallet_create_auth,
#         GetAccBalance,
#         GenNewWalletKey,
#         DepositAsset,x
#         NewAsset,
# ):
#     tradersDict = {}
#     wcli = Wallet.WalletClient(conftest.envs[conftest.ENV]["walletserver"])
#     logging.info("Setup tradersDict")
#     for trader in traders:
#         pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
#         r = wcli.login(trader, good_pass)
#         assert r.status_code == 200
#         context["pubkeys"][trader] = pubKey
#         exist_key = wcli.getkey(pubKey)
#         if exist_key.json()["key"].get("tainted"):
#             pubKey = GenNewWalletKey(trader)
#         tradersDict[trader] = pubKey
#
#     for sh in context["valid_proposer_voter"]:
#         context["pubkeys"][sh] = context["pubkeys"][sh]
#
#
#
#
#     # astsMod.DepositAsset(context,tDict=tradersDict, assetId="VOTE", amount=1000)
#     # pubKey  = walletsMod.wallet_create_auth("nfg_1", good_pass)
#     # context["pubkeys"]["nfg_1"] = pubKey
#     # astsMod.DepositAsset(context,partyId="nfg_1", pubKey=pubKey, assetId="VOTE", amount=0)
#     # tradersTokenBal[pubKey] = GetAccBalance(market="!", trader="nfg_1", asset="VOTE")
#
#     # add stakeholders to global vars
#
#
# smalltraders = ["pt_7", "pt_8", "pt_9", "pt_10", "pt_11", "pt_12"]
#
#
# @pytest.fixture(scope="module", autouse=True)
# def setup_SmallerTokenAccounts(
#         grpc_stub_trd, wallet_create_auth, GetAccBalance, GenNewWalletKey, DepositAsset
# ):
#     tradersDict = {}
#     wcli = Wallet.WalletClient(conftest.envs[conftest.ENV]["walletserver"])
#     for trader in smalltraders:
#         pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
#         r = wcli.login(trader, good_pass)
#         assert r.status_code == 200
#         context["pubkeys"][trader] = pubKey
#         exist_key = wcli.getkey(pubKey)
#         if exist_key.json()["key"].get("tainted"):
#             pubKey = GenNewWalletKey(trader)
#         tradersDict[trader] = pubKey
#
#
#     astsMod.DepositAsset(context,tDict=tradersDict, assetId="VOTE", amount=1)
#     pubKey  = walletsMod.wallet_create_auth("stok_1", good_pass)
#     context["pubkeys"]["stok_1"] = pubKey
#     astsMod.DepositAsset(context,partyId="stok_1", pubKey=pubKey, assetId="VOTE", amount=1)
#
#     logging.info('Deposit Asset balance for staked wallets')
#     astsMod.DepositAsset(context,
#         partyId=context["valid_proposer_voter"][0], pubKey=context["pubkeys"][context["valid_proposer_voter"][0]],
#         assetId=context["AssetID_Enacted"], amount=1
#     )
#     astsMod.DepositAsset(context,
#         partyId=context["valid_proposer_voter"][1], pubKey=context["pubkeys"][context["valid_proposer_voter"][1]],
#         assetId=context["AssetID_Enacted"], amount=1
# #     )
#
#
# mediumtraders = ["pt_13", "pt_14", "pt_15", "pt_16", "pt_17", "pt_18"]
#
#
# @pytest.fixture(scope="module", autouse=True)
# def setup_MediumTokenAccounts(
#         grpc_stub_trd, wallet_create_auth, DepositAsset, GenNewWalletKey
# ):
#     tradersDict = {}
#     wcli = Wallet.WalletClient(conftest.envs[conftest.ENV]["walletserver"])
#     for trader in mediumtraders:
#         pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
#         r = wcli.login(trader, good_pass)
#         assert r.status_code == 200
#         context["pubkeys"][trader] = pubKey
#         exist_key = wcli.getkey(pubKey)
#         if exist_key.json()["key"].get("tainted"):
#             pubKey = GenNewWalletKey(trader)
#         tradersDict[trader] = pubKey
#     astsMod.DepositAsset(context,tDict=tradersDict, assetId="VOTE", amount=100)
#
#
# @pytest.fixture(scope="module")
# def event_loop():
#     loop = asyncio.get_event_loop()
#     yield loop
#     loop.close()
#
#

@timefunc
@pytest.fixture(autouse=True, scope='module')
def setup(context):
    prep_data.traders(context, count=4, deposit=True, new_trader_set=True)
    prep_data.traders(context, count=1, new_trader_set=True, deposit_amount=1, trader_type='lowBalance')
    stake_holder_profiles = [('lessMinProposerBalance', 1, int(context['spam_protection_proposal_min_tokens']) - 1),
                             ('minProposerBalance', 1, int(context['spam_protection_proposal_min_tokens']))]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)


    return

    #
    # @pytest.fixture(autouse=True)
    # def create_Test_Proposals(
    # context
    # ):
    """
    Setup 3 NewMarket Proposals in State: OPEN, DECLINED
    and ENACTED
    """

    # tradersDict = {}
    # for trader in context["valid_proposer_voter"]:
    #     pubKey = context["pubkeys"][trader]
    #     tradersDict[trader] = pubKey

    # context["AssetID_Enacted"] = governMod.NewAsset(context,context["valid_proposer_voter"][0], context["valid_proposer_voter"][1])
    #
    # astsMod.DepositAsset(context,
    #     partyId=context["valid_proposer_voter"][0], pubKey=context["pubkeys"][context["valid_proposer_voter"][0]], assetId=context["AssetID_Enacted"], amount=90000000
    # )
    # astsMod.DepositAsset(context,
    #     partyId=context["valid_proposer_voter"][1], pubKey=context["pubkeys"][context["valid_proposer_voter"][1]], assetId=context["AssetID_Enacted"], amount=90000000
    # )

    # global liqProvDict
    # # OPEN
    # context["MarketID_Open"] = governMod.propose_new_market(context,
    #     proposer=context["valid_proposer_voter"][0],
    #     voter=context["valid_proposer_voter"][1],
    #     closeTimeOffset=50000,
    #     enactTimeOffset=86000,
    #     assetId=context["AssetID_Enacted"],
    #     state="Open",
    #     liqProv=liqProvDict,
    # )
    # context["ProposalID_Open"] = context["MarketID_Open"]
    # logging.info("Open Market %s" % context["MarketID_Open"])
    # # ENACTED
    # context["MarketID_Enacted"] = governMod.propose_new_market(context,
    #     proposer=context["valid_proposer_voter"][0],
    #     voter=context["valid_proposer_voter"][1],
    #     assetId=context["AssetID_Enacted"],
    #     liqProv=liqProvDict,
    # )
    # context["ProposalID_Enacted"] = context["MarketID_Enacted"]
    # logging.info("Enacted Market %s" % context["MarketID_Enacted"])
    # # DECLINED
    # context["MarketID_Declined"] = governMod.propose_new_market(context,
    #     proposer=context["valid_proposer_voter"][0],
    #     voter=context["valid_proposer_voter"][1],
    #     vote_profile="N",
    #     assetId=context["AssetID_Enacted"],
    #     state="Declined",
    #     liqProv=liqProvDict,
    # )
    # context["ProposalID_Declined"] = context["MarketID_Declined"]
    # logging.info("Declined Market %s" % context["MarketID_Declined"])
    # # PASSED
    # context["pytest.MarketID_Passed"] = governMod.propose_new_market(context,
    #     proposer=context["valid_proposer_voter"][0],
    #     voter=context["valid_proposer_voter"][1],
    #     enactTimeOffset=50000,
    #     state="Passed",
    #     assetId=context["AssetID_Enacted"],
    #     liqProv=liqProvDict,
    # )
    # context["ProposalID_Passed"] = context["pytest.MarketID_Passed"]
    # logging.info("Passed Market %s" % context["pytest.MarketID_Passed"])
    # # REJECTED
    # context["MarketID_Rejected"] = governMod.propose_new_market(context,
    #      proposer=context["valid_proposer_voter"][0],
    #      voter=context["valid_proposer_voter"][1],
    #      state='Rejected',
    #      assetId=context["AssetID_Enacted"],
    #      liqProv=liqProvDict_rejected
    # )
    # context["ProposalID_Rejected"] = context["MarketID_Rejected"]
    #
    # logging.info("Rejected Market %s" % context["MarketID_Rejected"])
    # global testpropMarkets
    # testpropMarkets = {
    #     "Declined": context["MarketID_Declined"],
    #     "Open": context["MarketID_Open"],
    # }
    # # 'Rejected': context["MarketID_Rejected"]}




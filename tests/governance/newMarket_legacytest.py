import calendar
import grpc
import json
import pytest
import time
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
from modules.marketTrad import marketsTrading
from modules import *
from tests import conftest
from settings import *
from modules import exceptionHandler
from data_node.api.v2 import trading_data_pb2 as trd_v2
from data_node.api.v1 import trading_data as trd
from modules.utils import utils

voters = set()
global testpropMarkets
testpropMarkets = {}
tradersTokenBal = {}
# _executor = ThreadPoolExecutor(200)
global liqProvDict
liqProvDict = {}
liqProvDict["commitment"] = "26000"
liqProvDict["fee"] = "0.01"
liqProvDict["bshape"] = [[2, "bestBidPrice", "5"]]
liqProvDict["shape"] = [[13, "bestOfferPrice", "5"]]
global liqProvDict_rejected
liqProvDict_rejected = {}
liqProvDict_rejected["commitment"] = "26000"
liqProvDict_rejected["fee"] = "-0.01"
liqProvDict_rejected["bshape"] = [[2, "bestBidPrice", "5"]]
liqProvDict_rejected["shape"] = [[13, "bestOfferPrice", "5"]]

# traders = ["pt_1", "pt_2", "pt_3", "pt_4", "pt_5", "pt_6"]

users = []
for n in range(5):
    user = utils.stringRand(10)
    users.append(user)

traders = ["pt_1", "pt_2", "pt_3", "pt_4", "pt_5", "pt_6"]


# @pytest.fixture(scope="module", autouse=True)
#
# def setup_newMarket(wallet_create_auth,
#                           DepositAsset,
#                           NewAsset):
# logging.info('Setup traders/Create Wallets')
# tradersDict = {}
# for trader in traders:
#     pubKey  = walletsMod.wallet_create_auth(trader, good_wallet_pass())
#     tradersDict[trader] = pubKey
#     context["walletsPubKeys"][trader] = pubKey
#
# context["AssetID"] = governMod.NewAsset(context,context["valid_proposer"][0], context["valid_proposer"][1])
#
# logging.info('Deposit Asset balance for staked wallets')
# for sh in context["valid_proposer"]:
#     astsMod.DepositAsset(context,
#         partyId=sh, pubKey=context["walletsPubKeys"][sh],
#         assetId=context["AssetID"], amount=10000000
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
#     wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
#     logging.info("Setup tradersDict")
#     for trader in traders:
#         pubKey  = walletsMod.wallet_create_auth(trader, good_wallet_pass())
#         r = wcli.login(trader, good_wallet_pass())
#         assert r.status_code == 200
#         context["walletsPubKeys"][trader] = pubKey
#         exist_key = wcli.getkey(pubKey)
#         if exist_key.json()["key"].get("tainted"):
#             pubKey = GenNewWalletKey(trader)
#         tradersDict[trader] = pubKey
#
#     for sh in context["valid_proposer"]:
#         context["walletsPubKeys"][sh] = context["walletsPubKeys"][sh]
#
#
#
#
#     # astsMod.DepositAsset(context,tDict=tradersDict, assetId="VOTE", amount=1000)
#     # pubKey  = walletsMod.wallet_create_auth("nfg_1", good_wallet_pass())
#     # context["walletsPubKeys"]["nfg_1"] = pubKey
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
#     wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
#     for trader in smalltraders:
#         pubKey  = walletsMod.wallet_create_auth(trader, good_wallet_pass())
#         r = wcli.login(trader, good_wallet_pass())
#         assert r.status_code == 200
#         context["walletsPubKeys"][trader] = pubKey
#         exist_key = wcli.getkey(pubKey)
#         if exist_key.json()["key"].get("tainted"):
#             pubKey = GenNewWalletKey(trader)
#         tradersDict[trader] = pubKey
#
#
#     astsMod.DepositAsset(context,tDict=tradersDict, assetId="VOTE", amount=1)
#     pubKey  = walletsMod.wallet_create_auth("stok_1", good_wallet_pass())
#     context["walletsPubKeys"]["stok_1"] = pubKey
#     astsMod.DepositAsset(context,partyId="stok_1", pubKey=pubKey, assetId="VOTE", amount=1)
#
#     logging.info('Deposit Asset balance for staked wallets')
#     astsMod.DepositAsset(context,
#         partyId=context["valid_proposer"][0], pubKey=context["walletsPubKeys"][context["valid_proposer"][0]],
#         assetId=context["AssetID"], amount=1
#     )
#     astsMod.DepositAsset(context,
#         partyId=context["valid_proposer"][1], pubKey=context["walletsPubKeys"][context["valid_proposer"][1]],
#         assetId=context["AssetID"], amount=1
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
#     wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
#     for trader in mediumtraders:
#         pubKey  = walletsMod.wallet_create_auth(trader, good_wallet_pass())
#         r = wcli.login(trader, good_wallet_pass())
#         assert r.status_code == 200
#         context["walletsPubKeys"][trader] = pubKey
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
@pytest.fixture(scope="module", autouse=True)
def create_Test_Proposals(
        context
):
    """
    Setup 3 NewMarket Proposals in State: OPEN, DECLINED
    and ENACTED
    """

    # tradersDict = {}
    # for trader in context["valid_proposer"]:
    #     pubKey = context["walletsPubKeys"][trader]
    #     tradersDict[trader] = pubKey

    # context["AssetID"] = governMod.NewAsset(context,context["valid_proposer"][0], context["valid_proposer"][1])
    #
    # astsMod.DepositAsset(context,
    #     partyId=context["valid_proposer"][0], pubKey=context["walletsPubKeys"][context["valid_proposer"][0]], assetId=context["AssetID"], amount=90000000
    # )
    # astsMod.DepositAsset(context,
    #     partyId=context["valid_proposer"][1], pubKey=context["walletsPubKeys"][context["valid_proposer"][1]], assetId=context["AssetID"], amount=90000000
    # )

    global liqProvDict
    # OPEN
    context["MarketID_Open"] = governMod.NewMarket(context,
                                                   proposer=context["valid_proposer"][0],
                                                   voter=context["valid_proposer"][1],
                                                   closeTimeOffset=50000,
                                                   enactTimeOffset=86000,
                                                   assetId=context["AssetID"],
                                                   state="Open",
                                                   liqProv=liqProvDict,
                                                   )
    context["ProposalID_Open"] = context["MarketID_Open"]
    logging.info("Open Market %s" % context["MarketID_Open"])
    # ENACTED
    context["MarketID"] = governMod.NewMarket(context,
                                                      proposer=context["valid_proposer"][0],
                                                      voter=context["valid_proposer"][1],
                                                      assetId=context["AssetID"],
                                                      liqProv=liqProvDict,
                                                      )
    context["ProposalID_Enacted"] = context["MarketID"]
    logging.info("Enacted Market %s" % context["MarketID"])
    # DECLINED
    context["MarketID_Declined"] = governMod.NewMarket(context,
                                                       proposer=context["valid_proposer"][0],
                                                       voter=context["valid_proposer"][1],
                                                       voteVal="N",
                                                       assetId=context["AssetID"],
                                                       state="Declined",
                                                       liqProv=liqProvDict,
                                                       )
    context["ProposalID_Declined"] = context["MarketID_Declined"]
    logging.info("Declined Market %s" % context["MarketID_Declined"])
    # PASSED
    context["pytest.MarketID_Passed"] = governMod.NewMarket(context,
                                                            proposer=context["valid_proposer"][0],
                                                            voter=context["valid_proposer"][1],
                                                            enactTimeOffset=50000,
                                                            state="Passed",
                                                            assetId=context["AssetID"],
                                                            liqProv=liqProvDict,
                                                            )
    context["ProposalID_Passed"] = context["pytest.MarketID_Passed"]
    logging.info("Passed Market %s" % context["pytest.MarketID_Passed"])
    # REJECTED
    context["MarketID_Rejected"] = governMod.NewMarket(context,
                                                       proposer=context["valid_proposer"][0],
                                                       voter=context["valid_proposer"][1],
                                                       state='Rejected',
                                                       assetId=context["AssetID"],
                                                       liqProv=liqProvDict_rejected
                                                       )
    context["ProposalID_Rejected"] = context["MarketID_Rejected"]

    logging.info("Rejected Market %s" % context["MarketID_Rejected"])
    global testpropMarkets
    testpropMarkets = {
        "Declined": context["MarketID_Declined"],
        "Open": context["MarketID_Open"],
    }
    # 'Rejected': context["MarketID_Rejected"]}


def test_Vote_N_Decline(
        context
):
    """
    New Market is proposed - Single No Vote
    sets the state to Declined
    """
    global liqProvDict
    ref = utils.stringRand(15)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = utils.scan_events(evtBusTypeList)
    logging.info("Step1. Submit new Market proposal")
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=30,
                                                  enactTimeOffSec=32,
                                                  validTimeOffSec=8,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    logging.info("Step2. Check proposal state changed" "to Open")
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 30)
    logging.info("Step3. Succesfully Vote N for the" "proposal")
    assert governMod.SubmitVoteForProposal(context, trader=context["valid_proposer"][0], propID=prop_id, voteYN="N")
    logging.info("Step3. Check that proposal is" "in state Declined")
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Declined", tmout=tm + 30) is not None


#
# @pytest.mark.skip(reason="will be redundant once oracle implemented")
#
# def test_MarketExpiryLessThanCloseTime(
#         grpc_stub_trd_data, EBusGetAllEvents, Exception_NewMarket_Proposal
# ):
#     """
#     Fails to create a market where maturity date for
#     the market is less than closingTime duration.
#     """
#     global liqProvDict
#     ref = utils.stringRand(15)
#     fmt = "%Y-%m-%dT%H:%M:%SZ"
#     now = pytz.utc.localize(datetime.datetime.utcnow())
#     t = now + datetime.timedelta(seconds=100)
#     maturity = datetime.datetime.strftime(t, fmt)
#     governMod.Exception_NewMarket_Proposal(context,
#         trader=context["valid_proposer"][0],
#         errMsg="failed to prepare a proposal",
#         ref=ref,
#         tickSize=1,
#         closeTimeOffSec=900,
#         enactTimeOffSec=86000,
#         validTimeOffSec=1,
#         ins_code="CRYPTO:GBPUSD/AUG20",
#         ins_name="Aug 2020 GBP vs USD future",
#         ins_base="GBP",
#         ins_quote="BTC",
#         f_maturity=maturity,
#         f_asset=context["AssetID"],
#         rmod_ravp=0.01,
#         rmod_tau=0.00011407711613050422,
#         rmodp_r=0.016,
#         rmodp_sgm=0.09,
#         rmodp_mu=0.1,
#         dec=5,
#         cmt_amnt=liqProvDict.get("commitment"),
#         lpfee=liqProvDict.get("fee"),
#         lp_sells=liqProvDict.get("shape"),
#         lp_buys=liqProvDict.get("bshape"),
#     )
#     # allEvents = marketsTrading.EBusGetAllEvents(ebus)
#     # print(allEvents)
#
#

# @pytest.mark.skip("need check for state")
#
# def test_ExpiredMarketState(
#         rp_logging,
#         grpc_stub_trd_data,
#         CheckMarketData,
#         NewMarket_Proposal_Chain_Submission,
#         SubmitVoteForProposal,
#         FindProposalVoteOnStream,
#         governMod.GetNewMarketIdFromPropStream,
# ):
#     """
#     Checks the market state of the market
#     that has expired.
#     """
#     global liqProvDict
#     fmt = "%Y-%m-%dT%H:%M:%SZ"
#     now = pytz.utc.localize(datetime.datetime.utcnow())
#     t = now + datetime.timedelta(seconds=20)
#     maturity = datetime.datetime.strftime(t, fmt)
#     ref = utils.stringRand(15)
#     evtBusTypeList = [
#         conftest.busEventTypeDict.get("Proposal")["Val"],
#         conftest.busEventTypeDict.get("Vote")["Val"],
#     ]
#     ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList)
#     logging.info("Step1. Submit new Market proposal")
#     governMod.NewMarket_Proposal_Chain_Submission(context,
#         trader=context["valid_proposer"][0],
#         ref=ref,
#         tickSize=1,
#         closeTimeOffSec=10,
#         enactTimeOffSec=12,
#         validTimeOffSec=8,
#         ins_code="CRYPTO:GBPUSD/AUG20",
#         ins_name="Aug 2020 GBP vs USD future",
#         ins_base="GBP",
#         ins_quote="USD",
#         f_maturity=maturity,
#         f_asset=context["AssetID"],
#         rmod_ravp=0.01,
#         rmod_tau=0.00011407711613050422,
#         rmodp_r=0.016,
#         rmodp_sgm=0.09,
#         rmodp_mu=0.1,
#         dec=5,
#         cmt_amnt=liqProvDict.get("commitment"),
#         lpfee=liqProvDict.get("fee"),
#         lp_sells=liqProvDict.get("shape"),
#         lp_buys=liqProvDict.get("bshape"),
#     )
#     # time.sleep(3)
#     logging.info("Step2. Check proposal state changed" "to Open")
#     prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open")
#     print(prop_id)
#     logging.info("Step3. Succesfully Vote Y for the" "proposal")
#     assert governMod.SubmitVoteForProposal(context,
#         trader=context["valid_proposer"][0], propID=prop_id, voteYN="Y"
#     )
#     assert governMod.FindProposalVoteOnStream(context,ebus, trader=context["valid_proposer"][0], propID=prop_id, voteYN="Y")
#     logging.info("Step3. Check that proposal is" "in state Passed")
#     assert (
#             governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Passed") is not None
#     )
#     # check market state - currently not possible gRPC
#     # time.sleep(10)
#     # CheckMarketData(marketId=prop_id, state='Terminated')
#
#

def test_NoInstrumentName(
        context
):
    """
    Fails to create a proposal for a market where
    instrument name is not specified.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = datetime.datetime.now()
    t = now + datetime.timedelta(seconds=10000)
    maturity = datetime.datetime.strftime(t, fmt)
    governMod.Exception_NewMarket_Proposal(context,
                                           trader=context["valid_proposer"][0],
                                           errDict={'errors': {
                                               'proposal_submission.terms.change.new_market.changes.instrument.name': [
                                                   'is required']}},
                                           ref=ref,
                                           tickSize=1,
                                           closeTimeOffSec=10,
                                           enactTimeOffSec=12,
                                           validTimeOffSec=1,
                                           ins_code="CRYPTO:GBPUSD/AUG20",
                                           ins_name=None,
                                           ins_base="GBP",
                                           ins_quote="BTC",
                                           f_maturity=maturity,
                                           f_asset=context["AssetID"],
                                           rmod_ravp=0.01,
                                           rmod_tau=0.00011407711613050422,
                                           rmodp_r=0.016,
                                           rmodp_sgm=0.09,
                                           rmodp_mu=0.1,
                                           dec=1,
                                           cmt_amnt=liqProvDict.get("commitment"),
                                           lpfee=liqProvDict.get("fee"),
                                           lp_sells=liqProvDict.get("shape"),
                                           lp_buys=liqProvDict.get("bshape"),
                                           )
    return


#
#

def test_NoInstrumentCode(
        context
):
    """
    Fails to create a proposal for a market where
    instrument name is not specified.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = datetime.datetime.now()
    t = now + datetime.timedelta(seconds=10000)
    maturity = datetime.datetime.strftime(t, fmt)
    governMod.Exception_NewMarket_Proposal(context,
                                           trader=context["valid_proposer"][0],
                                           errDict={'errors': {
                                               'proposal_submission.terms.change.new_market.changes.instrument.code': [
                                                   'is required']}},
                                           ref=ref,
                                           tickSize=1,
                                           closeTimeOffSec=10,
                                           enactTimeOffSec=12,
                                           validTimeOffSec=1,
                                           ins_code=None,
                                           ins_name="None",
                                           ins_base="GBP",
                                           ins_quote="BTC",
                                           f_maturity=maturity,
                                           f_asset=context["AssetID"],
                                           rmod_ravp=0.01,
                                           rmod_tau=0.00011407711613050422,
                                           rmodp_r=0.016,
                                           rmodp_sgm=0.09,
                                           rmodp_mu=0.1,
                                           dec=1,
                                           cmt_amnt=liqProvDict.get("commitment"),
                                           lpfee=liqProvDict.get("fee"),
                                           lp_sells=liqProvDict.get("shape"),
                                           lp_buys=liqProvDict.get("bshape"),
                                           )


#
#

def test_Future_Expired_Reject(
        context
):
    """
    New Market Proposal Future settlement date
    for the market is in the past.
    The proposal should be in Rejected state.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=10,
                                                  enactTimeOffSec=10,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2019-10-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    assert (
            governMod.CheckFinalProposalState(
                context, ref=ref, state="Rejected", rejectReason="MaturityPassed"
            )
            is not None
    )


#
#
# @pytest.mark.skip(reason="no balance check in prepare")
#
# def test_ERC20AssetFailProposal(
#         grpc_stub_trd_data,
#         GetRandomERC20AssetId,
#         FindProposalVoteOnStream,
#         Exception_NewMarket_Proposal,
#         SubmitVoteForProposal,
#         governMod.GetNewMarketIdFromPropStream,
# ):
#     """
#     New Market Proposal with ERC20 asset
#     is Declined as the proposer does not
#     have sufficient balance for the Liq Prov.
#     """
#     global liqProvDict
#     # evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
#     #                   conftest.busEventTypeDict.get('Vote')['Val']]
#     # ebus = utils.scan_events(
#     #     grpc_stub_trd_data, evtBusTypeList)
#     ref = utils.stringRand(15)
#     # print(ref)
#     assetId = GetRandomERC20AssetId()
#     # print(assetId)
#     governMod.Exception_NewMarket_Proposal(context,
#         trader=context["valid_proposer"][0],
#         errDict="failed to prepare a proposal",
#         ref=ref,
#         tickSize=1,
#         closeTimeOffSec=10,
#         enactTimeOffSec=12,
#         validTimeOffSec=1,
#         ins_code="CRYPTO:GBPUSD/AUG20",
#         ins_name="Aug 2020 GBP vs USD future",
#         ins_base="GBP",
#         ins_quote="USD",
#         f_maturity="2021-10-30T22:59:59Z",
#         f_asset=assetId,
#         rmod_ravp=0.01,
#         rmod_tau=0.00011407711613050422,
#         rmodp_r=0.016,
#         rmodp_sgm=0.09,
#         rmodp_mu=0.1,
#         dec=5,
#         cmt_amnt=10,
#         lpfee=liqProvDict.get("fee"),
#         lp_sells=liqProvDict.get("shape"),
#         lp_buys=liqProvDict.get("bshape"),
#     )
#     # prop_id = governMod.GetNewMarketIdFromPropStream(context,
#     #     stream=ebus,
#     #     ref=ref,
#     #     state='Declined')
#     # assert governMod.SubmitVoteForProposal(context,None,
#     #                                       trader='pt_2',
#     #                                       propID=prop_id,
#     #                                       voteYN='Y')
#     # assert governMod.FindProposalVoteOnStream(context,ebus,
#     #                                 trader='pt_2',
#     #                                 propID=prop_id,
#     #                                 voteYN='Y')
#     # assert governMod.GetNewMarketIdFromPropStream(context,
#     #     stream=ebus,
#     #     ref=ref,
#     #     state='Enacted') is not None
#
#


def test_Vote_YN_Proposal_Draw(
        context
):
    """
    New Market Proposal has 1 Yes Vote and 1 No Vote.
    Market should be in state Declined, on Enactment.
    """
    global liqProvDict
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList)
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  # errMsg='abc',
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=10,
                                                  enactTimeOffSec=10,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 10)
    assert governMod.SubmitVoteForProposal(context, trader=context["valid_proposer"][0], propID=prop_id, voteYN="Y")
    assert governMod.SubmitVoteForProposal(context, trader=context["valid_proposer"][0], propID=prop_id, voteYN="N")
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Declined", tmout=tm + 10) is not None


def test_Vote_YYN_Proposal_Pass(
        context
):
    """
    New Market Proposal nas 2 Yes Votes and 1 No vote.
    Proposal should be Enacted by the networkMod.
    """
    global liqProvDict
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=10,
                                                  enactTimeOffSec=10,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 10)
    assert governMod.SubmitVoteForProposal(context, trader=context["valid_proposer"][0], propID=prop_id, voteYN="Y")
    assert governMod.SubmitVoteForProposal(context, trader=context["valid_proposer"][1], propID=prop_id, voteYN="N")
    assert governMod.SubmitVoteForProposal(context, trader=context["valid_proposer"][2], propID=prop_id, voteYN="Y")
    assert governMod.GetVoteCountForProposalId(context, prop_id, "yes") == 2
    assert governMod.GetVoteCountForProposalId(context, prop_id, "no") == 1
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Enacted", tmout=tm + 10)


def test_NewMarketVOTEAssetProposal(
        context
):
    """
    New Market Proposal
    has been submitted and
    Proposal is in state Open.
    It is voted with Yes votes and Enacted.
    """
    global liqProvDict
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime()) + 6
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=6,
                                                  enactTimeOffSec=7,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=1,
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 6)
    assert governMod.SubmitVoteForProposal(context, trader=context["valid_proposer"][0], propID=prop_id, voteYN="Y")
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Enacted", tmout=tm + 6) is not None


#
#
def test_GetAllProposals(context):
    """
    Returns all of the Proposals on the Network.
    """
    gpe = Empty()
    resp = api.grpc_stub_trd_data_v2.ListGovernanceData(gpe)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    print(jsons["data"])
    assert len(jsons["connection"]["edges"]) > 0


#
#
@pytest.mark.parametrize(
    "param_req",
    [
        conftest.proposalStateDict.get("Enacted")["Val"],
        conftest.proposalStateDict.get("Open")["Val"],
        conftest.proposalStateDict.get("Declined")["Val"],
        conftest.proposalStateDict.get("Rejected")["Val"],
        conftest.proposalStateDict.get("Passed")["Val"],
    ],
    # gov.Proposal.State.FAILED],
    indirect=True,
)
def test_GetAllOfTheProposals(context, param_req):
    """
    Checks all of the available Proposal states on the Network.
    """
    req = trd_v2.ListGovernanceDataRequest()
    req.proposal_state = param_req
    resp = api.grpc_stub_trd_data_v2.ListGovernanceData(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    # print(jsons)
    assert len(jsons["connection"]["edges"]) > 4


#
#
@pytest.mark.parametrize(
    "param_req",
    [
        conftest.proposalStateDict.get("Enacted")["Val"],
        conftest.proposalStateDict.get("Open")["Val"],
        conftest.proposalStateDict.get("Declined")["Val"],
        conftest.proposalStateDict.get("Rejected")["Val"],
        conftest.proposalStateDict.get("Passed")["Val"],
    ],
    # gov.Proposal.State.FAILED],
    indirect=True,
)
def test_GetNewMarketProposals(context, param_req):
    """
    Gets all of the NewMarketProposals.
    """
    req = trd_v2.ListGovernanceDataRequest()
    req.type = trd_v2._LISTGOVERNANCEDATAREQUEST_TYPE.TYPE_NEW_MARKET
    req.proposal_state = param_req
    resp = api.grpc_stub_trd_data_v2.ListGovernanceData(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    print(param_req)
    assert len(jsons["connection"]["edges"]) > 4


def test_GetProposalsByParty(context):
    """
    Gets all of the Proposals for specific PartyId.
    """
    req = trd_v2.ListGovernanceDataRequest()
    req.proposer_party_id = context["walletsPubKeys"][context["valid_proposer"][0]]
    resp = api.grpc_stub_trd_data_v2.ListGovernanceData(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons["connection"]["edges"]) > 0


def test_GetOpenProposalsByParty(context):
    """
    Gets all of the Open Proposals for specific PartyId.
    """
    req = trd_v2.ListGovernanceDataRequest()
    req.proposer_party_id = context["walletsPubKeys"][context["valid_proposer"][0]]
    req.proposal_state = conftest.proposalStateDict.get("Open")["Val"]
    resp = api.grpc_stub_trd_data_v2.ListGovernanceData(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons["connection"]["edges"]) > 0


def test_GetVotesByParty(context):
    """
    Gets all of the Votes for the specific party.
    """
    req = trd_v2.ListVotesRequest(party_id=context["walletsPubKeys"][context["valid_proposer"][0]])
    resp = api.grpc_stub_trd_data_v2.ListVotes(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons["votes"]["edges"]) > 0


def test_NewMarketCustomTickSizeOrder(
        context
):
    """
    Submits New Market Proposal with tickSize = 5.
    Proposal is Enacted and can be traded on with
    the correct tickSize.
    """
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=5,
                                                  closeTimeOffSec=5,
                                                  enactTimeOffSec=5,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  )
    assert governMod.SubmitVoteForProposal(context, trader="pt_2", propID=prop_id, voteYN="Y")
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Enacted", tmout=tm + 5) is not None
    ordersMod.limit_order_submit(context,
                                 market=prop_id, size=21, price=22, side="Buy", trader=context["valid_proposer"][0],
                                 tforce="GTC",
                                 confirm_order=True
                                 )


@pytest.mark.skip("WIP - changed the totalSupply - to revisit")
def test_Vote_Y_SmallHolder(
        context
):
    """
    New Market Proposal has 6 Yes Vote from small token
    funds holders. Market should be Enacted.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=20,
                                                  enactTimeOffSec=20,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 20)
    votersList = [
        ("pt_7", "Y"),
        ("pt_8", "Y"),
        ("pt_9", "Y"),
        ("pt_10", "Y"),
        ("pt_11", "Y"),
        ("pt_12", "Y"),
    ]
    for vote in votersList:
        assert governMod.SubmitVoteForProposal(context, trader=vote[0], propID=prop_id, voteYN=vote[1])
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Enacted") is not None


def test_Vote_Y_Medium_N_SmallHolder(
        context
):
    """
    New Market Proposal has 2 No Vote from small token
    funds holders and 3 Yes Votes from medium size holders.
    Market should be Enacted.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=20,
                                                  enactTimeOffSec=20,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 20)
    votersList = [
        ("pt_8", "N"),
        ("pt_9", "N"),
        ("pt_13", "Y"),
        ("pt_14", "Y"),
        ("pt_15", "Y"),
    ]
    for vote in votersList:
        assert governMod.SubmitVoteForProposal(context, trader=vote[0], propID=prop_id, voteYN=vote[1])
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Enacted", tmout=tm + 20) is not None


def test_Vote_TopUpSmallDuringVote(
        context
):
    """
    New Market Proposal has 3 Yes Votes from small amount token
    holders. VEGA accounts from those holders are topped up
    before voting closes.
    Market should be Enacted.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][2],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=60,
                                                  enactTimeOffSec=60,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 60)
    assert prop_id is not None, "Proposal is None!"
    votersList = [
        ("pt_7", "Y"),
        ("pt_8", "Y"),
        ("pt_9", "Y"),
    ]
    for vote in votersList:
        assert governMod.SubmitVoteForProposal(context, trader=vote[0], propID=prop_id, voteYN=vote[1])
    tradersDict = {}
    for trader in ["pt_7", "pt_8", "pt_9"]:
        pubKey = walletsMod.wallet_create_auth(trader, good_wallet_pass())
        tradersDict[trader] = pubKey
    astsMod.deposit_asset(context, t_dict=tradersDict, asset_id="VOTE", amount=200)
    votersList = [
        ("pt_13", "N"),
        ("pt_14", "N"),
        ("pt_15", "N"),
    ]
    for vote in votersList:
        assert governMod.SubmitVoteForProposal(context, trader=vote[0], propID=prop_id, voteYN=vote[1])
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Enacted", tmout=tm + 60) is not None


def test_Vote_YN_NoFunds_Proposal(
        context
):
    """
    New Market Proposal has 1 Yes Vote and 1 No Vote.
    It also has a 1 Yes Vote of the trader with no funds.
    Market should be in state Declined, on Enactment.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    pubKey = walletsMod.wallet_create_auth(ref, good_wallet_pass())
    context["walletsPubKeys"][ref] = pubKey
    astsMod.deposit_asset(context, trader_id=ref, pubKey=pubKey, asset_id="VOTE", amount=0)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=10,
                                                  enactTimeOffSec=10,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 10)
    votersList = [(context["valid_proposer"][0], "Y"), (context["valid_proposer"][0], "N")]
    for vote in votersList:
        assert governMod.SubmitVoteForProposal(context, trader=vote[0], propID=prop_id, voteYN=vote[1])
    assert governMod.SubmitVoteForProposal(context, trader=ref, propID=prop_id, voteYN="Y")
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Declined", tmout=tm + 10) is not None


def test_InvalidEnactTime(context):
    """
    Submits New Market Proposal where closingTime is
    greater than enactmentTime.
    Proposal is not created.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    governMod.Exception_NewMarket_Proposal(context,
                                           errDict={'errors': {'proposal_submission.terms.closing_timestamp': [
                                               'cannot be after enactment time']}},
                                           trader=context["valid_proposer"][0],
                                           ref=ref,
                                           tickSize=1,
                                           closeTimeOffSec=500000,
                                           enactTimeOffSec=499999,
                                           validTimeOffSec=1,
                                           ins_code="CRYPTO:GBPUSD/AUG20",
                                           ins_name="Aug 2020 GBP vs USD future",
                                           ins_base="GBP",
                                           ins_quote="USD",
                                           f_maturity="2021-12-30T22:59:59Z",
                                           f_asset=context["AssetID"],
                                           rmod_ravp=0.01,
                                           rmod_tau=0.00011407711613050422,
                                           rmodp_r=0.016,
                                           rmodp_sgm=0.09,
                                           rmodp_mu=0.1,
                                           dec=5,
                                           cmt_amnt=liqProvDict.get("commitment"),
                                           lpfee=liqProvDict.get("fee"),
                                           lp_sells=liqProvDict.get("shape"),
                                           lp_buys=liqProvDict.get("bshape"),
                                           )
    governMod.NoProposalByRef(ref)


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [("100", "Equals"), ("150", "GtThan")],
                [("price.value.ETH", "Empty"), ("price.value.BTC", "String")],
                [{'errors': {
                    'proposal_submission.terms.change.new_market.changes.instrument.product.future.oracle_spec_binding.settlement_data_property': [
                        'is mismatching'],
                    'proposal_submission.terms.change.new_market.changes.instrument.product.future.oracle_spec_for_settlement_data.filters.0.key.name': [
                        'is required']}}]
            ],
            [[("100", "LessThan"), ("150", "GtThanEqual")], [("", "Timestamp")],
             {'errors': {
                 'proposal_submission.terms.change.new_market.changes.instrument.product.future.oracle_spec_binding.settlement_data_property': [
                     'is mismatching'],
                 'proposal_submission.terms.change.new_market.changes.instrument.product.future.oracle_spec_for_settlement_data.filters.0.key.name': [
                     'is required']}}
             ]
    ),
    indirect=True,
)
def test_InvalidOracle(
        context,
        order_param):
    """
    Submits New Market Proposal where oracle settings
    are not valid.
    Proposal is not created.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    governMod.Exception_NewMarket_Proposal(context,
                                           errDict=order_param[2],
                                           trader=context["valid_proposer"][0],
                                           ref=ref,
                                           tickSize=1,
                                           closeTimeOffSec=50000,
                                           enactTimeOffSec=50000,
                                           validTimeOffSec=1,
                                           ins_code="CRYPTO:GBPUSD/AUG20",
                                           ins_name="Aug 2020 GBP vs USD future",
                                           ins_base="GBP",
                                           ins_quote="USD",
                                           f_maturity="2021-12-30T22:59:59Z",
                                           f_asset=context["AssetID"],
                                           rmod_ravp=0.01,
                                           rmod_tau=0.00011407711613050422,
                                           rmodp_r=0.016,
                                           rmodp_sgm=0.09,
                                           rmodp_mu=0.1,
                                           dec=5,
                                           orclCondition=order_param[0],
                                           orclFilter=order_param[1],
                                           orclPubKeys="Ox012345",
                                           orclSettlePriceProp="price.value.BTC",
                                           cmt_amnt=liqProvDict.get("commitment"),
                                           lpfee=liqProvDict.get("fee"),
                                           lp_sells=liqProvDict.get("shape"),
                                           lp_buys=liqProvDict.get("bshape"),
                                           )
    governMod.NoProposalByRef(ref)


def test_NoReferenceProvided(context):
    """
    Submits New Market Proposal where reference
    is not provided.
    Proposal is in Open state.
    """
    global liqProvDict
    req = trd_v2.ListGovernanceDataRequest(party_id=context["walletsPubKeys"][context["valid_proposer"][0]])
    req.proposal_state = conftest.proposalStateDict.get("Open")["Val"]
    resp = api.grpc_stub_trd_data_v2.ListGovernanceData(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    # print(jsons)
    befCnt = len(jsons["connection"]["edges"])
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=None,
                                                  tickSize=1,
                                                  closeTimeOffSec=50000,
                                                  enactTimeOffSec=86000,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="ABC",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    time.sleep(3)
    req = trd_v2.ListGovernanceDataRequest(party_id=context["walletsPubKeys"][context["valid_proposer"][0]])
    req.proposal_state = conftest.proposalStateDict.get("Open")["Val"]
    resp = api.grpc_stub_trd_data_v2.ListGovernanceData(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    assert int(befCnt) + 1 == len(jsons["connection"]["edges"])


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2548")
def test_LargeReferenceProvided(context):
    """
    Submits New Market Proposal where reference
    is very large text
    Proposal fails submission.
    """
    global liqProvDict
    governMod.Exception_NewMarket_Proposal(context,
                                           trader=context["valid_proposer"][0],
                                           errDict="failed to prepare a proposal",
                                           ref=utils.stringRand(10000),
                                           tickSize=1,
                                           closeTimeOffSec=500000,
                                           enactTimeOffSec=860000,
                                           validTimeOffSec=1,
                                           ins_code="CRYPTO:GBPUSD/AUG20",
                                           ins_name="Aug 2020 GBP vs USD future",
                                           ins_base="GBP",
                                           ins_quote="ABC",
                                           f_maturity="2021-12-30T22:59:59Z",
                                           f_asset=context["AssetID"],
                                           rmod_ravp=0.01,
                                           rmod_tau=0.00011407711613050422,
                                           rmodp_r=0.016,
                                           rmodp_sgm=0.09,
                                           rmodp_mu=0.1,
                                           dec=5,
                                           cmt_amnt=liqProvDict.get("commitment"),
                                           lpfee=liqProvDict.get("fee"),
                                           lp_sells=liqProvDict.get("shape"),
                                           lp_buys=liqProvDict.get("bshape"),
                                           )


def test_InvalidFutureMaturity_Reject(context):
    """
    Submits New Market Proposal where future maturity
    date is not the correct format.
    Proposal is Rejected.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    governMod.Exception_NewMarket_Proposal(context,
                                           errDict={'errors': {
                                               'proposal_submission.terms.change.new_market.changes.instrument.product.future.maturity': [
                                                   'must be a RFC3339 date']}},
                                           trader=context["valid_proposer"][0],
                                           ref=ref,
                                           tickSize=1,
                                           closeTimeOffSec=500000,
                                           enactTimeOffSec=860000,
                                           validTimeOffSec=1,
                                           ins_code="CRYPTO:GBPUSD/AUG20",
                                           ins_name="Aug 2020 GBP vs USD future",
                                           ins_base="GBP",
                                           ins_quote="GBP",
                                           f_maturity="2021-30-12T22:59:59Z",
                                           f_asset=context["AssetID"],
                                           rmod_ravp=0.01,
                                           rmod_tau=0.00011407711613050422,
                                           rmodp_r=0.016,
                                           rmodp_sgm=0.09,
                                           rmodp_mu=0.1,
                                           dec=5,
                                           cmt_amnt=liqProvDict.get("commitment"),
                                           lpfee=liqProvDict.get("fee"),
                                           lp_sells=liqProvDict.get("shape"),
                                           lp_buys=liqProvDict.get("bshape"),
                                           )


def test_NoProduct_Reject(context):
    """
    Submits New Market Proposal where product maturity date
    is not specified.
    Proposal cannot be submitted.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    governMod.Exception_NewMarket_Proposal(context,
                                           errDict={'errors': {
                                               'proposal_submission.terms.change.new_market.changes.instrument.product': [
                                                   'is required']}},
                                           trader=context["valid_proposer"][0],
                                           ref=ref,
                                           tickSize=1,
                                           closeTimeOffSec=500000,
                                           enactTimeOffSec=860000,
                                           validTimeOffSec=1,
                                           ins_code="CRYPTO:GBPUSD/AUG20",
                                           ins_name="Aug 2020 GBP vs USD future",
                                           ins_base="ETH",
                                           ins_quote="BTC",
                                           f_maturity=None,
                                           f_asset=context["AssetID"],
                                           rmod_ravp=0.01,
                                           rmod_tau=0.00011407711613050422,
                                           rmodp_r=0.016,
                                           rmodp_sgm=0.09,
                                           rmodp_mu=0.1,
                                           dec=5,
                                           cmt_amnt=liqProvDict.get("commitment"),
                                           lpfee=liqProvDict.get("fee"),
                                           lp_sells=liqProvDict.get("shape"),
                                           lp_buys=liqProvDict.get("bshape"),
                                           )


def test_NoTradingMode_Reject(context):
    """
    Submits New Market Proposal where trading mode
    is not specified (tickSize not specified).
    Proposal is Rejected.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    governMod.Exception_NewMarket_Proposal(context,
                                           errDict={'errors': {
                                               'proposal_submission.terms.change.new_market.changes.trading_mode': [
                                                   'is required', 'is not a valid value']}},
                                           trader=context["valid_proposer"][0],
                                           ref=ref,
                                           tickSize=None,
                                           closeTimeOffSec=500000,
                                           enactTimeOffSec=860000,
                                           validTimeOffSec=1,
                                           ins_code="CRYPTO:GBPUSD/AUG20",
                                           ins_name="Aug 2020 GBP vs USD future",
                                           ins_base="ETH",
                                           ins_quote="BTC",
                                           f_maturity="2021-12-30T22:59:59Z",
                                           f_asset=context["AssetID"],
                                           rmod_ravp=0.01,
                                           rmod_tau=0.00011407711613050422,
                                           rmodp_r=0.016,
                                           rmodp_sgm=0.09,
                                           rmodp_mu=0.1,
                                           dec=5,
                                           cmt_amnt=liqProvDict.get("commitment"),
                                           lpfee=liqProvDict.get("fee"),
                                           lp_sells=liqProvDict.get("shape"),
                                           lp_buys=liqProvDict.get("bshape"),
                                           )


def test_IdenticalTimestamps_Reject(context):
    """
    Submits New Market Proposal Closing and Enactment
    timestamps are valid, but all the same.
    Proposal is Rejected.
    """
    global liqProvDict
    governMod.Exception_NewMarket_Proposal(context,
                                           trader=context["valid_proposer"][0],
                                           errDict={'errors': {'proposal_submission.terms.validation_timestamp': [
                                               'cannot be after or equal to closing time']}},
                                           ref=utils.stringRand(15),
                                           tickSize=1,
                                           closeTimeOffSec=45,
                                           enactTimeOffSec=45,
                                           validTimeOffSec=45,
                                           ins_code="CRYPTO:GBPUSD/AUG20",
                                           ins_name="Aug 2020 GBP vs USD future",
                                           ins_base="GBP",
                                           ins_quote="BTC",
                                           f_maturity="2021-12-30T22:59:59Z",
                                           f_asset=context["AssetID"],
                                           rmod_ravp=0.01,
                                           rmod_tau=0.00011407711613050422,
                                           rmodp_r=0.016,
                                           rmodp_sgm=0.09,
                                           rmodp_mu=0.1,
                                           dec=5,
                                           cmt_amnt=liqProvDict.get("commitment"),
                                           lpfee=liqProvDict.get("fee"),
                                           lp_sells=liqProvDict.get("shape"),
                                           lp_buys=liqProvDict.get("bshape"),
                                           )


def test_InvalidAuctionDuration(context):
    """
    Fails to create a market where Auction duration is
    greater than the maximum allowed
    """
    global liqProvDict
    governMod.Exception_NewMarket_Proposal(context,
                                           trader=context["valid_proposer"][0],
                                           errDict="failed to prepare a proposal",
                                           ref=utils.stringRand(15),
                                           tickSize=1,
                                           closeTimeOffSec=500000,
                                           enactTimeOffSec=14515201,
                                           validTimeOffSec=1,
                                           ins_code="CRYPTO:GBPUSD/AUG20",
                                           ins_name="Aug 2020 GBP vs USD future",
                                           ins_base="GBP",
                                           ins_quote="BTC",
                                           f_maturity="2021-12-30T22:59:59Z",
                                           f_asset=context["AssetID"],
                                           rmod_ravp=0.01,
                                           rmod_tau=0.00011407711613050422,
                                           rmodp_r=0.016,
                                           rmodp_sgm=0.09,
                                           rmodp_mu=0.1,
                                           dec=5,
                                           cmt_amnt=liqProvDict.get("commitment"),
                                           lpfee=liqProvDict.get("fee"),
                                           lp_sells=liqProvDict.get("shape"),
                                           lp_buys=liqProvDict.get("bshape"),
                                           )


def test_Vote_Y_Own_OpenProposal(
        context
):
    """
    Votes Yes on an Open New Market Proposal.
    proposed by the same partyId that made Proposal.
    """
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0],
                                           propID=context["ProposalID_Open"],
                                           voteYN="Y"
                                           )
    assert governMod.CheckVoteForProposalId(context, context["valid_proposer"][0], context["ProposalID_Open"], "yes")


def test_Vote_Y_OpenProposal(
        context
):
    """
    Votes Yes on an Open New Market Proposal,
    proposed by another partyId
    """
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0], propID=context["ProposalID_Open"],
                                           voteYN="Y"
                                           )
    assert governMod.CheckVoteForProposalId(context, context["valid_proposer"][0], context["ProposalID_Open"], "yes")


def test_Vote_N_OpenProposal(
        context
):
    """
    Votes No on an Open New Market Proposal,
    proposed by another partyId
    """
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0], propID=context["ProposalID_Open"],
                                           voteYN="N"
                                           ), "Vote N not received"
    assert governMod.CheckVoteForProposalId(context, context["valid_proposer"][0], context["ProposalID_Open"], "no")


def test_Vote_No_Stake_OpenProposal(
        context
):
    """
    PartyId with no stake votes No and Yes on an Open New Market Proposal.
    Vote is rejected.
    """
    ref = utils.stringRand(15)
    pubKey = walletsMod.wallet_create_auth(ref, good_wallet_pass())
    context["walletsPubKeys"][ref] = pubKey
    astsMod.deposit_asset(context, trader_id=ref, pubKey=pubKey, asset_id="VOTE", amount=0)
    governMod.SubmitVoteForProposal(context, trader=ref, propID=context["ProposalID_Open"], voteYN="N")
    assert not governMod.CheckVoteForProposalId(context, ref, context["ProposalID_Open"], "no")
    governMod.SubmitVoteForProposal(context, trader=ref, propID=context["ProposalID_Open"], voteYN="Y")
    assert not governMod.CheckVoteForProposalId(context, ref, context["ProposalID_Open"], "yes")


def test_Vote_No_Stake_AddFunds(
        context
):
    """
    PartyId with no stake votes No on an Open New Market Proposal.
    Vote is rejected. partyId adds tokens and Votes Y.
    Vote is accepted.
    """
    ref = utils.stringRand(15)
    pubKey = walletsMod.wallet_create_auth(ref, good_wallet_pass())
    context["walletsPubKeys"][ref] = pubKey
    astsMod.deposit_asset(context, trader_id=ref, pubKey=pubKey, asset_id="VOTE", amount=0)
    governMod.SubmitVoteForProposal(context, trader=ref, propID=context["ProposalID_Open"], voteYN="N")
    astsMod.deposit_asset(context, trader_id=ref, pubKey=pubKey, asset_id="VOTE", amount=1000)
    assert governMod.SubmitVoteForProposal(context, trader=ref, propID=context["ProposalID_Open"], voteYN="Y")
    assert governMod.CheckVoteForProposalId(context, ref, context["ProposalID_Open"], "yes")


def test_ProposeMarketWithdrawTokens(
        context
):
    """
    Proposer makes a proposal and then withdraws
    full tokens balance before closing time ends.
    Proposal is still Enacted with Yes votes.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    pubKey = walletsMod.wallet_create_auth(ref, good_wallet_pass())
    context["walletsPubKeys"][ref] = pubKey
    astsMod.deposit_asset(context, trader_id=ref, pubKey=pubKey, asset_id="VOTE", amount=10)
    astsMod.deposit_asset(context,
                          trader_id=ref, pubKey=pubKey, asset_id=context["AssetID"], amount=1000000
                          )
    tm = calendar.timegm(time.gmtime())
    prop_id = governMod.NewMarket(context,
                                  proposer=ref,
                                  voter=traders[1],
                                  enactTimeOffset=22,
                                  assetId=context["AssetID"],
                                  state="Open",
                                  liqProv=liqProvDict,
                                  )

    accs = conftest.acc_sub(
        "!",
        pubKey,
        "VOTE",
        "General")
    time.sleep(3)
    bal = accountsMod.GetPartyAccountBal(context, trader=ref, accType="General", asset="VOTE")
    astsMod.WithdrawAsset(context, trader=ref, assetId="VOTE", amount=int(bal))
    assert accountsMod.GetSubStreamAcc(
        accs, "VOTE", "General", 0
    ), "General acc bal for asset: {} not set to 0".format(context["AssetID"])
    assert governMod.SubmitVoteForProposal(context, trader=ref, propID=prop_id, voteYN="Y")
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Enacted", tmout=tm + 22) is not None


def test_VotePassedProposal(
        context
):
    """
    Vote is submitted on Passed Proposal.
    Vote is not included in total count.
    """
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0], propID=context["ProposalID_Passed"],
                                           voteYN="N"
                                           )
    assert not governMod.CheckVoteForProposalId(context, context["valid_proposer"][0], context["ProposalID_Passed"],
                                                "no")


def test_VoteBoth_Y_N_Open(
        context
):
    """
    Same partyId votes both Y and N on the Open Proposal.
    Last N vote is only stored for the partyId.
    """
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0], propID=context["ProposalID_Open"],
                                           voteYN="Y"
                                           )
    assert governMod.CheckVoteForProposalId(context, context["valid_proposer"][0], context["ProposalID_Open"], "yes")
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0], propID=context["ProposalID_Open"],
                                           voteYN="N"
                                           )
    assert governMod.CheckVoteForProposalId(context, context["valid_proposer"][0], context["ProposalID_Open"], "no")
    assert not governMod.CheckVoteForProposalId(context, context["valid_proposer"][0], context["ProposalID_Open"],
                                                "yes")


def test_VoteTwice_Y_SameUser(
        context
):
    """
    Same partyId votes Y twice on the same Proposal.
    Single vote is only recorded.
    """
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0], propID=context["ProposalID_Open"],
                                           voteYN="Y"
                                           )
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0], propID=context["ProposalID_Open"],
                                           voteYN="Y"
                                           )
    assert (
            governMod.GetVoteCountForProposalId(context,
                                                propId=context["ProposalID_Open"], partyId=context["valid_proposer"][0],
                                                vote="yes"
                                                )
            == 1
    )


def test_VoteInvalidProposalID(
        context
):
    """
    Vote is submitted on non-existing Proposal Id.
    Exception is thrown by the gRPC.
    """
    invPropId = "P9999999999-9999999999"
    assert (
            governMod.SubmitVoteForProposal(context,
                                            trader=context["valid_proposer"][0], propID=invPropId, voteYN="Y"
                                            )
            is True
    )
    time.sleep(2)
    req = trd_v2.GetGovernanceDataRequest(proposal_id=invPropId)
    with pytest.raises(ValueError) as e_info:
        try:
            api.grpc_stub_trd_data_v2.GetGovernanceData(req)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
    assert "missing proposal id" in str(e_info.value)


def test_VoteEnactedMarket(
        context
):
    """
    Vote has been cast on the Proposal that has already been
    Enacted. Vote is disregarded.
    """
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0], propID=context["ProposalID_Enacted"],
                                           voteYN="Y"
                                           )
    assert not governMod.CheckVoteForProposalId(context, context["valid_proposer"][0], context["ProposalID_Enacted"],
                                                "yes")


def test_VoteDeclinedMarket(
        context
):
    """
    Vote has been cast on the Proposal that has already been
    Declined. Vote is disregarded.
    """

    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0], propID=context["ProposalID_Declined"],
                                           voteYN="Y"
                                           )
    assert not governMod.CheckVoteForProposalId(context, context["valid_proposer"][0], context["ProposalID_Declined"],
                                                "yes")


def test_Vote_Y_TaintedKey(
        context
):
    """
    Votes Yes on an Open New Market Proposal,
    with the tainted key in the wallet.
    Vote is rejected
    """
    wcli = walletsMod.WalletClient(get_base_url()["walletserver"])
    r = wcli.login(context["valid_proposer"][0], good_wallet_pass())
    assert r.status_code == 200
    wcli.taintkey(context["walletsPubKeys"][context["valid_proposer"][0]], good_wallet_pass())
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0], propID=context["ProposalID_Open"],
                                           voteYN="Y"
                                           )
    assert not governMod.CheckVoteForProposalId(context, context["valid_proposer"][0], context["ProposalID_Open"],
                                                "yes")


def test_SubmitProposalVote_Y_TaintKey(
        context
):
    """
    Votes Yes on an Open New Market Proposal,
    User  taints the key in the wallet.
    Proposal is Enacted
    """
    global liqProvDict
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id="VOTE", amount=1000)
    astsMod.deposit_asset(context,
                          trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=1000000
                          )
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=ruser,
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=7,
                                                  enactTimeOffSec=7,
                                                  ins_code="CRYPTO:GBPUSD/NOV20",
                                                  ins_name="NOV 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open")
    assert governMod.SubmitVoteForProposal(context, trader=ruser, propID=prop_id, voteYN="Y")
    wcli = walletsMod.WalletClient(get_base_url()["walletserver"])
    r = wcli.login(ruser, good_wallet_pass())
    assert r.status_code == 200
    wcli.taintkey(context["walletsPubKeys"][ruser], good_wallet_pass())
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Enacted", tmout=tm + 7) is not None


def test_NewMarketClosedProposal(
        context
):
    """
    New Market Proposal has Closed without any Votes.
    The Proposal is Declined.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=7,
                                                  enactTimeOffSec=86400,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/NOV20",
                                                  ins_name="NOV 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2022-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    assert (
            governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Declined", tmout=tm + 7) is not None
    )


def test_RejectProposalMarketExpired(
        context
):
    """
    New Market Proposal is Rejected as
    the Market Expiry date is in the past.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=7,
                                                  enactTimeOffSec=86400,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/NOV20",
                                                  ins_name="NOV 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2019-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    assert (
            governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Rejected", tmout=tm + 7) is not None
    )


def test_SubmitEnactedGTCOrder(context):
    """
    A Limit order has been submitted on a newly Enacted market.
    """
    astsMod.deposit_asset(context,
                          trader_id=context["valid_proposer"][0],
                          pubKey=context["walletsPubKeys"][context["valid_proposer"][0]],
                          asset_id=context["AssetID"],
                          amount=1000,
                          )
    ord_ref_1 = ordersMod.limit_order_submit(context,
                                             market=context["MarketID"],
                                             size=21,
                                             price=22,
                                             side="Buy",
                                             trader=context["valid_proposer"][0],
                                             tforce="GTC",
                                             )
    assert (
            ordersMod.find_and_verify_order_event(context,
                                         market=context["MarketID"],
                                         trader=context["valid_proposer"][0],
                                         size=21,
                                         price=22,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )


def test_HundredYesVoteProposal(
        context
):
    """
    New Market Proposal has been submitted and
    Proposal is in state Open. 50 of
    Yes Votes have been casted.
    """
    global liqProvDict
    for i in range(100):
        voters.add(utils.stringRand(10))
    tradersDict = {}
    for voter in voters:
        pubKey = walletsMod.wallet_create_auth(voter, good_wallet_pass())
        tradersDict[voter] = pubKey
    astsMod.deposit_asset(context, t_dict=tradersDict, asset_id="VOTE", amount=1000)
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=180,
                                                  enactTimeOffSec=86000,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    propId = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 180)
    for voter in voters:
        assert governMod.SubmitVoteForProposal(
            context,
            trader=voter,
            propID=propId,
            voteYN="Y",
            locate=False
        )
    assert governMod.GetVoteCountForProposalId(context, propId=propId, vote="yes") == 100
    assert governMod.GetVoteCountForProposalId(context, propId=propId, vote="no") == 0


def test_Vote_WithdrawAllDuringVote(
        context
):
    """
    New Market Proposal has 3 Yes Votes from token
    holders. VOTE balance from those holders have gone to 0 during
    before voting closes.
    Market should be Declined.
    """
    global liqProvDict

    # need 3 erc20 deposits
    # will need to withdraw erc20 also

    holders = []

    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=holders[0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=40,
                                                  enactTimeOffSec=40,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 40)
    votersList = [
        (holders[1], "Y"),
        (holders[2], "Y"),
        (holders[3], "Y"),
    ]
    for vote in votersList:
        assert governMod.SubmitVoteForProposal(context,
                                               trader=vote[0], propID=prop_id, voteYN=vote[1]
                                               )
    for trader in l_traders:
        astsMod.WithdrawAsset(context, trader=trader, assetId="VOTE", amount=100)
    assert (
            governMod.CheckFinalProposalState(context, ref=ref, state="Declined", partyId="pt_16") is not None
    )


def test_DeclineNoMajorityStake(
        context
):
    """
    New Market Proposal has Y Votes from single Token holders.
    This does not meet the criteria for the Majority Participation
    requirement from the total Token issuance.
    Market should be Declined.
    """
    global liqProvDict
    token_holder = utils.stringRand(15)
    pubKey = walletsMod.wallet_create_auth(token_holder, good_wallet_pass())
    context["walletsPubKeys"][token_holder] = pubKey

    deposit_logs = stakingMod.erc20_contract_workflow(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=pubKey,
        test_eth_account=get_w3().eth.get_accounts()[1],
        main_eth_account=get_w3().eth.get_accounts()[0]
    )

    now = time.time()
    ebus_evnts = utils.scan_events(
        busEventTypeDict.get("Deposit")["Name"], tmout=now + 10, pubkey=pubKey
    )

    values = {
        'status': 'STATUS_FINALIZED',
        'partyId': bytearray(deposit_logs['vega_public_key']).hex(),
        'asset': bytearray(deposit_logs['asset_id']).hex(),
        'amount': str(deposit_logs['amount']),
        'txHash': '0x' + deposit_logs['txn_hash'],
    }
    logging.info("Searching for deposit event matching %s" % values)
    Evts = marketsTrading.EBusGetMatchingEvents(ebus_evnts,
                                                object='deposit',
                                                values=values)
    assert Evts is not [], 'No deposit STATUS_FINALIZED events found in vegatools stream'
    ref = utils.stringRand(15)
    astsMod.deposit_asset(context, trader_id=ref, pubKey=pubKey, asset_id="VOTE", amount=1)
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=10,
                                                  enactTimeOffSec=10,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 10)
    votersList = [(token_holder, "Y")]
    for vote in votersList:
        assert governMod.SubmitVoteForProposal(context,
                                               trader=vote[0], propID=prop_id, voteYN=vote[1]
                                               )
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Declined") is not None


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3829")
def test_WithdrawYesVoteFundsDuringVote(
        context
):
    """
    New Market Proposal has 7 Yes Votes from 100 VOTE token
    holders. It has also 3 No Votes from 100 token holders.
    VOTE balance from 1 Yes vote holder
    have gone to 0 before voting closes.
    Market should be Enacted.
    """
    global liqProvDict
    token_holders = []
    tokens = 100
    for token_holder in range(9):
        token_holder = utils.stringRand(15)
        pubKey = walletsMod.wallet_create_auth(token_holder, good_wallet_pass())
        context["walletsPubKeys"][token_holder] = pubKey
        deposit_logs = stakingMod.erc20_contract_workflow(
            bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
            token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
            wallet_public_key=pubKey,
            test_eth_account=get_w3().eth.get_accounts()[1],
            main_eth_account=get_w3().eth.get_accounts()[0],
            no_of_tokens_to_mint_override=tokens
        )
        now = time.time()
        ebus_evnts = utils.scan_events(
            busEventTypeDict.get("Deposit")["Name"], tmout=now + 10, pubkey=pubKey
        )
        values = {
            'status': 'STATUS_FINALIZED',
            'partyId': bytearray(deposit_logs['vega_public_key']).hex(),
            'asset': bytearray(deposit_logs['asset_id']).hex(),
            'amount': str(deposit_logs['amount']),
            'txHash': '0x' + deposit_logs['txn_hash'],
        }
        logging.info("Searching for deposit event matching %s" % values)
        Evts = marketsTrading.EBusGetMatchingEvents(ebus_evnts,
                                                    object='deposit',
                                                    values=values)
        assert Evts is not [], 'No deposit STATUS_FINALIZED events found in vegatools stream'
        token_holders.append(token_holder)

    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["stake_holder"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=60,
                                                  enactTimeOffSec=60,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity="2021-12-30T22:59:59Z",
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open")
    votersList = ['Y', 'Y', 'Y', 'Y', 'Y', 'Y', 'Y', 'N', 'N', 'N']

    for idx, vote in enumerate(votersList):
        assert governMod.SubmitVoteForProposal(context, trader=token_holders[idx], propID=prop_id, voteYN=vote[1])

    stakingMod.withdrawERC20tokens(context, tokens, token_holders[7], 7)
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Enacted", tmout=tm + 60)


# Skip because we no longer return an order event when order submission fails
@pytest.mark.skip
@pytest.mark.parametrize(
    "order_param",
    ([20, "Sell", 0, "GTC", "bestOfferPrice", 3000, "bestStaticOfferPrice"],),
    indirect=True,
)
def test_ExpiredMarketSubmitOrders(
        context, order_param
):
    """
    New Market is proposed and Enacted.
    Market expires in 60 secs after which trader
    - submits both Limit and Pegged order which
    are Rejected.
    - votes Y for the expired market.
    - cancels Rejected Pegged order
    """
    global liqProvDict
    astsMod.deposit_asset(context,
                          trader_id=context["valid_proposer"][0],
                          pubKey=context["walletsPubKeys"][context["valid_proposer"][0]],
                          asset_id=context["AssetID"],
                          amount=1000000,
                          )
    ref = utils.stringRand(15)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = pytz.utc.localize(datetime.datetime.utcnow())
    t = now + datetime.timedelta(seconds=60)
    maturity = datetime.datetime.strftime(t, fmt)
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList)
    logging.info("Step1. Submit new Market proposal")
    governMod.NewMarket_Proposal_Chain_Submission(context,
                                                  trader=context["valid_proposer"][0],
                                                  ref=ref,
                                                  tickSize=1,
                                                  closeTimeOffSec=10,
                                                  enactTimeOffSec=12,
                                                  validTimeOffSec=1,
                                                  ins_code="CRYPTO:GBPUSD/AUG20",
                                                  ins_name="Aug 2020 GBP vs USD future",
                                                  ins_base="GBP",
                                                  ins_quote="USD",
                                                  f_maturity=maturity,
                                                  f_asset=context["AssetID"],
                                                  rmod_ravp=0.01,
                                                  rmod_tau=0.00011407711613050422,
                                                  rmodp_r=0.016,
                                                  rmodp_sgm=0.09,
                                                  rmodp_mu=0.1,
                                                  dec=5,
                                                  cmt_amnt=liqProvDict.get("commitment"),
                                                  lpfee=liqProvDict.get("fee"),
                                                  lp_sells=liqProvDict.get("shape"),
                                                  lp_buys=liqProvDict.get("bshape"),
                                                  )
    # time.sleep(3)
    logging.info("Step2. Check proposal state changed" "to Open")
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open")
    logging.info("Step3. Succesfully Vote Y for the" "proposal")
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0], propID=prop_id, voteYN="Y"
                                           )
    assert governMod.FindProposalVoteOnStream(context, ebus, trader=context["valid_proposer"][0], propID=prop_id,
                                              voteYN="Y")
    logging.info("Step3. Check that proposal is" " in state Enacted")
    assert (
            governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Enacted") is not None
    )
    oref = ordersMod.pegged_order_submit(context,
                                         market=prop_id,
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=context["valid_proposer"][2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         )
    opeg = ordersMod.find_and_verify_order_event(context,
                                        market=prop_id,
                                        trader=order_param[2],
                                        size=order_param[0],
                                        side=order_param[1],
                                        status="Parked",
                                        ordRef=oref,
                                        tforce=order_param[3],
                                        ordtype="Limit",
                                        )
    ordref = ordersMod.limit_order_submit(context,
                                          market=prop_id, size=10, price=9000, side="Sell",
                                          trader=context["valid_proposer"][0], tforce="GTC"
                                          )
    assert (
            ordersMod.find_and_verify_order_event(context,
                                         market=prop_id,
                                         trader=context["valid_proposer"][0],
                                         size=10,
                                         price=9000,
                                         status="Active",
                                         ordRef=ordref,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(50)
    ord_ref_1 = ordersMod.limit_order_submit(context,
                                             market=prop_id, size=10, price=9000, side="Buy",
                                             trader=context["valid_proposer"][0], tforce="GTC"
                                             )
    assert (
            ordersMod.find_and_verify_order_event(context,
                                         market=prop_id,
                                         trader=context["valid_proposer"][0],
                                         size=10,
                                         price=9000,
                                         status="Rejected",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         reason="InvalidMarketId",
                                         ordtype="Limit",
                                         )
            is not None
    )
    oref = ordersMod.pegged_order_submit(context,
                                         market=prop_id,
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=context["valid_proposer"][2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         )
    ordId = ordersMod.find_and_verify_order_event(context,
                                         market=prop_id,
                                         trader=context["valid_proposer"][2],
                                         size=order_param[0],
                                         side=order_param[1],
                                         status="Rejected",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         reason="InvalidMarketId",
                                         )
    ordersMod.cancel_order(context, market=prop_id, trader=context["valid_proposer"][2], orderId=opeg)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(opeg)
    assert response.get("status") == conftest.statusDict["Parked"]["Name"]
    ordersMod.cancel_order(context, market=prop_id, trader=context["valid_proposer"][2], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Rejected"]["Name"]
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer"][0], propID=prop_id, voteYN="Y"
                                           )


@pytest.mark.skip(reason="waiting for the implementation in Core")
def test_CloseOutMarketExpire(
        context
):
    """
    Trader has been closed out and shortly after
    the market expires.
    There are funds in the Insurance pool account.
    """
    global liqProvDict
    ruser_4 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_4, good_wallet_pass())
    context["walletsPubKeys"][ruser_4] = pubKey
    astsMod.deposit_asset(context,
                          trader_id=ruser_4, pubKey=pubKey, asset_id=context["AssetID"], amount=500000
                          )
    ruser_5 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_5, good_wallet_pass())
    context["walletsPubKeys"][ruser_5] = pubKey
    astsMod.deposit_asset(context,
                          trader_id=ruser_5, pubKey=pubKey, asset_id=context["AssetID"], amount=100
                          )
    ruser_6 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_6, good_wallet_pass())
    context["walletsPubKeys"][ruser_6] = pubKey
    astsMod.deposit_asset(context,
                          trader_id=ruser_6, pubKey=pubKey, asset_id=context["AssetID"], amount=100000000
                          )
    ruser_10 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_10, good_wallet_pass())
    context["walletsPubKeys"][ruser_10] = pubKey
    astsMod.deposit_asset(context,
                          trader_id=ruser_10, pubKey=pubKey, asset_id=context["AssetID"], amount=10000000
                          )
    ruser_11 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_11, good_wallet_pass())
    context["walletsPubKeys"][ruser_11] = pubKey
    astsMod.deposit_asset(context,
                          trader_id=ruser_11, pubKey=pubKey, asset_id=context["AssetID"], amount=10000000
                          )
    evtBusTypeList = [
        eBusEventType.BUS_EVENT_TYPE_LEDGER_MOVEMENTS,
        eBusEventType.BUS_EVENT_TYPE_SETTLE_POSITION,
        ebusEventTypeDict.get("Trade")["Val"],
        eBusEventType.BUS_EVENT_TYPE_SETTLE_DISTRESSED,
    ]
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = datetime.datetime.now()
    t = now + datetime.timedelta(seconds=60)
    fmaturity = datetime.datetime.strftime(t, fmt)
    marketId = governMod.NewMarket(context,
                                   proposer=traders[1],
                                   voter=traders[2],
                                   assetId=context["AssetID"],
                                   maturity=fmaturity,
                                   liqProv=liqProvDict,
                                   )

    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList)
    ordersMod.limit_order_submit(context,
                                 market=marketId,
                                 size=5,
                                 price=20,
                                 side="Buy",
                                 trader=ruser_10,
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ordersMod.limit_order_submit(context,
                                 market=marketId,
                                 size=5,
                                 price=20,
                                 side="Sell",
                                 trader=ruser_11,
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    for i in range(0, 2):
        ordersMod.limit_order_submit(context,
                                     market=marketId,
                                     size=2,
                                     price=50,
                                     side="Sell",
                                     trader=ruser_10,
                                     tforce="GTC",
                                     )
    for i in range(0, 2):
        ordersMod.limit_order_submit(context,
                                     market=marketId, size=2, price=20, side="Sell", trader=ruser_5, tforce="GTC"
                                     )
        ordersMod.limit_order_submit(context,
                                     market=marketId, size=2, price=20, side="Buy", trader=ruser_4, tforce="GTC"
                                     )

    time.sleep(5)
    assert (
            marketsTrading.CheckTradesForParty(context,
                                               partyId=ruser_10, direction="buyer", nettradeType="CloseOutGood"
                                               )
            == 2
    )
    assert (
            marketsTrading.CheckTradesForParty(context,
                                               partyId=ruser_5, direction="seller", nettradeType="CloseOutBad"
                                               )
            == 1
    )
    marketsTrading.CheckNetworkOrder(context, partyId=ruser_5, side="Buy")
    marketsTrading.wait_for_party_positions(context,
                                          ruser_5, openVolume=0, unrealisedPNL=0, realisedPNL=-102, averageEntryPrice=0
                                          )
    accountsMod.CheckTraderAcctBal(context, ruser_5, context["AssetID"], "General", 0)
    accountsMod.wait_for_market_acc_balance(
        marketId=marketId,
        acctype="Insurance",
        asset=context["AssetID"],
        balance="38",
    )
    # AssertMarkPrice( context["MarketID"], '20')
    AssertLastTrade(
        marketId=marketId, price="50", buyer=ruser_5, seller="networkMod", size="4"
    )
    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvents)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=context["walletsPubKeys"][ruser_5],
        toAcct=context["walletsPubKeys"][ruser_5],
    )
    assert (conftest.txferTypeDict.get("Confiscated")["Name"], 38) in txfrList


@pytest.mark.skip("reason=https://github.com/vegaprotocol/vega/issues/3935")
def test_graphQl_CheckMetaData():
    """
    Checks that metadata values are in New Market Proposals.
    """
    query = """
    {
  proposals {
    reference

    state
    party { id }
terms {
      change {
        ... on NewMarket {
          metadata
decimalPlaces
        }
      }
    }
  }
}
    """

    r = requests.post(conftest.envs[conftest.env]["gql_node"], json={"query": query})
    # print(r.status_code)
    # print(r.text)
    json_data = json.loads(r.text)
    # print(json_data)
    for prop in json_data["data"].get("proposals"):
        if prop:
            if "metadata" in prop["terms"]["change"]:
                # print(prop['terms']['change']['metadata'])
                assert all(
                    a == b
                    for a, b in zip(
                        ["asset_class:fx/crypto", "product:futures"],
                        prop["terms"]["change"]["metadata"],
                    )
                )
            else:
                print(prop["terms"]["change"])

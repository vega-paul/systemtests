import grpc
import json
import pytest
import asyncio
import time
import requests
import pytz
import datetime
import multiprocessing
from functools import partial
from itertools import repeat

from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from CoreTesting.modules.walletMod import walletsMod as Wallet
from concurrent.futures import ThreadPoolExecutor
from CoreTesting.modules.smartContractsMod.stakingMod import ContractsClient
from CoreTesting import conftest, exceptionHandler
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import vegaapiclient.generated.vega.events.v1 as events


def pytest_configure(context):
    pytest.MarketID_Enacted = (None,)
    pytest.MarketID_Declined = (None,)
    pytest.MarketID_Open = (None,)
    pytest.ProposalID_Enacted = (None,)
    pytest.ProposalID_Declined = (None,)
    context["ProposalID_MarketID_Open"] = (None,)
    pytest.MarketID_Rejected = (None,)
    pytest.ProposalID_Rejected = (None,)
    context["AssetID_Enacted"] = None


import logging

LOGGER = logging.getLogger(__name__)


def setup_method(method):
    tname = os.environ.get('PYTEST_CURRENT_TEST').split(':')[-1].split(' ')[0]
    LOGGER.info(tname)


# voters = set()
# global testpropMarkets
# testpropMarkets = {}
# tradersTokenBal = {}
_executor = ThreadPoolExecutor(200)
global liqProvDict
liqProvDict = {}
liqProvDict["commitment"] = "26000"
liqProvDict["fee"] = "0.01"
liqProvDict["bshape"] = [[2, "bestBidPrice", -5]]
liqProvDict["shape"] = [[13, "bestOfferPrice", 5]]

global liqProvDict_rejected
liqProvDict_rejected = {}
liqProvDict_rejected["commitment"] = "26000"
liqProvDict_rejected["fee"] = "0.01"
liqProvDict_rejected["bshape"] = [[2, "bestBidPrice", 0]]
liqProvDict_rejected["shape"] = [[13, "bestOfferPrice", 0]]

# traders = ["pt_1", "pt_2", "pt_3", "pt_4", "pt_5", "pt_6"]

users = []

traders = ["pt_1", "pt_2", "pt_3", "pt_4", "pt_5", "pt_6"]


# @pytest.fixture(scope="module", autouse=True)
# @pytest.mark.asyncio
# async def setup_newMarket(wallet_create_auth,
#                           DepositAsset,
#                           NewAsset):
# LOGGER.info('Setup traders/Create Wallets')
# tradersDict = {}
# for trader in traders:
#     pubKey = wallet_create_auth(trader, conftest.good_pass)
#     tradersDict[trader] = pubKey
#     context["walletsPubKeys"][trader] = pubKey
#
# context["AssetID_Enacted"] = await NewAsset(context["stake_holders"][0], context["stake_holders"][1])
#
# LOGGER.info('Deposit Asset balance for staked wallets')
# for sh in context["stake_holders"]:
#     DepositAsset(
#         partyId=sh, pubKey=context["walletsPubKeys"][sh],
#         assetId=context["AssetID_Enacted"], amount=10000000
#     )

# return

#
# @pytest.fixture(scope="module", autouse=True)
# @pytest.mark.asyncio
# async def createWallets_topUpAccounts(
#         grpc_stub_trd,
#         wallet_create_auth,
#         GetAccBalance,
#         GenNewWalletKey,
#         DepositAsset,x
#         NewAsset,
# ):
#     tradersDict = {}
#     wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
#     LOGGER.info("Setup tradersDict")
#     for trader in traders:
#         pubKey = wallet_create_auth(trader, conftest.good_pass)
#         r = wcli.login(trader, conftest.good_pass)
#         assert r.status_code == 200
#         context["walletsPubKeys"][trader] = pubKey
#         exist_key = wcli.getkey(pubKey)
#         if exist_key.json()["key"].get("tainted"):
#             pubKey = GenNewWalletKey(trader)
#         tradersDict[trader] = pubKey
#
#     for sh in context["stake_holders"]:
#         context["walletsPubKeys"][sh] = context["walletsPubKeys"][sh]
#
#
#
#
#     # DepositAsset(tDict=tradersDict, assetId="VOTE", amount=1000)
#     # pubKey = wallet_create_auth("nfg_1", conftest.good_pass)
#     # context["walletsPubKeys"]["nfg_1"] = pubKey
#     # DepositAsset(partyId="nfg_1", pubKey=pubKey, assetId="VOTE", amount=0)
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
#         pubKey = wallet_create_auth(trader, conftest.good_pass)
#         r = wcli.login(trader, conftest.good_pass)
#         assert r.status_code == 200
#         context["walletsPubKeys"][trader] = pubKey
#         exist_key = wcli.getkey(pubKey)
#         if exist_key.json()["key"].get("tainted"):
#             pubKey = GenNewWalletKey(trader)
#         tradersDict[trader] = pubKey
#
#
#     DepositAsset(tDict=tradersDict, assetId="VOTE", amount=1)
#     pubKey = wallet_create_auth("stok_1", conftest.good_pass)
#     context["walletsPubKeys"]["stok_1"] = pubKey
#     DepositAsset(partyId="stok_1", pubKey=pubKey, assetId="VOTE", amount=1)
#
#     LOGGER.info('Deposit Asset balance for staked wallets')
#     DepositAsset(
#         partyId=context["stake_holders"][0], pubKey=context["walletsPubKeys"][context["stake_holders"][0]],
#         assetId=context["AssetID_Enacted"], amount=1
#     )
#     DepositAsset(
#         partyId=context["stake_holders"][1], pubKey=context["walletsPubKeys"][context["stake_holders"][1]],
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
#     wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
#     for trader in mediumtraders:
#         pubKey = wallet_create_auth(trader, conftest.good_pass)
#         r = wcli.login(trader, conftest.good_pass)
#         assert r.status_code == 200
#         context["walletsPubKeys"][trader] = pubKey
#         exist_key = wcli.getkey(pubKey)
#         if exist_key.json()["key"].get("tainted"):
#             pubKey = GenNewWalletKey(trader)
#         tradersDict[trader] = pubKey
#     DepositAsset(tDict=tradersDict, assetId="VOTE", amount=100)
#
#
# @pytest.fixture(scope="module")
# def event_loop():
#     loop = asyncio.get_event_loop()
#     yield loop
#     loop.close()
#
#

def starmap_with_kwargs(pool, fn, args_iter, kwargs_iter):
    args_for_starmap = zip(repeat(fn), args_iter, kwargs_iter)
    return pool.starmap(apply_args_and_kwargs, args_for_starmap)


def apply_args_and_kwargs(fn, args, kwargs):
    return fn(*args, **kwargs)


@pytest.fixture(scope="module", autouse=True)
@pytest.mark.asyncio
async def create_Test_Proposals(
        grpc_stub_trd_data,
        NewAsset,
        NewMarket,
        CheckFinalProposalState,
        FindProposalVoteOnStream,
        DepositAsset,
        wallet_create_auth,
        propstate,
        GetNetworkParams,
        pause_until_new_epoch,
        fix_web3_instance,
        context
):
    """
    Setup 3 NewMarket Proposals in State: OPEN, DECLINED
    and ENACTED
    """

    # tradersDict = {}
    # for trader in context["stake_holders"]:
    #     pubKey = context["walletsPubKeys"][trader]
    #     tradersDict[trader] = pubKey

    # context["AssetID_Enacted"] = await NewAsset(context["stake_holders"][0], context["stake_holders"][1])
    #
    # DepositAsset(
    #     partyId=context["stake_holders"][0], pubKey=context["walletsPubKeys"][context["stake_holders"][0]], assetId=context["AssetID_Enacted"], amount=90000000
    # )
    # DepositAsset(
    #     partyId=context["stake_holders"][1], pubKey=context["walletsPubKeys"][context["stake_holders"][1]], assetId=context["AssetID_Enacted"], amount=90000000
    # )

    params = GetNetworkParams()
    nps = params["networkParameters"]
    spam_protection_proposal_min_tokens = \
        [x["value"] for x in nps if
         x["key"] == "spam.protection.proposal.min.tokens"][0]
    context["spam_protection_proposal_min_tokens"] = spam_protection_proposal_min_tokens

    LOGGER.info("**SETTING UP TEST DATA FOR MARKET TESTS**")
    global liqProvDict

    # pool = multiprocessing.Pool(2)
    # # pool = multiprocessing.Pool(processes=pool_size, initializer=start_processes)
    #
    # kwargs_iter = repeat(dict(payload={'proposer': context["stake_holders"][0],
    #                                    'voter': context["stake_holders"][1],
    #                                    'closeTimeOffset': 50000,
    #                                    'enactTimeOffset': 86000,
    #                                    'assetId': context["AssetID_Enacted"],
    #                                    'state': 'Open',
    #                                    'liqProv': liqProvDict},
    #                           key=True))
    #
    # f = starmap_with_kwargs(pool, NewAsset, (), kwargs_iter)

    # OPEN
    ProposalID_MarketID_Open = await NewMarket(
        proposer=context["stake_holders"][0],
        voter=context["stake_holders"][1],
        closeTimeOffset=50000,
        enactTimeOffset=86000,
        assetId=context["AssetID_Enacted"],
        state="Open",
        liqProv=liqProvDict,
    )
    pause_until_new_epoch()
    LOGGER.info(f"requesting {ProposalID_MarketID_Open}")
    request = trd.MarketByIDRequest(market_id=ProposalID_MarketID_Open)
    response = grpc_stub_trd_data.MarketByID(request)
    LOGGER.debug(f"Market State for Open {response.market}")
    assert conftest.marketStateDict.get("Proposed")["Val"] == response.market.state
    context["ProposalID_MarketID_Open"] = ProposalID_MarketID_Open
    LOGGER.info("Open Market %s" % ProposalID_MarketID_Open)
    # ENACTED
    ProposalID_MarketID_Enacted = await NewMarket(
        proposer=context["stake_holders"][0],
        voter=context["stake_holders"][1],
        assetId=context["AssetID_Enacted"],
        liqProv=liqProvDict,
    )
    request = trd.MarketByIDRequest(market_id=ProposalID_MarketID_Enacted)
    response = grpc_stub_trd_data.MarketByID(request)
    assert conftest.marketStateDict.get("Active")["Val"] == response.market.state
    context["ProposalID_MarketID_Enacted"] = ProposalID_MarketID_Enacted
    LOGGER.info("Enacted Market %s" % ProposalID_MarketID_Enacted)
    # DECLINED
    ProposalID_MarketID_Declined = await NewMarket(
        proposer=context["stake_holders"][0],
        voter=context["stake_holders"][1],
        voteVal="N",
        assetId=context["AssetID_Enacted"],
        state="Declined",
        liqProv=liqProvDict,
        ebustmout=30
    )
    request = trd.MarketByIDRequest(market_id=ProposalID_MarketID_Declined)
    response = grpc_stub_trd_data.MarketByID(request)
    assert conftest.marketStateDict.get("Rejected")["Val"] == response.market.state
    context["ProposalID_MarketID_Declined"] = ProposalID_MarketID_Declined
    LOGGER.info("Declined Market %s" % ProposalID_MarketID_Declined)
    # PASSED
    ProposalID_MarketID_Passed = await NewMarket(
        proposer=context["stake_holders"][0],
        voter=context["stake_holders"][1],
        enactTimeOffset=50000,
        state="Passed",
        assetId=context["AssetID_Enacted"],
        liqProv=liqProvDict,
    )
    request = trd.MarketByIDRequest(market_id=ProposalID_MarketID_Passed)
    response = grpc_stub_trd_data.MarketByID(request)
    assert conftest.marketStateDict.get("Active")["Val"] == response.market.state
    context["ProposalID_MarketID_Passed"] = ProposalID_MarketID_Passed
    LOGGER.info("Passed Market %s" % ProposalID_MarketID_Passed)
    # REJECTED
    # ProposalID_MarketID_Rejected = await NewMarket(
    #     proposer=context["stake_holders"][0],
    #     voter=context["stake_holders"][1],
    #     state='Rejected',
    #     assetId=context["AssetID_Enacted"],
    #     liqProv=liqProvDict_rejected
    # )
    # request = trd.MarketByIDRequest(market_id=ProposalID_MarketID_Rejected)
    # response = grpc_stub_trd_data.MarketByID(request)
    # assert conftest.marketStateDict.get("Rejected")["Val"] == response.market.state
    # context["ProposalID_MarketID_Rejected"] = ProposalID_MarketID_Rejected
    # LOGGER.info("Rejected Market %s" % ProposalID_MarketID_Rejected)
    web3_instances = {
        'token': fix_web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': fix_web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    context['web3_instances'] = web3_instances


@pytest.mark.asyncio
async def test_Vote_N_Decline(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        SubmitVoteForProposal,
        FindProposalVoteOnStream,
        GetNewMarketIdFromPropStream,
        context
):
    """
    New Market is proposed - Single No Vote
    sets the state to Declined
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = pytz.utc.localize(datetime.datetime.utcnow())
    t = now + datetime.timedelta(seconds=100)
    maturity = datetime.datetime.strftime(t, fmt)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)

    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=12,
        enactTimeOffSec=14,
        validTimeOffSec=0,
        ins_code="CRYPTO:VEGA CORE SYS TEST",
        ins_name="Futures System-Tests Market",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity=maturity,
        f_asset=context["AssetID_Enacted"],
        rmod_ravp=0.001,
        rmod_tau=None,
        rmodp_r=0.016,
        rmodp_sgm=1.5,
        rmodp_mu=0,
        dec=5,
        cmt_amnt=liqProvDict.get("commitment"),
        lpfee=liqProvDict.get("fee"),
        lp_sells=liqProvDict.get("shape"),
        lp_buys=liqProvDict.get("bshape"),
        ebus=ebus
    )
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=prop_id, voteYN="N", context=context
    )
    LOGGER.info("Check that proposal is state Declined")
    assert (
            await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Declined") is not None
    )


#
# @pytest.mark.skip(reason="will be redundant once oracle implemented")
# @pytest.mark.asyncio
# async def test_MarketExpiryLessThanCloseTime(
#         grpc_stub_trd_data, EBusGetAllEvents, Exception_NewMarket_Proposal
# ):
#     """
#     Fails to create a market where maturity date for
#     the market is less than closingTime duration.
#     """
#     global liqProvDict
#     ref = await conftest.stringRand(15)
#     fmt = "%Y-%m-%dT%H:%M:%SZ"
#     now = pytz.utc.localize(datetime.datetime.utcnow())
#     t = now + datetime.timedelta(seconds=100)
#     maturity = datetime.datetime.strftime(t, fmt)
#     Exception_NewMarket_Proposal(
#         trader=context["stake_holders"][0],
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
#         f_asset=context["AssetID_Enacted"],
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
#     # allEvents = EBusGetAllEvents(ebus)
#     # print(allEvents)
#
#

# @pytest.mark.skip("need check for state")
# @pytest.mark.asyncio
# async def test_ExpiredMarketState(
#         rp_logger,
#         grpc_stub_trd_data,
#         CheckMarketData,
#         NewMarket_Proposal_Chain_Submission,
#         SubmitVoteForProposal,
#         FindProposalVoteOnStream,
#         GetNewMarketIdFromPropStream,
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
#     ref = await conftest.stringRand(15)
#     evtBusTypeList = [
#         conftest.busEventTypeDict.get("Proposal")["Val"],
#         conftest.busEventTypeDict.get("Vote")["Val"],
#     ]
#     ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
#     LOGGER.info("Step1. Submit new Market proposal"),
#     await NewMarket_Proposal_Chain_Submission(
#         trader=context["stake_holders"][0],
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
#         f_asset=context["AssetID_Enacted"],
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
#     LOGGER.info("Step2. Check proposal state changed" "to Open")
#     prop_id = await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Open")
#     print(prop_id)
#     LOGGER.info("Step3. Succesfully Vote Y for the" "proposal")
#     assert await SubmitVoteForProposal(
#         trader=context["stake_holders"][0], propID=prop_id, voteYN="Y"
#     )
#     assert FindProposalVoteOnStream(ebus, trader=context["stake_holders"][0], propID=prop_id, voteYN="Y")
#     LOGGER.info("Step3. Check that proposal is" "in state Passed")
#     assert (
#             await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Passed") is not None
#     )
#     # check market state - currently not possible gRPC
#     # time.sleep(10)
#     # CheckMarketData(marketId=prop_id, state='Terminated')
#
#
@pytest.mark.asyncio
async def test_NoInstrumentName(
        grpc_stub_trd_data, EBusGetAllEvents, Exception_NewMarket_Proposal, context
):
    """
    Fails to create a proposal for a market where
    instrument name is not specified.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = datetime.datetime.now()
    t = now + datetime.timedelta(seconds=10000)
    maturity = datetime.datetime.strftime(t, fmt)
    Exception_NewMarket_Proposal(
        trader=context["stake_holders"][0],
        errDict={
            'errors': {'proposal_submission.terms.change.new_market.changes.instrument.name': ['is required']}},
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
        f_asset=context["AssetID_Enacted"],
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
@pytest.mark.asyncio
async def test_NoInstrumentCode(
        grpc_stub_trd_data, EBusGetAllEvents, Exception_NewMarket_Proposal, context
):
    """
    Fails to create a proposal for a market where
    instrument name is not specified.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = datetime.datetime.now()
    t = now + datetime.timedelta(seconds=10000)
    maturity = datetime.datetime.strftime(t, fmt)
    Exception_NewMarket_Proposal(
        trader=context["stake_holders"][0],
        errDict={
            'errors': {'proposal_submission.terms.change.new_market.changes.instrument.code': ['is required']}},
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
        f_asset=context["AssetID_Enacted"],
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
@pytest.mark.asyncio
async def test_Future_Expired_Reject(
        grpc_stub_trd_data, NewMarket_Proposal_Chain_Submission, CheckFinalProposalState, context
):
    """
    New Market Proposal Future settlement date
    for the market is in the past.
    The proposal should be in Rejected state.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)

    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2019-10-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        reqd_state="Rejected"
    )
    prop_id = CheckFinalProposalState(
        ref=ref, state="Rejected", rejectReason="MaturityPassed"
    )
    assert prop_id is not None, f"Cannot locate a Rejected proposal Id for new market ref {ref}"


#
#
# @pytest.mark.skip(reason="no balance check in prepare")
# @pytest.mark.asyncio
# async def test_ERC20AssetFailProposal(
#         grpc_stub_trd_data,
#         GetRandomERC20AssetId,
#         FindProposalVoteOnStream,
#         Exception_NewMarket_Proposal,
#         SubmitVoteForProposal,
#         GetNewMarketIdFromPropStream,
# ):
#     """
#     New Market Proposal with ERC20 asset
#     is Declined as the proposer does not
#     have sufficient balance for the Liq Prov.
#     """
#     global liqProvDict
#     # evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
#     #                   conftest.busEventTypeDict.get('Vote')['Val']]
#     # ebus = conftest.events_bus_sub(
#     #     grpc_stub_trd_data, evtBusTypeList)
#     ref = await conftest.stringRand(15)
#     # print(ref)
#     assetId = GetRandomERC20AssetId()
#     # print(assetId)
#     Exception_NewMarket_Proposal(
#         trader=context["stake_holders"][0],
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
#     # prop_id = await GetNewMarketIdFromPropStream(
#     #     stream=ebus,
#     #     ref=ref,
#     #     state='Declined')
#     # assert await SubmitVoteForProposal(None,
#     #                                       trader='pt_2',
#     #                                       propID=prop_id,
#     #                                       voteYN='Y')
#     # assert FindProposalVoteOnStream(ebus,
#     #                                 trader='pt_2',
#     #                                 propID=prop_id,
#     #                                 voteYN='Y')
#     # assert GetNewMarketIdFromPropStream(
#     #     stream=ebus,
#     #     ref=ref,
#     #     state='Enacted') is not None
#
#

@pytest.mark.asyncio
async def test_Vote_YN_Proposal_Draw(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        SubmitVoteForProposal,
        FindProposalVoteOnStream,
        GetNewMarketIdFromPropStream,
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
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    ref = await conftest.stringRand(15)

    prop_id = await NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=prop_id, voteYN="Y", context=context
    )
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][1], propID=prop_id, voteYN="N", context=context
    )
    assert (
            await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Declined") is not None
    )


#
# #
# @pytest.mark.asyncio
# async def test_Vote_YYN_Proposal_Pass(
#         grpc_stub_trd_data,
#         NewMarket_Proposal_Chain_Submission,
#         GetNewMarketIdFromPropStream,
#         SubmitVoteForProposal,
#         GetVoteCountForProposalId,
#         FindProposalVoteOnStream,
#         CheckFinalProposalState,
#         context
# ):
#     """
#     New Market Proposal nas 2 Yes Votes and 1 No vote.
#     Proposal should be Enacted by the network.
#     """
#     global liqProvDict
#     evtBusTypeList = [
#         conftest.busEventTypeDict.get("Proposal")["Val"],
#         conftest.busEventTypeDict.get("Vote")["Val"],
#     ]
#     ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
#     ref = await conftest.stringRand(15)
#     await NewMarket_Proposal_Chain_Submission(
#         trader=context["stake_holders"][0],
#         ref=ref,
#         tickSize=1,
#         closeTimeOffSec=10,
#         enactTimeOffSec=12,
#         validTimeOffSec=0,
#         ins_code="CRYPTO:GBPUSD/AUG20",
#         ins_name="Aug 2020 GBP vs USD future",
#         ins_base="GBP",
#         ins_quote="USD",
#         f_maturity="2021-12-30T22:59:59Z",
#         f_asset=context["AssetID_Enacted"],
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
#     prop_id = await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Open")
#     assert await SubmitVoteForProposal(
#         trader=context["stake_holders"][0], propID=prop_id, voteYN="Y"
#     )
#     assert FindProposalVoteOnStream(ebus, trader=context["stake_holders"][0], propID=prop_id, voteYN="Y")
#
#     assert await SubmitVoteForProposal(
#         trader=context["stake_holders"][1], propID=prop_id, voteYN="N"
#     )
#     assert FindProposalVoteOnStream(ebus, trader=context["stake_holders"][1], propID=prop_id, voteYN="N")
#
#     assert await SubmitVoteForProposal(
#         trader=context["stake_holders"][2], propID=prop_id, voteYN="Y"
#     )
#     assert FindProposalVoteOnStream(ebus, trader=context["stake_holders"][2], propID=prop_id, voteYN="Y")
#
#     assert GetVoteCountForProposalId(prop_id, "yes") == 2
#     assert GetVoteCountForProposalId(prop_id, "no") == 1
#     CheckFinalProposalState(ref=ref, state="Enacted", partyId=context["stake_holders"][0])


#
@pytest.mark.asyncio
async def test_NewMarketVOTEAssetProposal(
        grpc_stub_trd_data,
        FindProposalVoteOnStream,
        GetNewMarketIdFromPropStream,
        SubmitVoteForProposal,
        NewMarket_Proposal_Chain_Submission,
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
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    ref = await conftest.stringRand(15)

    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=prop_id, voteYN="Y", context=context
    )
    assert (
            await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Enacted") is not None
    )


#
#
def test_GetAllProposals(grpc_stub_trd_data, context):
    """
    Returns all of the Proposals on the Network.
    """
    gpe = Empty()
    resp = grpc_stub_trd_data.GetProposals(gpe)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    print(jsons["data"])
    assert len(jsons["data"]) > 0


#
#
@pytest.mark.parametrize(
    "param_req",
    [
        conftest.proposalStateDict.get("Enacted")["Val"],
        conftest.proposalStateDict.get("Open")["Val"],
        conftest.proposalStateDict.get("Declined")["Val"],
        # conftest.proposalStateDict.get("Rejected")["Val"],
        conftest.proposalStateDict.get("Passed")["Val"],
    ],
    # gov.Proposal.State.FAILED],
    indirect=True,
)
def test_GetAllOfTheProposals(grpc_stub_trd_data, param_req, propstate, context):
    """
    Checks all of the available Proposal states on the Network.
    """
    req = trd.GetProposalsRequest()
    req.select_in_state.value = param_req
    resp = grpc_stub_trd_data.GetProposals(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    # print(jsons)
    assert len(jsons["data"]) > 0, "Cant retrieve proposal Id for state %s" % propstate(param_req)


#
#
@pytest.mark.parametrize(
    "param_req",
    [
        conftest.proposalStateDict.get("Enacted")["Val"],
        conftest.proposalStateDict.get("Open")["Val"],
        conftest.proposalStateDict.get("Declined")["Val"],
        # conftest.proposalStateDict.get("Rejected")["Val"],
        conftest.proposalStateDict.get("Passed")["Val"],
    ],
    # gov.Proposal.State.FAILED],
    indirect=True,
)
def test_GetNewMarketProposals(grpc_stub_trd_data, param_req, context):
    """
    Gets all of the NewMarketProposals.
    """
    req = trd.GetNewMarketProposalsRequest()
    req.select_in_state.value = param_req
    resp = grpc_stub_trd_data.GetNewMarketProposals(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    print(param_req)
    assert len(jsons["data"]) > 0


def test_GetProposalsByParty(grpc_stub_trd_data, context):
    """
    Gets all of the Proposals for specific PartyId.
    """
    req = trd.GetProposalsByPartyRequest(party_id=context["walletsPubKeys"][context["stake_holders"][0]])
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons["data"]) > 0


def test_GetOpenProposalsByParty(grpc_stub_trd_data, context):
    """
    Gets all of the Open Proposals for specific PartyId.
    """
    req = trd.GetProposalsByPartyRequest(party_id=context["walletsPubKeys"][context["stake_holders"][0]])
    req.select_in_state.value = conftest.proposalStateDict.get("Open")["Val"]
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons["data"]) > 0


def test_GetVotesByParty(grpc_stub_trd_data, context):
    """
    Gets all of the Votes for the specific party.
    """
    req = trd.GetVotesByPartyRequest(party_id=context["walletsPubKeys"][context["stake_holders"][0]])
    resp = grpc_stub_trd_data.GetVotesByParty(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons["votes"]) > 0


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1835")
@pytest.mark.asyncio
async def test_NewMarketCustomTickSizeOrder(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        SubmitVoteForProposal,
        Limit_Order_Submit,
        CheckOrderOnStream,
        context
):
    """
    Submits New Market Proposal with tickSize = 5.
    Proposal is Enacted and can be traded on with
    the correct tickSize.
    """
    ref = await conftest.stringRand(15)
    loop = asyncio.get_event_loop()
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=5,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    prop_id = None
    vstrm = await loop.run_in_executor(
        _executor,
        conftest.party_votes_sub,
        context["walletsPubKeys"][context["stake_holders"][0]],
        grpc_stub_trd_data,
    )
    assert await SubmitVoteForProposal(
        vstrm, trader=context["stake_holders"][0], propID=prop_id, voteYN="Y", context=context
    )
    ord_ref_1 = Limit_Order_Submit(
        market=prop_id, size=21, price=22, side="Buy", trader=context["stake_holders"][0], tforce="GTC"
    )
    assert (
            CheckOrderOnStream(
                market=prop_id,
                trader=context["stake_holders"][0],
                size=21,
                price=22,
                status="Active",
                ordRef=ord_ref_1,
                tforce="GTC",
                ordtype="Limit",
            )
            is None
    )


@pytest.mark.skip("WIP - changed the totalSupply - to revisit")
@pytest.mark.asyncio
async def test_Vote_Y_SmallHolder(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        SubmitVoteForProposal,
        FindProposalVoteOnStream,
        CheckVoteForProposalId,
        context
):
    """
    New Market Proposal has 6 Yes Vote from small token
    funds holders. Market should be Enacted.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
    prop_id = await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Open")
    votersList = [
        ("pt_7", "Y"),
        ("pt_8", "Y"),
        ("pt_9", "Y"),
        ("pt_10", "Y"),
        ("pt_11", "Y"),
        ("pt_12", "Y"),
    ]
    for vote in votersList:
        assert await SubmitVoteForProposal(
            None, trader=vote[0], propID=prop_id, voteYN=vote[1], context=context
        )
        assert FindProposalVoteOnStream(
            ebus, trader=vote[0], propID=prop_id, voteYN=vote[1], context=context
        )
    assert (
            CheckFinalProposalState(ref=ref, state="Enacted", partyId=context["stake_holders"][0]) is not None
    )


@pytest.mark.asyncio
async def test_Vote_TopUpUnderMinStakeAfterClose(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        SubmitVoteForProposal,
        wallet_create_auth,
        WithdrawAsset,
        FindProposalVoteOnStream,
        DepositAsset,
        set_stake_holder,
        context

):
    """
    New Market Proposal has 2 Yes Votes from stakeholders with less than minimum stake
    VEGA accounts from those holders are topped up
    before closeTimeOffset is reached
    Market should be Enacted.
    """

    start = time.time()
    LOGGER.info("Setup stakeholder - start %s " % time.time())
    stake_holder1, test_eth_account1, no_tokens = await set_stake_holder(
        int(context["spam_protection_proposal_min_tokens"]) - 1)
    pk = context["walletsPubKeys"][stake_holder1]
    await DepositAsset(partyId=stake_holder1, pubKey=pk, assetId=context["AssetID_Enacted"], amount=1000000)
    LOGGER.info("Setup stakeholder - end %s secs" % (time.time() - start))
    LOGGER.info("Response for staking setup %s" % stake_holder1)

    start = time.time()
    LOGGER.info("Setup stakeholder - start %s " % time.time())
    stake_holder2, test_eth_account2, no_tokens = await set_stake_holder(
        int(context["spam_protection_proposal_min_tokens"]) - 1)
    pk = context["walletsPubKeys"][stake_holder2]
    await DepositAsset(partyId=stake_holder2, pubKey=pk, assetId=context["AssetID_Enacted"], amount=1000000)
    LOGGER.info("Setup stakeholder - end %s secs" % (time.time() - start))
    LOGGER.info("Response for staking setup %s" % stake_holder2)

    global liqProvDict
    ref = await conftest.stringRand(15)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context, tmout=70)
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=60,
        enactTimeOffSec=72,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    votersList = [
        (stake_holder1, "Y"),
        (stake_holder2, "Y")
    ]
    for vote in votersList:
        assert await SubmitVoteForProposal(
            None, trader=vote[0], propID=prop_id, voteYN=vote[1], context=context
        )

    start = time.time()
    LOGGER.info("Setup stakeholder - start %s " % time.time())
    no_tokens = await set_stake_holder(
        int(context["spam_protection_proposal_min_tokens"] - 1), top_up_tokens=1, top_up_eth=test_eth_account1)

    LOGGER.info("Setup stakeholder - start %s " % time.time())
    no_tokens = await set_stake_holder(
        int(context["spam_protection_proposal_min_tokens"] - 1), top_up_tokens=2, top_up_eth=test_eth_account2)

    assert (
            await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Enacted") is not None
    )


@pytest.mark.asyncio
async def test_Vote_YN_NoFunds_Proposal(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        wallet_create_auth,
        DepositAsset,
        SubmitVoteForProposal,
        FindProposalVoteOnStream,
        context
):
    """
    New Market Proposal has 1 Yes Vote and 1 No Vote.
    It also has a 1 Yes Vote of the trader with no funds.
    Market should be in state Declined, on Enactment.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    pubKey = wallet_create_auth(ref, conftest.good_pass)
    context["walletsPubKeys"][ref] = pubKey

    await DepositAsset(partyId=ref, pubKey=pubKey, assetId="VOTE", amount=0)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    votersList = [(context["stake_holders"][0], "Y"), (context["stake_holders"][1], "N")]
    for vote in votersList:
        assert await SubmitVoteForProposal(
            None, trader=vote[0], propID=prop_id, voteYN=vote[1], context=context
        )
    assert await SubmitVoteForProposal(None, trader=ref, propID=prop_id, voteYN="Y", context=context)
    assert (
            await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Declined") is not None
    )


@pytest.mark.asyncio
async def test_InvalidEnactTime(Exception_NewMarket_Proposal, NoProposalByRef, context):
    """
    Submits New Market Proposal where closingTime is
    greater than enactmentTime.
    Proposal is not created.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    Exception_NewMarket_Proposal(
        errDict={'errors': {'proposal_submission.terms.closing_timestamp': ['cannot be after enactment time']}},
        trader=context["stake_holders"][0],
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
        f_asset=context["AssetID_Enacted"],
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
    NoProposalByRef(ref)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "order_param",
    (
            [
                [("100", "Equals"), ("150", "GtThan")],
                [("price.value.ETH", "Empty"), ("price.value.BTC", "String")],
                [{'errors': {
                    'proposal_submission.terms.change.new_market.changes.instrument.product.future.oracle_spec_binding.settlement_price_property': [
                        'is mismatching'],
                    'proposal_submission.terms.change.new_market.changes.instrument.product.future.oracle_spec_for_settlement_price.filters.0.key.name': [
                        'is required']}}]
            ],
            [[("100", "LessThan"), ("150", "GtThanEqual")], [("", "Timestamp")],
             {'errors': {
                 'proposal_submission.terms.change.new_market.changes.instrument.product.future.oracle_spec_binding.settlement_price_property': [
                     'is mismatching'],
                 'proposal_submission.terms.change.new_market.changes.instrument.product.future.oracle_spec_for_settlement_price.filters.0.key.name': [
                     'is required']}}
             ]
    ),
    indirect=True,
)
async def test_InvalidOracle(request, Exception_NewMarket_Proposal, NoProposalByRef, order_param, context):
    """
    Submits New Market Proposal where oracle settings
    are not valid.
    Proposal is not created.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    Exception_NewMarket_Proposal(
        errDict=order_param[2],
        trader=context["stake_holders"][0],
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
        f_asset=context["AssetID_Enacted"],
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
    NoProposalByRef(ref)


@pytest.mark.asyncio
async def test_NoReferenceProvided(grpc_stub_trd_data, NewMarket_Proposal_Chain_Submission, context):
    """
    Submits New Market Proposal where reference
    is not provided.
    Proposal is in Open state.
    """
    global liqProvDict
    req = trd.GetProposalsByPartyRequest(party_id=context["walletsPubKeys"][context["stake_holders"][0]])
    req.select_in_state.value = conftest.proposalStateDict.get("Open")["Val"]
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    befCnt = len(jsons["data"])
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=None,
        tickSize=1,
        closeTimeOffSec=50000,
        enactTimeOffSec=86000,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="(No Ref)Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="ABC",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5,
        cmt_amnt=liqProvDict.get("commitment"),
        lpfee=liqProvDict.get("fee"),
        lp_sells=liqProvDict.get("shape"),
        lp_buys=liqProvDict.get("bshape")
    )

    wait_for_proposal = True
    wait_count = 0
    while wait_count < 30 and wait_for_proposal:
        LOGGER.info(f"Getting all proposals to check for increase")
        req = trd.GetProposalsByPartyRequest(party_id=context["walletsPubKeys"][context["stake_holders"][0]])
        req.select_in_state.value = conftest.proposalStateDict.get("Open")["Val"]
        resp = grpc_stub_trd_data.GetProposalsByParty(req)
        jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
        new_cnt = len(jsons["data"])
        if new_cnt > int(befCnt):
            wait_for_proposal = False
        else:
            wait_count += 1
            time.sleep(1)
    assert int(befCnt) + 1 == len(jsons["data"])


@pytest.mark.asyncio
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2548")
async def test_LargeReferenceProvided(Exception_NewMarket_Proposal, context):
    """
    Submits New Market Proposal where reference
    is very large text
    Proposal fails submission.
    """
    global liqProvDict
    Exception_NewMarket_Proposal(
        trader=context["stake_holders"][0],
        errMsg="failed to prepare a proposal",
        ref=await conftest.stringRand(10000),
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="ABC",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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


@pytest.mark.asyncio
async def test_InvalidFutureMaturity_Reject(Exception_NewMarket_Proposal, context):
    """
    Submits New Market Proposal where future maturity
    date is not the correct format.
    Proposal is Rejected.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    Exception_NewMarket_Proposal(
        errDict={
            'errors': {'proposal_submission.terms.change.new_market.changes.instrument.product.future.maturity': [
                'must be a RFC3339 date']}},
        trader=context["stake_holders"][0],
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
        f_asset=context["AssetID_Enacted"],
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


@pytest.mark.asyncio
async def test_NoProduct_Reject(Exception_NewMarket_Proposal, context):
    """
    Submits New Market Proposal where product maturity date
    is not specified.
    Proposal cannot be submitted.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    Exception_NewMarket_Proposal(
        errDict={
            'errors': {'proposal_submission.terms.change.new_market.changes.instrument.product': ['is required']}},
        trader=context["stake_holders"][0],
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
        f_asset=context["AssetID_Enacted"],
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


@pytest.mark.asyncio
async def test_NoTradingMode_Reject(Exception_NewMarket_Proposal, context):
    """
    Submits New Market Proposal where trading mode
    is not specified (tickSize not specified).
    Proposal is Rejected.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    Exception_NewMarket_Proposal(
        errDict={'errors': {'proposal_submission.terms.change.new_market.changes.trading_mode': ['is required',
                                                                                                 'is not a valid value']}},
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=None,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code="CRYPTO:GBPUSD/NOV20",
        ins_name="NOV 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2022-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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


@pytest.mark.asyncio
async def test_IdenticalTimestamps_Reject(Exception_NewMarket_Proposal, context):
    """
    Submits New Market Proposal Closing and Enactment
    timestamps are valid, but all the same.
    Proposal is Rejected.
    """
    global liqProvDict
    Exception_NewMarket_Proposal(
        trader=context["stake_holders"][0],
        errDict={
            'errors': {
                'proposal_submission.terms.validation_timestamp': ['cannot be after or equal to closing time']}},
        ref=await conftest.stringRand(15),
        tickSize=1,
        closeTimeOffSec=45,
        enactTimeOffSec=45,
        validTimeOffSec=45,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="BTC",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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


@pytest.mark.asyncio
async def test_InvalidAuctionDuration(Exception_NewMarket_Proposal, context):
    """
    Fails to create a market where Auction duration is
    greater than the maximum allowed
    """
    global liqProvDict
    Exception_NewMarket_Proposal(
        trader=context["stake_holders"][0],
        errDict="failed to prepare a proposal",
        ref=await conftest.stringRand(15),
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=14515201,
        validTimeOffSec=1,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="BTC",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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


@pytest.mark.asyncio
async def test_Vote_Y_Own_OpenProposal(
        SubmitVoteForProposal,
        FindProposalVoteOnStream,
        CheckVoteForProposalId,
        grpc_stub_trd_data,
        context
):
    """
    Votes Yes on an Open New Market Proposal.
    proposed by the same partyId that made Proposal.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=context["ProposalID_MarketID_Open"], voteYN="Y", context=context
    )
    assert FindProposalVoteOnStream(
        ebus, trader=context["stake_holders"][0], propID=context["ProposalID_MarketID_Open"], voteYN="Y"
    )
    time.sleep(2)
    assert CheckVoteForProposalId(context["stake_holders"][0], context["ProposalID_MarketID_Open"], "yes")


@pytest.mark.asyncio
async def test_Vote_Y_OpenProposal(
        CheckVoteForProposalId,
        SubmitVoteForProposal,
        grpc_stub_trd_data,
        FindProposalVoteOnStream,
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        CheckFinalProposalState,
        DepositAsset,
        set_stake_holder,
        context
):
    """
    Votes Yes on an Open New Market Proposal,
    proposed by another partyId
    """

    ref = await conftest.stringRand(15)

    start = time.time()
    LOGGER.info("Setup stakeholder - start %s " % time.time())
    stake_holder, test_eth_account, no_tokens = await set_stake_holder(
        int(context["spam_protection_proposal_min_tokens"]))
    pk = context["walletsPubKeys"][stake_holder]
    await DepositAsset(partyId=stake_holder, pubKey=pk, assetId=context["AssetID_Enacted"], amount=1000000)
    LOGGER.info("Setup stakeholder - end %s secs" % (time.time() - start))

    LOGGER.info("Response for staking setup %s" % stake_holder)

    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context, tmout=60)

    # OPEN
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=14,
        enactTimeOffSec=16,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2022-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    assert await SubmitVoteForProposal(
        None, trader=stake_holder, propID=prop_id, voteYN="Y", context=context
    )
    assert (
            CheckFinalProposalState(ref=ref, state="Enacted", partyId=context["stake_holders"][0]) is not None
    )


@pytest.mark.asyncio
async def test_Vote_N_OpenProposal(
        CheckVoteForProposalId,
        SubmitVoteForProposal,
        grpc_stub_trd_data,
        FindProposalVoteOnStream,
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        CheckFinalProposalState,
        DepositAsset,
        pause_until_new_epoch,
        set_stake_holder,
        context
):
    """
    Two Votes No and YEs on an Open New Market Proposal,
    A new stakeholder votes Yes to enact the market
    """

    global liqProvDict
    ref = await conftest.stringRand(15)

    start = time.time()
    LOGGER.info("Setup stakeholder - start %s " % time.time())
    stake_holder, test_eth_account, no_tokens = await set_stake_holder(
        int(context["spam_protection_proposal_min_tokens"]))
    pk = context["walletsPubKeys"][stake_holder]
    await DepositAsset(partyId=stake_holder, pubKey=pk, assetId=context["AssetID_Enacted"], amount=1000000)
    LOGGER.info("Setup stakeholder - end %s secs" % (time.time() - start))
    pause_until_new_epoch()

    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context, tmout=60)

    # OPEN
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=12,
        enactTimeOffSec=14,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2022-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=prop_id, voteYN="N", context=context
    ), "Vote N not received"

    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][1], propID=prop_id, voteYN="Y", context=context
    ), "Vote N not received"

    assert await SubmitVoteForProposal(
        None, trader=stake_holder, propID=prop_id, voteYN="Y", context=context
    ), "Vote Y not received"

    assert (
            CheckFinalProposalState(ref=ref, state="Enacted", partyId=context["stake_holders"][0]) is not None
    )

    # assert (
    #         await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Enacted") is not None
    # )


@pytest.mark.asyncio
async def test_Vote_No_Stake_OpenProposal(
        CheckVoteForProposalId,
        grpc_stub_trd_data,
        wallet_create_auth,
        EBusGetAllEvents,
        SubmitVoteForProposal,
        DepositAsset,
        context
):
    """
    PartyId with no stake votes No and Yes on an Open New Market Proposal.
    Vote is rejected.
    """
    ref = await conftest.stringRand(15)
    pubKey = wallet_create_auth(ref, conftest.good_pass)
    context["walletsPubKeys"][ref] = pubKey
    await DepositAsset(partyId=ref, pubKey=pubKey, assetId="VOTE", amount=0)
    # ebus_1 = conftest.events_bus_sub(
    #     grpc_stub_trd_data,
    #     [events.BusEventType.BUS_EVENT_TYPE_TX_ERROR],
    #     trader=ref)
    await SubmitVoteForProposal(
        None, trader=ref, propID=context["ProposalID_MarketID_Open"], voteYN="N", context=context
    )
    time.sleep(2)
    assert not CheckVoteForProposalId(ref, context["ProposalID_MarketID_Open"], "no")
    await SubmitVoteForProposal(
        None, trader=ref, propID=context["ProposalID_MarketID_Open"], voteYN="Y", context=context
    )
    time.sleep(2)
    assert not CheckVoteForProposalId(ref, context["ProposalID_MarketID_Open"], "yes")
    # allEvts = EBusGetAllEvents(ebus_1)
    # print(allEvts)
    # assert len(allEvts) > 0


@pytest.mark.asyncio
async def test_Vote_No_Stake_Add_Tokens(
        CheckVoteForProposalId,
        SubmitVoteForProposal,
        FindProposalVoteOnStream,
        wallet_create_auth,
        grpc_stub_trd_data,
        DepositAsset,
        set_stake_holder,
        pause_until_new_epoch,
        NewMarket_Proposal_Chain_Submission,
        context
):
    """
    PartyId with no stake votes No on an Open New Market Proposal.
    Vote is rejected. partyId adds tokens and Votes Y.
    Vote is accepted.
    """

    start = time.time()
    LOGGER.info("Setup stakeholder - start %s " % time.time())
    stake_holder, test_eth_account, no_tokens = await set_stake_holder(1)
    LOGGER.info("Setup stakeholder - end %s secs" % (time.time() - start))

    LOGGER.info("Response for staking setup %s" % stake_holder)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context, tmout=180)
    ref = await conftest.stringRand(15)
    LOGGER.info(f"Setting up new market with ref {ref} for this test")
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffset=10,
        enactTimeOffset=12,
        validTimeOffset=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    LOGGER.info(f"Market proposed id {prop_id}")

    await SubmitVoteForProposal(
        trader=stake_holder, propID=prop_id, voteYN="N", context=context
    )
    LOGGER.info("Topup stakeholder - start %s " % time.time())
    no_tokens = await set_stake_holder(
        no_tokens=0,
        pub_wallet=context["walletsPubKeys"][stake_holder],
        top_up_token=int(context["spam_protection_proposal_min_tokens"]),
        top_up_eth=test_eth_account)

    LOGGER.info("Topup stakeholder - end %s secs" % (time.time() - start))
    pause_until_new_epoch()
    LOGGER.info("Response for staking setup %s" % stake_holder)

    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    assert await SubmitVoteForProposal(
        trader=stake_holder, propID=prop_id, voteYN="Y", context=context
    )
    assert CheckVoteForProposalId(stake_holder, prop_id, "yes")


@pytest.mark.asyncio
async def testStakeProposeUnstake(
        NewMarket,
        wallet_create_auth,
        FindProposalVoteOnStream,
        SubmitVoteForProposal,
        DepositAsset,
        grpc_stub_trd_data,
        GetPartyAccountBal,
        WithdrawAsset,
        GetSubStreamAcc,
        CheckFinalProposalState,
        pause_until_new_epoch,
        removeStakeFromStakingBridge,
        fix_bridge_instance,
        fix_web3_instance,
        set_stake_holder,
        ERC20Withdrawal,
        fix_return_erc20_asset_id,
        context
):
    """
    Proposer makes a proposal and then withdraws
    full tokens balance before closing time ends.
    Proposal is still Enacted with Yes votes.
    """

    """
    Deposit
    """

    start = time.time()
    LOGGER.info("Setup stakeholder - start %s " % time.time())
    stake_holder, test_eth_account, no_tokens = await set_stake_holder(
        int(context["spam_protection_proposal_min_tokens"]))
    LOGGER.info("Setup stakeholder - end %s secs" % (time.time() - start))
    LOGGER.info("Response for staking setup %s" % stake_holder)

    global liqProvDict
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    pubKey = context["walletsPubKeys"][stake_holder]
    """
    Deposit asset balance for stake_holder
    """
    await DepositAsset(partyId=stake_holder, pubKey=pubKey, assetId=context["AssetID_Enacted"],
                       amount=100000000)

    """
    Submit proposal
    """
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    prop_id = await NewMarket(
        proposer=stake_holder,
        voter=context["stake_holders"][0],
        closeTimeOffset=10,
        enactTimeOffset=30,
        assetId=context["AssetID_Enacted"],
        state="Open",
        liqProv=liqProvDict,
    )

    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=prop_id, voteYN="Y", context=context
    )
    # bal = GetPartyAccountBal(trader=context["stake_holders"][2], accType="General",
    #                          asset=context["AssetID_Enacted"])

    """
    Unstake
    """

    receipt, hash = removeStakeFromStakingBridge(fix_bridge_instance,
                                                 int(context["spam_protection_proposal_min_tokens"]),
                                                 pubKey,
                                                 test_eth_account)

    pause_until_new_epoch()

    req = trd.GetProposalsByPartyRequest(party_id=pubKey)
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))

    CheckFinalProposalState(
        ref=jsons["data"][0]["proposal"]["reference"], state="Enacted", partyId=pubKey
    )

    # assert (
    #         CheckFinalProposalState(
    #             ref=jsons["data"][0]["proposal"]["reference"], state="Enacted", partyId=pubkey
    #         )
    #         is not None
    # )


@pytest.mark.asyncio
async def test_VotePassedProposal(
        CheckVoteForProposalId,
        SubmitVoteForProposal,
        context
):
    """
    Vote is submitted on Passed Proposal.
    Vote is not included in total count.
    """

    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=context["ProposalID_MarketID_Passed"], voteYN="N", context=context
    )
    time.sleep(2)
    assert not CheckVoteForProposalId(context["stake_holders"][0], context["ProposalID_MarketID_Passed"], "no")


@pytest.mark.asyncio
async def test_VoteBoth_Y_N_Open(
        CheckVoteForProposalId,
        SubmitVoteForProposal,
        FindProposalVoteOnStream,
        grpc_stub_trd_data,
        context
):
    """
    Same partyId votes both Y and N on the Open Proposal.
    Last N vote is only stored for the partyId.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=context["ProposalID_MarketID_Open"], voteYN="Y", context=context
    )
    assert CheckVoteForProposalId(context["stake_holders"][0], context["ProposalID_MarketID_Open"], "yes")

    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=context["ProposalID_MarketID_Open"], voteYN="N", context=context
    )
    assert CheckVoteForProposalId(context["stake_holders"][0], context["ProposalID_MarketID_Open"], "no")


@pytest.mark.asyncio
async def test_VoteTwice_Y_SameUser(
        grpc_stub_trd_data,
        SubmitVoteForProposal,
        FindProposalVoteOnStream,
        GetVoteCountForProposalId,
        context
):
    """
    Same partyId votes Y twice on the same Proposal.
    Single vote is only recorded.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=context["ProposalID_MarketID_Open"], voteYN="Y", context=context
    )
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=context["ProposalID_MarketID_Open"], voteYN="Y", context=context
    )
    assert (
            GetVoteCountForProposalId(
                propId=context["ProposalID_MarketID_Open"], partyId=context["stake_holders"][0], vote="yes"
            )
            == 1
    )


@pytest.mark.skip(reason='https://github.com/vegaprotocol/vega/issues/4249')
@pytest.mark.asyncio
async def test_VoteInvalidProposalID(
        grpc_stub_trd_data, SubmitVoteForProposal, context
):
    """
    Vote is submitted on non-existing Proposal Id.
    Exception is thrown by the gRPC.
    """
    invPropId = "P9999999999-9999999999"
    assert (
            await SubmitVoteForProposal(
                trader=context["stake_holders"][0], propID=invPropId, voteYN="Y", context=context
            )
            is True
    )
    req = trd.GetProposalByIDRequest(proposal_id=invPropId)
    try:
        grpc_stub_trd_data.GetProposalByID(req)
    except grpc.RpcError as e:
        pass
    assert "missing proposal id" in str(e.value)


@pytest.mark.asyncio
async def test_VoteEnactedMarket(
        CheckVoteForProposalId, SubmitVoteForProposal, context
):
    """
    Vote has been cast on the Proposal that has already been
    Enacted. Vote is disregarded.
    """
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=context["ProposalID_MarketID_Enacted"], voteYN="Y", context=context
    )
    time.sleep(2)
    assert not CheckVoteForProposalId(context["stake_holders"][0], context["ProposalID_MarketID_Enacted"], "yes")


@pytest.mark.asyncio
async def test_VoteDeclinedMarket(
        CheckVoteForProposalId, SubmitVoteForProposal, context
):
    """
    Vote has been cast on the Proposal that has already been
    Declined. Vote is disregarded.
    """

    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=context["ProposalID_MarketID_Declined"], voteYN="Y", context=context
    )
    time.sleep(2)
    assert not CheckVoteForProposalId(context["stake_holders"][0], context["ProposalID_MarketID_Declined"], "yes")


@pytest.mark.asyncio
async def test_Vote_Y_TaintedKey(
        CheckVoteForProposalId,
        SubmitVoteForProposal,
        set_stake_holder,
        context
):
    """
    Votes Yes on an Open New Market Proposal,
    with the tainted key in the wallet.
    Vote is rejected
    """

    start = time.time()
    LOGGER.info("Setup stakeholder - start %s " % time.time())
    stake_holder, test_eth_account, no_tokens = await set_stake_holder(
        int(context["spam_protection_proposal_min_tokens"]))
    LOGGER.info("Setup stakeholder - end %s secs" % (time.time() - start))

    LOGGER.info("Response for staking setup %s" % stake_holder)

    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login(context["stake_holders"][0], conftest.good_pass)
    assert r.status_code == 200
    wcli.taintkey(context["walletsPubKeys"][stake_holder], conftest.good_pass)
    assert await SubmitVoteForProposal(
        None, trader=stake_holder, propID=context["ProposalID_MarketID_Open"], voteYN="Y", context=context
    )
    time.sleep(4)
    assert not CheckVoteForProposalId(stake_holder, context["ProposalID_MarketID_Open"], "yes")


@pytest.mark.asyncio
async def test_SubmitProposalVote_Y_TaintKey(
        wallet_create_auth,
        GetNewMarketIdFromPropStream,
        DepositAsset,
        SubmitVoteForProposal,
        NewMarket_Proposal_Chain_Submission,
        FindProposalVoteOnStream,
        grpc_stub_trd_data,
        set_stake_holder,
        pause_until_new_epoch,
        context
):
    """
    Votes Yes on an Open New Market Proposal,
    User  taints the key in the wallet.
    Proposal is Enacted
    """
    global liqProvDict

    start = time.time()
    LOGGER.info("Setup stakeholder - start %s " % time.time())
    stake_holder, test_eth_account, no_tokens = await set_stake_holder(
        int(context["spam_protection_proposal_min_tokens"]))
    pk = context["walletsPubKeys"][stake_holder]
    await DepositAsset(partyId=stake_holder, pubKey=pk, assetId=context["AssetID_Enacted"], amount=1000000)
    LOGGER.info("Setup stakeholder - end %s secs" % (time.time() - start))
    pause_until_new_epoch()

    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    ref = await conftest.stringRand(15)
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=stake_holder,
        ref=ref,
        tickSize=1,
        closeTimeOffSec=15,
        enactTimeOffSec=17,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/NOV20",
        ins_name="NOV 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    assert await SubmitVoteForProposal(
        None, trader=stake_holder, propID=prop_id, voteYN="Y", context=context
    )
    wcli = Wallet.WalletClient(conftest.envs[conftest.env]["walletserver"])
    r = wcli.login(stake_holder, conftest.good_pass)
    assert r.status_code == 200
    wcli.taintkey(context["walletsPubKeys"][stake_holder], conftest.good_pass)
    assert (
            await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Enacted") is not None
    )


@pytest.mark.asyncio
async def test_NewMarketClosedProposal(
        grpc_stub_trd_data,
        GetNewMarketIdFromPropStream,
        NewMarket_Proposal_Chain_Submission,
        context
):
    """
    New Market Proposal has Closed without any Votes.
    The Proposal is Declined.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/NOV20",
        ins_name="NOV 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2022-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    assert (
            await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Declined") is not None
    )


@pytest.mark.asyncio
async def test_RejectProposalMarketExpired(
        grpc_stub_trd_data,
        GetProposalByRef,
        GetNewMarketIdFromPropStream,
        NewMarket_Proposal_Chain_Submission,
        context
):
    """
    New Market Proposal is Rejected as
    the Market Expiry date is in the past.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/NOV20",
        ins_name="NOV 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2019-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus,
        reqd_state="Rejected",
    )


@pytest.mark.asyncio
async def test_SubmitEnactedGTCOrder(CheckOrderOnStream, Limit_Order_Submit, DepositAsset, context):
    """
    A Limit order has been submitted on a newly Enacted market.
    """
    ord_ref_1 = Limit_Order_Submit(
        market=context["MarketID_Enacted"],
        size=21,
        price=22,
        side="Buy",
        trader=context["stake_holders"][0],
        tforce="GTC",
    )
    assert (
            CheckOrderOnStream(
                market=context["MarketID_Enacted"],
                trader=context["stake_holders"][0],
                size=21,
                price=22,
                status="Active",
                ordRef=ord_ref_1,
                tforce="GTC",
                ordtype="Limit",
            )
            is not None
    )


#
# @pytest.mark.skip
# # Skip because we no longer return an order event when order submission fails
# async def test_SubmitUnEnactedMarketGTCOrder(
#         CheckOrderOnStream, Limit_Order_Submit, EBusGetAllEvents, grpc_stub_trd_data, context
# ):
#     """
#     A Limit order has been submitted on a Declined, Open,
#     proposal market.
#     Order is Rejected with Invalid Market Id.
#     """
#     ord_ref_1 = Limit_Order_Submit(
#         market=pytest.MarketID_Declined,
#         size=21,
#         price=22,
#         side="Buy",
#         trader=context["stake_holders"][0],
#         tforce="GTC",
#     )
#
#     assert (
#             CheckOrderOnStream(
#                 market=pytest.MarketID_Declined,
#                 trader=context["stake_holders"][0],
#                 size=21,
#                 price=22,
#                 status="Rejected",
#                 ordRef=ord_ref_1,
#                 reason="InvalidMarketId",
#                 tforce="GTC",
#                 ordtype="Limit",
#             )
#             is not None
#     )
#     ord_ref_1 = Limit_Order_Submit(
#         market=pytest.MarketID_Open,
#         size=21,
#         price=22,
#         side="Buy",
#         trader=context["stake_holders"][0],
#         tforce="GTC",
#     )
#
#     assert (
#             CheckOrderOnStream(
#                 market=pytest.MarketID_Open,
#                 trader=context["stake_holders"][0],
#                 size=21,
#                 price=22,
#                 status="Rejected",
#                 ordRef=ord_ref_1,
#                 reason="MarketClosed",
#                 tforce="GTC",
#                 ordtype="Limit",
#             )
#             is not None
#     )
#
#
# @pytest.mark.asyncio
# async def test_HundredYesVoteProposal(
#         grpc_stub_trd_data,
#         GetNewMarketIdFromPropStream,
#         NewMarket_Proposal_Chain_Submission,
#         SubmitVoteForProposal,
#         FindProposalVoteOnStream,
#         wallet_create_auth,
#         GetVoteCountForProposalId,
#         DepositAsset,
#         context
# ):
#     """
#     New Market Proposal has been submitted and
#     Proposal is in state Open. 50 of
#     Yes Votes have been casted.
#     """
#     global liqProvDict
#     for i in range(100):
#         voters.add(await conftest.stringRand(10))
#     tradersDict = {}
#     for voter in voters:
#         pubKey = wallet_create_auth(voter, conftest.good_pass)
#         tradersDict[voter] = pubKey
#     await DepositAsset(tDict=tradersDict, assetId="VOTE", amount=1000)
#     ref = await conftest.stringRand(15)
#     evtBusTypeList = [
#         conftest.busEventTypeDict.get("Proposal")["Val"],
#         conftest.busEventTypeDict.get("Vote")["Val"],
#     ]
#     ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, tmout=190)
#     await NewMarket_Proposal_Chain_Submission(
#         # errMsg='abc',
#         trader=context["stake_holders"][0],
#         ref=ref,
#         tickSize=1,
#         closeTimeOffSec=180,
#         enactTimeOffSec=86000,
#         validTimeOffSec=1,
#         ins_code="CRYPTO:GBPUSD/AUG20",
#         ins_name="Aug 2020 GBP vs USD future",
#         ins_base="GBP",
#         ins_quote="USD",
#         f_maturity="2021-12-30T22:59:59Z",
#         f_asset=context["AssetID_Enacted"],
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
#     propId = await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Open")
#     for voter in voters:
#         assert await SubmitVoteForProposal(
#             None, trader=voter, propID=propId, voteYN="Y"
#         )
#         assert FindProposalVoteOnStream(ebus, trader=voter, propID=propId, voteYN="Y")
#     assert GetVoteCountForProposalId(propId=propId, vote="yes") == 100
#     assert GetVoteCountForProposalId(propId=propId, vote="no") == 0
#

@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3829")
@pytest.mark.asyncio
async def test_Vote_WithdrawAllDuringVote(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        SubmitVoteForProposal,
        wallet_create_auth,
        FindProposalVoteOnStream,
        GetNewMarketIdFromPropStream,
        WithdrawAsset,
        DepositAsset,
        CheckFinalProposalState,
        context
):
    """
    New Market Proposal has 3 Yes Votes from token
    holders. VOTE balance from those holders have gone to 0 during
    before voting closes.
    Market should be Declined.
    """
    global liqProvDict
    l_traders = ["lt_1", "lt_2", "lt_3"]
    for trader in l_traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        context["walletsPubKeys"][trader] = pubKey
        await DepositAsset(partyId=trader, pubKey=pubKey, assetId="VOTE", amount=100)
    ref = await conftest.stringRand(15)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader="pt_16",
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    votersList = [
        ("lt_1", "Y"),
        ("lt_2", "Y"),
        ("lt_3", "Y"),
    ]
    for vote in votersList:
        assert await SubmitVoteForProposal(
            None, trader=vote[0], propID=prop_id, voteYN=vote[1], context=context
        )
    for trader in l_traders:
        await WithdrawAsset(trader=trader, assetId="VOTE", amount=100)
    assert (
            CheckFinalProposalState(ref=ref, state="Declined", partyId="pt_16") is not None
    )


@pytest.mark.asyncio
async def test_DeclineNoMajorityStake(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        EBusGetAllEvents,
        SubmitVoteForProposal,
        DepositAsset,
        wallet_create_auth,
        FindProposalVoteOnStream,
        context
):
    """
    New Market Proposal has Y Votes from single Token holders.
    This does not meet the criteria for the Majority Participation
    requirement from the total Token issuance.
    Market should be Declined.
    """
    global liqProvDict
    ref = await conftest.stringRand(15)
    pubKey = wallet_create_auth(ref, conftest.good_pass)
    context["walletsPubKeys"][ref] = pubKey
    await DepositAsset(partyId=ref, pubKey=pubKey, assetId="VOTE", amount=1)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    votersList = [(ref, "Y")]
    for vote in votersList:
        assert await SubmitVoteForProposal(
            None, trader=vote[0], propID=prop_id, voteYN=vote[1], context=context
        )
    assert (
            await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Declined") is not None
    )


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3829")
@pytest.mark.asyncio
async def test_WithdrawYesVoteFundsDuringVote(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        SubmitVoteForProposal,
        wallet_create_auth,
        FindProposalVoteOnStream,
        WithdrawAsset,
        DepositAsset,
        CheckFinalProposalState,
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
    l_traders = [
        "lt_10",
        "lt_20",
        "lt_30",
        "lt_40",
        "lt_4",
        "lt_5",
        "lt_6",
        "lt_7",
        "lt_8",
        "lt_9",
    ]
    for trader in l_traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        context["walletsPubKeys"][trader] = pubKey
        await DepositAsset(partyId=trader, pubKey=pubKey, assetId="VOTE", amount=100)
    ref = await conftest.stringRand(15)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader="pt_16",
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    votersList = [
        ("lt_10", "Y"),
        ("lt_20", "Y"),
        ("lt_30", "Y"),
        ("lt_4", "Y"),
        ("lt_5", "Y"),
        ("lt_6", "Y"),
        ("lt_7", "N"),
        ("lt_8", "N"),
        ("lt_9", "N"),
    ]
    for vote in votersList:
        assert await SubmitVoteForProposal(
            None, trader=vote[0], propID=prop_id, voteYN=vote[1], context=context
        )

    await WithdrawAsset(trader="lt_40", assetId="VOTE", amount=100)
    assert (
            CheckFinalProposalState(ref=ref, state="Enacted", partyId="pt_16") is not None
    )


# Skip because we no longer return an order event when order submission fails
@pytest.mark.skip
@pytest.mark.parametrize(
    "order_param",
    ([20, "Sell", 0, "GTC", "bestOfferPrice", 3000, "bestStaticOfferPrice"],),
    indirect=True,
)
@pytest.mark.asyncio
async def test_ExpiredMarketSubmitOrders(
        grpc_stub_trd_data,
        Cancel_Order,
        NewMarket_Proposal_Chain_Submission,
        SubmitVoteForProposal,
        FindProposalVoteOnStream,
        order_param,
        GetNewMarketIdFromPropStream,
        Get_Order_ById,
        DepositAsset,
        Limit_Order_Submit,
        Pegged_Order_Submit,
        CheckOrderOnStream,
        context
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
    await DepositAsset(
        partyId=context["stake_holders"][0],
        pubKey=context["walletsPubKeys"][context["stake_holders"][0]],
        assetId=context["AssetID_Enacted"],
        amount=1000000,
    )
    ref = await conftest.stringRand(15)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = pytz.utc.localize(datetime.datetime.utcnow())
    t = now + datetime.timedelta(seconds=60)
    maturity = datetime.datetime.strftime(t, fmt)
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    LOGGER.info("Step1. Submit new Market proposal")

    prop_id = await NewMarket_Proposal_Chain_Submission(
        trader=context["stake_holders"][0],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity=maturity,
        f_asset=context["AssetID_Enacted"],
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
        ebus=ebus
    )
    LOGGER.info("Step3. Succesfully Vote Y for the" "proposal")
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=prop_id, voteYN="Y", context=context
    )
    LOGGER.info("Step3. Check that proposal is" " in state Enacted")
    assert (
            await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Enacted") is not None
    )
    oref = Pegged_Order_Submit(
        market=prop_id,
        size=order_param[0],
        side=order_param[1],
        trader=context["stake_holders"][2],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
    )
    opeg = CheckOrderOnStream(
        market=prop_id,
        trader=order_param[2],
        size=order_param[0],
        side=order_param[1],
        status="Parked",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
    )
    ordref = Limit_Order_Submit(
        market=prop_id, size=10, price=9000, side="Sell", trader=context["stake_holders"][0], tforce="GTC"
    )
    assert (
            CheckOrderOnStream(
                market=prop_id,
                trader=context["stake_holders"][0],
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
    ord_ref_1 = Limit_Order_Submit(
        market=prop_id, size=10, price=9000, side="Buy", trader=context["stake_holders"][0], tforce="GTC"
    )
    assert (
            CheckOrderOnStream(
                market=prop_id,
                trader=context["stake_holders"][0],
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
    oref = Pegged_Order_Submit(
        market=prop_id,
        size=order_param[0],
        side=order_param[1],
        trader=context["stake_holders"][2],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
    )
    ordId = CheckOrderOnStream(
        market=prop_id,
        trader=context["stake_holders"][2],
        size=order_param[0],
        side=order_param[1],
        status="Rejected",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        reason="InvalidMarketId",
    )
    Cancel_Order(market=prop_id, trader=context["stake_holders"][2], orderId=opeg)
    time.sleep(3)
    response = Get_Order_ById(opeg)
    assert response.get("status") == conftest.statusDict["Parked"]["Name"]
    Cancel_Order(market=prop_id, trader=context["stake_holders"][2], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Rejected"]["Name"]
    assert await SubmitVoteForProposal(
        trader=context["stake_holders"][0], propID=prop_id, voteYN="Y"
    )


@pytest.mark.skip(reason="waiting for the implementation in Core")
@pytest.mark.asyncio
async def test_CloseOutMarketExpire(
        Limit_Order_Submit,
        CheckTradesForParty,
        CheckPositionsForParty,
        grpc_stub_trd_data,
        CheckTraderAcctBal,
        EBusGetAllEvents,
        AssertLastTrade,
        wallet_create_auth,
        GetTxfrBalListFromEBus,
        NewMarket,
        CheckMarketData,
        CheckMarketAcctBal,
        CheckNetworkOrder,
        DepositAsset,
        context
):
    """
    Trader has been closed out and shortly after
    the market expires.
    There are funds in the Insurance pool account.
    """
    global liqProvDict
    ruser_4 = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_4, conftest.good_pass)
    context["walletsPubKeys"][ruser_4] = pubKey
    await DepositAsset(
        partyId=ruser_4, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=500000
    )
    ruser_5 = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_5, conftest.good_pass)
    context["walletsPubKeys"][ruser_5] = pubKey
    await DepositAsset(
        partyId=ruser_5, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100
    )
    ruser_6 = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_6, conftest.good_pass)
    context["walletsPubKeys"][ruser_6] = pubKey
    await DepositAsset(
        partyId=ruser_6, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
    )
    ruser_10 = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_10, conftest.good_pass)
    context["walletsPubKeys"][ruser_10] = pubKey
    await DepositAsset(
        partyId=ruser_10, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
    )
    ruser_11 = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_11, conftest.good_pass)
    context["walletsPubKeys"][ruser_11] = pubKey
    await DepositAsset(
        partyId=ruser_11, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
    )
    evtBusTypeList = [
        events.BusEventType.BUS_EVENT_TYPE_TRANSFER_RESPONSES,
        events.BusEventType.BUS_EVENT_TYPE_SETTLE_POSITION,
        conftest.busEventTypeDict.get("Trade")["Val"],
        events.BusEventType.BUS_EVENT_TYPE_SETTLE_DISTRESSED,
    ]
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = datetime.datetime.now()
    t = now + datetime.timedelta(seconds=60)
    fmaturity = datetime.datetime.strftime(t, fmt)
    marketId = await NewMarket(
        proposer=traders[1],
        voter=traders[2],
        assetId=context["AssetID_Enacted"],
        maturity=fmaturity,
        liqProv=liqProvDict,
    )

    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
    Limit_Order_Submit(
        market=marketId,
        size=5,
        price=20,
        side="Buy",
        trader=ruser_10,
        tforce="GTT",
        expireInSecs=120,
    )
    Limit_Order_Submit(
        market=marketId,
        size=5,
        price=20,
        side="Sell",
        trader=ruser_11,
        tforce="GTT",
        expireInSecs=120,
    )
    for i in range(0, 2):
        Limit_Order_Submit(
            market=marketId,
            size=2,
            price=50,
            side="Sell",
            trader=ruser_10,
            tforce="GTC",
        )
    for i in range(0, 2):
        Limit_Order_Submit(
            market=marketId, size=2, price=20, side="Sell", trader=ruser_5, tforce="GTC"
        )
        Limit_Order_Submit(
            market=marketId, size=2, price=20, side="Buy", trader=ruser_4, tforce="GTC"
        )

    time.sleep(5)
    assert (
            CheckTradesForParty(
                partyId=ruser_10, direction="buyer", nettradeType="CloseOutGood"
            )
            == 2
    )
    assert (
            CheckTradesForParty(
                partyId=ruser_5, direction="seller", nettradeType="CloseOutBad"
            )
            == 1
    )
    CheckNetworkOrder(partyId=ruser_5, side="Buy")
    CheckPositionsForParty(
        ruser_5, openVolume=0, unrealisedPNL=0, realisedPNL=-102, averageEntryPrice=0
    )
    CheckTraderAcctBal(ruser_5, context["AssetID_Enacted"], "General", 0)
    CheckMarketAcctBal(
        marketId=marketId,
        acctype="Insurance",
        asset=context["AssetID_Enacted"],
        balance="38",
    )
    # AssertMarkPrice( context["MrktID_Enacted"], '20')
    AssertLastTrade(
        marketId=marketId, price="50", buyer=ruser_5, seller="network", size="4"
    )
    allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    txfrList = GetTxfrBalListFromEBus(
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

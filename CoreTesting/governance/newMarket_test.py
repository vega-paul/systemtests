import grpc
import json
import pytest
import asyncio
import time
import requests
import pytz
import datetime

from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from CoreTesting.modules.walletMod import walletsMod as Wallet
from concurrent.futures import ThreadPoolExecutor

from CoreTesting import conftest, exceptionHandler
from proto.api import trading as trd
from proto import (
    events_pb2 as events
)


def pytest_configure():
    pytest.MarketID_Enacted = None,
    pytest.MarketID_Declined = None,
    pytest.MarketID_Open = None,
    pytest.ProposalID_Enacted = None,
    pytest.ProposalID_Declined = None,
    pytest.ProposalID_Open = None,
    pytest.MarketID_Rejected = None,
    pytest.ProposalID_Rejected = None,
    pytest.AssetID_Enacted = None


voters = set()
global testpropMarkets
testpropMarkets = {}
tradersTokenBal = {}
_executor = ThreadPoolExecutor(200)
global liqProvDict
liqProvDict = {}
liqProvDict['commitment'] = 26000
liqProvDict['fee'] = '0.01'
liqProvDict['bshape'] = [[2, 'bestBidPrice', -5]]
liqProvDict['shape'] = [[13, 'bestOfferPrice', 5]]
traders = ['pt_1', 'pt_2', 'pt_3', 'pt_4', 'pt_5', 'pt_6']
users = []
for n in range(5):
    users.append(conftest.stringRand(10))


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(grpc_stub_trd,
                                      wallet_create_auth,
                                      GetAccBalance,
                                      GenNewWalletKey,
                                      DepositAsset, NewAsset):
    tradersDict = {}
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(pubKey)
        if exist_key.json()["key"].get('tainted'):
            pubKey = GenNewWalletKey(trader)
        tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId='VOTE',
                 amount=1000)
    print(trader, " - ", conftest.walletsPubKeys[trader])
    pubKey = wallet_create_auth('nfg_1', conftest.good_pass)
    conftest.walletsPubKeys['nfg_1'] = pubKey
    DepositAsset(partyId='nfg_1',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=0)
    print('nfg_1', " - ", pubKey)
    tradersTokenBal[pubKey] = GetAccBalance(
        market="!", trader='nfg_1', asset="VOTE"
    )
    print(tradersTokenBal)


smalltraders = ['pt_7', 'pt_8', 'pt_9', 'pt_10', 'pt_11', 'pt_12']


@pytest.fixture(scope='module', autouse=True)
def setup_SmallerTokenAccounts(grpc_stub_trd,
                               wallet_create_auth,
                               GetAccBalance,
                               GenNewWalletKey,
                               DepositAsset):
    tradersDict = {}
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in smalltraders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(pubKey)
        if exist_key.json()["key"].get('tainted'):
            pubKey = GenNewWalletKey(trader)
        tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId='VOTE',
                 amount=1)
    pubKey = wallet_create_auth('stok_1', conftest.good_pass)
    conftest.walletsPubKeys['stok_1'] = pubKey
    DepositAsset(partyId='stok_1',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1)


mediumtraders = ['pt_13', 'pt_14', 'pt_15', 'pt_16', 'pt_17', 'pt_18']


@pytest.fixture(scope='module', autouse=True)
def setup_MediumTokenAccounts(grpc_stub_trd,
                              wallet_create_auth,
                              DepositAsset,
                              GenNewWalletKey
                              ):
    tradersDict = {}
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in mediumtraders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(pubKey)
        if exist_key.json()["key"].get('tainted'):
            pubKey = GenNewWalletKey(trader)
        tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId='VOTE',
                 amount=100)


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def create_Test_Proposals(grpc_stub_trd_data,
                                NewAsset, NewMarket,
                                NewMarket_Proposal_Chain_Submission,
                                Vote_Proposal_Chain_Submission,
                                CheckFinalProposalState,
                                Vote_Registered_Proposal, DepositAsset,
                                wallet_create_auth):
    """
    Setup 3 NewMarket Proposals in State: OPEN, DECLINED
    and ENACTED
    """
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    tradersDict = {}
    for trader in [traders[0], 'pt_1', 'pt_16', 'stok_1']:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    global liqProvDict
    # OPEN
    pytest.MarketID_Open = await NewMarket(
        proposer=traders[0], voter=traders[1], closeTimeOffset=50000,
        enactTimeOffset=86000,
        assetId=pytest.AssetID_Enacted, state='Open',
        liqProv=liqProvDict)
    pytest.ProposalID_Open = pytest.MarketID_Open
    # ENACTED
    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[0], voter=traders[1],
        assetId=pytest.AssetID_Enacted,
        liqProv=liqProvDict)
    pytest.ProposalID_Enacted = pytest.MarketID_Enacted

    # DECLINED
    pytest.MarketID_Declined = await NewMarket(
        proposer=traders[0], voter=traders[1], voteVal='N',
        assetId=pytest.AssetID_Enacted, state='Declined',
        liqProv=liqProvDict)
    pytest.ProposalID_Declined = pytest.MarketID_Declined
    # PASSED
    pytest.MarketID_Passed = await NewMarket(
        proposer=traders[0], voter=traders[1],
        enactTimeOffset=50000, state='Passed',
        assetId=pytest.AssetID_Enacted,
        liqProv=liqProvDict)
    pytest.ProposalID_Passed = pytest.MarketID_Passed
    # REJECTED
    # pytest.MarketID_Rejected = await NewMarket(
    #      proposer=traders[0], voter=traders[0],
    #      state='Rejected',
    #      assetId=pytest.AssetID_Enacted)
    # pytest.ProposalID_Rejected = pytest.MarketID_Rejected
    # print(pytest.MarketID_Rejected)
    global testpropMarkets
    testpropMarkets = {
        'Declined': pytest.MarketID_Declined,
        'Open': pytest.MarketID_Open}
    # 'Rejected': pytest.MarketID_Rejected}


@pytest.mark.asyncio
async def test_Vote_N_Decline(rp_logger,
                              grpc_stub_trd_data,
                              NewMarket_Proposal_Chain_Submission,
                              Vote_Proposal_Chain_Submission,
                              Vote_Registered_Proposal,
                              GetNewMarketIdFromPropStream
                              ):
    """
    New Market is proposed - Single No Vote
    sets the state to Declined
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    rp_logger.info("Step1. Submit new Market proposal")
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=8,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    # time.sleep(3)
    rp_logger.info("Step2. Check proposal state changed"
                   "to Open")
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    rp_logger.info("Step3. Succesfully Vote N for the"
                   "proposal")
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='N')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='N')
    rp_logger.info("Step3. Check that proposal is"
                   "in state Declined")
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Declined') is not None


@pytest.mark.skip(reason="will be redundant once oracle implemented")
@pytest.mark.asyncio
async def test_MarketExpiryLessThanCloseTime(
        grpc_stub_trd_data, EBusGetAllEvents,
        Exception_NewMarket_Proposal):
    """
    Fails to create a market where maturity date for
    the market is less than closingTime duration.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = pytz.utc.localize(datetime.datetime.utcnow())
    t = now + datetime.timedelta(seconds=100)
    maturity = datetime.datetime.strftime(t, fmt)
    Exception_NewMarket_Proposal(
        trader='pt_1',
        errMsg='failed to prepare a proposal',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=900,
        enactTimeOffSec=86000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='BTC',
        f_maturity=maturity,
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    # allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)


@pytest.mark.skip("need check for state")
@pytest.mark.asyncio
async def test_ExpiredMarketState(
        rp_logger,
        grpc_stub_trd_data, CheckMarketData,
        NewMarket_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        Vote_Registered_Proposal,
        GetNewMarketIdFromPropStream):
    """
    Checks the market state of the market
    that has expired.
    """
    global liqProvDict
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = pytz.utc.localize(datetime.datetime.utcnow())
    t = now + datetime.timedelta(seconds=20)
    maturity = datetime.datetime.strftime(t, fmt)
    ref = conftest.stringRand(15)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    rp_logger.info("Step1. Submit new Market proposal")
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=8,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity=maturity,
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    # time.sleep(3)
    rp_logger.info("Step2. Check proposal state changed"
                   "to Open")
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    print(prop_id)
    rp_logger.info("Step3. Succesfully Vote Y for the"
                   "proposal")
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='Y')
    rp_logger.info("Step3. Check that proposal is"
                   "in state Passed")
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Passed') is not None
    # check market state - currently not possible gRPC
    # time.sleep(10)
    # CheckMarketData(marketId=prop_id, state='Terminated')


@pytest.mark.asyncio
async def test_NoInstrumentName(
        grpc_stub_trd_data, EBusGetAllEvents,
        Exception_NewMarket_Proposal):
    """
    Fails to create a proposal for a market where
    instrument name is not specified.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = datetime.datetime.now()
    t = now + datetime.timedelta(seconds=10000)
    maturity = datetime.datetime.strftime(t, fmt)
    Exception_NewMarket_Proposal(
        trader='pt_1',
        errMsg='must not be an empty string',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name=None,
        ins_base='GBP',
        ins_quote='BTC',
        f_maturity=maturity,
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=1,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )


@pytest.mark.asyncio
async def test_NoInstrumentCode(
        grpc_stub_trd_data, EBusGetAllEvents,
        Exception_NewMarket_Proposal):
    """
    Fails to create a proposal for a market where
    instrument name is not specified.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = datetime.datetime.now()
    t = now + datetime.timedelta(seconds=10000)
    maturity = datetime.datetime.strftime(t, fmt)
    Exception_NewMarket_Proposal(
        trader='pt_1',
        errMsg='must not be an empty string',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=1,
        ins_code=None,
        ins_name='None',
        ins_base='GBP',
        ins_quote='BTC',
        f_maturity=maturity,
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=1,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )


@pytest.mark.asyncio
async def test_Future_Expired_Reject(grpc_stub_trd_data,
                                     NewMarket_Proposal_Chain_Submission,
                                     CheckFinalProposalState
                                     ):
    """
    New Market Proposal Future settlement date
    for the market is in the past.
    The proposal should be in Rejected state.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=10,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2019-10-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    assert CheckFinalProposalState(
        ref=ref,
        state='Rejected',
        rejectReason='MaturityPassed') is not None


@pytest.mark.skip(reason="no balance check in prepare")
@pytest.mark.asyncio
async def test_ERC20AssetFailProposal(
        grpc_stub_trd_data, GetRandomERC20AssetId,
        Vote_Registered_Proposal, Exception_NewMarket_Proposal,
        Vote_Proposal_Chain_Submission, GetNewMarketIdFromPropStream
):
    """
    New Market Proposal with ERC20 asset
    is Declined as the proposer does not
    have sufficient balance for the Liq Prov.
    """
    global liqProvDict
    # evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
    #                   conftest.busEventTypeDict.get('Vote')['Val']]
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList)
    ref = conftest.stringRand(15)
    print(ref)
    assetId = GetRandomERC20AssetId()
    print(assetId)
    Exception_NewMarket_Proposal(
        trader='pt_1',
        errMsg='failed to prepare a proposal',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-10-30T22:59:59Z',
        f_asset=assetId,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=10,
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    # prop_id = GetNewMarketIdFromPropStream(
    #     stream=ebus,
    #     ref=ref,
    #     state='Declined')
    # assert Vote_Proposal_Chain_Submission(None,
    #                                       trader='pt_2',
    #                                       propID=prop_id,
    #                                       voteYN='Y')
    # assert Vote_Registered_Proposal(ebus,
    #                                 trader='pt_2',
    #                                 propID=prop_id,
    #                                 voteYN='Y')
    # assert GetNewMarketIdFromPropStream(
    #     stream=ebus,
    #     ref=ref,
    #     state='Enacted') is not None


@pytest.mark.asyncio
async def test_Vote_YN_Proposal_Draw(grpc_stub_trd_data,
                                     NewMarket_Proposal_Chain_Submission,
                                     Vote_Proposal_Chain_Submission,
                                     Vote_Registered_Proposal,
                                     GetNewMarketIdFromPropStream,
                                     ):
    """
    New Market Proposal has 1 Yes Vote and 1 No Vote.
    Market should be in state Declined, on Enactment.
    """
    global liqProvDict
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    ref = conftest.stringRand(15)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=10,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='Y')
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_3',
                                          propID=prop_id,
                                          voteYN='N')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_3',
                                    propID=prop_id,
                                    voteYN='N')
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Declined') is not None


@pytest.mark.asyncio
async def test_Vote_YYN_Proposal_Pass(grpc_stub_trd_data,
                                      NewMarket_Proposal_Chain_Submission,
                                      GetNewMarketIdFromPropStream,
                                      Vote_Proposal_Chain_Submission,
                                      GetVoteCountForProposalId,
                                      Vote_Registered_Proposal,
                                      CheckFinalProposalState
                                      ):
    """
    New Market Proposal nas 2 Yes Votes and 1 No vote.
    Proposal should be Enacted by the network.
    """
    global liqProvDict
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    ref = conftest.stringRand(15)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=10,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='Y')
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_3',
                                          propID=prop_id,
                                          voteYN='N')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_3',
                                    propID=prop_id,
                                    voteYN='N')
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_1',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_1',
                                    propID=prop_id,
                                    voteYN='Y')
    assert GetVoteCountForProposalId(prop_id,
                                     'yes') == 2
    assert GetVoteCountForProposalId(prop_id,
                                     'no') == 1
    CheckFinalProposalState(ref=ref,
                            state='Enacted',
                            partyId='pt_1')


@pytest.mark.asyncio
async def test_NewMarketVOTEAssetProposal(
        grpc_stub_trd_data,
        Vote_Registered_Proposal, GetNewMarketIdFromPropStream,
        Vote_Proposal_Chain_Submission,
        NewMarket_Proposal_Chain_Submission):
    """
    New Market Proposal where Asset = VOTE
    has been submitted and
    Proposal is in state Open.
    It is voted with Yes votes and Enacted.
    """
    global liqProvDict
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=6,
        enactTimeOffSec=7,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset='VOTE',
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=1,
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    print(prop_id)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='Y')
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Enacted') is not None


def test_GetAllProposals(grpc_stub_trd_data):
    """
    Returns all of the Proposals on the Network.
    """
    gpe = Empty()
    resp = grpc_stub_trd_data.GetProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


@pytest.mark.parametrize("param_req",
                         [conftest.proposalStateDict.get('Enacted')['Val'],
                          conftest.proposalStateDict.get('Open')['Val'],
                          conftest.proposalStateDict.get('Declined')['Val'],
                          conftest.proposalStateDict.get('Rejected')['Val'],
                          conftest.proposalStateDict.get('Passed')['Val']],
                         # gov.Proposal.State.FAILED],
                         indirect=True)
def test_GetAllOfTheProposals(grpc_stub_trd_data, param_req):
    """
    Checks all of the available Proposal states on the Network.
    """
    req = trd.GetProposalsRequest(
    )
    req.select_in_state.value = param_req
    resp = grpc_stub_trd_data.GetProposals(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    # print(jsons)
    assert len(jsons['data']) > 0


@pytest.mark.parametrize("param_req",
                         [conftest.proposalStateDict.get('Enacted')['Val'],
                          conftest.proposalStateDict.get('Open')['Val'],
                          conftest.proposalStateDict.get('Declined')['Val'],
                          conftest.proposalStateDict.get('Rejected')['Val'],
                          conftest.proposalStateDict.get('Passed')['Val']],
                         # gov.Proposal.State.FAILED],
                         indirect=True)
def test_GetNewMarketProposals(grpc_stub_trd_data, param_req):
    """
    Gets all of the NewMarketProposals.
    """
    req = trd.GetNewMarketProposalsRequest(
    )
    req.select_in_state.value = param_req
    resp = grpc_stub_trd_data.GetNewMarketProposals(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons['data']) > 0


def test_GetProposalsByParty(grpc_stub_trd_data):
    """
        Gets all of the Proposals for specific PartyId.
        """
    req = trd.GetProposalsByPartyRequest(
        party_id=conftest.walletsPubKeys['pt_1']
    )
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons['data']) > 0


def test_GetOpenProposalsByParty(grpc_stub_trd_data):
    """
            Gets all of the Open Proposals for specific PartyId.
            """
    req = trd.GetProposalsByPartyRequest(
        party_id=conftest.walletsPubKeys['pt_1']
    )
    req.select_in_state.value = conftest.proposalStateDict.get('Open')['Val']
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons['data']) > 0


def test_GetVotesByParty(grpc_stub_trd_data):
    """
                Gets all of the Votes for the specific party.
                """
    req = trd.GetVotesByPartyRequest(
        party_id=conftest.walletsPubKeys['pt_3']
    )
    resp = grpc_stub_trd_data.GetVotesByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons['votes']) > 0


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1835")
@pytest.mark.asyncio
async def test_NewMarketCustomTickSizeOrder(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        Limit_Order_Submit,
        CheckOrderOnStream):
    """
    Submits New Market Proposal with tickSize = 5.
    Proposal is Enacted and can be traded on with
    the correct tickSize.
    """
    ref = conftest.stringRand(15)
    loop = asyncio.get_event_loop()
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=5,
        closeTimeOffSec=5,
        enactTimeOffSec=5,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = None
    vstrm = await loop.run_in_executor(
        _executor,
        conftest.party_votes_sub,
        conftest.walletsPubKeys['pt_2'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    ord_ref_1 = Limit_Order_Submit(market=prop_id,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='pt_1',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=prop_id,
                              trader='pt_1',
                              size=21,
                              price=22, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is None


@pytest.mark.asyncio
async def test_NewMarketOpenSingleTok(grpc_stub_trd_data,
                                      GetNewMarketIdFromPropStream,
                                      NewMarket_Proposal_Chain_Submission):
    """
    New Market Proposal has been submitted by the party
    that has single token. Proposal is Open vor Voting..
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    NewMarket_Proposal_Chain_Submission(
        trader='stok_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=10,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open') is not None


@pytest.mark.skip("WIP - changed the totalSupply - to revisit")
@pytest.mark.asyncio
async def test_Vote_Y_SmallHolder(grpc_stub_trd_data,
                                  NewMarket_Proposal_Chain_Submission,
                                  GetNewMarketIdFromPropStream,
                                  Vote_Proposal_Chain_Submission,
                                  Vote_Registered_Proposal
                                  ):
    """
    New Market Proposal has 6 Yes Vote from small token
    funds holders. Market should be Enacted.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=20,
        enactTimeOffSec=20,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    votersList = [('pt_7', 'Y'), ('pt_8', 'Y'), ('pt_9', 'Y'),
                  ('pt_10', 'Y'), ('pt_11', 'Y'), ('pt_12', 'Y')]
    for vote in votersList:
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(ebus,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Enacted') is not None


@pytest.mark.asyncio
async def test_Vote_Y_Medium_N_SmallHolder(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        Vote_Proposal_Chain_Submission,
        Vote_Registered_Proposal
):
    """
    New Market Proposal has 2 No Vote from small token
    funds holders and 3 Yes Votes from medium size holders.
    Market should be Enacted.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=20,
        enactTimeOffSec=20,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    votersList = [('pt_8', 'N'), ('pt_9', 'N'),
                  ('pt_13', 'Y'), ('pt_14', 'Y'), ('pt_15', 'Y')]
    for vote in votersList:
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(ebus,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Enacted') is not None


@pytest.mark.asyncio
async def test_Vote_TopUpSmallDuringVote(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        Vote_Proposal_Chain_Submission,
        wallet_create_auth, WithdrawAsset,
        Vote_Registered_Proposal,
        DepositAsset
):
    """
    New Market Proposal has 3 Yes Votes from small amount token
    holders. VOTE accounts from those holders are topped up
    before voting closes.
    Market should be Enacted.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=70)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_16',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=60,
        enactTimeOffSec=60,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    votersList = [('pt_7', 'Y'), ('pt_8', 'Y'), ('pt_9', 'Y'),
                  ]
    for vote in votersList:
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(ebus,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])
    tradersDict = {}
    for trader in ['pt_7', 'pt_8', 'pt_9']:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId='VOTE',
                 amount=200)
    votersList = [('pt_13', 'N'), ('pt_14', 'N'), ('pt_15', 'N'),
                  ]
    for vote in votersList:
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(ebus,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Enacted') is not None


@pytest.mark.asyncio
async def test_Vote_YN_NoFunds_Proposal(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        wallet_create_auth, DepositAsset,
        Vote_Proposal_Chain_Submission,
        Vote_Registered_Proposal
):
    """
    New Market Proposal has 1 Yes Vote and 1 No Vote.
    It also has a 1 Yes Vote of the trader with no funds.
    Market should be in state Declined, on Enactment.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    pubKey = wallet_create_auth(ref, conftest.good_pass)
    conftest.walletsPubKeys[ref] = pubKey
    DepositAsset(partyId=ref,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=0)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=10,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    votersList = [('pt_2', 'Y'), ('pt_3', 'N')]
    for vote in votersList:
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(ebus,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=ref,
                                          propID=prop_id,
                                          voteYN='Y')
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Declined') is not None


def test_NewMarketInvalidParty(NewMarket_Proposal_Chain_Submission,
                               grpc_stub_trd_data, NoProposalByRef):
    """
    Submits New Market Proposal with Invalid Party.
    Proposal is not created.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    NewMarket_Proposal_Chain_Submission(
        trader='non_exist',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    NoProposalByRef(ref)


def test_InvalidEnactTime(Exception_NewMarket_Proposal,
                          NoProposalByRef):
    """
    Submits New Market Proposal where closingTime is
    greater than enactmentTime.
    Proposal is not created.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    Exception_NewMarket_Proposal(
        errMsg='failed to prepare a proposal',
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=499999,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    NoProposalByRef(ref)


@pytest.mark.parametrize(
    'order_param',
    (
            [[('100', 'Equals'), ('150', 'GtThan')],
             [('price.value.ETH', 'Empty'),
              ('price.value.BTC', 'String')]],
            [[('100', 'LessThan'), ('150', 'GtThanEqual')],
             [('', 'Timestamp')]],
    ),
    indirect=True
)
def test_InvalidOracle(Exception_NewMarket_Proposal,
                       NoProposalByRef, order_param):
    """
    Submits New Market Proposal where oracle settings
    are not valid.
    Proposal is not created.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    Exception_NewMarket_Proposal(
        errMsg='failed to prepare a proposal',
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=50000,
        enactTimeOffSec=50000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        orclCondition=order_param[0],
        orclFilter=order_param[1],
        orclPubKeys='Ox012345',
        orclSettlePriceProp='price.value.BTC',
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    NoProposalByRef(ref)


def test_NoReferenceProvided(grpc_stub_trd_data,
                             NewMarket_Proposal_Chain_Submission):
    """
    Submits New Market Proposal where reference
    is not provided.
    Proposal is in Open state.
    """
    global liqProvDict
    req = trd.GetProposalsByPartyRequest(
        party_id=conftest.walletsPubKeys['pt_1']
    )
    req.select_in_state.value = conftest.proposalStateDict.get('Open')['Val']
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    # print(jsons)
    befCnt = len(jsons['data'])
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=None,
        tickSize=1,
        closeTimeOffSec=50000,
        enactTimeOffSec=86000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='ABC',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    time.sleep(3)
    req = trd.GetProposalsByPartyRequest(
        party_id=conftest.walletsPubKeys['pt_1']
    )
    req.select_in_state.value = conftest.proposalStateDict.get('Open')['Val']
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    assert int(befCnt) + 1 == len(jsons['data'])


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2548")
def test_LargeReferenceProvided(Exception_NewMarket_Proposal):
    """
    Submits New Market Proposal where reference
    is very large text
    Proposal fails submission.
    """
    global liqProvDict
    Exception_NewMarket_Proposal(
        trader='pt_1',
        errMsg='failed to prepare a proposal',
        ref=conftest.stringRand(10000),
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='ABC',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )


def test_InvalidFutureMaturity_Reject(Exception_NewMarket_Proposal):
    """
       Submits New Market Proposal where future maturity
       date is not the correct format.
       Proposal is Rejected.
       """
    global liqProvDict
    ref = conftest.stringRand(15)
    Exception_NewMarket_Proposal(
        errMsg='failed to prepare a proposal',
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='GBP',
        f_maturity='2021-30-12T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )


def test_NoProduct_Reject(Exception_NewMarket_Proposal):
    """
       Submits New Market Proposal where product maturity date
       is not specified.
       Proposal cannot be submitted.
       """
    global liqProvDict
    ref = conftest.stringRand(15)
    Exception_NewMarket_Proposal(
        errMsg='no product has been specified',
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='ETH',
        ins_quote='BTC',
        f_maturity=None,
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )


def test_NoTradingMode_Reject(Exception_NewMarket_Proposal):
    """
       Submits New Market Proposal where trading mode
       is not specified (tickSize not specified).
       Proposal is Rejected.
       """
    global liqProvDict
    ref = conftest.stringRand(15)
    Exception_NewMarket_Proposal(
        errMsg='failed to prepare a proposal',
        trader='pt_1',
        ref=ref,
        tickSize=None,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='ETH',
        ins_quote='BTC',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )


def test_IdenticalTimestamps_Reject(
        Exception_NewMarket_Proposal):
    """
    Submits New Market Proposal Closing and Enactment
    timestamps are valid, but all the same.
    Proposal is Rejected.
    """
    global liqProvDict
    Exception_NewMarket_Proposal(
        trader='pt_1',
        errMsg='failed to prepare a proposal',
        ref=conftest.stringRand(15),
        tickSize=1,
        closeTimeOffSec=45,
        enactTimeOffSec=45,
        validTimeOffSec=45,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='BTC',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )


@pytest.mark.asyncio
async def test_InvalidAuctionDuration(Exception_NewMarket_Proposal):
    """
    Fails to create a market where Auction duration is
    greater than the maximum allowed
    """
    global liqProvDict
    Exception_NewMarket_Proposal(
        trader='pt_1',
        errMsg='failed to prepare a proposal',
        ref=conftest.stringRand(15),
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=1860000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='BTC',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )


@pytest.mark.asyncio
async def test_Vote_Y_Own_OpenProposal(Vote_Proposal_Chain_Submission,
                                       Vote_Registered_Proposal,
                                       CheckVoteForProposalId,
                                       grpc_stub_trd_data):
    """
    Votes Yes on an Open New Market Proposal.
    proposed by the same partyId that made Proposal.
    """
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_1',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_1',
                                    propID=pytest.ProposalID_Open,
                                    voteYN='Y')
    time.sleep(2)
    assert CheckVoteForProposalId('pt_1',
                                  pytest.ProposalID_Open,
                                  'yes')


@pytest.mark.asyncio
async def test_Vote_Y_OpenProposal(CheckVoteForProposalId,
                                   Vote_Proposal_Chain_Submission,
                                   grpc_stub_trd_data,
                                   Vote_Registered_Proposal):
    """
    Votes Yes on an Open New Market Proposal,
    proposed by another partyId
    """
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_2',
                                    propID=pytest.ProposalID_Open,
                                    voteYN='Y')
    assert CheckVoteForProposalId('pt_2',
                                  pytest.ProposalID_Open,
                                  'yes')


@pytest.mark.asyncio
async def test_Vote_N_OpenProposal(
        CheckVoteForProposalId,
        Vote_Proposal_Chain_Submission,
        grpc_stub_trd_data,
        Vote_Registered_Proposal):
    """
    Votes No on an Open New Market Proposal,
    proposed by another partyId
    """
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_3',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='N'), "Vote N not received"
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_3',
                                    propID=pytest.ProposalID_Open,
                                    voteYN='N')
    assert CheckVoteForProposalId('pt_3',
                                  pytest.ProposalID_Open,
                                  'no')


@pytest.mark.asyncio
async def test_Vote_No_Stake_OpenProposal(
        CheckVoteForProposalId, grpc_stub_trd_data,
        wallet_create_auth, EBusGetAllEvents,
        Vote_Proposal_Chain_Submission, DepositAsset):
    """
    PartyId with no stake votes No and Yes on an Open New Market Proposal.
    Vote is rejected.
    """
    ref = conftest.stringRand(15)
    pubKey = wallet_create_auth(ref, conftest.good_pass)
    conftest.walletsPubKeys[ref] = pubKey
    DepositAsset(partyId=ref,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=0)
    # ebus_1 = await conftest.events_bus_sub(
    #     grpc_stub_trd_data,
    #     [events.BusEventType.BUS_EVENT_TYPE_TX_ERROR],
    #     trader=ref)
    Vote_Proposal_Chain_Submission(None,
                                   trader=ref,
                                   propID=pytest.ProposalID_Open,
                                   voteYN='N')
    time.sleep(2)
    assert not CheckVoteForProposalId(ref,
                                      pytest.ProposalID_Open,
                                      'no')
    Vote_Proposal_Chain_Submission(None,
                                   trader=ref,
                                   propID=pytest.ProposalID_Open,
                                   voteYN='Y')
    time.sleep(2)
    assert not CheckVoteForProposalId(ref,
                                      pytest.ProposalID_Open,
                                      'yes')
    # allEvts = EBusGetAllEvents(ebus_1)
    # print(allEvts)
    # assert len(allEvts) > 0


@pytest.mark.asyncio
async def test_Vote_No_Stake_AddFunds(CheckVoteForProposalId,
                                      Vote_Proposal_Chain_Submission,
                                      Vote_Registered_Proposal,
                                      wallet_create_auth,
                                      grpc_stub_trd_data,
                                      DepositAsset):
    """
    PartyId with no stake votes No on an Open New Market Proposal.
    Vote is rejected. partyId adds tokens and Votes Y.
    Vote is accepted.
    """
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ref = conftest.stringRand(15)
    pubKey = wallet_create_auth(ref, conftest.good_pass)
    conftest.walletsPubKeys[ref] = pubKey
    DepositAsset(partyId=ref,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=0)
    Vote_Proposal_Chain_Submission(None,
                                   trader=ref,
                                   propID=pytest.ProposalID_Open,
                                   voteYN='N')
    DepositAsset(partyId=ref,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    time.sleep(2)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=ref,
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader=ref,
                                    propID=pytest.ProposalID_Open,
                                    voteYN='Y')
    time.sleep(2)
    assert CheckVoteForProposalId(ref,
                                  pytest.ProposalID_Open,
                                  'yes')


@pytest.mark.asyncio
async def test_ProposeMarketWithdrawTokens(
        NewMarket, wallet_create_auth, Vote_Registered_Proposal,
        Vote_Proposal_Chain_Submission, DepositAsset,
        grpc_stub_trd_data, GetPartyAccountBal, WithdrawAsset,
        GetSubStreamAcc, CheckFinalProposalState
):
    """
    Proposer makes a proposal and then withdraws
    full tokens balance before closing time ends.
    Proposal is still Enacted with Yes votes.
    """
    global liqProvDict
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ref = conftest.stringRand(15)
    pubKey = wallet_create_auth(ref, conftest.good_pass)
    conftest.walletsPubKeys[ref] = pubKey
    DepositAsset(partyId=ref,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=10)
    DepositAsset(partyId=ref,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    prop_id = await NewMarket(
        proposer=ref, voter=traders[1],
        enactTimeOffset=22,
        assetId=pytest.AssetID_Enacted, state='Open',
        liqProv=liqProvDict)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[1],
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader=traders[1],
                                    propID=prop_id,
                                    voteYN='Y')
    accs = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.acc_sub,
                        '!',
                        pubKey,
                        'VOTE',
                        'General',
                        grpc_stub_trd_data)
    time.sleep(3)
    bal = GetPartyAccountBal(trader=ref,
                             accType='General',
                             asset='VOTE')
    WithdrawAsset(trader=ref,
                  assetId='VOTE',
                  amount=int(bal))
    assert GetSubStreamAcc(accs, 'VOTE', 'General', 0), \
        "General acc bal for asset: {} not set to 0".format(
            pytest.AssetID_Enacted)
    req = trd.GetProposalsByPartyRequest(
        party_id=pubKey
    )
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    assert CheckFinalProposalState(
        ref=jsons['data'][0]['proposal']['reference'],
        state='Enacted',
        partyId=ref) is not None


@pytest.mark.asyncio
async def test_VotePassedProposal(CheckVoteForProposalId,
                                  Vote_Proposal_Chain_Submission,
                                  ):
    """
    Vote is submitted on Passed Proposal.
    Vote is not included in total count.
    """

    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Passed,
                                          voteYN='N')
    time.sleep(2)
    assert not CheckVoteForProposalId('pt_4',
                                      pytest.ProposalID_Passed,
                                      'no')


@pytest.mark.asyncio
async def test_VoteBoth_Y_N_Open(CheckVoteForProposalId,
                                 Vote_Proposal_Chain_Submission,
                                 Vote_Registered_Proposal,
                                 grpc_stub_trd_data):
    """
    Same partyId votes both Y and N on the Open Proposal.
    Last N vote is only stored for the partyId.
    """
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_4',
                                    propID=pytest.ProposalID_Open,
                                    voteYN='Y')
    time.sleep(2)
    assert CheckVoteForProposalId('pt_4',
                                  pytest.ProposalID_Open,
                                  'yes')
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='N')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_4',
                                    propID=pytest.ProposalID_Open,
                                    voteYN='N')
    time.sleep(2)
    assert CheckVoteForProposalId('pt_4',
                                  pytest.ProposalID_Open,
                                  'no')
    assert not CheckVoteForProposalId('pt_4',
                                      pytest.ProposalID_Open,
                                      'yes')


@pytest.mark.asyncio
async def test_VoteTwice_Y_SameUser(grpc_stub_trd_data,
                                    Vote_Proposal_Chain_Submission,
                                    Vote_Registered_Proposal,
                                    GetVoteCountForProposalId):
    """
    Same partyId votes Y twice on the same Proposal.
    Single vote is only recorded.
    """
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_5',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_5',
                                    propID=pytest.ProposalID_Open,
                                    voteYN='Y')
    time.sleep(2)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_5',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    time.sleep(2)
    assert GetVoteCountForProposalId(propId=pytest.ProposalID_Open,
                                     partyId='pt_5',
                                     vote='yes') == 1


@pytest.mark.asyncio
async def test_VoteInvalidProposalID(grpc_stub_trd_data,
                                     Vote_Proposal_Chain_Submission):
    """
    Vote is submitted on non-existing Proposal Id.
    Exception is thrown by the gRPC.
    """
    invPropId = 'P9999999999-9999999999'
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=invPropId,
                                          voteYN='Y') is True
    time.sleep(2)
    req = trd.GetProposalByIDRequest(proposal_id=invPropId)
    with pytest.raises(ValueError) as e_info:
        try:
            grpc_stub_trd_data.GetProposalByID(req)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
    assert 'missing proposal id' in str(e_info.value)


@pytest.mark.asyncio
async def test_VoteEnactedMarket(CheckVoteForProposalId,
                                 Vote_Proposal_Chain_Submission):
    """
    Vote has been cast on the Proposal that has already been
    Enacted. Vote is disregarded.
    """
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Enacted,
                                          voteYN='Y')
    time.sleep(2)
    assert not CheckVoteForProposalId('pt_4',
                                      pytest.ProposalID_Enacted,
                                      'yes')


@pytest.mark.asyncio
async def test_VoteDeclinedMarket(CheckVoteForProposalId,
                                  Vote_Proposal_Chain_Submission):
    """
    Vote has been cast on the Proposal that has already been
    Declined. Vote is disregarded.
    """

    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_5',
                                          propID=pytest.ProposalID_Declined,
                                          voteYN='Y')
    time.sleep(2)
    assert not CheckVoteForProposalId('pt_5',
                                      pytest.ProposalID_Declined,
                                      'yes')


@pytest.mark.asyncio
async def test_Vote_Y_TaintedKey(CheckVoteForProposalId,
                                 Vote_Proposal_Chain_Submission,
                                 ):
    """
    Votes Yes on an Open New Market Proposal,
    with the tainted key in the wallet.
    Vote is rejected
    """
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('pt_6', conftest.good_pass)
    assert r.status_code == 200
    wcli.taintkey(conftest.walletsPubKeys['pt_6'],
                  conftest.good_pass)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_6',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    time.sleep(4)
    assert not CheckVoteForProposalId('pt_6',
                                      pytest.ProposalID_Open,
                                      'yes')


@pytest.mark.asyncio
async def test_SubmitProposalVote_Y_TaintKey(
        wallet_create_auth, GetNewMarketIdFromPropStream,
        DepositAsset, Vote_Proposal_Chain_Submission,
        NewMarket_Proposal_Chain_Submission,
        Vote_Registered_Proposal,
        grpc_stub_trd_data):
    """
    Votes Yes on an Open New Market Proposal,
    User  taints the key in the wallet.
    Proposal is Enacted
    """
    global liqProvDict
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    ref = conftest.stringRand(15)
    NewMarket_Proposal_Chain_Submission(
        trader=ruser,
        ref=ref,
        tickSize=1,
        closeTimeOffSec=7,
        enactTimeOffSec=7,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/NOV20',
        ins_name='NOV 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=ruser,
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader=ruser,
                                    propID=prop_id,
                                    voteYN='Y') is True
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login(ruser, conftest.good_pass)
    assert r.status_code == 200
    wcli.taintkey(conftest.walletsPubKeys[ruser],
                  conftest.good_pass)
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Enacted') is not None


@pytest.mark.asyncio
async def test_NewMarketClosedProposal(grpc_stub_trd_data,
                                       GetNewMarketIdFromPropStream,
                                       NewMarket_Proposal_Chain_Submission):
    """
    New Market Proposal has Closed without any Votes.
    The Proposal is Declined.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=7,
        enactTimeOffSec=86400,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/NOV20',
        ins_name='NOV 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2022-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Declined') is not None


@pytest.mark.asyncio
async def test_RejectProposalMarketExpired(
        grpc_stub_trd_data,
        GetProposalByRef,
        GetNewMarketIdFromPropStream,
        NewMarket_Proposal_Chain_Submission):
    """
    New Market Proposal is Rejected as
    the Market Expiry date is in the past.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=7,
        enactTimeOffSec=86400,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/NOV20',
        ins_name='NOV 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2019-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Rejected') is not None


def test_SubmitEnactedGTCOrder(CheckOrderOnStream,
                               Limit_Order_Submit,
                               DepositAsset):
    """
    A Limit order has been submitted on a newly Enacted market.
    """
    DepositAsset(partyId='pt_2',
                 pubKey=conftest.walletsPubKeys['pt_2'],
                 assetId=pytest.AssetID_Enacted,
                 amount=1000)
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='pt_2',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader='pt_2',
                              size=21,
                              price=22, status='Active',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              ordtype='Limit') is not None


@pytest.mark.asyncio
async def test_SubmitUnEnactedMarketGTCOrder(CheckOrderOnStream,
                                             Limit_Order_Submit,
                                             EBusGetAllEvents,
                                             grpc_stub_trd_data):
    """
    A Limit order has been submitted on a Declined, Open,
    proposal market.
    Order is Rejected with Invalid Market Id.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Declined,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='pt_2',
                                   tforce='GTC')

    assert CheckOrderOnStream(market=pytest.MarketID_Declined,
                              trader='pt_2',
                              size=21,
                              price=22, status='Rejected',
                              ordRef=ord_ref_1,
                              reason='InvalidMarketId',
                              tforce='GTC',
                              ordtype='Limit') is not None
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Open,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='pt_2',
                                   tforce='GTC')

    assert CheckOrderOnStream(market=pytest.MarketID_Open,
                              trader='pt_2',
                              size=21,
                              price=22, status='Rejected',
                              ordRef=ord_ref_1,
                              reason='MarketClosed',
                              tforce='GTC',
                              ordtype='Limit') is not None


@pytest.mark.asyncio
async def test_HundredYesVoteProposal(grpc_stub_trd_data,
                                      GetNewMarketIdFromPropStream,
                                      NewMarket_Proposal_Chain_Submission,
                                      Vote_Proposal_Chain_Submission,
                                      Vote_Registered_Proposal,
                                      wallet_create_auth,
                                      GetVoteCountForProposalId,
                                      DepositAsset
                                      ):
    """
    New Market Proposal has been submitted and
    Proposal is in state Open. 50 of
    Yes Votes have been casted.
    """
    global liqProvDict
    for i in range(100):
        voters.add(conftest.stringRand(10))
    tradersDict = {}
    for voter in voters:
        pubKey = wallet_create_auth(voter, conftest.good_pass)
        tradersDict[voter] = pubKey
    DepositAsset(tDict=tradersDict,
                 assetId='VOTE',
                 amount=1000)
    ref = conftest.stringRand(15)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=190)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=180,
        enactTimeOffSec=86000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    propId = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    for voter in voters:
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=voter,
                                              propID=propId,
                                              voteYN='Y')
        assert Vote_Registered_Proposal(ebus,
                                        trader=voter,
                                        propID=propId,
                                        voteYN='Y')
    assert GetVoteCountForProposalId(propId=propId,
                                     vote='yes') == 100
    assert GetVoteCountForProposalId(propId=propId,
                                     vote='no') == 0


@pytest.mark.asyncio
async def test_Vote_WithdrawAllDuringVote(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        wallet_create_auth,
        Vote_Registered_Proposal,
        GetNewMarketIdFromPropStream,
        WithdrawAsset, DepositAsset,
        CheckFinalProposalState
):
    """
    New Market Proposal has 3 Yes Votes from token
    holders. VOTE balance from those holders have gone to 0 during
    before voting closes.
    Market should be Declined.
    """
    global liqProvDict
    l_traders = ['lt_1', 'lt_2', 'lt_3']
    for trader in l_traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=100)
    ref = conftest.stringRand(15)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_16',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=40,
        enactTimeOffSec=40,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    votersList = [('lt_1', 'Y'), ('lt_2', 'Y'), ('lt_3', 'Y'),
                  ]
    for vote in votersList:
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(ebus,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])
    for trader in l_traders:
        WithdrawAsset(trader=trader,
                      assetId='VOTE',
                      amount=100)
    assert CheckFinalProposalState(
        ref=ref,
        state='Declined',
        partyId='pt_16') is not None


@pytest.mark.asyncio
async def test_DeclineNoMajorityStake(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream, EBusGetAllEvents,
        Vote_Proposal_Chain_Submission, DepositAsset,
        wallet_create_auth, Vote_Registered_Proposal
):
    """
    New Market Proposal has Y Votes from single Token holders.
    This does not meet the criteria for the Majority Participation
    requirement from the total Token issuance.
    Market should be Declined.
    """
    global liqProvDict
    ref = conftest.stringRand(15)
    pubKey = wallet_create_auth(ref, conftest.good_pass)
    conftest.walletsPubKeys[ref] = pubKey
    DepositAsset(partyId=ref,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=10,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    votersList = [(ref, 'Y')]
    for vote in votersList:
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Declined') is not None


@pytest.mark.asyncio
async def test_WithdrawYesVoteFundsDuringVote(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        Vote_Proposal_Chain_Submission,
        wallet_create_auth,
        Vote_Registered_Proposal,
        WithdrawAsset, DepositAsset,
        CheckFinalProposalState
):
    """
    New Market Proposal has 7 Yes Votes from 100 VOTE token
    holders. It has also 3 No Votes from 100 token holders.
    VOTE balance from 1 Yes vote holder
    have gone to 0 before voting closes.
    Market should be Enacted.
    """
    global liqProvDict
    l_traders = ['lt_10', 'lt_20', 'lt_30', 'lt_40',
                 'lt_4', 'lt_5', 'lt_6',
                 'lt_7', 'lt_8', 'lt_9']
    for trader in l_traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=100)
    ref = conftest.stringRand(15)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_16',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=30,
        enactTimeOffSec=30,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    votersList = [('lt_10', 'Y'), ('lt_20', 'Y'), ('lt_30', 'Y'),
                  ('lt_4', 'Y'), ('lt_5', 'Y'), ('lt_6', 'Y'),
                  ('lt_7', 'N'), ('lt_8', 'N'), ('lt_9', 'N')]
    for vote in votersList:
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(ebus,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])

    WithdrawAsset(trader='lt_40',
                  assetId='VOTE',
                  amount=100)
    assert CheckFinalProposalState(
        ref=ref,
        state='Enacted',
        partyId='pt_16') is not None


@pytest.mark.parametrize(
    'order_param',
    (
            [20, 'Sell', 'pt_2', 'GTC',
             'bestOfferPrice', 3000, 'bestStaticOfferPrice'],
    ),
    indirect=True
)
@pytest.mark.asyncio
async def test_ExpiredMarketSubmitOrders(
        rp_logger,
        grpc_stub_trd_data, Cancel_Order,
        NewMarket_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        Vote_Registered_Proposal, order_param,
        GetNewMarketIdFromPropStream,
        Get_Order_ById, DepositAsset, Limit_Order_Submit,
        Pegged_Order_Submit, CheckOrderOnStream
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
    DepositAsset(partyId='pt_2',
                 pubKey=conftest.walletsPubKeys['pt_2'],
                 assetId=pytest.AssetID_Enacted,
                 amount=1000000)
    ref = conftest.stringRand(15)
    evtBusTypeList = [conftest.busEventTypeDict.get('Proposal')['Val'],
                      conftest.busEventTypeDict.get('Vote')['Val']]
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = pytz.utc.localize(datetime.datetime.utcnow())
    t = now + datetime.timedelta(seconds=60)
    maturity = datetime.datetime.strftime(t, fmt)
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    rp_logger.info("Step1. Submit new Market proposal")
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity=maturity,
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        cmt_amnt=liqProvDict.get('commitment'),
        lpfee=liqProvDict.get('fee'),
        lp_sells=liqProvDict.get('shape'),
        lp_buys=liqProvDict.get('bshape')
    )
    # time.sleep(3)
    rp_logger.info("Step2. Check proposal state changed"
                   "to Open")
    prop_id = GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Open')
    rp_logger.info("Step3. Succesfully Vote Y for the"
                   "proposal")
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(ebus,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='Y')
    rp_logger.info("Step3. Check that proposal is"
                   " in state Enacted")
    assert GetNewMarketIdFromPropStream(
        stream=ebus,
        ref=ref,
        state='Enacted') is not None
    oref = Pegged_Order_Submit(market=prop_id,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               )
    opeg = CheckOrderOnStream(market=prop_id,
                              trader=order_param[2],
                              size=order_param[0],
                              side=order_param[1],
                              status='Parked',
                              ordRef=oref,
                              tforce=order_param[3],
                              ordtype='Limit'
                              )
    ordref = Limit_Order_Submit(market=prop_id,
                                size=10,
                                price=9000,
                                side='Sell',
                                trader='pt_2',
                                tforce='GTC')
    assert CheckOrderOnStream(market=prop_id,
                              trader='pt_2',
                              size=10,
                              price=9000, status='Active',
                              ordRef=ordref,
                              tforce='GTC',
                              ordtype='Limit') is not None
    time.sleep(50)
    ord_ref_1 = Limit_Order_Submit(market=prop_id,
                                   size=10,
                                   price=9000,
                                   side='Buy',
                                   trader='pt_2',
                                   tforce='GTC')
    assert CheckOrderOnStream(market=prop_id,
                              trader='pt_2',
                              size=10,
                              price=9000, status='Rejected',
                              ordRef=ord_ref_1,
                              tforce='GTC',
                              reason='InvalidMarketId',
                              ordtype='Limit') is not None
    oref = Pegged_Order_Submit(market=prop_id,
                               size=order_param[0],
                               side=order_param[1],
                               trader=order_param[2],
                               tforce=order_param[3],
                               pegRef=order_param[4],
                               pegOffset=order_param[5],
                               )
    ordId = CheckOrderOnStream(market=prop_id,
                               trader=order_param[2],
                               size=order_param[0],
                               side=order_param[1],
                               status='Rejected',
                               ordRef=oref,
                               tforce=order_param[3],
                               ordtype='Limit',
                               reason='InvalidMarketId',
                               )
    Cancel_Order(market=prop_id,
                 trader=order_param[2], orderId=opeg)
    time.sleep(3)
    response = Get_Order_ById(opeg)
    assert response.get('status') == conftest.statusDict['Parked']['Name']
    Cancel_Order(market=prop_id,
                 trader=order_param[2], orderId=ordId)
    time.sleep(3)
    response = Get_Order_ById(ordId)
    assert response.get('status') == conftest.statusDict['Rejected']['Name']
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')


@pytest.mark.skip(reason="waiting for the implementation in Core")
@pytest.mark.asyncio
async def test_CloseOutMarketExpire(
        Limit_Order_Submit,
        CheckTradesForParty,
        CheckPositionsForParty,
        grpc_stub_trd_data,
        CheckTraderAcctBal, EBusGetAllEvents,
        AssertLastTrade, wallet_create_auth,
        GetTxfrBalListFromEBus, NewMarket,
        CheckMarketData, CheckMarketAcctBal,
        CheckNetworkOrder, DepositAsset):
    """
    Trader has been closed out and shortly after
    the market expires.
    There are funds in the Insurance pool account.
    """
    global liqProvDict
    ruser_4 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_4, conftest.good_pass)
    conftest.walletsPubKeys[ruser_4] = pubKey
    DepositAsset(partyId=ruser_4,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=500000)
    ruser_5 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_5, conftest.good_pass)
    conftest.walletsPubKeys[ruser_5] = pubKey
    DepositAsset(partyId=ruser_5,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100)
    ruser_6 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_6, conftest.good_pass)
    conftest.walletsPubKeys[ruser_6] = pubKey
    DepositAsset(partyId=ruser_6,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=100000000)
    ruser_10 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_10, conftest.good_pass)
    conftest.walletsPubKeys[ruser_10] = pubKey
    DepositAsset(partyId=ruser_10,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    ruser_11 = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_11, conftest.good_pass)
    conftest.walletsPubKeys[ruser_11] = pubKey
    DepositAsset(partyId=ruser_11,
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=10000000)
    evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_TRANSFER_RESPONSES,
                      events.BusEventType.BUS_EVENT_TYPE_SETTLE_POSITION,
                      conftest.busEventTypeDict.get('Trade')['Val'],
                      events.BusEventType.BUS_EVENT_TYPE_SETTLE_DISTRESSED]
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = datetime.datetime.now()
    t = now + datetime.timedelta(seconds=60)
    fmaturity = datetime.datetime.strftime(t, fmt)
    marketId = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, maturity=fmaturity,
        liqProv=liqProvDict)

    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList)
    Limit_Order_Submit(market=marketId,
                       size=5,
                       price=20,
                       side='Buy',
                       trader=ruser_10,
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(
        market=marketId,
        size=5,
        price=20,
        side='Sell',
        trader=ruser_11,
        tforce='GTT',
        expireInSecs=120)
    for i in range(0, 2):
        Limit_Order_Submit(market=marketId,
                           size=2,
                           price=50,
                           side='Sell',
                           trader=ruser_10,
                           tforce='GTC')
    for i in range(0, 2):
        Limit_Order_Submit(market=marketId,
                           size=2,
                           price=20,
                           side='Sell',
                           trader=ruser_5,
                           tforce='GTC')
        Limit_Order_Submit(market=marketId,
                           size=2,
                           price=20,
                           side='Buy',
                           trader=ruser_4,
                           tforce='GTC')

    time.sleep(5)
    assert CheckTradesForParty(partyId=ruser_10,
                               direction='buyer',
                               nettradeType='CloseOutGood'
                               ) == 2
    assert CheckTradesForParty(partyId=ruser_5,
                               direction='seller',
                               nettradeType='CloseOutBad'
                               ) == 1
    CheckNetworkOrder(partyId=ruser_5, side='Buy')
    CheckPositionsForParty(ruser_5, openVolume=0, unrealisedPNL=0,
                           realisedPNL=-102, averageEntryPrice=0)
    CheckTraderAcctBal(ruser_5, pytest.AssetID_Enacted,
                       'General', 0)
    CheckMarketAcctBal(marketId=marketId,
                       acctype='Insurance',
                       asset=pytest.AssetID_Enacted,
                       balance='38')
    # AssertMarkPrice( pytest.MrktID_Enacted, '20')
    AssertLastTrade(marketId=marketId,
                    price='50',
                    buyer=ruser_5,
                    seller='network',
                    size='4')
    allEvents = EBusGetAllEvents(ebus)
    # print(allEvents)
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[ruser_5],
        toAcct=conftest.walletsPubKeys[ruser_5])
    assert (conftest.txferTypeDict.get('Confiscated')['Name'], 38) in txfrList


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

    r = requests.post(
        conftest.ENVS[conftest.ENV]['gql_node'], json={'query': query})
    # print(r.status_code)
    # print(r.text)
    json_data = json.loads(r.text)
    # print(json_data)
    for prop in json_data['data'].get('proposals'):
        if prop:
            if 'metadata' in prop['terms']['change']:
                # print(prop['terms']['change']['metadata'])
                assert all(a == b for a, b in zip(
                    ['asset_class:fx/crypto', 'product:futures'],
                    prop['terms']['change']['metadata']))
            else:
                print(prop['terms']['change'])

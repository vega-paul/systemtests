import grpc
import json
import pytest
import asyncio
import time
import requests

from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from grpcTesting.modules.walletMod import walletsMod as Wallet
from concurrent.futures import ThreadPoolExecutor

from grpcTesting import conftest, exceptionHandler
from proto.api import trading as trd

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS77'


def pytest_namespace():
    return {'MarketID_Enacted': None,
            'MarketID_Declined': None,
            'MarketID_Open': None,
            'ProposalID_Enacted': None,
            'ProposalID_Declined': None,
            'ProposalID_Open': None,
            'MarketID_Passed': None,
            'ProposalID_Passed': None,
            'MarketID_Rejected': None,
            'ProposalID_Rejected': None,
            'VUSD_ID': None
            }


voters = set()
global testpropMarkets
testpropMarkets = {}
tradersTokenBal = {}
_executor = ThreadPoolExecutor(200)

traders = ['pt_1', 'pt_2', 'pt_3', 'pt_4', 'pt_5', 'pt_6']


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                GetAccBalance,
                                FindAssetId,
                                GenNewWalletKey,
                                DepositAsset):
    pytest.VUSD_ID = FindAssetId('VUSD')
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(pubKey)
        if exist_key.json()["key"].get('tainted'):
            print("Tainted key for trader: ", trader,
                  pubKey)
            pubKey = GenNewWalletKey(trader)
            DepositAsset(partyId=trader,
                         pubKey=pubKey,
                         assetId='VOTE',
                         amount=1000)

        else:
            conftest.walletsPubKeys[trader] = pubKey
            DepositAsset(partyId=trader,
                         pubKey=pubKey,
                         assetId='VOTE',
                         amount=1000)
        tradersTokenBal[pubKey] = GetAccBalance(
            market="!", trader=trader, asset="VOTE"
        )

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
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in smalltraders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(pubKey)
        if exist_key.json()["key"].get('tainted'):
            print("Tainted key for trader: ", trader,
                  pubKey)
            pubKey = GenNewWalletKey(trader)
            DepositAsset(partyId=trader,
                         pubKey=pubKey,
                         assetId='VOTE',
                         amount=1)
        else:
            conftest.walletsPubKeys[trader] = pubKey
            DepositAsset(partyId=trader,
                         pubKey=pubKey,
                         assetId='VOTE',
                         amount=1)
        tradersTokenBal[pubKey] = GetAccBalance(
            market="!", trader=trader, asset="VOTE"
        )

        print(trader, " - ", conftest.walletsPubKeys[trader])
    pubKey = wallet_create_auth('stok_1', conftest.good_pass)
    conftest.walletsPubKeys['stok_1'] = pubKey
    DepositAsset(partyId='stok_1',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1)
    print('stok_1', " - ", pubKey)
    tradersTokenBal[pubKey] = GetAccBalance(
        market="!", trader='stok_1', asset="VOTE"
    )
    print(tradersTokenBal)


mediumtraders = ['pt_13', 'pt_14', 'pt_15', 'pt_16', 'pt_17', 'pt_18']


@pytest.fixture(scope='module', autouse=True)
def setup_MediumTokenAccounts(grpc_stub_trd,
                              wallet_create_auth,
                              GetAccBalance,
                              DepositAsset,
                              GenNewWalletKey
                              ):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in mediumtraders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(pubKey)
        if exist_key.json()["key"].get('tainted'):
            print("Tainted key for trader: ", trader,
                  pubKey)
            pubKey = GenNewWalletKey(trader)
            DepositAsset(partyId=trader,
                         pubKey=pubKey,
                         assetId='VOTE',
                         amount=100)
        else:
            conftest.walletsPubKeys[trader] = pubKey
            DepositAsset(partyId=trader,
                         pubKey=pubKey,
                         assetId='VOTE',
                         amount=100)
        tradersTokenBal[pubKey] = GetAccBalance(
            market="!", trader=trader, asset="VOTE"
        )

        print(trader, " - ", conftest.walletsPubKeys[trader])

    print(tradersTokenBal)


@pytest.fixture(scope='module')
def party_prop_sub(grpc_stub_trd_data):
    def _party_prop(pKey):
        pprop_sub_req = trd.ObservePartyProposalsRequest(
            partyID=pKey)
        return grpc_stub_trd_data.ObservePartyProposals(
            pprop_sub_req, timeout=40)

    return _party_prop


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=70)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=10)


def proposal_votes_sub(pId, grpc_stub_trd_data):
    votes_sub_req = trd.ObserveProposalVotesRequest(
        proposalID=pId)
    return grpc_stub_trd_data.ObserveProposalVotes(
        votes_sub_req, timeout=240)


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def create_Test_Proposals(grpc_stub_trd_data,
                                NewMarket_Proposal_Chain_Submission,
                                Vote_Proposal_Chain_Submission,
                                GetIdAssertProposal,
                                CheckFinalProposalState,
                                Vote_Registered_Proposal
                                ):
    """
    Setup 3 NewMarket Proposals in State: OPEN, DECLINED
    and ENACTED
    """
    pass
    # OPEN
    ref = conftest.stringRand(15)
    print(ref)

    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['pt_1'],
                        grpc_stub_trd_data)

    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )

    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId='pt_1')

    pytest.MarketID_Open = prop_id
    pytest.ProposalID_Open = prop_id

    # ENACTED
    ref = conftest.stringRand(15)
    print(ref)

    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=6,
        enactTimeOffSec=6,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId='pt_1')

    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys['pt_2'],
                         grpc_stub_trd_data)

    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='Y')
    time.sleep(2)
    # uncomment once https://github.com/vegaprotocol/vega/issues/2173 fixed
    # GetIdAssertProposal(stream=pprops,
    #                     ref=ref,
    #                     state='Passed',
    #                     partyId='pt_1')

    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId='pt_1') is not None
    pytest.MarketID_Enacted = prop_id
    pytest.ProposalID_Enacted = prop_id
    #
    # DECLINED
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=7,
        enactTimeOffSec=7,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(stream=pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    vstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_2'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='N')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='N')
    prop_id = CheckFinalProposalState(ref=ref,
                                      state='Declined',
                                      partyId='pt_1')
    pytest.MarketID_Declined = prop_id
    pytest.ProposalID_Declined = prop_id

    # PASSED
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_proposals_sub,
        conftest.walletsPubKeys['pt_1'],
        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=6,
        enactTimeOffSec=50000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',

        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )

    prop_id = GetIdAssertProposal(stream=pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    vstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_2'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='Y')
    time.sleep(2)
    prop_id = GetIdAssertProposal(stream=pprops,
                                  ref=ref,
                                  state='Passed',
                                  partyId='pt_1'
                                  )
    pytest.MarketID_Passed = prop_id
    pytest.ProposalID_Passed = prop_id

    # REJECTED
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['nfg_1'],
                        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader='nfg_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=3,
        enactTimeOffSec=300,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )

    prop_id = GetIdAssertProposal(stream=pprops,
                                  ref=ref,
                                  state='Rejected',
                                  partyId='nfg_1')
    pytest.MarketID_Rejected = prop_id
    pytest.ProposalID_Rejected = prop_id

    global testpropMarkets
    testpropMarkets = {'Declined': pytest.MarketID_Declined,
                       'Open': pytest.MarketID_Open,
                       'Passed': pytest.MarketID_Passed,
                       'Rejected': pytest.MarketID_Rejected}


@pytest.mark.asyncio
async def test_Vote_N_Decline(grpc_stub_trd_data,
                              NewMarket_Proposal_Chain_Submission,
                              Vote_Proposal_Chain_Submission,
                              Vote_Registered_Proposal,
                              CheckFinalProposalState,
                              GetIdAssertProposal
                              ):
    """
    New Market is proposed - Single No Vote
    sets the state to Declined
    """
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['pt_1'],
                        grpc_stub_trd_data)

    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=6,
        enactTimeOffSec=6,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',

        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    # time.sleep(3)
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    vstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_2'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='N')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='N')
    time.sleep(7)
    assert CheckFinalProposalState(ref=ref,
                                   state='Declined',
                                   partyId='pt_1') is not None


@pytest.mark.asyncio
async def test_Future_Expired_Reject(grpc_stub_trd_data,
                                     NewMarket_Proposal_Chain_Submission,
                                     Vote_Proposal_Chain_Submission,
                                     GetIdAssertProposal,
                                     party_prop_sub,
                                     CheckFinalProposalState
                                     ):
    """
    New Market Proposal Future settlement date
    for the market is in the past.
    The proposal should be in Rejected state.
    """
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['pt_1'],
                        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=5,
        enactTimeOffSec=5,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',

        f_maturity='2019-10-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )

    assert GetIdAssertProposal(pprops,
                               ref=ref,
                               state='Rejected',
                               partyId='pt_1') is not None


@pytest.mark.skip("WIP")
@pytest.mark.asyncio
async def test_Future_ExpireBeforeClosing_Reject(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        GetIdAssertProposal,
        party_prop_sub,
        CheckFinalProposalState
):
    """
    New Market Proposal Future settlement date
    for the market expires before Closing.
    The proposal should be in Rejected state.
    """
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['pt_1'],
                        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=60,
        enactTimeOffSec=60,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',

        f_maturity='2020-09-17T09:47:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )

    assert GetIdAssertProposal(pprops,
                               ref=ref,
                               state='Rejected',
                               partyId='pt_1') is not None


@pytest.mark.asyncio
async def test_Vote_YN_Proposal_Draw(grpc_stub_trd_data,
                                     NewMarket_Proposal_Chain_Submission,
                                     GetIdAssertProposal,
                                     Vote_Proposal_Chain_Submission,
                                     Vote_Registered_Proposal,
                                     party_prop_sub,
                                     CheckFinalProposalState,
                                     ):
    """
    New Market Proposal has 1 Yes Vote and 1 No Vote.
    Market should be in state Declined, on Enactment.
    """
    ref = conftest.stringRand(15)
    print(ref)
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
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    strm = party_prop_sub(conftest.walletsPubKeys['pt_1'])
    prop_id = GetIdAssertProposal(strm,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    vstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_2'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='Y')
    vstrm1 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_3'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm1,
                                          trader='pt_3',
                                          propID=prop_id,
                                          voteYN='N')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_3',
                                    propID=prop_id,
                                    voteYN='N')
    assert GetIdAssertProposal(strm,
                               ref=ref,
                               state='Declined',
                               partyId='pt_1') is not None


@pytest.mark.asyncio
async def test_Vote_YYN_Proposal_Pass(grpc_stub_trd_data,
                                      NewMarket_Proposal_Chain_Submission,
                                      GetIdAssertProposal,
                                      Vote_Proposal_Chain_Submission,
                                      GetVoteCountForProposalId,
                                      Vote_Registered_Proposal,
                                      CheckFinalProposalState
                                      ):
    """
    New Market Proposal nas 2 Yes Votes and 1 No vote.
    Proposal should be Enacted by the network.
    """
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['pt_1'],
                        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=12,
        enactTimeOffSec=12,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    # time.sleep(3)
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    vstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_2'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='Y')
    vstrm1 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_3'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_3',
                                          propID=prop_id,
                                          voteYN='N')
    assert Vote_Registered_Proposal(vstrm1,
                                    trader='pt_3',
                                    propID=prop_id,
                                    voteYN='N')
    vstrm2 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_1'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_1',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm2,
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
async def test_NewMarketRejectNoStake(grpc_stub_trd_data,
                                      GetIdAssertProposal,
                                      NewMarket_Proposal_Chain_Submission):
    """
    New Market Proposal has been submitted by the party
    that has 0 stake. Proposal should be Rejected.
    """
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['nfg_1'],
                        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader='nfg_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=5,
        enactTimeOffSec=300,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    assert GetIdAssertProposal(pprops,
                               ref=ref,
                               state='Rejected',
                               partyId='nfg_1',
                               reason='InsufficientTokens') is not None


@pytest.mark.asyncio
async def test_NewMarketValidProposal(grpc_stub_trd_data,
                                      GetIdAssertProposal,
                                      party_prop_sub,
                                      NewMarket_Proposal_Chain_Submission):
    """
    New Market Proposal has been submitted and
    Proposal is in state Open.
    """
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_proposals_sub,
        conftest.walletsPubKeys['pt_1'],
        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    assert GetIdAssertProposal(pprops,
                               ref=ref,
                               state='Open',
                               partyId='pt_1') is not None


@pytest.mark.asyncio
async def test_NewMarketVOTEAssetProposal(
        grpc_stub_trd_data, CheckFinalProposalState,
        Vote_Registered_Proposal, GetIdAssertProposal,
        Vote_Proposal_Chain_Submission, party_prop_sub,
        NewMarket_Proposal_Chain_Submission):
    """
    New Market Proposal where Asset = VOTE
    has been submitted and
    Proposal is in state Open.
    It is voted with Yes votes and Enacted.
    """
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_proposals_sub,
        conftest.walletsPubKeys['pt_1'],
        grpc_stub_trd_data)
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
        f_maturity='2020-12-30T22:59:59Z',
        f_asset='VOTE',
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    vstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_2'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_2',
                                    propID=prop_id,
                                    voteYN='Y')
    time.sleep(7)
    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId='pt_1') is not None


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
                         [conftest.proposalStateDict.get('Enacted'),
                          conftest.proposalStateDict.get('Open'),
                          conftest.proposalStateDict.get('Declined'),
                          conftest.proposalStateDict.get('Rejected'),
                          conftest.proposalStateDict.get('Passed')],
                         # gov.Proposal.State.FAILED],
                         indirect=True)
def test_GetAllOfTheProposals(grpc_stub_trd_data, param_req):
    """
    Checks all of the available Proposal states on the Network.
    """
    req = trd.GetProposalsRequest(
    )
    req.selectInState.value = param_req
    resp = grpc_stub_trd_data.GetProposals(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


@pytest.mark.parametrize("param_req",
                         [conftest.proposalStateDict.get('Enacted'),
                          conftest.proposalStateDict.get('Open'),
                          conftest.proposalStateDict.get('Declined'),
                          conftest.proposalStateDict.get('Rejected'),
                          conftest.proposalStateDict.get('Passed')],
                         # gov.Proposal.State.FAILED],
                         indirect=True)
def test_GetNewMarketProposals(grpc_stub_trd_data, param_req):
    """
    Gets all of the NewMarketProposals.
    """
    req = trd.GetNewMarketProposalsRequest(
    )
    req.selectInState.value = param_req
    resp = grpc_stub_trd_data.GetNewMarketProposals(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


def test_GetProposalsByParty(grpc_stub_trd_data):
    """
        Gets all of the Proposals for specific PartyId.
        """
    req = trd.GetProposalsByPartyRequest(
        partyID=conftest.walletsPubKeys['pt_1']
    )
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


def test_GetRejectedProposalsByParty(grpc_stub_trd_data):
    """
        Gets all of the Rejected Proposals for specific PartyId.
        """
    req = trd.GetProposalsByPartyRequest(
        partyID=conftest.walletsPubKeys['nfg_1']
    )
    req.selectInState.value = conftest.proposalStateDict.get('Rejected')
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


def test_GetOpenProposalsByParty(grpc_stub_trd_data):
    """
            Gets all of the Open Proposals for specific PartyId.
            """
    req = trd.GetProposalsByPartyRequest(
        partyID=conftest.walletsPubKeys['pt_1']
    )
    req.selectInState.value = conftest.proposalStateDict.get('Open')
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


def test_GetVotesByParty(grpc_stub_trd_data):
    """
                Gets all of the Votes for the specific party.
                """
    req = trd.GetVotesByPartyRequest(
        partyID=conftest.walletsPubKeys['pt_3']
    )
    resp = grpc_stub_trd_data.GetVotesByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['votes']) > 0


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1835")
@pytest.mark.asyncio
async def test_NewMarketCustomTickSizeOrder(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetIdAssertProposal,
        Vote_Proposal_Chain_Submission,
        Limit_Order_Submit,
        CheckOrderOnStream):
    """
    Submits New Market Proposal with tickSize = 5.
    Proposal is Enacted and can be traded on with
    the correct tickSize.
    """
    ref = conftest.stringRand(15)
    print(ref)
    loop = asyncio.get_event_loop()
    pprops = await loop.run_in_executor(
        _executor,
        party_proposals_sub,
        conftest.walletsPubKeys['pt_1'],
        grpc_stub_trd_data)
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
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    vstrm = await loop.run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_2'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Enacted',
                                  partyId='pt_1')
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
                                      GetIdAssertProposal,
                                      party_prop_sub,
                                      NewMarket_Proposal_Chain_Submission):
    """
    New Market Proposal has been submitted by the party
    that has single token. Proposal is Open vor Voting..
    """
    ref = conftest.stringRand(15)
    print(ref)
    loop = asyncio.get_event_loop()
    pprops = await loop.run_in_executor(_executor,
                                        party_proposals_sub,
                                        conftest.walletsPubKeys['stok_1'],
                                        grpc_stub_trd_data)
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
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    assert GetIdAssertProposal(pprops,
                               ref=ref,
                               state='Open',
                               partyId='stok_1') is not None


@pytest.mark.asyncio
async def test_Vote_Y_SmallHolder(grpc_stub_trd_data,
                                  NewMarket_Proposal_Chain_Submission,
                                  GetIdAssertProposal,
                                  Vote_Proposal_Chain_Submission,
                                  CheckFinalProposalState,
                                  Vote_Registered_Proposal
                                  ):
    """
    New Market Proposal has 6 Yes Vote from small token
    funds holders. Market should be Enacted.
    """
    ref = conftest.stringRand(15)
    print(ref)
    loop = asyncio.get_event_loop()
    pprops = await loop.run_in_executor(_executor,
                                        party_proposals_sub,
                                        conftest.walletsPubKeys['pt_1'],
                                        grpc_stub_trd_data)

    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,

        tickSize=1,
        closeTimeOffSec=30,
        enactTimeOffSec=30,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )

    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    votersList = [('pt_7', 'Y'), ('pt_8', 'Y'), ('pt_9', 'Y'),
                  ('pt_10', 'Y'), ('pt_11', 'Y'), ('pt_12', 'Y')]
    for vote in votersList:
        vstrm = await loop.run_in_executor(
            _executor,
            party_votes_sub,
            conftest.walletsPubKeys[vote[0]],
            grpc_stub_trd_data)
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(vstrm,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])
    assert CheckFinalProposalState(
        ref=ref,
        state='Enacted',
        partyId='pt_1') is not None


@pytest.mark.asyncio
async def test_Vote_Y_Medium_N_SmallHolder(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetIdAssertProposal,
        Vote_Proposal_Chain_Submission,
        CheckFinalProposalState,
        party_prop_sub,
        Vote_Registered_Proposal
):
    """
    New Market Proposal has 3 No Vote from small token
    funds holders and 3 Yes Votes from medium size holders.
    Market should be Enacted.
    """
    ref = conftest.stringRand(15)
    print(ref)
    loop = asyncio.get_event_loop()
    pprops = await loop.run_in_executor(
        _executor,
        party_proposals_sub,
        conftest.walletsPubKeys['pt_1'],
        grpc_stub_trd_data)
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
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    votersList = [('pt_8', 'N'), ('pt_9', 'N'),
                  ('pt_13', 'Y'), ('pt_14', 'Y'), ('pt_15', 'Y')]
    for vote in votersList:
        vstrm = await loop.run_in_executor(
            _executor,
            party_votes_sub,
            conftest.walletsPubKeys[vote[0]],
            grpc_stub_trd_data)
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(vstrm,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])

    assert CheckFinalProposalState(
        ref=ref,
        state='Enacted',
        partyId='pt_1') is not None


@pytest.mark.asyncio
async def test_Vote_TopUpSmallDuringVote(
        grpc_stub_trd_data,
        grpc_stub_trd,
        NewMarket_Proposal_Chain_Submission,
        GetIdAssertProposal,
        Vote_Proposal_Chain_Submission,
        wallet_create_auth,
        GetAccBalance,
        Vote_Registered_Proposal,
        GetPartyAccountBal,
        DepositAsset,
        CheckFinalProposalState
):
    """
    New Market Proposal has 3 Yes Votes from small amount token
    holders. VOTE accounts from those holders are topped up during
    before voting closes.
    Market should be Enacted.
    """
    ref = conftest.stringRand(15)
    print(ref)
    loop = asyncio.get_event_loop()
    pprops = await loop.run_in_executor(
        _executor,
        party_proposals_sub,
        conftest.walletsPubKeys['pt_16'],
        grpc_stub_trd_data)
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
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_16')
    votersList = [('pt_7', 'Y'), ('pt_8', 'Y'), ('pt_9', 'Y'),
                  ]
    for vote in votersList:
        vstrm = await loop.run_in_executor(
            _executor,
            party_votes_sub,
            conftest.walletsPubKeys[vote[0]],
            grpc_stub_trd_data)
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(vstrm,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])
    for trader in ['pt_7', 'pt_8', 'pt_9']:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=conftest.walletsPubKeys[trader],
                     assetId='VOTE',
                     amount=200)
    votersList = [('pt_13', 'N'), ('pt_14', 'N'), ('pt_15', 'N'),
                  ]
    for vote in votersList:
        vstrm = await loop.run_in_executor(
            _executor,
            party_votes_sub,
            conftest.walletsPubKeys[vote[0]],
            grpc_stub_trd_data)
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(vstrm,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])

    assert CheckFinalProposalState(
        ref=ref,
        state='Enacted',
        partyId='pt_16') is not None


@pytest.mark.asyncio
async def test_Vote_YN_NoFunds_Proposal(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetIdAssertProposal,
        Vote_Proposal_Chain_Submission,
        CheckFinalProposalState,
        Vote_Registered_Proposal
):
    """
    New Market Proposal has 1 Yes Vote and 1 No Vote.
    It also has a 1 Yes Vote of the trader with no funds.
    Market should be in state Declined, on Enactment.
    """
    ref = conftest.stringRand(15)
    print(ref)
    loop = asyncio.get_event_loop()
    pprops = await loop.run_in_executor(
        _executor,
        party_proposals_sub,
        conftest.walletsPubKeys['pt_1'],
        grpc_stub_trd_data)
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
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    votersList = [('pt_2', 'Y'), ('pt_3', 'N')]
    for vote in votersList:
        vstrm = await loop.run_in_executor(
            _executor,
            party_votes_sub,
            conftest.walletsPubKeys[vote[0]],
            grpc_stub_trd_data)
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(vstrm,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])
    vstrm = await loop.run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['nfg_1'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='nfg_1',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='nfg_1',
                                    propID=prop_id,
                                    voteYN='Y') is False

    assert CheckFinalProposalState(
        ref=ref,
        state='Declined',
        partyId='pt_1') is not None


def test_NewMarketInvalidParty(NewMarket_Proposal_Chain_Submission,
                               GetIdAssertProposal,
                               grpc_stub_trd_data):
    """
    Submits New Market Proposal with Invalid Party.
    Proposal is Rejected.
    """
    ref = conftest.stringRand(15)
    print(ref)

    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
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
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    time.sleep(4)
    req = trd.GetProposalByReferenceRequest(Reference=ref)
    with pytest.raises(ValueError) as e_info:
        try:
            grpc_stub_trd_data.GetProposalByReference(req)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
    assert 'proposal not found' in str(e_info.value)


def test_InvalidEnactTime(grpc_stub_trd_data,
                          Exception_NewMarket_Proposal):
    """
    Submits New Market Proposal where closingTime is
    greater than enactmentTime.
    Proposal is Rejected.
    """
    ref = conftest.stringRand(15)
    print(ref)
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
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )


def test_SameBaseQuote_Reject(grpc_stub_trd_data, CheckFinalProposalState,
                              NewMarket_Proposal_Chain_Submission):
    """
    Submits New Market Proposal where quote and base
    instrument names are the same.
    Proposal is Rejected.
    """
    ref = conftest.stringRand(15)
    print(ref)

    NewMarket_Proposal_Chain_Submission(
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='BTC',
        ins_quote='BTC',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    time.sleep(4)
    assert CheckFinalProposalState(
        ref=ref,
        state='Rejected',
        partyId='pt_1',
        rejectReason='InvalidInstrumentSecurity') is not None


def test_InvalidFutureMaturity_Reject(grpc_stub_trd_data,
                                      CheckFinalProposalState,
                                      NewMarket_Proposal_Chain_Submission):
    """
       Submits New Market Proposal where future maturity
       date is not the correct format.
       Proposal is Rejected.
       """
    ref = conftest.stringRand(15)
    print(ref)

    NewMarket_Proposal_Chain_Submission(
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
        f_maturity='2021-30-12T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    time.sleep(4)
    assert CheckFinalProposalState(
        ref=ref,
        state='Rejected',
        partyId='pt_1',
        rejectReason='InvalidFutureTimestamp') is not None


def test_NoProduct_Reject(grpc_stub_trd_data,
                          CheckFinalProposalState,
                          NewMarket_Proposal_Chain_Submission):
    """
       Submits New Market Proposal where product
       is not specified.
       Proposal is Rejected.
       """

    ref = conftest.stringRand(15)
    print(ref)

    NewMarket_Proposal_Chain_Submission(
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
        f_maturity='2021-30-12T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5, product='None'
    )
    time.sleep(4)
    assert CheckFinalProposalState(
        ref=ref,
        state='Rejected',
        partyId='pt_1',
        rejectReason='NoProduct') is not None


def test_NoTradingMode_Reject(grpc_stub_trd_data,
                              CheckFinalProposalState,
                              NewMarket_Proposal_Chain_Submission):
    """
       Submits New Market Proposal where trading mode
       is not specified.
       Proposal is Rejected.
       """

    ref = conftest.stringRand(15)
    print(ref)

    NewMarket_Proposal_Chain_Submission(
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
        f_maturity='2021-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5, tmode='None'
    )
    time.sleep(4)
    assert CheckFinalProposalState(
        ref=ref,
        state='Rejected',
        partyId='pt_1',
        rejectReason='NoTradingMode') is not None


def test_IdenticalTimestamps_Reject(grpc_stub_trd_data,
                                    CheckFinalProposalState,
                                    Exception_NewMarket_Proposal):
    """
    Submits New Market Proposal Closing and Enactment
    timestamps are valid, but all the same.
    Proposal is Rejected.
    """
    ref = conftest.stringRand(15)
    print(ref)

    Exception_NewMarket_Proposal(
        trader='pt_1',
        errMsg='failed to prepare a proposal',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=45,
        enactTimeOffSec=45,
        validTimeOffSec=45,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='BTC',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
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
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_1'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_1',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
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
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_2'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_2',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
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
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_3'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_3',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='N'), "Vote N not received"
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_3',
                                    propID=pytest.ProposalID_Open,
                                    voteYN='N')
    assert CheckVoteForProposalId('pt_3',
                                  pytest.ProposalID_Open,
                                  'no')


@pytest.mark.asyncio
async def test_Vote_No_Stake_OpenProposal(
        CheckVoteForProposalId,
        Vote_Proposal_Chain_Submission,
        grpc_stub_trd_data):
    """
    PartyId with no stake votes No and Yes on an Open New Market Proposal.
    Vote is rejected.
    """
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['nfg_1'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='nfg_1',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='N') is False
    time.sleep(2)
    assert not CheckVoteForProposalId('nfg_1',
                                      pytest.ProposalID_Open,
                                      'no')

    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['nfg_1'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='nfg_1',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y') is False
    time.sleep(2)
    assert not CheckVoteForProposalId('nfg_1',
                                      pytest.ProposalID_Open,
                                      'yes')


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
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['nfg_1'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='nfg_1',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='N') is False
    pubKey = wallet_create_auth('nfg_1', conftest.good_pass)
    DepositAsset(partyId='nfg_1',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    # AddWalletFunds('nfg_1', 1000)
    time.sleep(2)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='nfg_1',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='nfg_1',
                                    propID=pytest.ProposalID_Open,
                                    voteYN='Y')
    time.sleep(2)
    assert CheckVoteForProposalId('nfg_1',
                                  pytest.ProposalID_Open,
                                  'yes')


@pytest.mark.asyncio
async def test_VoteRejectProposal(
        CheckVoteForProposalId,
        Vote_Proposal_Chain_Submission,
        grpc_stub_trd_data,
        Vote_Registered_Proposal):
    """
    Vote is submitted on Rejected Proposal.
    Vote is not included in total count.
    """
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_4'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Rejected,
                                          voteYN='N')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_4',
                                    propID=pytest.ProposalID_Rejected,
                                    voteYN='Y') is False
    time.sleep(2)
    assert not CheckVoteForProposalId('pt_4',
                                      pytest.ProposalID_Rejected,
                                      'no')


@pytest.mark.asyncio
async def test_VotePassedProposal(CheckVoteForProposalId,
                                  Vote_Proposal_Chain_Submission,
                                  Vote_Registered_Proposal,
                                  grpc_stub_trd_data):
    """
    Vote is submitted on Passed Proposal.
    Vote is not included in total count.
    """
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_4'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Passed,
                                          voteYN='N')
    assert not Vote_Registered_Proposal(vstrm,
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
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_4'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_4',
                                    propID=pytest.ProposalID_Open,
                                    voteYN='Y')
    time.sleep(2)
    assert CheckVoteForProposalId('pt_4',
                                  pytest.ProposalID_Open,
                                  'yes')
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='N')
    assert Vote_Registered_Proposal(vstrm,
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
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_5'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_5',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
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
    req = trd.GetProposalByIDRequest(proposalID=invPropId)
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
                                 Vote_Proposal_Chain_Submission,
                                 Vote_Registered_Proposal,
                                 grpc_stub_trd_data):
    """
    Vote has been cast on the Proposal that has already been
    Enacted. Vote is disregarded.
    """
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_4'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Enacted,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_4',
                                    propID=pytest.ProposalID_Enacted,
                                    voteYN='Y') is False
    time.sleep(2)
    assert not CheckVoteForProposalId('pt_4',
                                      pytest.ProposalID_Enacted,
                                      'yes')


@pytest.mark.asyncio
async def test_VoteDeclinedMarket(CheckVoteForProposalId,
                                  Vote_Proposal_Chain_Submission,
                                  Vote_Registered_Proposal,
                                  grpc_stub_trd_data):
    """
    Vote has been cast on the Proposal that has already been
    Declined. Vote is disregarded.
    """
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_5'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_5',
                                          propID=pytest.ProposalID_Declined,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_5',
                                    propID=pytest.ProposalID_Declined,
                                    voteYN='Y') is False
    time.sleep(2)
    assert not CheckVoteForProposalId('pt_5',
                                      pytest.ProposalID_Declined,
                                      'yes')


@pytest.mark.asyncio
async def test_Vote_Y_TaintedKey(CheckVoteForProposalId,
                                 Vote_Proposal_Chain_Submission,
                                 Vote_Registered_Proposal,
                                 grpc_stub_trd_data):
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
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_6'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='pt_6',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='pt_6',
                                    propID=pytest.ProposalID_Open,
                                    voteYN='Y') is False
    time.sleep(4)
    assert not CheckVoteForProposalId('pt_6',
                                      pytest.ProposalID_Open,
                                      'yes')


@pytest.mark.asyncio
async def test_SubmitProposalVote_Y_TaintKey(
        wallet_create_auth, GetIdAssertProposal, CheckVoteForProposalId,
        CheckFinalProposalState, DepositAsset, Vote_Proposal_Chain_Submission,
        NewMarket_Proposal_Chain_Submission, Vote_Registered_Proposal,
        grpc_stub_trd_data):
    """
    Votes Yes on an Open New Market Proposal,
    User  taints the key in the wallet.
    Proposal is Enacted
    """
    ruser = conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser,
                                conftest.good_pass)
    print(pubKey)
    DepositAsset(partyId=ruser,
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=1000)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys[ruser],
                        grpc_stub_trd_data)
    ref = conftest.stringRand(15)
    print(ref)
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
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(stream=pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId=ruser)
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys[ruser],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=ruser,
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader=ruser,
                                    propID=prop_id,
                                    voteYN='Y') is True
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login(ruser, conftest.good_pass)
    assert r.status_code == 200
    wcli.taintkey(conftest.walletsPubKeys[ruser],
                  conftest.good_pass)
    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId=ruser) is not None


@pytest.mark.asyncio
async def test_NewMarketClosedProposal(grpc_stub_trd_data,
                                       GetIdAssertProposal,
                                       CheckFinalProposalState,
                                       NewMarket_Proposal_Chain_Submission):
    """
    New Market Proposal has Closed without any Votes.
    The Proposal is Declined.
    """
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=5,
        enactTimeOffSec=86400,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/NOV20',
        ins_name='NOV 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-11-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    time.sleep(5)
    assert CheckFinalProposalState(
        ref=ref,
        state='Declined',
        partyId='pt_1') is not None


def test_SubmitEnactedGTCOrder(CheckOrderOnStream,
                               Limit_Order_Submit,
                               DepositAsset):
    """
    A Limit order has been submitted on a newly Enacted market.
    """
    DepositAsset(partyId='pt_2',
                 pubKey=conftest.walletsPubKeys['pt_2'],
                 assetId=pytest.VUSD_ID,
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


def test_SubmitUnEnactedMarketGTCOrder(CheckOrderOnStream, Limit_Order_Submit):
    """
    A Limit order has been submitted on a Declined, Open,
    Rejected, Passed proposal market.
    Order is Rejected with Invalid Market Id.
    """
    for val in testpropMarkets.values():
        ord_ref_1 = Limit_Order_Submit(market=val,
                                       size=21,
                                       price=22,
                                       side='Buy',
                                       trader='pt_2',
                                       tforce='GTC')
        assert CheckOrderOnStream(market=val,
                                  trader='pt_2',
                                  size=21,
                                  price=22, status='Rejected',
                                  ordRef=ord_ref_1,
                                  reason='InvalidMarketId',
                                  tforce='GTC',
                                  ordtype='Limit') is not None


@pytest.mark.asyncio
async def test_FiftyYesVoteProposal(grpc_stub_trd_data,
                                    GetIdAssertProposal,
                                    NewMarket_Proposal_Chain_Submission,
                                    Vote_Proposal_Chain_Submission,
                                    Vote_Registered_Proposal,
                                    wallet_create_auth,
                                    grpc_stub_trd,
                                    GetVoteCountForProposalId,
                                    DepositAsset,
                                    party_prop_sub
                                    ):
    """
    New Market Proposal has been submitted and
    Proposal is in state Open. 50 of
    Yes Votes have been casted.
    """
    for i in range(50):
        voters.add(conftest.stringRand(10))
    for voter in voters:
        pubKey = wallet_create_auth(voter, conftest.good_pass)
        DepositAsset(partyId=voter,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['pt_1'],
                        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=240,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    propId = GetIdAssertProposal(pprops,
                                 ref=ref,
                                 state='Open',
                                 partyId='pt_1')
    pvotes = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        proposal_votes_sub,
                        propId,
                        grpc_stub_trd_data)
    for voter in voters:
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=voter,
                                              propID=propId,
                                              voteYN='Y')
        assert Vote_Registered_Proposal(pvotes,
                                        trader=voter,
                                        propID=propId,
                                        voteYN='Y')
    assert GetVoteCountForProposalId(propId=propId,
                                     vote='yes') == 50
    assert GetVoteCountForProposalId(propId=propId,
                                     vote='no') == 0


@pytest.mark.asyncio
async def test_Vote_WithdrawAllDuringVote(
        grpc_stub_trd_data,
        grpc_stub_trd,
        NewMarket_Proposal_Chain_Submission,
        GetIdAssertProposal,
        Vote_Proposal_Chain_Submission,
        wallet_create_auth,
        GetAccBalance,
        Vote_Registered_Proposal,
        GetPartyAccountBal,
        WithdrawAsset, DepositAsset,
        CheckFinalProposalState
):
    """
    New Market Proposal has 3 Yes Votes from token
    holders. VOTE balance from those holders have gone to 0 during
    before voting closes.
    Market should be Declined.
    """
    l_traders = ['lt_1', 'lt_2', 'lt_3']
    for trader in l_traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=100)
    ref = conftest.stringRand(15)
    print(ref)
    loop = asyncio.get_event_loop()
    pprops = await loop.run_in_executor(
        _executor,
        party_proposals_sub,
        conftest.walletsPubKeys['pt_16'],
        grpc_stub_trd_data)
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
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_16')
    votersList = [('lt_1', 'Y'), ('lt_2', 'Y'), ('lt_3', 'Y'),
                  ]
    for vote in votersList:
        vstrm = await loop.run_in_executor(
            _executor,
            party_votes_sub,
            conftest.walletsPubKeys[vote[0]],
            grpc_stub_trd_data)
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(vstrm,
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
async def test_WithdrawYesVotesFundsDuringVote(
        grpc_stub_trd_data,
        grpc_stub_trd,
        NewMarket_Proposal_Chain_Submission,
        GetIdAssertProposal,
        Vote_Proposal_Chain_Submission,
        wallet_create_auth,
        GetAccBalance,
        Vote_Registered_Proposal,
        GetPartyAccountBal,
        WithdrawAsset, DepositAsset,
        CheckFinalProposalState
):
    """
    New Market Proposal has 6 Yes Votes from token
    holders. It has also 3 No Votes from token holders.
    VOTE balance from 2 Yes votes holders
    have gone to 0 during before voting closes.
    Market should be Enacted.
    """
    l_traders = ['lt_10', 'lt_20', 'lt_30', 'lt_4', 'lt_5', 'lt_6',
                 'lt_7', 'lt_8', 'lt_9']
    for trader in l_traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=100)
    ref = conftest.stringRand(15)
    print(ref)
    loop = asyncio.get_event_loop()
    pprops = await loop.run_in_executor(
        _executor,
        party_proposals_sub,
        conftest.walletsPubKeys['pt_16'],
        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader='pt_16',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=50,
        enactTimeOffSec=50,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5
    )
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_16')
    votersList = [('lt_10', 'Y'), ('lt_20', 'Y'), ('lt_30', 'Y'),
                  ('lt_4', 'Y'), ('lt_5', 'Y'), ('lt_6', 'Y'),
                  ('lt_7', 'N'), ('lt_8', 'N'), ('lt_9', 'N')]
    for vote in votersList:
        vstrm = await loop.run_in_executor(
            _executor,
            party_votes_sub,
            conftest.walletsPubKeys[vote[0]],
            grpc_stub_trd_data)
        assert Vote_Proposal_Chain_Submission(None,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1])
        assert Vote_Registered_Proposal(vstrm,
                                        trader=vote[0],
                                        propID=prop_id,
                                        voteYN=vote[1])
    time.sleep(30)
    for trader in ['lt_10', 'lt_20']:
        WithdrawAsset(trader=trader,
                      assetId='VOTE',
                      amount=100)
    assert CheckFinalProposalState(
        ref=ref,
        state='Enacted',
        partyId='pt_16') is not None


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
                print(prop['terms']['change']['metadata'])
                assert all(a == b for a, b in zip(
                    ['asset_class:fx/crypto', 'product:futures'],
                    prop['terms']['change']['metadata']))
            else:
                print(prop['terms']['change'])

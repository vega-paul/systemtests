import grpc
import json
import pytest
import asyncio
import time

from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from concurrent.futures import ThreadPoolExecutor

import conftest
import exceptionHandler
from proto import (
    vega
)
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
            'ProposalID_Rejected': None
            }


voters = set()
global testpropMarkets
testpropMarkets = {}
tradersTokenBal = {}
_executor = ThreadPoolExecutor(2)


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                GetAccBalance,
                                GenNewKeyAddFunds,
                                traders=['pt_1',
                                         'pt_2',
                                         'pt_3',
                                         'pt_4',
                                         'pt_5',
                                         'pt_6']):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(pubKey)
        if exist_key.json()["key"].get('tainted'):
            print("Tainted key for trader: ", trader,
                  pubKey)
            GenNewKeyAddFunds(trader, 1000)
        else:
            req = trd.NotifyTraderAccountRequest(
                notif=vega.NotifyTraderAccount(traderID=pubKey, amount=1000)
            )
            response = grpc_stub_trd.NotifyTraderAccount(req)
            assert response.submitted
            conftest.walletsPubKeys[trader] = pubKey
        tradersTokenBal[pubKey] = GetAccBalance(
            market="!", trader=trader, asset="VOTE"
        )

        print(trader, " - ", conftest.walletsPubKeys[trader])
    pubKey = wallet_create_auth('nfg_1', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=pubKey, amount=0)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['nfg_1'] = pubKey
    print('nfg_1', " - ", pubKey)
    tradersTokenBal[pubKey] = GetAccBalance(
        market="!", trader='nfg_1', asset="VOTE"
    )
    print(tradersTokenBal)


@pytest.fixture(scope='module', autouse=True)
def setup_SmallerTokenAccounts(grpc_stub_trd,
                               wallet_create_auth,
                               GetAccBalance,
                               GenNewKeyAddFunds,
                               traders=['pt_7',
                                        'pt_8',
                                        'pt_9',
                                        'pt_10',
                                        'pt_11',
                                        'pt_12']):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(pubKey)
        if exist_key.json()["key"].get('tainted'):
            print("Tainted key for trader: ", trader,
                  pubKey)
            GenNewKeyAddFunds(trader, 1)
        else:
            req = trd.NotifyTraderAccountRequest(
                notif=vega.NotifyTraderAccount(traderID=pubKey, amount=1)
            )
            response = grpc_stub_trd.NotifyTraderAccount(req)
            assert response.submitted
            conftest.walletsPubKeys[trader] = pubKey
        tradersTokenBal[pubKey] = GetAccBalance(
            market="!", trader=trader, asset="VOTE"
        )

        print(trader, " - ", conftest.walletsPubKeys[trader])
    pubKey = wallet_create_auth('stok_1', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=pubKey, amount=1)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['stok_1'] = pubKey
    print('stok_1', " - ", pubKey)
    tradersTokenBal[pubKey] = GetAccBalance(
        market="!", trader='stok_1', asset="VOTE"
    )
    print(tradersTokenBal)


@pytest.fixture(scope='module', autouse=True)
def setup_MediumTokenAccounts(grpc_stub_trd,
                              wallet_create_auth,
                              GetAccBalance,
                              GenNewKeyAddFunds,
                              traders=['pt_13',
                                       'pt_14',
                                       'pt_15',
                                       'pt_16',
                                       'pt_17',
                                       'pt_18']):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(pubKey)
        if exist_key.json()["key"].get('tainted'):
            print("Tainted key for trader: ", trader,
                  pubKey)
            GenNewKeyAddFunds(trader, 100)
        else:
            req = trd.NotifyTraderAccountRequest(
                notif=vega.NotifyTraderAccount(traderID=pubKey, amount=100)
            )
            response = grpc_stub_trd.NotifyTraderAccount(req)
            assert response.submitted
            conftest.walletsPubKeys[trader] = pubKey
        tradersTokenBal[pubKey] = GetAccBalance(
            market="!", trader=trader, asset="VOTE"
        )

        print(trader, " - ", conftest.walletsPubKeys[trader])

    print(tradersTokenBal)


'''
Setup 3 NewMarket Proposals in State: OPEN, DECLINED
and ENACTED
'''


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=120)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=20)


# @pytest.fixture(scope='module')
# async def party_prop_sub(grpc_stub_trd_data):
#     # run blocking function in another thread,
#     # and wait for it's result:
#     loop = asyncio.get_event_loop()
#     await loop.run_in_executor(_executor,
#                                hello)


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def create_Test_Proposals(grpc_stub_trd_data,
                                NewMarket_Proposal_Chain_Submission,
                                Vote_Proposal_Chain_Submission,
                                GetIdAssertProposal
                                ):
    pass
    # OPEN
    ref = conftest.stringRand(15)
    print(ref)
    mrktOpen = conftest.stringRand(25)

    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['pt_1'],
                        grpc_stub_trd_data)

    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=mrktOpen,
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(5)
    print(pprops)
    print(dir(pprops))

    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId='pt_1')
    # print(prop_id)
    # print(dir(prop_id))
    pytest.MarketID_Open = mrktOpen
    pytest.ProposalID_Open = prop_id

    # ENACTED
    ref = conftest.stringRand(15)
    mrktId = conftest.stringRand(25)
    print(ref)
    # pprops = await loop.run_in_executor(_executor,
    #                                     party_proposals_sub,
    #                                     conftest.walletsPubKeys['pt_1'],
    #                                     grpc_stub_trd_data)

    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=mrktId,
        tickSize=1,
        closeTimeOffSec=15,
        enactTimeOffSec=15,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(4)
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

    # pprops = await loop.run_in_executor(_executor,
    #                                     party_proposals_sub,
    #                                     conftest.walletsPubKeys['pt_1'],
    #                                     grpc_stub_trd_data)

    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    # time.sleep(6)
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Enacted',
                                  partyId='pt_1')
    # pytest.MarketID_Enacted = mrktId
    pytest.MarketID_Enacted = prop_id
    pytest.ProposalID_Enacted = prop_id
    #
    # DECLINED
    ref = conftest.stringRand(15)
    print(ref)
    mrktId_dec = conftest.stringRand(25)
    # pprops = await loop.run_in_executor(_executor,
    #                                     party_proposals_sub,
    #                                     conftest.walletsPubKeys['pt_1'],
    #                                     grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=mrktId_dec,
        tickSize=1,
        closeTimeOffSec=15,
        enactTimeOffSec=15,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(2)
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    # pprops = await loop.run_in_executor(_executor,
    #                                     party_proposals_sub,
    #                                     conftest.walletsPubKeys['pt_1'],
    #                                     grpc_stub_trd_data)
    vstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_2'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='N')
    # time.sleep(6)
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Declined',
                                  partyId='pt_1')
    pytest.MarketID_Declined = mrktId_dec
    pytest.ProposalID_Declined = prop_id

    # PASSED
    ref = conftest.stringRand(15)
    print(ref)
    # pprops = await loop.run_in_executor(_executor,
    #                                     party_proposals_sub,
    #                                     conftest.walletsPubKeys['pt_1'],
    #                                     grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=50000,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(3)
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    # pprops = await loop.run_in_executor(_executor,
    #                                     party_proposals_sub,
    #                                     conftest.walletsPubKeys['pt_1'],
    #                                     grpc_stub_trd_data)
    vstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_2'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    # time.sleep(6)
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Passed',
                                  partyId='pt_1'
                                  )
    pytest.MarketID_Passed = mrktId_dec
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
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=3,
        enactTimeOffSec=300,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=130000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(4)
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Rejected',
                                  partyId='nfg_1')
    pytest.MarketID_Rejected = mrktId_dec
    pytest.ProposalID_Rejected = prop_id

    global testpropMarkets
    testpropMarkets = {'Declined': pytest.MarketID_Declined,
                       'Open': pytest.MarketID_Open,
                       'Passed': pytest.MarketID_Passed,
                       'Rejected': pytest.MarketID_Rejected}


'''
New Market is proposed - Single No Vote
sets the state to Declined
'''


@pytest.mark.asyncio
async def test_Vote_N_Decline(grpc_stub_trd_data,
                              NewMarket_Proposal_Chain_Submission,
                              Vote_Proposal_Chain_Submission,
                              GetIdAssertProposal
                              ):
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
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=10,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(3)
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='pt_1')
    # pprops = await loop.run_in_executor(_executor,
    #                                     party_proposals_sub,
    #                                     conftest.walletsPubKeys['pt_1'],
    #                                     grpc_stub_trd_data)
    vstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_2'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='N')

    GetIdAssertProposal(pprops,
                        ref=ref,
                        state='Declined',
                        partyId='pt_1')


'''
New Market Proposal has 1 Yes Vote and can be Enacted.
As Future settlement date for the market is in the past
the proposal should be in FAILED state on Enactement.
'''


@pytest.mark.asyncio
async def test_Vote_Y_Enacted_Fail(grpc_stub_trd_data,
                                   NewMarket_Proposal_Chain_Submission,
                                   Vote_Proposal_Chain_Submission,
                                   GetIdAssertProposal,
                                   CheckFinalProposalState
                                   ):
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
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=5,
        enactTimeOffSec=5,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2019-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(3)
    assert GetIdAssertProposal(pprops,
                               ref=ref,
                               state='Rejected',
                               partyId='pt_1') is not None
    CheckFinalProposalState(ref=ref,
                            state='REJECTED',
                            partyId='pt_1')


'''
New Market Proposal has 1 Yes Vote and 1 No Vote.
Market should be in state Declined, on Enactment.
'''


@pytest.mark.f
@pytest.mark.asyncio
async def test_Vote_YN_Proposal_Draw(grpc_stub_trd_data,
                                     NewMarket_Proposal_Chain_Submission,
                                     GetIdAssertProposal,
                                     Vote_Proposal_Chain_Submission,
                                     CheckFinalProposalState,
                                     ):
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
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=10,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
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
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_2',
                                          propID=prop_id,
                                          voteYN='Y') is True
    vstrm1 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_3'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm1,
                                          trader='pt_3',
                                          propID=prop_id,
                                          voteYN='N') is True
    time.sleep(12)
    CheckFinalProposalState(ref=ref,
                            state='Declined',
                            partyId='pt_1')


'''
New Market Proposal nas 2 Yes Votes and 1 No vote.
Proposal should be Enacted by the network.
'''


@pytest.mark.asyncio
async def test_Vote_YYN_Proposal_Pass(grpc_stub_trd_data,
                                      NewMarket_Proposal_Chain_Submission,
                                      GetIdAssertProposal,
                                      Vote_Proposal_Chain_Submission,
                                      GetVoteCountForProposalId,
                                      CheckFinalProposalState
                                      ):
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
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=12,
        enactTimeOffSec=12,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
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
    assert Vote_Proposal_Chain_Submission(vstrm,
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
    vstrm2 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_votes_sub,
                        conftest.walletsPubKeys['pt_1'],
                        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm2,
                                          trader='pt_1',
                                          propID=prop_id,
                                          voteYN='Y')
    time.sleep(12)
    assert GetVoteCountForProposalId(prop_id,
                                     'yes') == 2
    assert GetVoteCountForProposalId(prop_id,
                                     'no') == 1
    CheckFinalProposalState(ref=ref,
                            state='Enacted',
                            partyId='pt_1')


'''
New Market Proposal has been submitted by the party
that has 0 stake. Proposal should be Rejected.
'''


@pytest.mark.asyncio
async def test_NewMarketRejectNoStake(grpc_stub_trd_data,
                                      GetIdAssertProposal,
                                      NewMarket_Proposal_Chain_Submission):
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
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=3,
        enactTimeOffSec=300,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=130000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(4)
    GetIdAssertProposal(pprops,
                        ref=ref,
                        state='Rejected',
                        partyId='nfg_1')


'''
New Market Proposal has been submitted and
Proposal is in state Open.
'''


@pytest.mark.asyncio
async def test_NewMarketValidProposal(grpc_stub_trd_data,
                                      GetIdAssertProposal,
                                      NewMarket_Proposal_Chain_Submission):
    ref = conftest.stringRand(15)
    print(ref)
    loop = asyncio.get_event_loop()
    pprops = await loop.run_in_executor(
        _executor,
        party_proposals_sub,
        conftest.walletsPubKeys['pt_1'],
        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(4)
    GetIdAssertProposal(pprops,
                        ref=ref,
                        state='Open',
                        partyId='pt_1')


'''
Returns all of the Proposals on the Network.
'''


def test_GetAllProposals(grpc_stub_trd_data):
    gpe = Empty()
    resp = grpc_stub_trd_data.GetProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


'''
Checks all of the available Proposal states on the Network.
'''


@pytest.mark.parametrize("param_req",
                         [conftest.proposalStateDict.get('Enacted'),
                          conftest.proposalStateDict.get('Open'),
                          conftest.proposalStateDict.get('Declined'),
                          conftest.proposalStateDict.get('Rejected'),
                          conftest.proposalStateDict.get('Passed')],
                         # gov.Proposal.State.FAILED],
                         indirect=True)
def test_GetAllOfTheProposals(grpc_stub_trd_data, param_req):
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
    req = trd.GetNewMarketProposalsRequest(
    )
    req.selectInState.value = param_req
    resp = grpc_stub_trd_data.GetNewMarketProposals(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


def test_GetProposalsByParty(grpc_stub_trd_data):
    req = trd.GetProposalsByPartyRequest(
        partyID=conftest.walletsPubKeys['pt_1']
    )
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


def test_GetRejectedProposalsByParty(grpc_stub_trd_data):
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
    req = trd.GetVotesByPartyRequest(
        partyID=conftest.walletsPubKeys['pt_3']
    )
    resp = grpc_stub_trd_data.GetVotesByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['votes']) > 0


'''
Submits New Market Proposal with tickSize = 5.
Proposal is Enacted and can be traded on with
the correct tickSize.
'''


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1835")
@pytest.mark.asyncio
async def test_NewMarketCustomTickSizeOrder(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetIdAssertProposal,
        Vote_Proposal_Chain_Submission,
        Limit_Order_Submit,
        CheckOrderOnStream):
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
        marketId=conftest.stringRand(25),
        tickSize=5,
        closeTimeOffSec=5,
        enactTimeOffSec=5,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(5)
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
    # time.sleep(10)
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


'''
New Market Proposal has been submitted by the party
that has single token. Proposal is Open vor Voting..
'''


@pytest.mark.asyncio
async def test_NewMarketOpenSingleTok(grpc_stub_trd_data,
                                      GetIdAssertProposal,
                                      NewMarket_Proposal_Chain_Submission):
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
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=5,
        enactTimeOffSec=5,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=130000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(5)
    GetIdAssertProposal(pprops,
                        ref=ref,
                        state='Open',
                        partyId='stok_1')


'''
New Market Proposal has 6 Yes Vote from small token
funds holders. Market should be Enacted.
'''


@pytest.mark.small
@pytest.mark.asyncio
async def test_Vote_Y_SmallHolder(grpc_stub_trd_data,
                                  NewMarket_Proposal_Chain_Submission,
                                  GetIdAssertProposal,
                                  Vote_Proposal_Chain_Submission,
                                  CheckFinalProposalState
                                  ):
    ref = conftest.stringRand(15)
    print(ref)
    loop = asyncio.get_event_loop()
    pprops = await loop.run_in_executor(_executor,
                                        party_proposals_sub,
                                        conftest.walletsPubKeys['pt_1'],
                                        grpc_stub_trd_data)

    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=40,
        enactTimeOffSec=40,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(3)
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
        assert Vote_Proposal_Chain_Submission(vstrm,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1]) is True
    # vstrm7 = await loop.run_in_executor(
    #     _executor,
    #     party_votes_sub,
    #     conftest.walletsPubKeys['pt_7'],
    #     grpc_stub_trd_data)
    # assert Vote_Proposal_Chain_Submission(vstrm7,
    #                                       trader='pt_7',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    # vstrm8 = await loop.run_in_executor(
    #     _executor,
    #     party_votes_sub,
    #     conftest.walletsPubKeys['pt_8'],
    #     grpc_stub_trd_data)
    # assert Vote_Proposal_Chain_Submission(vstrm8,
    #                                       trader='pt_8',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    # vstrm9 = await loop.run_in_executor(
    #     _executor,
    #     party_votes_sub,
    #     conftest.walletsPubKeys['pt_9'],
    #     grpc_stub_trd_data)
    # assert Vote_Proposal_Chain_Submission(vstrm9,
    #                                       trader='pt_9',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    # vstrm10 = await loop.run_in_executor(
    #     _executor,
    #     party_votes_sub,
    #     conftest.walletsPubKeys['pt_10'],
    #     grpc_stub_trd_data)
    # assert Vote_Proposal_Chain_Submission(vstrm10,
    #                                       trader='pt_10',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    # vstrm11 = await loop.run_in_executor(
    #     _executor,
    #     party_votes_sub,
    #     conftest.walletsPubKeys['pt_11'],
    #     grpc_stub_trd_data)
    # assert Vote_Proposal_Chain_Submission(vstrm11,
    #                                       trader='pt_11',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    # vstrm12 = await loop.run_in_executor(
    #     _executor,
    #     party_votes_sub,
    #     conftest.walletsPubKeys['pt_12'],
    #     grpc_stub_trd_data)
    # assert Vote_Proposal_Chain_Submission(vstrm12,
    #                                       trader='pt_12',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId='pt_1') is not None


'''
New Market Proposal has 3 No Vote from small token
funds holders and 3 Yes Votes from medium size holders.
Market should be Enacted.
'''


@pytest.mark.asyncio
async def test_Vote_Y_Medium_N_SmallHolder(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetIdAssertProposal,
        Vote_Proposal_Chain_Submission,
        CheckFinalProposalState
):
    ref = conftest.stringRand(15)
    print(ref)
    loop = asyncio.get_event_loop()
    pprops = await loop.run_in_executor(
        _executor,
        party_proposals_sub,
        conftest.walletsPubKeys['pt_1'],
        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=20,
        enactTimeOffSec=20,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(3)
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
        asyncio.wait(1)
        assert Vote_Proposal_Chain_Submission(vstrm,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1]) is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_8',
    #                                       propID=prop_id,
    #                                       voteYN='N') is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_9',
    #                                       propID=prop_id,
    #                                       voteYN='N') is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_13',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_14',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_15',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    assert CheckFinalProposalState(pprops,
                                   ref=ref,
                                   state='Enacted',
                                   partyId='pt_1') is not None


@pytest.mark.topup
@pytest.mark.asyncio
async def test_Vote_TopUpSmallDuringVote(
        grpc_stub_trd_data,
        grpc_stub_trd,
        NewMarket_Proposal_Chain_Submission,
        GetIdAssertProposal,
        Vote_Proposal_Chain_Submission,
        wallet_create_auth,
        GetAccBalance,
        CheckFinalProposalState,
        GetPartyAccountBal,
        AddWalletFunds
):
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
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=30,
        enactTimeOffSec=30,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(3)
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
        assert Vote_Proposal_Chain_Submission(vstrm,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1]) is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_7',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_8',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_9',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    # wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in ['pt_7', 'pt_8', 'pt_9']:
        # pubKey = wallet_create_auth(trader, conftest.good_pass)
        # r = wcli.login(trader, conftest.good_pass)
        # assert r.status_code == 200
        # req = trd.NotifyTraderAccountRequest(
        #     notif=vega.NotifyTraderAccount(traderID=pubKey, amount=200)
        # )
        # grpc_stub_trd.NotifyTraderAccount(req)
        AddWalletFunds(trader, 200)
        # time.sleep(1)
        # tradersTokenBal[pubKey] = GetAccBalance(
        #     market="!", trader=trader, asset="VOTE"
        # )
        # print(trader, " - ", tradersTokenBal[pubKey])
    votersList = [('pt_13', 'N'), ('pt_14', 'N'), ('pt_15', 'N'),
                  ]
    for vote in votersList:
        vstrm = await loop.run_in_executor(
            _executor,
            party_votes_sub,
            conftest.walletsPubKeys[vote[0]],
            grpc_stub_trd_data)
        assert Vote_Proposal_Chain_Submission(vstrm,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1]) is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_13',
    #                                       propID=prop_id,
    #                                       voteYN='N') is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_14',
    #                                       propID=prop_id,
    #                                       voteYN='N') is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_15',
    #                                       propID=prop_id,
    #                                       voteYN='N') is True
    # time.sleep(10)
    # for trader in ['pt_7', 'pt_8', 'pt_9']:
    #     tradersTokenBal[conftest.walletsPubKeys[trader]] \
    #         = GetPartyAccountBal(trader,
    #                              'General',
    #                              'VOTE')
    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId='pt_16') is not None


'''
New Market Proposal has 1 Yes Vote and 1 No Vote.
It also has a 1 Yes Vote of the trader with no funds.
Market should be in state Declined, on Enactment.
'''


@pytest.mark.asyncio
async def test_Vote_YN_NoFunds_Proposal(
        grpc_stub_trd_data,
        NewMarket_Proposal_Chain_Submission,
        GetIdAssertProposal,
        Vote_Proposal_Chain_Submission,
        CheckFinalProposalState
):
    ref = conftest.stringRand(15)
    print(ref)
    loop = asyncio.get_event_loop()
    pprops = await loop.run_in_executor(
        _executor,
        party_proposals_sub,
        conftest.walletsPubKeys['pt_1'],
        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=10,
        enactTimeOffSec=10,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(3)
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
        assert Vote_Proposal_Chain_Submission(vstrm,
                                              trader=vote[0],
                                              propID=prop_id,
                                              voteYN=vote[1]) is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_2',
    #                                       propID=prop_id,
    #                                       voteYN='Y') is True
    # assert Vote_Proposal_Chain_Submission(trader='pt_3',
    #                                       propID=prop_id,
    #                                       voteYN='N') is True
    vstrm = await loop.run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys[vote[0]],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='nfg_1',
                                          propID=prop_id,
                                          voteYN='Y') is None
    assert CheckFinalProposalState(ref=ref,
                                   state='Declined',
                                   partyId='pt_1') is not None


'''
Submits New Market Proposal with Invalid Party.
Proposal is Rejected.
'''


def test_NewMarketInvalidParty(NewMarket_Proposal_Chain_Submission,
                               GetIdAssertProposal,
                               grpc_stub_trd_data):
    ref = conftest.stringRand(15)
    print(ref)

    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='non_exist',
        ref=ref,
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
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


'''
Submits New Market Proposal where closingTime is
greater than enactmentTime.
Proposal is Rejected.
'''


def test_InvalidEnactTime(grpc_stub_trd_data,
                          Exception_NewMarket_Proposal):
    ref = conftest.stringRand(15)
    print(ref)
    Exception_NewMarket_Proposal(
        errMsg='invalid proposal terms',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=499999,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )


'''
Votes Yes on an Open New Market Proposal.
proposed by the same partyId that made Proposal.
'''


@pytest.mark.asyncio
async def test_Vote_Y_Own_OpenProposal(Vote_Proposal_Chain_Submission,
                                       CheckVoteForProposalId,
                                       grpc_stub_trd_data):
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_1'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_1',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    time.sleep(2)
    assert CheckVoteForProposalId('pt_1',
                                  pytest.ProposalID_Open,
                                  'yes')


'''
Votes Yes on an Open New Market Proposal,
proposed by another partyId
'''


@pytest.mark.asyncio
async def test_Vote_Y_OpenProposal(CheckVoteForProposalId,
                                   Vote_Proposal_Chain_Submission,
                                   grpc_stub_trd_data):
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_2'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_2',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    time.sleep(4)
    assert CheckVoteForProposalId('pt_2',
                                  pytest.ProposalID_Open,
                                  'yes')


'''
Votes No on an Open New Market Proposal,
proposed by another partyId
'''


@pytest.mark.asyncio
async def test_Vote_N_OpenProposal(
        CheckVoteForProposalId,
        Vote_Proposal_Chain_Submission,
        grpc_stub_trd_data):
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_3'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_3',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='N'), "Vote N not received"
    time.sleep(2)
    assert CheckVoteForProposalId('pt_3',
                                  pytest.ProposalID_Open,
                                  'no')


'''
PartyId with no stake votes No and Yes on an Open New Market Proposal.
Vote is rejected.
'''


@pytest.mark.asyncio
async def test_Vote_No_Stake_OpenProposal(
        CheckVoteForProposalId,
        Vote_Proposal_Chain_Submission,
        grpc_stub_trd_data):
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


'''
PartyId with no stake votes No on an Open New Market Proposal.
Vote is rejected. partyId adds tokens and Votes Y.
Vote is accepted.
'''


@pytest.mark.asyncio
async def test_Vote_No_Stake_AddFunds(CheckVoteForProposalId,
                                      Vote_Proposal_Chain_Submission,
                                      wallet_create_auth,
                                      grpc_stub_trd_data,
                                      AddWalletFunds):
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
    # token = wallet_create_auth('nfg_1',
    #                            conftest.good_pass)
    # req = trd.NotifyTraderAccountRequest(
    #     notif=vega.NotifyTraderAccount(traderID=token, amount=1000)
    # )
    # response = grpc_stub_trd.NotifyTraderAccount(req)
    # assert response.submitted
    # conftest.walletsPubKeys['nfg_1'] = token
    AddWalletFunds('nfg_1', 1000)
    time.sleep(2)
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['nfg_1'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='nfg_1',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    time.sleep(2)
    assert CheckVoteForProposalId('nfg_1',
                                  pytest.ProposalID_Open,
                                  'yes')


'''
Vote is submitted on Rejected Proposal.
Vote is not included in total count.
'''


@pytest.mark.asyncio
async def test_VoteRejectProposal(
        CheckVoteForProposalId,
        Vote_Proposal_Chain_Submission,
        grpc_stub_trd_data):
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_4'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Rejected,
                                          voteYN='N') is False
    time.sleep(2)
    assert not CheckVoteForProposalId('pt_4',
                                      pytest.ProposalID_Rejected,
                                      'no')


'''
Vote is submitted on Passed Proposal.
Vote is not included in total count.
'''


@pytest.mark.asyncio
async def test_VotePassedProposal(CheckVoteForProposalId,
                                  Vote_Proposal_Chain_Submission,
                                  grpc_stub_trd_data):
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_4'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Passed,
                                          voteYN='N') is False
    time.sleep(2)
    assert not CheckVoteForProposalId('pt_4',
                                      pytest.ProposalID_Passed,
                                      'no')


'''
Same partyId votes both Y and N on the Open Proposal.
Last N vote is only stored for the partyId.
'''


@pytest.mark.asyncio
async def test_VoteBoth_Y_N_Open(CheckVoteForProposalId,
                                 Vote_Proposal_Chain_Submission,
                                 grpc_stub_trd_data):
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_4'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    time.sleep(2)
    assert CheckVoteForProposalId('pt_4',
                                  pytest.ProposalID_Open,
                                  'yes')
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_4'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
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


'''
Same partyId votes Y twice on the same Proposal.
Single vote is only recorded.
'''


@pytest.mark.asyncio
async def test_VoteTwice_Y_SameUser(grpc_stub_trd_data,
                                    Vote_Proposal_Chain_Submission,
                                    GetVoteCountForProposalId):
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_5'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_5',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y')
    time.sleep(2)
    # vstrm = await asyncio.get_event_loop().run_in_executor(
    #     _executor,
    #     party_votes_sub,
    #     conftest.walletsPubKeys['pt_5'],
    #     grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_5',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y') is True
    time.sleep(2)
    assert GetVoteCountForProposalId(propId=pytest.ProposalID_Open,
                                     partyId='pt_5',
                                     vote='yes') == 1


'''
Vote is submitted on non-existing Proposal Id.
Exception is thrown by the gRPC.
'''


@pytest.mark.asyncio
async def test_VoteInvalidProposalID(grpc_stub_trd_data,
                                     Vote_Proposal_Chain_Submission):
    invPropId = 'P9999999999-9999999999'
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_2'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_2',
                                          propID=invPropId,
                                          voteYN='Y') is False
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


'''
Vote has been cast on the Proposal that has already been
Enacted. Vote is disregarded.
'''


async def test_VoteEnactedMarket(CheckVoteForProposalId,
                                 Vote_Proposal_Chain_Submission,
                                 grpc_stub_trd_data):
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_4'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_4',
                                          propID=pytest.ProposalID_Enacted,
                                          voteYN='Y') is None
    time.sleep(2)
    assert not CheckVoteForProposalId('pt_4',
                                      pytest.ProposalID_Enacted,
                                      'yes')


'''
Vote has been cast on the Proposal that has already been
Declined. Vote is disregarded.
'''


@pytest.mark.asyncio
async def test_VoteDeclinedMarket(CheckVoteForProposalId,
                                  Vote_Proposal_Chain_Submission,
                                  grpc_stub_trd_data):
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_5'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_5',
                                          propID=pytest.ProposalID_Declined,
                                          voteYN='Y') is False
    time.sleep(2)
    assert not CheckVoteForProposalId('pt_5',
                                      pytest.ProposalID_Declined,
                                      'yes')


'''
Votes Yes on an Open New Market Proposal,
with the tainted key in the wallet.
Vote is rejected
'''


@pytest.mark.asyncio
async def test_Vote_Y_TaintedKey(CheckVoteForProposalId,
                                 Vote_Proposal_Chain_Submission,
                                 grpc_stub_trd_data):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    r = wcli.login('pt_6', conftest.good_pass)
    assert r.status_code == 200
    wcli.taintkey(conftest.walletsPubKeys['pt_6'],
                  conftest.good_pass)
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        party_votes_sub,
        conftest.walletsPubKeys['pt_6'],
        grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm,
                                          trader='pt_6',
                                          propID=pytest.ProposalID_Open,
                                          voteYN='Y') is False
    time.sleep(4)
    assert not CheckVoteForProposalId('pt_6',
                                      pytest.ProposalID_Open,
                                      'yes')


'''
New Market Proposal has Closed without any Votes.
The Proposal is Declined.
'''


# @pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1834")
@pytest.mark.dec
async def test_NewMarketClosedProposal(grpc_stub_trd_data,
                                       GetIdAssertProposal,
                                       NewMarket_Proposal_Chain_Submission):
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
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=5,
        enactTimeOffSec=86400,
        validTimeOffSec=1,
        name='GBPUSD/NOV20',
        ins_id='Crypto/GBPUSD/Futures/NOV20',
        ins_code='CRYPTO:GBPUSD/NOV20',
        ins_name='NOV 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-11-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(10)
    GetIdAssertProposal(pprops,
                        ref=ref,
                        state='Declined',
                        partyId='pt_1')


'''
A Limit order has been submitted on a newly Enacted market.
'''


@pytest.mark.order
def test_SubmitEnactedGTCOrder(CheckOrderOnStream, Limit_Order_Submit):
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


'''
A Limit order has been submitted on a Declined, Open,
Rejected, Passed proposal market.
Order is Rejected with Invalid Market Id.
'''


def test_SubmitUnEnactedMarketGTCOrder(CheckOrderOnStream, Limit_Order_Submit):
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


'''
New Market Proposal has been submitted and
Proposal is in state Open. 100 of
Yes Votes have been casted.
'''


@pytest.mark.asyncio
async def test_FiftyYesVoteProposal(grpc_stub_trd_data,
                                    GetIdAssertProposal,
                                    NewMarket_Proposal_Chain_Submission,
                                    Vote_Proposal_Chain_Submission,
                                    wallet_create_auth,
                                    grpc_stub_trd,
                                    GetVoteCountForProposalId,
                                    AddWalletFunds):
    for i in range(50):
        voters.add(conftest.stringRand(10))
    for voter in voters:
        # pubKey = wallet_create_auth(voter, conftest.good_pass)
        # req = trd.NotifyTraderAccountRequest(
        #     notif=vega.NotifyTraderAccount(traderID=pubKey, amount=1000)
        # )
        # response = grpc_stub_trd.NotifyTraderAccount(req)
        # assert response.submitted
        # conftest.walletsPubKeys[voter] = pubKey
        # print(voter, " - ", pubKey)
        AddWalletFunds(voter, 1000)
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
        marketId=conftest.stringRand(25),
        tickSize=1,
        closeTimeOffSec=240,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # time.sleep(4)
    propId = GetIdAssertProposal(pprops,
                                 ref=ref,
                                 state='Open',
                                 partyId='pt_1')
    for voter in voters:
        vstrm = await asyncio.get_event_loop().run_in_executor(
            _executor,
            party_votes_sub,
            conftest.walletsPubKeys[voter],
            grpc_stub_trd_data)
        assert Vote_Proposal_Chain_Submission(vstrm,
                                              trader=voter,
                                              propID=propId,
                                              voteYN='Y')
    assert GetVoteCountForProposalId(propId=propId,
                                     vote='yes') == 50
    assert GetVoteCountForProposalId(propId=propId,
                                     vote='no') == 0
    # GetIdAssertProposal(ref=ref,
    #                    state='Open',
    #                    partyId='pt_1')

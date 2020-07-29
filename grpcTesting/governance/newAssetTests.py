import pytest
import asyncio
from concurrent.futures import ThreadPoolExecutor
from grpcTesting import conftest
from proto.api import trading as trd
import time

_executor = ThreadPoolExecutor(2)

traders = ['ta_1', 'ta_2', 'ta_3', 'ta_4']


def pytest_namespace():
    return {'AssetID_Enacted': None,
            'AssetID_Declined': None,
            'AssetID_Open': None,
            'AssetID_Passed': None,
            'AssetID_Rejected': None
            }


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=50)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=10)


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                DepositAsset,
                                ):
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        print(trader, "- ", pubKey)


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def create_NewBuiltIn_Asset(grpc_stub_trd_data,
                                  NewBuiltInAsset_Proposal_Chain_Submission,
                                  Vote_Proposal_Chain_Submission,
                                  GetIdAssertProposal,
                                  Vote_Registered_Proposal
                                  ):
    # OPEN
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTK'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['ta_1'],
                        grpc_stub_trd_data)

    NewBuiltInAsset_Proposal_Chain_Submission(
        trader='ta_1',
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name='George Token',
        sym=sym,
        totalSupply='1000000000',
        decimals=5
    )

    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId='ta_1')

    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys['ta_2'],
                         grpc_stub_trd_data)

    assert Vote_Proposal_Chain_Submission(None,
                                          trader='ta_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='ta_2',
                                    propID=prop_id,
                                    voteYN='Y')

    asset_id = GetIdAssertProposal(stream=pprops,
                                   ref=ref,
                                   state='Enacted',
                                   partyId='ta_1')
    print(asset_id)
    pytest.AssetID_Enacted = asset_id


def test_Deposit_BuiltIn_Asset(wallet_create_auth, DepositAsset):
    pubKey = wallet_create_auth('ta_1', conftest.good_pass)
    DepositAsset(partyId='ta_1',
                 pubKey=pubKey,
                 assetId=pytest.AssetID_Enacted,
                 amount=200)


def test_Deposit_BuiltIn_Asset_NegAmt(wallet_create_auth, DepositAsset):
    pubKey = wallet_create_auth('ta_2', conftest.good_pass)
    response = DepositAsset(partyId='ta_2',
                            pubKey=pubKey,
                            assetId=pytest.AssetID_Enacted,
                            amount=-200)
    assert '-200' in response


def test_ProposeBuiltIn_Asset_NoSymbol(
        grpc_stub_trd_data,
        Exception_NewBuiltInAsset_Proposal,
        GetIdAssertProposal
):
    ref = conftest.stringRand(15)
    print(ref)

    Exception_NewBuiltInAsset_Proposal(
        trader='ta_1',
        ref=ref,
        errMsg='abc',
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        name='George Token 2',
        totalSupply='1000000000',
        decimals=5
    )


def test_ProposeBuiltIn_Asset_NoName(
        grpc_stub_trd_data,
        Exception_NewBuiltInAsset_Proposal
):
    ref = conftest.stringRand(15)
    print(ref)

    Exception_NewBuiltInAsset_Proposal(
        trader='ta_1',
        ref=ref,
        errMsg='abc',
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym='ABC',
        totalSupply='1000000000',
        decimals=5
    )


def test_ProposeBuiltIn_Asset_NoTotalSupply(
        grpc_stub_trd_data,
        Exception_NewBuiltInAsset_Proposal
):
    ref = conftest.stringRand(15)
    print(ref)

    Exception_NewBuiltInAsset_Proposal(
        trader='ta_1',
        ref=ref,
        errMsg='abc',
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym='ABC',
        name='George Token 3',
        decimals=5
    )


def test_ProposeBuiltIn_Asset_NoDecimals(
        grpc_stub_trd_data,
        Exception_NewBuiltInAsset_Proposal
):
    ref = conftest.stringRand(15)
    print(ref)

    Exception_NewBuiltInAsset_Proposal(
        trader='ta_1',
        ref=ref,
        errMsg='abc',
        closeTimeOffSec=7,
        enactTimeOffSec=10,
        validTimeOffSec=20,
        sym='ABC',
        name='George Token 3',
        totalSupply='1000000000'
    )


@pytest.mark.asyncio
async def test_Declined_BuiltinAsset_Deposit(
        grpc_stub_trd_data,
        wallet_create_auth,
        NewBuiltInAsset_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        GetIdAssertProposal,
        DepositAsset,
        Vote_Registered_Proposal,
        GetPartyAccountBal
):
    # OPEN
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTA'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['ta_1'],
                        grpc_stub_trd_data)

    NewBuiltInAsset_Proposal_Chain_Submission(
        trader='ta_1',
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name='George Token',
        sym=sym,
        totalSupply='1000000000',
        decimals=5
    )

    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId='ta_1')

    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys['ta_2'],
                         grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader='ta_2',
                                          propID=prop_id,
                                          voteYN='N')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='ta_2',
                                    propID=prop_id,
                                    voteYN='N')

    asset_id = GetIdAssertProposal(stream=pprops,
                                   ref=ref,
                                   state='Declined',
                                   partyId='ta_1')
    print(asset_id)
    pubKey = wallet_create_auth('ta_3', conftest.good_pass)
    assert not DepositAsset(partyId='ta_3',
                            pubKey=pubKey,
                            assetId=asset_id,
                            amount=200,
                            invalidDeposit=True)
    time.sleep(3)
    assert GetPartyAccountBal(trader='ta_3', accType='General',
                              asset=asset_id) is None
# @pytest.mark.asyncio
# async def test_NewBuiltIn_Asset(grpc_stub_trd_data,
#                                 NewBuiltInAsset_Proposal_Chain_Submission,
#                                 Vote_Proposal_Chain_Submission,
#                                 GetIdAssertProposal,
#                                 Vote_Registered_Proposal
#                                 ):
#     # OPEN
#     ref = conftest.stringRand(15)
#     print(ref)
#     sym = 'ZERO'
#     pprops = await asyncio.get_event_loop(). \
#         run_in_executor(_executor,
#                         party_proposals_sub,
#                         conftest.walletsPubKeys['ta_1'],
#                         grpc_stub_trd_data)
#
#     NewBuiltInAsset_Proposal_Chain_Submission(
#         trader='ta_1',
#         ref=ref,
#         closeTimeOffSec=30,
#         enactTimeOffSec=35,
#         validTimeOffSec=20,
#         name='Zero Supply Token',
#         sym=sym,
#         totalSupply='1',
#         decimals=5
#     )
#
#     prop_id = GetIdAssertProposal(
#         stream=pprops,
#         ref=ref,
#         state='Rejected',
#         partyId='ta_1')

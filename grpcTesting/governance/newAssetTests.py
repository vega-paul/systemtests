import pytest
import asyncio
from concurrent.futures import ThreadPoolExecutor

from grpcTesting import conftest
from proto.api import trading as trd
from proto import (
    vega
)

_executor = ThreadPoolExecutor(2)

traders = ['ta_1', 'ta_2', 'ta_3', 'ta_4']


def pytest_namespace():
    return {'AssetID_Enacted': None,
            'AssetID_Enacted_Symbol': None,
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
    pytest.AssetID_Enacted_Symbol = sym


def test_Deposit_BuiltIn_Asset(wallet_create_auth, DepositAsset):
    pubKey = wallet_create_auth('ta_1', conftest.good_pass)
    if pytest.AssetID_Enacted_Symbol:
        DepositAsset(partyId='ta_1',
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=200,
                     symbol=pytest.AssetID_Enacted_Symbol)


def test_Deposit_BuiltIn_Asset_NegAmt(wallet_create_auth, DepositAsset):
    pubKey = wallet_create_auth('ta_2', conftest.good_pass)
    if pytest.AssetID_Enacted_Symbol:
        response = DepositAsset(partyId='ta_2',
                                pubKey=pubKey,
                                assetId=pytest.AssetID_Enacted,
                                amount=-200,
                                symbol=pytest.AssetID_Enacted_Symbol)
        assert '-200' in response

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

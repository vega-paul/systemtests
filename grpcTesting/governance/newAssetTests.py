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
            'AssetID_Declined': None,
            'AssetID_Open': None,
            'AssetID_Passed': None,
            'AssetID_Rejected': None
            }


@pytest.fixture(scope='module')
def party_prop_sub(grpc_stub_trd_data):
    def _party_prop(pKey):
        pprop_sub_req = trd.ObservePartyProposalsRequest(
            partyID=pKey)
        return grpc_stub_trd_data.ObservePartyProposals(
            pprop_sub_req, timeout=20)
    return _party_prop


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
                                traders=traders):
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega.NotifyTraderAccount(traderID=pubKey, amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert (str(response).rstrip('\n') == "submitted: true")
        conftest.walletsPubKeys[trader] = pubKey
        print(trader, "- ", pubKey)


# @pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def test_NewBuiltIn_Asset(grpc_stub_trd_data,
                                NewBuiltInAsset_Proposal_Chain_Submission,
                                Vote_Proposal_Chain_Submission,
                                GetIdAssertProposal,
                                party_prop_sub,
                                Vote_Registered_Proposal
                                ):
    # OPEN
    ref = conftest.stringRand(15)
    print(ref)
    # pprops = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     party_proposals_sub,
    #                     conftest.walletsPubKeys['ta_1'],
    #                     grpc_stub_trd_data)

    NewBuiltInAsset_Proposal_Chain_Submission(
        trader='ta_1',
        ref=ref,
        closeTimeOffSec=15,
        enactTimeOffSec=20,
        validTimeOffSec=10,
        name='George Token',
        sym='GTK',
        totalSupply='1000000000',
        decimals=5
    )
    strm = party_prop_sub(conftest.walletsPubKeys['ta_1'])
    prop_id = GetIdAssertProposal(
        stream=strm,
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
    strm = party_prop_sub(conftest.walletsPubKeys['ta_1'])
    asset_id = GetIdAssertProposal(stream=strm,
                                   ref=ref,
                                   state='Enacted',
                                   partyId='ta_1')
    print(asset_id)
    pytest.AssetID_Enacted = asset_id


# def test_Deposit_BuiltIn_Asset(DepositAsset):
#     DepositAsset(partyId='ta_1',
#                  assetId=pytest.AssetID_Enacted,
#                  amount=200)

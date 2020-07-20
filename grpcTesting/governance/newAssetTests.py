import pytest
import asyncio
from concurrent.futures import ThreadPoolExecutor

from grpcTesting import conftest
from proto import (
    vega
)
from proto.api import trading as trd

_executor = ThreadPoolExecutor(2)

traders = ['ta_1', 'ta_2', 'ta_3', 'ta_4']


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=10)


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


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def create_Test_Assets(grpc_stub_trd_data,
                             NewBuiltInAsset_Proposal_Chain_Submission,
                             Vote_Proposal_Chain_Submission,
                             GetIdAssertProposal,
                             Vote_Registered_Proposal
                             ):
    # OPEN
    ref = conftest.stringRand(15)
    print(ref)
    await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['ta_1'],
                        grpc_stub_trd_data)

    NewBuiltInAsset_Proposal_Chain_Submission(
        trader='ta_1',
        ref=ref,
        closeTimeOffSec=7,
        enactTimeOffSec=7,
        validTimeOffSec=1,
        name='George Token',
        sym='GTK',
        totalSupply='1000000000',
        decimals=5
    )

    # prop_id = GetIdAssertProposal(
    #     stream=aprop,
    #     ref=ref,
    #     state='Open',
    #     partyId='ta_1')
    # print(prop_id)
    # # print(dir(prop_id))
    # pytest.MarketID_Open = prop_id
    # pytest.ProposalID_Open = prop_id


def test_MyNewAsset():
    return "asset"

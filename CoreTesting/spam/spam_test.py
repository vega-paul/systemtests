import concurrent.futures
import datetime
import logging
import asyncio
from asyncio.locks import Semaphore

from CoreTesting import conftest
import pytest
from multiprocessing.pool import ThreadPool
semaphore = Semaphore(2)


LOGGER = logging.getLogger(__name__)

@pytest.fixture(scope="module", autouse=True)
async def setupTestData(set_stake_holder,
                        GetNetworkParams,
                        grpc_stub_trd_data):
    pytest.networkparams = GetNetworkParams()["networkParameters"]
    spam_protection_proposal_min_tokens = \
        [x["value"] for x in pytest.networkparams if x["key"] == "spam.protection.proposal.min.tokens"][0]
    less_min_tokens = int(spam_protection_proposal_min_tokens) - int(spam_protection_proposal_min_tokens[:-1])
    stake_holder = await set_stake_holder(less_min_tokens)
    pytest.stake_holder_under_spam_min = stake_holder


"""
Submitting a proposal with not enough vote tokens - (Available tokens < min_proposing_tokens (100,000))
"""


@pytest.mark.spam
@pytest.mark.asyncio
async def test_proposal_under_min_votes(NewBuiltInAsset_Proposal_Chain_Submission,
                                        GetNewMarketIdFromPropStream,
                                        grpc_stub_trd_data):
    evtBusTypeList = [conftest.busEventTypeDict.get("Proposal")["Val"]]
    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=50
    )
    ref = conftest.stringRand(15)
    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=pytest.stake_holder_under_spam_min,
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name="My New Asset",
        sym="GTK",
        totalSupply="100000000000",
        decimals=5,
        maxDeposit=100000000,
    )
    prop_id = await GetNewMarketIdFromPropStream(stream=ebus_evnts, ref=ref, state="Open", wait_override=20)
    assert prop_id == None, 'Proposals by stakeholders with less than spam.protection.proposal.min.tokens were opened'
    return


"""
Submitting a proposal with a user (A) enough vote tokens - (Available tokens > min_proposing_tokens (100,000))
User A submits 3 proposal in different blocks but within an epoch. All 3 proposals are accepted into the block and put forward for voting.
"""


@pytest.mark.spam2
@pytest.mark.asyncio
async def test_proposal_3_proposals_with_epoch(
        grpc_stub_trd_data,
        UpdateNetworkParam,
        CheckNetworkParam,
        NewAsset):
    """
    Epoc length network param is updated
    Check on chain events
    """
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        keyChange="validators.epoch.length",
        valChange="5m",
    )
    #
    # # epoch should be defaulting to 1m on zero-genesis.json
    # CheckNetworkParam('validators.epoch.length', '5m')
    loop = asyncio.get_event_loop()
    loop.run_until_complete(asyncio.gather(
        test_par(1),
        test_par(2)
    ))

    # coros = [NewAsset(pytest.stake_holders[0],pytest.stake_holders[1]) for _ in range(2)]
    # await asyncio.gather(*coros)

    return

async def test_par(no):
    now = datetime.datetime.now()
    LOGGER.info(no)
    LOGGER.info(now.strftime("%d/%m/%Y %H:%M:%S"))





"""
Too many proposals
User A creates a valid proposal. They then create a second and third proposal.
 They then attempt to create a forth but it is rejected. This is all within an epoch.
"""

"""
Moving proposal tokens after epoch starts for proposals
"""

"""
Voting with not enough tokens - (Available tokens < min_voting_tokens (100))
"""

"""
Voting with a user (B) with enough vote tokens - (Available tokens > min_voting_tokens (100))
"""

"""
Moving vote tokens after epoch starts for votes
"""

"""
Forcing a ban due to spamming
"""

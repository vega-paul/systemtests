import time
from concurrent.futures import ThreadPoolExecutor
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from google.protobuf.empty_pb2 import Empty
import logging
import asyncio
import logging
from asyncio.locks import Semaphore
from CoreTesting import conftest
import pytest

import itertools


def logging_decorator(fn):
    def func(*a, **kw):
        LOGGER.info('%s', fn)
        return fn

    return func


semaphore = Semaphore(2)

LOGGER = logging.getLogger(__name__)


def a(z):
    time.sleep(1)
    return z * 12


@pytest.fixture(scope="module", autouse=True)
async def setupSpamTestData(set_stake_holder,
                            GetNetworkParams,
                            grpc_stub_trd_data,
                            stakingBridgeBalance,
                            fix_web3_instance,
                            UpdateNetworkParam,
                            CheckNetworkParam,
                            request,
                            pause_until_new_epoch,
                            getEpochData,
                            context):
    pytest.networkparams = GetNetworkParams()["networkParameters"]
    spam_protection_proposal_min_tokens = \
        [x["value"] for x in pytest.networkparams if x["key"] == "spam.protection.proposal.min.tokens"][0]
    less_min_tokens = int(spam_protection_proposal_min_tokens) - int(spam_protection_proposal_min_tokens[:-1])
    context["min_stake_for_proposals"] = int(spam_protection_proposal_min_tokens)

    stake = int(spam_protection_proposal_min_tokens)
    lt_stake = less_min_tokens

    stake_profiles = [stake, stake, stake, lt_stake, lt_stake, lt_stake]

    start = time.time()
    LOGGER.info("--------------------------")
    LOGGER.info("Setup stakeholders - start")
    LOGGER.info("--------------------------")
    loop = asyncio.get_event_loop()
    co_routines = [
        asyncio.ensure_future(set_stake_holder(profile)) for profile in stake_profiles]
    responses = loop.run_until_complete(asyncio.gather(*co_routines))
    LOGGER.info("Setup stakeholders - end %s secs" % (time.time() - start))

    LOGGER.info("Responses for staking setup %s" % responses)
    request.config.cache.set("spam_stakeholder_data", {"proposers":
                                                           [r[0] for r in responses],
                                                       "proposer_eth":
                                                           [r[1] for r in responses],
                                                       })

    # pause_until_new_epoch()
    new_len = '2m'
    params = GetNetworkParams()["networkParameters"]
    epoch_len = [x["value"] for x in params if x["key"] == "validators.epoch.length"][0]
    if epoch_len != new_len:
        LOGGER.info(f"Updating networkparam validators.epoch.length to {new_len}")
        await UpdateNetworkParam(
            proposer=responses[0][0],
            voter=responses[1][0],
            keyChange="validators.epoch.length",
            valChange=new_len,
        )

    CheckNetworkParam(GetNetworkParams, new_len)
    time.sleep(5)
    yield
    LOGGER.info("Resetting networkparam validators.epoch.length")
    await UpdateNetworkParam(
        proposer=responses[0][0],
        voter=responses[1][0],
        keyChange="validators.epoch.length",
        valChange="5s",
    )
    CheckNetworkParam('validators.epoch.length', '5s')
    pause_until_new_epoch()



"""
Submitting a proposal with not enough vote tokens - (Available tokens < min_proposing_tokens (100,000))
"""


@pytest.mark.spam
@pytest.mark.asyncio
async def test_spam_proposal_under_min_votes(NewBuiltInAsset_Proposal_Chain_Submission,
                                             GetNewMarketIdFromPropStream,
                                             grpc_stub_trd_data,
                                             request,
                                             context):
    proposers = request.config.cache.get('spam_stakeholder_data', None)["proposers"]

    evtBusTypeList = [conftest.busEventTypeDict.get("Proposal")["Val"]]
    ebus_evnts = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, context, tmout=50
    )
    ref = await conftest.stringRand(15)
    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=proposers[4],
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


@pytest.mark.spam
@pytest.mark.asyncio
async def test_spam_proposal_3_proposals_within_epoch(
        grpc_stub_trd_data,
        UpdateNetworkParam,
        CheckNetworkParam,
        NewAsset,
        request):
    proposers = request.config.cache.get('spam_stakeholder_data', None)["proposers"]

    proposals = 3
    start = time.time()
    LOGGER.info("Submitting %s proposals in epoch (start)")
    loop = asyncio.get_event_loop()
    co_routines = [
        asyncio.ensure_future(NewAsset(proposers[2], "n/a", state='Open')) for i in range(3)]
    responses = loop.run_until_complete(asyncio.gather(*co_routines))
    LOGGER.info("Submitting %s proposals in epoch (end) %s secs" % (proposals, time.time() - start))

    assert len(responses) == 3, ""
    print(responses)

    return


"""
Too many proposals
User A creates a valid proposal. They then create a second and third proposal.
 They then attempt to create a forth but it is rejected. This is all within an epoch.
"""


@pytest.mark.spam
@pytest.mark.asyncio
async def test_spam_proposal_4rejected_proposals_within_epoch(
        grpc_stub_trd_data,
        UpdateNetworkParam,
        CheckNetworkParam,
        NewAsset,
        request):
    proposers = request.config.cache.get('spam_stakeholder_data', None)["proposers"]

    # wait for new epoch
    LOGGER.info("Waiting for start of epoch....")
    new_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
    cur_epoch = new_epoch
    while cur_epoch == new_epoch:
        cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)

    start = time.time()
    LOGGER.info(f"Epoch {cur_epoch} submitting 4 NewAsset proposals in epoch - {start}")
    loop = asyncio.get_event_loop()
    co_routines = [
        asyncio.ensure_future(NewAsset(proposers[1], "n/a", state='Open')) for i in range(4)]
    responses = loop.run_until_complete(asyncio.gather(*co_routines))

    cur_epoch = int(grpc_stub_trd_data.GetEpoch(Empty()).epoch.seq)
    elapsed = (time.time() - start)
    LOGGER.info(f"Epoch {cur_epoch} submitting 4 NewAsset proposals in epoch {elapsed}")

    assert [prop_id for prop_id in itertools.islice(responses, 0,
                                                    2)] != None, "Proposals 1 to 3 (which spam should not reject) do not all have propId"
    assert responses[3] == None, "Fourth proposal (which spam should reject) has a propId"

    return


"""
Moving proposal tokens after epoch starts for proposals

User A creates a valid proposal, had enough propose tokens at epoch start to submit a proposal but they
 are all moved out of their account. They are still able to submit proposal because the proposing amount
  at epoch start defines their proposal count for the whole epoch

User A did not have any propose tokens at the start of the epoch. Enough tokens are transferred to them
before they submit a proposal. The proposal is rejected because they did not have enough tokens at the start of the epoch.

"""


@pytest.mark.spam
@pytest.mark.asyncio
async def test_spam_unstake_during_epoch(
        grpc_stub_trd_data,
        UpdateNetworkParam,
        CheckNetworkParam,
        NewAsset,
        removeStakeFromStakingBridge,
        fix_web3_instance,
        request,
        pause_until_new_epoch,
        getEpochData,
        transferStake,
        context):

    proposers = request.config.cache.get('spam_stakeholder_data', None)["proposers"]
    proposer_eth = request.config.cache.get('spam_stakeholder_data', None)["proposer_eth"]

    pubkey = context["walletsPubKeys"][proposers[0]]
    bridge_instance, bridge_contract_address = fix_web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')

    req = trd.PartyStakeRequest(party=pubkey)
    current_stake = grpc_stub_trd_data.PartyStake(req).current_stake_available
    LOGGER.info("Party Stake balance before:%s" % current_stake)

    stake_receipt, txn_hash = removeStakeFromStakingBridge(bridge_instance,
                                                           context["min_stake_for_proposals"],
                                                           pubkey,
                                                           proposer_eth[0])

    assert stake_receipt.status == 1, 'removeStakeFromStakingBridge for spam test has not been successful'

    current_stake = grpc_stub_trd_data.PartyStake(req).current_stake_available
    LOGGER.info("Party Stake balance after:%s" % current_stake)
    # User creates a valid proposal, had enough propose tokens at epoch start to submit a proposal but they are all moved out of their account
    assert await NewAsset(proposers[0], "n/a", state='Open') is not None

    LOGGER.info("Current EPOCH seq %s" % getEpochData().epoch.seq)
    pause_until_new_epoch()
    LOGGER.info("New EPOCH seq %s" % getEpochData().epoch.seq)

    from_eth_account = proposer_eth[1]
    to_eth_account = proposer_eth[0]
    # User did not have any propose tokens at the start of the epoch. Enough tokens are transferred to them before they submit a proposal
    pubkey = context["walletsPubKeys"][proposers[0]]
    stake_receipt, txn_hash = transferStake(bridge_instance,
                                            context["min_stake_for_proposals"],
                                            pubkey,
                                            from_eth_account,
                                            to_eth_account)
    assert stake_receipt.status == 1
    # The proposal is rejected because they did not have enough tokens at the start of the epoch
    assert await NewAsset(proposers[1], "n/a", state='Open') is not None
    return


"""
Voting with not enough tokens - (Available tokens < min_voting_tokens (100))
User A creates a valid proposal, user B attempts to vote on it but does not have enough vote tokens. The message is rejected due to a lack of vote tokens.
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

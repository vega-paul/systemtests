import time
import itertools
import pytest
from modules.govMod import governMod
from modules import grpc_stub_trd_data
from modules.smartContractsMod import stakingMod
from modules.apiMod import apiMod
from modules.utils import utils
from settings import *

from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import logging


@pytest.fixture(scope="module", autouse=True)
def setupSpamTestData(request, context):
    networkparams = apiMod.GetNetworkParams()["networkParameters"]
    spam_protection_proposal_min_tokens = \
        [x["value"] for x in networkparams if x["key"] == "spam.protection.proposal.min.tokens"][0]
    less_min_tokens = int(spam_protection_proposal_min_tokens) - int(spam_protection_proposal_min_tokens[:-1])

    stake = int(spam_protection_proposal_min_tokens)
    lt_stake = less_min_tokens

    stake_profiles = [stake, stake, stake, lt_stake, lt_stake, lt_stake]

    start = time.time()
    logging.info("Setup stakeholders - start")

    responses = []
    for sp in stake_profiles:
        result = stakingMod.set_stake_holder(context, sp)
        responses.append(result)

    logging.info("Setup stakeholders - end %s secs" % (time.time() - start))

    logging.info("Responses for staking setup %s" % responses)
    request.config.cache.set("spam_stakeholder_data", {"proposers":
                                                           [r[0] for r in responses],
                                                       "proposer_eth":
                                                           [r[1] for r in responses],
                                                       "min_stake_for_proposals":
                                                           int(spam_protection_proposal_min_tokens) })

    logging.info("Current EPOCH seq %s" % apiMod.getEpochData().epoch.seq)
    utils.pause_until_new_epoch()
    logging.info("New EPOCH seq %s" % apiMod.getEpochData().epoch.seq)
    governMod.UpdateNetworkParam(context,
                                 proposer=responses[0][0],
                                 voter=responses[1][0],
                                 keyChange="validators.epoch.length",
                                 valChange="2m",
                                 )

    governMod.CheckNetworkParam('validators.epoch.length', '2m')
    yield
    logging.info("Spam test teardown....")
    governMod.UpdateNetworkParam(context,
                                 proposer=responses[0][0],
                                 voter=responses[1][0],
                                 keyChange="validators.epoch.length",
                                 valChange="5s",
                                 )
    assert governMod.CheckNetworkParam('validators.epoch.length', '5s')
    logging.info("Current EPOCH seq %s" % apiMod.getEpochData().epoch.seq)
    utils.pause_until_new_epoch()
    logging.info("New EPOCH seq %s" % apiMod.getEpochData().epoch.seq)



"""
Submitting a proposal with not enough vote tokens - (Available tokens < min_proposing_tokens (100,000))
"""


@pytest.mark.spam1
def test_spam_proposal_under_min_votes(request, context):
    proposers = request.config.cache.get('spam_stakeholder_data', None)["proposers"]
    ref = utils.stringRand(15)
    governMod.NewBuiltInAsset_Proposal_Chain_Submission(
        context,
        trader=proposers[4],
        ref=ref,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=12,
        name="My New Asset",
        sym="GTK",
        totalSupply="100000000000",
        decimals=5,
        maxDeposit=100000000,
    )
    ebus_evnts = utils.scan_events(busEventTypeDict.get("Proposal")["Val"], tmout=time.time()+10, ref=ref, state='OPEN')
    prop_id = governMod.GetNewMarketIdFromPropStream(stream=ebus_evnts)
    assert prop_id == None, 'Proposals by stakeholders with less than spam.protection.proposal.min.tokens were opened'
    return


"""
Submitting a proposal with a user (A) enough vote tokens - (Available tokens > min_proposing_tokens (100,000))
User A submits 3 proposal in different blocks but within an epoch. All 3 proposals are accepted into the block and put forward for voting.
"""


@pytest.mark.spam2
def test_spam_proposal_3_proposals_within_epoch(
        context,
        request):
    proposers = request.config.cache.get('spam_stakeholder_data', None)["proposers"]

    proposals = 3
    start = time.time()
    utils.pause_until_new_epoch()
    current_epoch = apiMod.getEpochData().epoch.seq
    logging.info(f"Submitting %s proposals in epoch {current_epoch}")

    responses = []
    for i in range(3):
        proposed_block = apiMod.get_api_statistics().statistics.block_height
        logging.info(f"Current block for proposal {proposed_block}")
        result = governMod.NewAsset(context, proposers[2], "n/a", state='Open')
        responses.append(result)
        new_block = apiMod.get_api_statistics().statistics.block_height
        while new_block == proposed_block:
            time.sleep(1)
            new_block = apiMod.get_api_statistics().statistics.block_height
    latest_epoch = apiMod.getEpochData().epoch.seq
    assert latest_epoch == current_epoch, f"epoch has rolled so test is invalid"
    logging.info(f"Submitted {proposals} proposals in epoch {latest_epoch} { time.time() - start} secs")
    assert len(responses) == 3, f"All three proposals were not accepted in one epoch {current_epoch}"
    print(responses)

    return


"""
Too many proposals
User A creates a valid proposal. They then create a second and third proposal.
 They then attempt to create a forth but it is rejected. This is all within an epoch.
"""


@pytest.mark.spam3
def test_spam_proposal_4rejected_proposals_within_epoch(request, context):
    proposers = request.config.cache.get('spam_stakeholder_data', None)["proposers"]

    utils.pause_until_new_epoch()
    current_epoch = apiMod.getEpochData().epoch.seq
    logging.info(f"Submitting %s proposals in epoch {current_epoch}")

    start = time.time()
    logging.info("Submitting 4 stakeholders - start")

    responses = []
    submit_only = [False,False,False,True]
    for i in range(4):
        current_epoch = apiMod.getEpochData().epoch.seq
        logging.info(f"Current epoch {current_epoch}")
        result = governMod.NewAsset(context, proposers[2], "n/a", state='Open', submit_only=submit_only[i])
        current_epoch = apiMod.getEpochData().epoch.seq
        responses.append(result)
    assert apiMod.getEpochData().epoch.seq == current_epoch, f"epoch has rolled test is now invalid"
    logging.info(f"Submitted 4 stakeholders in epoch {current_epoch}- end {time.time() - start} secs")

    assert [prop_id for prop_id in itertools.islice(responses, 0,
                                                    2)] is not None, "Proposals 1 to 3 (which spam should not reject) do not all have propId"
    assert responses[3] is None, "Fourth proposal (which spam should reject) has a propId"
    return


"""
Moving proposal tokens after epoch starts for proposals

User A creates a valid proposal, had enough propose tokens at epoch start to submit a proposal but they
 are all moved out of their account. They are still able to submit proposal because the proposing amount
  at epoch start defines their proposal count for the whole epoch

User A did not have any propose tokens at the start of the epoch. Enough tokens are transferred to them
before they submit a proposal. The proposal is rejected because they did not have enough tokens at the start of the epoch.

"""

@pytest.mark.spam4
def test_spam_unstake_during_epoch(
        request,
        context):

    cache = request.config.cache.get('spam_stakeholder_data', None)

    min_stake_for_proposals = cache["min_stake_for_proposals"]
    proposers = cache["proposers"]
    proposer_eth = cache["proposer_eth"]
    pubkey = context["walletsPubKeys"][proposers[0]]
    bridge_instance, bridge_contract_address = stakingMod.web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')

    #  reset to start of 2m epoch
    utils.pause_until_new_epoch()
    current_epoch = apiMod.getEpochData().epoch.seq
    logging.info(f"Submitting %s proposals in epoch {current_epoch}")

    req = trd.PartyStakeRequest(party=pubkey)
    current_stake = grpc_stub_trd_data().PartyStake(req).current_stake_available

    logging.info(f"Proposal Stake available is {current_stake}")

    stake_receipt, txn_hash = stakingMod.removeStakeFromStakingBridge(bridge_instance,
                                                                      min_stake_for_proposals,
                                                                      pubkey,
                                                                      proposer_eth[0])

    assert stake_receipt.status == 1, 'removeStakeFromStakingBridge for spam test has not been successful'

    current_stake = grpc_stub_trd_data().PartyStake(req).current_stake_available
    logging.info("Party Stake balance after:%s" % current_stake)

    # User creates a valid proposal, had enough propose tokens at epoch start to submit a proposal but they are all moved out of their account
    assert governMod.NewAsset(context, proposers[0], "n/a", state='Open') is not None

    logging.info("Current EPOCH seq %s" % apiMod.getEpochData().epoch.seq)
    utils.pause_until_new_epoch()
    logging.info("New EPOCH seq %s" % apiMod.getEpochData().epoch.seq)

    from_eth_account = proposer_eth[1]
    to_eth_account = proposer_eth[0]
    # User did not have any propose tokens at the start of the epoch. Enough tokens are transferred to them before they submit a proposal
    pubkey = context["walletsPubKeys"][proposers[0]]
    stake_receipt, txn_hash = stakingMod.transferStake(bridge_instance,
                                                       min_stake_for_proposals,
                                                       pubkey,
                                                       from_eth_account,
                                                       to_eth_account)
    assert stake_receipt.status == 1
    # The proposal is rejected because they did not have enough tokens at the start of the epoch
    assert governMod.NewAsset(context, proposers[1], "n/a", state='Open') is not None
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

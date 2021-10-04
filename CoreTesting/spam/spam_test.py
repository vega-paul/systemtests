import time
from concurrent.futures import ThreadPoolExecutor
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import logging
import asyncio
from asyncio.locks import Semaphore

from CoreTesting import conftest
import pytest

semaphore = Semaphore(2)

LOGGER = logging.getLogger(__name__)


@pytest.fixture(scope="module", autouse=True)
async def setupSpamTestData(set_stake_holder,
                            GetNetworkParams,
                            grpc_stub_trd_data,
                            stakingBridgeBalance,
                            fix_web3_instance):

    pytest.networkparams = GetNetworkParams()["networkParameters"]
    spam_protection_proposal_min_tokens = \
        [x["value"] for x in pytest.networkparams if x["key"] == "spam.protection.proposal.min.tokens"][0]
    less_min_tokens = int(spam_protection_proposal_min_tokens) - int(spam_protection_proposal_min_tokens[:-1])
    pytest.min_stake_for_proposals = int(spam_protection_proposal_min_tokens)

    pytest.proposer_less_min_wallet, pytest.proposer_less_min_eth_account = await set_stake_holder(less_min_tokens)
    pytest.voter_less_min_wallet, pytest.voter_less_min_eth_account = await set_stake_holder(less_min_tokens)
    pytest.proposer_min_stake_wallet, pytest.proposer_min_stake_eth_account = await set_stake_holder(
        int(spam_protection_proposal_min_tokens))
    pytest.voter_min_stake_wallet, pytest.voter_min_stake_eth_account = await set_stake_holder(
        int(spam_protection_proposal_min_tokens))

    bridge_instance, bridge_contract_address = fix_web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    token_instance, token_contract_address = fix_web3_instance('VEGA', 'Base_Faucet_Token_ABI')
    dps = token_instance.functions.decimals().call()

    bal = stakingBridgeBalance(bridge_instance,pytest.proposer_less_min_eth_account,pytest.walletsPubKeys[pytest.proposer_less_min_wallet])
    LOGGER.info("Staking Bridge balance for proposer <min %s is %s tokens" % (pytest.proposer_less_min_wallet, bal))
    assert bal == less_min_tokens


    bal = stakingBridgeBalance(bridge_instance, pytest.voter_less_min_eth_account,
                               pytest.walletsPubKeys[pytest.voter_less_min_wallet])
    LOGGER.info("Staking Bridge balance for voter <min %s is %s tokens" % (pytest.voter_less_min_wallet, bal))
    assert bal == less_min_tokens


    bal = stakingBridgeBalance(bridge_instance, pytest.proposer_min_stake_eth_account,
                               pytest.walletsPubKeys[pytest.proposer_min_stake_wallet])
    LOGGER.info("Staking Bridge balance for proposer =min %s is %s tokens" % (pytest.proposer_min_stake_wallet, bal))
    assert bal == int(spam_protection_proposal_min_tokens)

    bal = stakingBridgeBalance(bridge_instance, pytest.voter_min_stake_eth_account,
                               pytest.walletsPubKeys[pytest.voter_min_stake_wallet])
    LOGGER.info("Staking Bridge balance for voter =min %s is %s tokens" % (pytest.voter_min_stake_wallet, bal))
    assert bal == int(spam_protection_proposal_min_tokens)
    time.sleep(5)
"""
Submitting a proposal with not enough vote tokens - (Available tokens < min_proposing_tokens (100,000))
"""


@pytest.mark.spam1
@pytest.mark.asyncio
async def test_spam_proposal_under_min_votes(NewBuiltInAsset_Proposal_Chain_Submission,
                                             GetNewMarketIdFromPropStream,
                                             grpc_stub_trd_data):
    evtBusTypeList = [conftest.busEventTypeDict.get("Proposal")["Val"]]
    ebus_evnts = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=50
    )
    ref = conftest.stringRand(15)
    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=pytest.proposer_less_min_wallet,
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
async def test_spam_proposal_3_proposals_within_epoch(
        grpc_stub_trd_data,
        UpdateNetworkParam,
        CheckNetworkParam,
        NewAsset):
    """
    Epoc length network param is updated
    Check on chain events
    """
    await UpdateNetworkParam(
        proposer=pytest.proposer_min_stake_wallet,
        voter=pytest.voter_min_stake_wallet,
        keyChange="validators.epoch.length",
        valChange="5m",
    )
    #
    # # epoch should be defaulting to 1m on zero-genesis.json
    CheckNetworkParam('validators.epoch.length', '5m')

    a1 = asyncio.ensure_future(NewAsset(pytest.stake_holders[0], "n/a", state='Open'))
    a2 = asyncio.ensure_future(NewAsset(pytest.stake_holders[0], "n/a", state='Open'))

    loop = asyncio.get_event_loop()
    loop.run_forever()

    time.sleep(5)
    for na in range(3):
        prop_id = await NewAsset(pytest.stake_holders[0], "n/a", state='Open')
        assert prop_id is not None
    return


"""
Too many proposals
User A creates a valid proposal. They then create a second and third proposal.
 They then attempt to create a forth but it is rejected. This is all within an epoch.
"""


@pytest.mark.spam3
@pytest.mark.asyncio
async def test_spam_proposal_4rejected_proposals_within_epoch(
        grpc_stub_trd_data,
        UpdateNetworkParam,
        CheckNetworkParam,
        NewAsset):
    """
    Epoc length network param is updated
    Check on chain events
    """

    await UpdateNetworkParam(
        proposer=pytest.proposer_min_stake_wallet,
        voter=pytest.voter_min_stake_wallet,
        keyChange="validators.epoch.length",
        valChange="5m",
    )
    #
    # # epoch should be defaulting to 1m on zero-genesis.json
    chk = CheckNetworkParam('validators.epoch.length', '5m')
    time.sleep(5)
    for na in range(3):
        prop_id = await NewAsset(pytest.proposer_min_stake_wallet, "n/a", state='Open')
        assert prop_id is not None
    rejected_prop_id = await NewAsset(pytest.proposer_min_stake_wallet, "n/a", state='Open')
    assert rejected_prop_id is None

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
@pytest.mark.asyncio
async def test_spam_unstake_during_epoch(
        grpc_stub_trd_data,
        UpdateNetworkParam,
        CheckNetworkParam,
        NewAsset,
        removeStakeFromStakingBridge,
        fix_web3_instance):
    """
    Epoc length network param is updated
    Check on chain events
    """
    await UpdateNetworkParam(
        proposer=pytest.proposer_min_stake_wallet,
        voter=pytest.voter_min_stake_wallet,
        keyChange="validators.epoch.length",
        valChange="5m",
    )
    #
    # # epoch should be defaulting to 1m on zero-genesis.json
    chk = CheckNetworkParam('validators.epoch.length', '5m')
    time.sleep(10)

    bridge_instance, bridge_contract_address = fix_web3_instance('erc20_bridge_1', 'ERC20_bridge_ABI')

    stake_receipt, txn_hash = removeStakeFromStakingBridge(bridge_instance,
                                                           pytest.min_stake_for_proposals,
                                                           pytest.stake_holder_has_min_stake_wallet_pubkey,
                                                           pytest.stake_holder_has_min_stake_eth_acc)

    assert stake_receipt.status == 1, 'removeStakeFromStakingBridge for spam test has not been successful'
    # submit propsal which should be successful
    assert await NewAsset(pytest.stake_holder_has_min_stake, pytest.stake_holders[3], state='Open') is not None

    return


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

import logging
import time

import pytest

import settings
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils, tendermint
from modules.walletMod import walletsMod
from modules.apiMod.apiMod import get_api

api = get_api()
max_block_retries = 20
spam_break_rules_msg = "the transaction per block limit has been reached"
network_params = "app_state.network_parameters"


@pytest.fixture(autouse=True)
def client_interaction_setup(market, traders):
    # Create a new stakeholder for spam client interaction tests
    networkMod.stakeholders(
        settings.context,
        ("clie_spam_proposer", 1, governMod.token_threshold(type="Asset")),
        deposit=True,
    )
    # start the tx per block at default
    reset_spam_pow_numberofTxPerBlock()
    yield
    reset_spam_pow_numberofTxPerBlock()


def reset_spam_pow_numberofTxPerBlock():
    governMod.param_change(settings.context, keyChange="spam.pow.numberOfTxPerBlock", valChange=10)


def set_spam_pow_numberofTxPerBlock(value):
    proposal = governMod.param_change(settings.context, keyChange="spam.pow.numberOfTxPerBlock", valChange=value)
    # determine block for above NP
    return int(proposal.state_block)


def set_spam_pow_difficulty(value):
    proposal = governMod.param_change(settings.context, keyChange="spam.pow.difficulty", valChange=value)
    # determine block for above NP
    return int(proposal.state_block)


def get_spam_pow_difficulty():
    return int(networkMod.return_network_param("spam.pow.difficulty"))


def get_spam_pow_numberOfTxPerBlock():
    return int(networkMod.return_network_param("spam.pow.numberOfTxPerBlock"))


def set_spam_pow_increase_difficulty(value):
    proposal = governMod.param_change(settings.context, keyChange="spam.pow.increaseDifficulty", valChange=value)
    # determine block for above NP
    return int(proposal.state_block)


def set_spam_pow_numberOfPastBlocks(value):
    proposal = governMod.param_change(settings.context, keyChange="spam.pow.numberOfPastBlocks", valChange=value)
    # determine block for above NP
    return int(proposal.state_block)


def set_spam_protection_max_delegations(value):
    governMod.param_change(settings.context, keyChange="spam.protection.max.delegations", valChange=value)


def set_spam_protection_max_votes(value):
    governMod.param_change(settings.context, keyChange="spam.protection.max.votes", valChange=value)


def set_spam_protection_max_proposals(value):
    governMod.param_change(settings.context, keyChange="spam.protection.max.proposals", valChange=value)


def set_wallet_v2(context):
    settings.context["use_wallet_v1"] = False


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_decreased_max_trx_not_sent():
    """
    The parameter spam.pow.numberofTxPerBlock is decreased. Verify that:
    The new parameter is communicated to and adapted/used by the wallet, i.e., if a user has too many transactions according
    to the new parameter, the wallet does not submit the excess transactions and returns an appropriate error message OR
    delays sending the transactions. (0011-NP-CLIE-001)
    """
    set_spam_pow_numberofTxPerBlock(3)
    set_spam_pow_increase_difficulty(0)
    height_register, hash_responses, wallet_warnings, trx_block_register = submit_trxs(
        number_trxs_to_send=5, max_trx=3, async_trx=False
    )
    assert len(wallet_warnings) == 2
    assert all("the transaction per block limit has been reached" in ww for ww in wallet_warnings)
    assert len(hash_responses) == 3


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_wallet_submits_excess_with_higher_pow_difficulty():
    """
    The parameter spam.pow.numberofTxPerBlock is decreased.
    The new parameter is communicated to and adapted/used by the wallet, i.e., if a user has too many transactions according
    to the new parameter, AND if the parameter spam.pow.increaseDifficulty is set to 1, the wallet submits the excess
    transactions by submitting a PoW of higher difficulty. (0011-NP-CLIE-002)
    """
    set_spam_pow_difficulty(4)
    base_pow_diff = get_spam_pow_difficulty()
    set_spam_pow_increase_difficulty(1)
    np_block_height = set_spam_pow_numberofTxPerBlock(3)

    # Wait for a couple of blocks before starting the test so that the above network param change is complete
    utils.pause_for_n_blocks(n_blocks=2)
    curr_block = int(networkMod.get_api_statistics().statistics.block_height)
    assert curr_block > int(np_block_height), "Network not producing blocks, investigate"

    to_send = 6
    max_trxs = 3

    height_register, hash_responses, wallet_warnings, _ = submit_trxs(
        number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False, np_block=np_block_height
    )
    assert len(wallet_warnings) == 0
    assert len(hash_responses) == to_send
    logging.info(f"{height_register=} {base_pow_diff=}")

    # we can get up to 3(max_trxs) txns with diff 4(set_spam_pow_difficulty) - the rest will be >set_spam_pow_difficulty
    no_of_eq_pow_diffs = [x[1] for x in height_register].count(base_pow_diff)
    assert no_of_eq_pow_diffs <= max_trxs
    no_of_gt_pow_diffs = len([x[1] for x in height_register if x[1] > base_pow_diff])
    assert to_send - no_of_eq_pow_diffs == no_of_gt_pow_diffs

    # Ensure all diffs across the responses are >= set_spam_pow_difficulty
    assert all(x[1] >= base_pow_diff for x in height_register), f"Found trx pow difficulty < base_difficulty"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_multi_height_tied_block_increase_max():
    """
    The parameter spam.pow.numberOfTxPerBlock is increased. Verify that:
    This is communicated to the wallet, and the wallet uses the new parameter for each transaction tied to a block with a height higher than the one in which the change happened.
    This means that a wallet, for each transaction tied to a block with a height lower than the one in which the change happened will honour the previous limit. (0011-NP-CLIE-003)
    This means that a wallet, for each transaction tied to a block with a height higher than the one in which the change happened will honour the new limit. (0011-NP-CLIE-004)
    """

    # process trx set in first tied block
    set_spam_pow_numberofTxPerBlock(1)
    set_spam_pow_increase_difficulty(0)
    to_send = 3
    max_trxs = 1
    height_register, hash_responses, wallet_warnings, trx_block_register = submit_trxs(
        number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
    )
    assert len(wallet_warnings) == to_send - max_trxs
    assert len(hash_responses) == max_trxs

    # process trx set in second tied block
    max_trxs = 3
    np_block_height = set_spam_pow_numberofTxPerBlock(max_trxs)
    logging.info(
        f"set_spam_pow_numberofTxPerBlock increased to 3 now - next batch all expected to be accepted in 1 block and tied to 1 block"
    )
    trx_honoured = False
    now = time.time()
    while time.time() < now + 20:
        height_register, hash_responses, wallet_warnings, _ = submit_trxs(
            number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
        )
        trx_tied_block = int(height_register[0][2])
        # loop until transaction tied to blocks greater that np block
        # should honour the new np value i.e. 3
        if trx_tied_block > np_block_height:
            trx_honoured = True
            break

    logging.info(f"left loop {get_spam_pow_numberOfTxPerBlock()}")
    assert trx_honoured, f"Timed out searching for trx with tied block > NP trx block"

    # Ensure above trx tied to a block with a height higher than the one in which the change happened will honour the new limit
    assert len(wallet_warnings) == 0
    assert len(hash_responses) == to_send


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_difficulty_increased():
    """
    The parameter spam.pow.difficulty is increased. Verify that:
    This is communicated to the wallet, and the wallet uses the new parameter for each transaction tied to a block with a
    height higher than the one in which the change happened. (0011-NP-CLIE-005)
    """

    to_send = 4
    max_trxs = 2
    set_spam_pow_increase_difficulty(1)
    set_spam_pow_numberofTxPerBlock(max_trxs)
    np_block_height = set_spam_pow_difficulty(2)
    increase_pow_diff = get_spam_pow_difficulty()

    retry = 0
    retry_max = 5
    base_pow_diff = increase_pow_diff
    trx_honoured = False
    while retry <= retry_max and not trx_honoured:
        retry = +1
        # increase base difficulty each retry
        base_pow_diff += 1
        np_block_height = set_spam_pow_difficulty(base_pow_diff)
        logging.info(f"Retry #{retry} Increase base difficulty to {base_pow_diff}")
        now = time.time()
        while now + 20 > time.time():
            height_register, hash_responses, wallet_warnings, _ = submit_trxs(
                number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
            )
            trx_tied_block = int(height_register[0][2])
            # loop until transaction tied to blocks greater that np block
            # should honour the new np value i.e. 10
            if trx_tied_block > np_block_height:
                trx_honoured = True
                break

    assert trx_honoured, f"Timed out searching for trx with tied block > NP base diff block"

    max_trx_set = height_register[:max_trxs]
    excess_trxs = height_register[max_trxs:]
    logging.info(f"{max_trx_set=}")
    logging.info(f"{excess_trxs=}")
    assert all(
        x[1] >= base_pow_diff for x in max_trx_set
    ), f"Found trx pow difficulty < base_difficulty in 1st batch {max_trx_set}"
    assert all(
        x[1] >= base_pow_diff + 1 for x in excess_trxs
    ), f"Found trx pow difficulty < base_difficulty+1 in excess {excess_trxs}"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_difficulty_decreased():
    """
    The parameter spam.pow.difficulty is decreased. Verify that
    This is communicated to the wallet, and the wallet uses these new parameters for each transaction tied to a block with
    a height higher than the one in which the change happened. (0011-NP-CLIE-006)
    """

    to_send = 4
    max_trxs = 2
    set_spam_pow_increase_difficulty(1)
    set_spam_pow_numberofTxPerBlock(max_trxs)
    np_block_height = set_spam_pow_difficulty(6)
    pow_diff = get_spam_pow_difficulty()

    retry = 0
    retry_max = 5
    trx_honoured = False
    base_pow_diff = pow_diff
    while retry <= retry_max and not trx_honoured:
        retry = +1
        # decrease base difficulty each retry
        base_pow_diff -= 1
        np_block_height = set_spam_pow_difficulty(base_pow_diff)
        logging.info(f"Retry #{retry} Decrease base difficulty to {base_pow_diff}")
        now = time.time()
        while now + 20 > time.time():
            height_register, hash_responses, wallet_warnings, _ = submit_trxs(
                number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
            )
            trx_tied_block = int(height_register[0][2])
            # loop until transaction tied to blocks greater that np block
            # should honour the new np value i.e. 10
            if trx_tied_block > np_block_height:
                trx_honoured = True
                break

    assert trx_honoured, f"Timed out searching for trx with tied block > NP base diff block"

    max_trx_set = height_register[:max_trxs]
    excess_trxs = height_register[max_trxs:]
    logging.info(f"{max_trx_set=}")
    logging.info(f"{excess_trxs=}")
    assert all(
        x[1] >= base_pow_diff for x in max_trx_set
    ), f"Found trx pow difficulty < base_difficulty in 1st batch {max_trx_set}"
    assert all(
        x[1] >= base_pow_diff + 1 for x in excess_trxs
    ), f"Found trx pow difficulty < base_difficulty+1 in excess {excess_trxs}"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_increase_difficulty_set_one():
    """
    The parameter spam.pow.increaseDifficulty is changed from 0 to 1. Verify that
    This is communicated to the wallet, and wallet uses the new parameter for each transaction tied to a block with a height
    higher than the one in which the change happened. This requires the wallet to be subjected to a difficulty increase due
    to too many messages (0011-NP-CLIE-007)
    """
    to_send = 6
    max_trxs = 3
    set_spam_pow_increase_difficulty(0)
    set_spam_pow_numberofTxPerBlock(max_trxs)
    set_spam_pow_difficulty(1)
    pow_diff = get_spam_pow_difficulty()

    retry = 0
    retry_max = 10
    trx_honoured = False
    while retry <= retry_max and not trx_honoured:
        retry = +1
        # decrease base difficulty each retry
        base_pow_diff = pow_diff - retry
        np_block_height = set_spam_pow_increase_difficulty(1)
        logging.info(f"Retry #{retry} Increase base difficulty to {base_pow_diff}")
        now = time.time()
        while now + 20 > time.time():
            height_register, hash_responses, wallet_warnings, _ = submit_trxs(
                number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
            )
            trx_tied_block = int(height_register[0][2])
            # loop until transaction tied to blocks greater that np block
            # should honour the new np value i.e. 10
            if trx_tied_block > np_block_height:
                trx_honoured = True
                break

    assert trx_honoured, f"Timed out searching for trx with tied block > NP base diff block"

    max_trx_set = height_register[:max_trxs]
    excess_trxs = height_register[max_trxs:]
    logging.info(f"{max_trx_set=}")
    logging.info(f"{excess_trxs=}")
    assert all(
        x[1] >= base_pow_diff for x in max_trx_set
    ), f"Found trx pow difficulty < base_difficulty in 1st batch {max_trx_set}"
    assert all(
        x[1] >= base_pow_diff + 1 for x in excess_trxs
    ), f"Found trx pow difficulty < base_difficulty+1 in excess {excess_trxs}"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_decrease_difficulty_set_to_zero():
    """
    The parameter spam.pow.decreaseDifficulty is changed from 1 to 0. Verify that
    This is communicated to the wallet, and wallet uses the new parameter for each transaction tied to a block with a
    height higher than the one in which the change happened. The wallet should submit no more than spam.pow.numberofTxPerBlock
    number of transactions when tied to a block higher than the one in which the change happened. In case of excess
    transactions (i.e. greater than spam.pow.numberofTxPerBlock), transactions should not be sent and returns an
    appropriate error message OR reprocesses the transactions. (0011-NP-CLIE-008)
    """
    to_send = 4
    max_trxs = 3
    set_spam_pow_increase_difficulty(1)
    set_spam_pow_numberofTxPerBlock(max_trxs)
    set_spam_pow_difficulty(4)
    pow_diff = get_spam_pow_difficulty()

    retry = 0
    retry_max = 5
    trx_honoured = False
    while retry <= retry_max and not trx_honoured:
        retry = +1
        # decrease base difficulty each retry
        base_pow_diff = pow_diff - retry
        np_block_height = set_spam_pow_increase_difficulty(0)
        logging.info(f"Retry #{retry} spam.pow.increaseDifficulty=0")
        now = time.time()
        while now + 20 > time.time():
            height_register, hash_responses, wallet_warnings, _ = submit_trxs(
                number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
            )
            trx_tied_block = int(height_register[0][2])
            # loop until transaction tied to blocks greater that np block
            # should honour the new np value i.e. 10
            if trx_tied_block > np_block_height:
                trx_honoured = True
                break

    assert trx_honoured, f"Timed out searching for trx with tied block > NP base diff block"
    assert len(wallet_warnings) == 1, "Expected 1 trx rejected warning msg"
    assert all("the transaction per block limit has been reached" in ww for ww in wallet_warnings)
    assert len(height_register) == 3, "Expected 3 accepted trxs"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_submit_more_votes_than_spam_protection_max_votes(context, market):
    """
    Submit significantly (ten times) more votes than allowed (SpamProtectionMaxVotes = 3)
    for the same proposal at the same time, and verify that the wallet does not allow more than
    (SpamProtectionMaxVotes = 3) to be submitted simultaneously,
    i.e., does not cause the account to get blocked.(0011-NP-CLIE-012)
    """
    # Set the epoch length to something manageable
    utils.reset_epoch(context, "15s")
    no_of_txnx_to_pump_in = 10
    # First set the param value
    governMod.param_change(settings.context, keyChange="spam.protection.max.votes", valChange=3)

    max_votes = int(networkMod.return_network_param("spam.protection.max.votes"))
    proposer = settings.context["clie_spam_proposer"][0][0]
    voter = proposer
    _asset = governMod.Asset(closeTimeOffSec=58, enactTimeOffSec=60)  # needs to exceed epoch
    _asset.propose(proposer=proposer, no_vote=True, state="Open", ref="CLIE-tests")
    assert _asset.current_proposal.id is not None and _asset.current_proposal.event is not None

    utils.pause_until_new_epoch()  # submit votes all in one epoch
    start_epoch = networkMod.getEpochData().epoch.seq

    # Submit 10 votes simultaneously
    vote_results_1 = networkMod.submit_multiple_vote_transactions_to_pool(
        number_of_txns=no_of_txnx_to_pump_in, proposal_id=_asset.current_proposal.id, voter=voter, vote_yn="Yes"
    )
    logging.info(f"Parallel Vote submission results {vote_results_1}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in v
        for v in vote_results_1
    )
    logging.info(f"Parallel Vote submission Exception count is {exception_count}")
    assert (
        exception_count == no_of_txnx_to_pump_in - max_votes
    ), f"Exception count does not match - expected {no_of_txnx_to_pump_in - max_votes}, actual {exception_count}"
    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"

    # Submit 10 votes serially in a new epoch
    utils.pause_until_new_epoch()  # submit votes all in one epoch
    start_epoch = networkMod.getEpochData().epoch.seq
    # Submit 10 votes serially - one after another
    vote_results_2 = networkMod.submit_multiple_vote_transactions(
        number_of_txns=no_of_txnx_to_pump_in, proposal_id=_asset.current_proposal.id, voter=voter, vote_yn="Yes"
    )
    logging.info(f"Serial Vote submission results {vote_results_2}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in v
        for v in vote_results_2
    )
    logging.info(f"Serial Vote submission Exception count is {exception_count}")
    assert (
        exception_count == no_of_txnx_to_pump_in - max_votes
    ), f"Exception count does not match - expected {no_of_txnx_to_pump_in - max_votes}, actual {exception_count}"

    # Check and make sure the party is not banned by the above actions by placing an order
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=7,
        price=1000,
        side="Sell",
        trader=voter,
        tforce="GTC",
        confirm_order=True,
        ord_ref="Spam Tests",
    )
    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_submit_more_proposals_than_spam_protection_max_proposals(context, market):
    """
    Submit significantly (ten times) more proposals than allowed (SpamProtectionMaxProposals = 3)
    at the same time (from an account that has more than SpamProtectionMinTokensForProposal tokens),
    and verify that the wallet does not allow more than (SpamProtectionMaxProposals = 3)
    to be submitted simultaneously, i.e.,
    does not cause the account to get blocked.(0011-NP-CLIE-013)
    """
    # Set the epoch length to something manageable
    utils.reset_epoch(context, "15s")
    no_of_txnx_to_pump_in = 10
    # First set the param value
    governMod.param_change(settings.context, keyChange="spam.protection.max.proposals", valChange=3)

    max_proposals = int(networkMod.return_network_param("spam.protection.max.proposals"))
    proposer = settings.context["clie_spam_proposer"][0][0]

    # Submit 10 proposals simultaneously
    utils.pause_until_new_epoch()
    start_epoch = networkMod.getEpochData().epoch.seq
    proposal_results_1 = networkMod.submit_multiple_proposal_transactions_to_pool(
        number_of_txns=no_of_txnx_to_pump_in, proposer=proposer, state="Open"
    )
    logging.info(f"Parallel Proposal submission result is{proposal_results_1}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in p
        for p in proposal_results_1
    )
    logging.info(f"Parallel Proposal submission Exception count is {exception_count}")
    assert (
        exception_count == no_of_txnx_to_pump_in - max_proposals
    ), f"Exception count does not match - expected {no_of_txnx_to_pump_in - max_proposals}, actual {exception_count}"
    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"

    # Submit 10 proposals serially
    utils.pause_until_new_epoch()
    start_epoch = networkMod.getEpochData().epoch.seq
    proposal_results_2 = networkMod.submit_multiple_proposal_transactions(
        number_of_txns=no_of_txnx_to_pump_in, proposer=proposer, state="Open"
    )
    logging.info(f"Serial Proposal submission result is {proposal_results_2}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in p
        for p in proposal_results_2
    )
    logging.info(f"Serial Proposal submission Exception count is {exception_count}")
    assert (
        exception_count == no_of_txnx_to_pump_in - max_proposals
    ), f"Exception count does not match - expected {no_of_txnx_to_pump_in - max_proposals}, actual {exception_count}"

    # Check and make sure the party is not banned by the above actions by placing an order
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=7,
        price=1000,
        side="Sell",
        trader=proposer,
        tforce="GTC",
        confirm_order=True,
        ord_ref="Spam Tests",
    )
    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_submit_more_delegations_than_spam_protection_max_delegations(context, market, reset_stake_delegations):
    """
    Submit significantly (ten times) more delegation changes than allowed (SpamProtectionMaxDelegations = 390)
    at the same time (from an account that has more than SpamProtectionMinTokensForDelegation tokens),
    and verify that the wallet does not allow more than (SpamProtectionMaxProposals = 390)
    to be submitted simultaneously, i.e., does not cause the account to get blocked.(0011-NP-CLIE-014)
    """
    # Set the epoch length to something manageable
    utils.reset_epoch(context, "15s")
    no_of_txnx_to_pump_in = 10
    # First set the param value
    governMod.param_change(settings.context, keyChange="spam.protection.max.delegations", valChange=3)
    governMod.param_change(settings.context, keyChange="spam.protection.delegation.min.tokens", valChange=1)
    governMod.param_change(settings.context, keyChange="validators.delegation.minAmount", valChange=1)

    tokens_to_delegate = settings.context[network_params]["spam.protection.delegation.min.tokens"]
    max_delegations = int(networkMod.return_network_param("spam.protection.max.delegations"))
    delegator = settings.context["clie_spam_proposer"][0][0]

    node_details = networkMod.get_node_details()
    node_ids = [node_detail["id"] for node_detail in node_details]

    # Submit 10 delegations simultaneously
    utils.pause_until_new_epoch()
    start_epoch = networkMod.getEpochData().epoch.seq
    delegation_results_1 = networkMod.submit_multiple_delegation_transactions_to_pool(
        number_of_txns=no_of_txnx_to_pump_in,
        node_ids=node_ids,
        delegator=delegator,
        tokens_to_delegate=tokens_to_delegate,
    )
    logging.info(f"Parallel Delegation submission result is{delegation_results_1}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in d
        for d in delegation_results_1
    )
    logging.info(f"Parallel Delegation submission Exception count is {exception_count}")
    assert (
        exception_count == no_of_txnx_to_pump_in - max_delegations
    ), f"Exception count does not match - expected {no_of_txnx_to_pump_in - max_delegations}, actual {exception_count}"
    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"

    # Submit 10 delegtions serially
    utils.pause_until_new_epoch()
    start_epoch = networkMod.getEpochData().epoch.seq
    delegation_results_2 = networkMod.submit_multiple_delegation_transactions(
        number_of_txns=no_of_txnx_to_pump_in,
        node_ids=node_ids,
        delegator=delegator,
        tokens_to_delegate=tokens_to_delegate,
    )
    logging.info(f"Serial Delegation submission result is {delegation_results_2}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in d
        for d in delegation_results_2
    )
    logging.info(f"Serial Delegation submission Exception count is {exception_count}")
    assert (
        exception_count == no_of_txnx_to_pump_in - max_delegations
    ), f"Exception count does not match - expected {no_of_txnx_to_pump_in - max_delegations}, actual {exception_count}"

    # Check and make sure the party is not banned by the above actions by placing an order
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=7,
        price=1000,
        side="Sell",
        trader=delegator,
        tforce="GTC",
        confirm_order=True,
        ord_ref="Spam Tests",
    )
    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_submit_one_less_vote_than_spam_protection_max_votes(context, market):
    """
    Submit one vote less than (SpamProtectionMaxVotes = 3) , i.e., 2 votes in the same epoch.
    Once all votes are processed, submit 2 new votes at once (still in the same epoch).
    Verify that the wallet does not allow more than 1 to be submitted simultaneously,
    i.e., does not cause the account to get blocked.
    Submit 2 new simultaneous votes on that proposal in the next epoch
    and verify that the wallet allows it (and the account does not get blocked)(0011-NP-CLIE-015)
    """
    # Set the epoch length to something manageable
    utils.reset_epoch(context, "15s")
    no_of_txnx_to_pump_in = 2
    # First set the param value
    governMod.param_change(settings.context, keyChange="spam.protection.max.votes", valChange=3)

    max_votes = int(networkMod.return_network_param("spam.protection.max.votes"))
    proposer = settings.context["clie_spam_proposer"][0][0]
    voter = proposer
    _asset = governMod.Asset(closeTimeOffSec=58, enactTimeOffSec=60)  # needs to exceed epoch
    _asset.propose(proposer=proposer, no_vote=True, state="Open", ref="CLIE-tests")
    assert _asset.current_proposal.id is not None and _asset.current_proposal.event is not None

    utils.pause_until_new_epoch()  # submit votes all in one epoch
    start_epoch = networkMod.getEpochData().epoch.seq

    # First Submit 2 votes simultaneously - they will go through fine
    vote_results_1 = networkMod.submit_multiple_vote_transactions_to_pool(
        number_of_txns=no_of_txnx_to_pump_in, proposal_id=_asset.current_proposal.id, voter=voter, vote_yn="Yes"
    )
    logging.info(f"Parallel Vote submission results {vote_results_1}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in v
        for v in vote_results_1
    )
    logging.info(f"Parallel Vote submission Exception count is {exception_count}")
    assert exception_count == 0, f"Exception count does not match - expected 0, actual {exception_count}"

    # Wait for a couple of blocks before submitting the remaining votes
    utils.pause_for_n_blocks(n_blocks=2)

    # Now Submit 2 more votes simultaneously - one should go through and another should error
    vote_results_1 = networkMod.submit_multiple_vote_transactions_to_pool(
        number_of_txns=no_of_txnx_to_pump_in, proposal_id=_asset.current_proposal.id, voter=voter, vote_yn="Yes"
    )
    logging.info(f"Parallel Vote submission results {vote_results_1}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in v
        for v in vote_results_1
    )
    logging.info(f"Parallel Vote submission Exception count is {exception_count}")
    assert exception_count == 1, f"Exception count does not match - expected 1, actual {exception_count}"

    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"

    # Submit 2 votes serially in a new epoch
    utils.pause_until_new_epoch()  # submit votes all in one epoch
    utils.pause_for_n_blocks(n_blocks=2)
    start_epoch = networkMod.getEpochData().epoch.seq
    # Submit 2 votes serially - one after another
    vote_results_2 = networkMod.submit_multiple_vote_transactions(
        number_of_txns=no_of_txnx_to_pump_in, proposal_id=_asset.current_proposal.id, voter=voter, vote_yn="Yes"
    )
    logging.info(f"Serial Vote submission results {vote_results_2}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in v
        for v in vote_results_2
    )
    logging.info(f"Serial Vote submission Exception count is {exception_count}")
    assert exception_count == 0, f"Exception count does not match - expected 0, actual {exception_count}"

    # Wait for a couple of blocks before submitting the remaining votes
    utils.pause_for_n_blocks(n_blocks=2)

    # Now Submit 2 more votes serially - one should go through and another should error
    vote_results_2 = networkMod.submit_multiple_vote_transactions(
        number_of_txns=no_of_txnx_to_pump_in, proposal_id=_asset.current_proposal.id, voter=voter, vote_yn="Yes"
    )
    logging.info(f"Serial Vote submission results {vote_results_2}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in v
        for v in vote_results_2
    )
    logging.info(f"Serial Vote submission Exception count is {exception_count}")
    assert exception_count == 1, f"Exception count does not match - expected 1, actual {exception_count}"

    # Check and make sure the party is not banned by the above actions by placing an order
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=7,
        price=1000,
        side="Sell",
        trader=voter,
        tforce="GTC",
        confirm_order=True,
        ord_ref="Spam Tests",
    )
    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"

    # Wait for a fresh epoch to start
    utils.pause_until_new_epoch()
    utils.pause_for_n_blocks(n_blocks=2)

    # Now submit 2 more votes - they should go through
    vote_results_1 = networkMod.submit_multiple_vote_transactions_to_pool(
        number_of_txns=no_of_txnx_to_pump_in, proposal_id=_asset.current_proposal.id, voter=voter, vote_yn="Yes"
    )
    logging.info(f"Parallel Vote submission results {vote_results_1}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in v
        for v in vote_results_1
    )
    logging.info(f"Parallel Vote submission Exception count is {exception_count}")
    assert exception_count == 0, f"Exception count does not match - expected 0, actual {exception_count}"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_submit_one_less_proposal_than_spam_protection_max_proposals(context, market):
    """
    Submit one proposal less than (SpamProtectionMaxProposals = 3) , i.e., 2 proposals in an epoch from an account
    that has more than SpamProtectionMinTokensForProposal tokens).
    Once all proposals are processed, submit 2 new proposals at once (still in the same epoch).
    Verify that the wallet does not allow more than 1 proposal to be submitted simultaneously,
    i.e., does not cause the account to get blocked. Submit 2 new proposals at the same time in the next epoch
    and verify that the wallet allows it (and the account does not get blocked)(0011-NP-CLIE-016)
    """
    # Set the epoch length to something manageable
    utils.reset_epoch(context, "15s")
    no_of_txnx_to_pump_in = 2
    # First set the param value
    governMod.param_change(settings.context, keyChange="spam.protection.max.proposals", valChange=3)

    max_proposals = int(networkMod.return_network_param("spam.protection.max.proposals"))
    proposer = settings.context["clie_spam_proposer"][0][0]

    # Submit 2 proposals simultaneously
    utils.pause_until_new_epoch()
    start_epoch = networkMod.getEpochData().epoch.seq
    proposal_results_1 = networkMod.submit_multiple_proposal_transactions_to_pool(
        number_of_txns=no_of_txnx_to_pump_in, proposer=proposer, state="Open"
    )
    logging.info(f"Parallel Proposal submission result is{proposal_results_1}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in p
        for p in proposal_results_1
    )
    logging.info(f"Parallel Proposal submission Exception count is {exception_count}")
    assert exception_count == 0, f"Exception count does not match - expected 0, actual {exception_count}"

    # Wait for a couple of blocks before submitting the remaining proposals
    utils.pause_for_n_blocks(n_blocks=2)

    # Now submit the remaining 2 proposals
    proposal_results_1 = networkMod.submit_multiple_proposal_transactions_to_pool(
        number_of_txns=no_of_txnx_to_pump_in, proposer=proposer, state="Open"
    )
    logging.info(f"Parallel Proposal submission result is{proposal_results_1}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in p
        for p in proposal_results_1
    )
    logging.info(f"Parallel Proposal submission Exception count is {exception_count}")
    assert exception_count == 1, f"Exception count does not match - expected 1, actual {exception_count}"

    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"

    # Submit 2 proposals serially
    utils.pause_until_new_epoch()
    utils.pause_for_n_blocks(n_blocks=2)

    start_epoch = networkMod.getEpochData().epoch.seq
    proposal_results_2 = networkMod.submit_multiple_proposal_transactions(
        number_of_txns=no_of_txnx_to_pump_in, proposer=proposer, state="Open"
    )
    logging.info(f"Serial Proposal submission result is {proposal_results_2}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in p
        for p in proposal_results_2
    )
    logging.info(f"Serial Proposal submission Exception count is {exception_count}")
    assert exception_count == 0, f"Exception count does not match - expected 0, actual {exception_count}"

    # Wait for a couple of blocks before submitting the remaining proposals
    utils.pause_for_n_blocks(n_blocks=2)

    # Now submit the remaining 2 proposals
    proposal_results_2 = networkMod.submit_multiple_proposal_transactions(
        number_of_txns=no_of_txnx_to_pump_in, proposer=proposer, state="Open"
    )
    logging.info(f"Serial Proposal submission result is {proposal_results_2}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in p
        for p in proposal_results_2
    )
    logging.info(f"Serial Proposal submission Exception count is {exception_count}")
    assert exception_count == 1, f"Exception count does not match - expected 1, actual {exception_count}"

    # Check and make sure the party is not banned by the above actions by placing an order
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=7,
        price=1000,
        side="Sell",
        trader=proposer,
        tforce="GTC",
        confirm_order=True,
        ord_ref="Spam Tests",
    )
    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"

    # Now wait for a fresh epoch and submit 2 proposals
    utils.pause_until_new_epoch()
    utils.pause_for_n_blocks(n_blocks=2)

    proposal_results_2 = networkMod.submit_multiple_proposal_transactions(
        number_of_txns=no_of_txnx_to_pump_in, proposer=proposer, state="Open"
    )
    logging.info(f"Serial Proposal submission result is {proposal_results_2}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in p
        for p in proposal_results_2
    )
    logging.info(f"Serial Proposal submission Exception count is {exception_count}")
    assert exception_count == 0, f"Exception count does not match - expected 0, actual {exception_count}"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_submit_one_less_delegation_than_spam_protection_max_delegations(context, market):
    """
    Submit one delegation less than (SpamProtectionMaxDelegations = 10) , i.e., 9 delegations in the same epoch
    from an account that has more than SpamProtectionMinTokensForDelegation tokens).
    Once all delegations are processed, submit 5 new delegations at once (still in the same epoch).
    Verify that the wallet does not allow more than 1 delegation to be submitted simultaneously,
    i.e., does not cause the account to get blocked.
    Submit 10 new delegations at once in the next epoch and verify that the wallet allows it
    (and the account does not get blocked).(0011-NP-CLIE-017)
    """
    # Set the epoch length to something manageable
    utils.reset_epoch(context, "15s")
    no_of_txnx_to_pump_in = 2
    # First set the param value
    governMod.param_change(settings.context, keyChange="spam.protection.max.delegations", valChange=3)

    tokens_to_delegate = settings.context[network_params]["spam.protection.delegation.min.tokens"]
    max_delegations = int(networkMod.return_network_param("spam.protection.max.delegations"))
    delegator = settings.context["clie_spam_proposer"][0][0]

    node_details = networkMod.get_node_details()
    node_ids = [node_detail["id"] for node_detail in node_details]

    # Submit 2 delegations simultaneously
    utils.pause_until_new_epoch()
    start_epoch = networkMod.getEpochData().epoch.seq
    delegation_results_1 = networkMod.submit_multiple_delegation_transactions_to_pool(
        number_of_txns=no_of_txnx_to_pump_in,
        node_ids=node_ids,
        delegator=delegator,
        tokens_to_delegate=tokens_to_delegate,
    )
    logging.info(f"Parallel Delegation submission result is{delegation_results_1}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in d
        for d in delegation_results_1
    )
    logging.info(f"Parallel Delegation submission Exception count is {exception_count}")
    assert exception_count == 0, f"Exception count does not match - expected 0, actual {exception_count}"

    # Wait for a couple of blocks before submitting the remaining delegations
    utils.pause_for_n_blocks(n_blocks=2)

    # Now submit the remaining 2 delegations
    delegation_results_1 = networkMod.submit_multiple_delegation_transactions_to_pool(
        number_of_txns=no_of_txnx_to_pump_in,
        node_ids=node_ids,
        delegator=delegator,
        tokens_to_delegate=tokens_to_delegate,
    )
    logging.info(f"Parallel Delegation submission result is{delegation_results_1}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in d
        for d in delegation_results_1
    )
    logging.info(f"Parallel Delegation submission Exception count is {exception_count}")
    assert exception_count == 1, f"Exception count does not match - expected 1, actual {exception_count}"

    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"

    # Submit 2 delegations serially
    utils.pause_until_new_epoch()
    utils.pause_for_n_blocks(n_blocks=2)

    start_epoch = networkMod.getEpochData().epoch.seq
    delegation_results_2 = networkMod.submit_multiple_delegation_transactions(
        number_of_txns=no_of_txnx_to_pump_in,
        node_ids=node_ids,
        delegator=delegator,
        tokens_to_delegate=tokens_to_delegate,
    )
    logging.info(f"Serial Delegation submission result is {delegation_results_2}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in d
        for d in delegation_results_2
    )
    logging.info(f"Serial Delegation submission Exception count is {exception_count}")
    assert exception_count == 0, f"Exception count does not match - expected 0, actual {exception_count}"

    # Wait for a couple of blocks before submitting the remaining delegations
    utils.pause_for_n_blocks(n_blocks=2)

    # Now submit the remaining 2 delegations
    delegation_results_2 = networkMod.submit_multiple_delegation_transactions(
        number_of_txns=no_of_txnx_to_pump_in,
        node_ids=node_ids,
        delegator=delegator,
        tokens_to_delegate=tokens_to_delegate,
    )
    logging.info(f"Serial Delegation submission result is {delegation_results_2}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in d
        for d in delegation_results_2
    )
    logging.info(f"Serial Delegation submission Exception count is {exception_count}")
    assert exception_count == 1, f"Exception count does not match - expected 1, actual {exception_count}"

    # Check and make sure the party is not banned by the above actions by placing an order
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=7,
        price=1000,
        side="Sell",
        trader=delegator,
        tforce="GTC",
        confirm_order=True,
        ord_ref="Spam Tests",
    )
    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"

    # Now wait for a new epoch and submit 2 delegations
    utils.pause_until_new_epoch()
    utils.pause_for_n_blocks(n_blocks=2)

    delegation_results_2 = networkMod.submit_multiple_delegation_transactions(
        number_of_txns=no_of_txnx_to_pump_in,
        node_ids=node_ids,
        delegator=delegator,
        tokens_to_delegate=tokens_to_delegate,
    )
    logging.info(f"Serial Delegation submission result is {delegation_results_2}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in d
        for d in delegation_results_2
    )
    logging.info(f"Serial Delegation submission Exception count is {exception_count}")
    assert exception_count == 0, f"Exception count does not match - expected 0, actual {exception_count}"


@pytest.mark.parametrize("party_count", ["Single", "Multiple"])
@pytest.mark.full
@pytest.mark.spam_wallet
def test_multiple_transactions_across_multiple_epochs(context, party_count, market):
    """
    Create a key with sufficient tokens to be allowed to submit proposals and delegations
    (i.e., more than SpamProtectionMinTokensForDelegation and SpamProtectionMinTokensForProposal.
    Submit random (but valid) votes, delegation changes, transactions and proposals in sets of at least 13 each at the
    same time, at a rate of one set per second. Let that run for 4 epochs, with an epoch length of at least 100 blocks.
    Verify that the wallet returns an error for the excess transactions OR reprocesses the transactions.
    Verify the account never gets banned, and that the client never crashed. (0011-NP-CLIE-018)

    Create 20 keys with sufficient tokens to be allowed proposals and delegations
    (i.e., more than SpamProtectionMinTokensForDelegation and SpamProtectionMinTokensForProposal.
    For all keys (within their respective wallets), submit random (but valid) votes, delegation changes, transactions
    and proposals in sets of at least 13 each at the same time, at a rate of one set per second.
    Let that run for 4 epochs, with an epoch length of at least 100 blocks.
    Verify that the wallet returns an error for the excess transactions OR reprocesses the transactions.
    Verify that no account ever gets banned, and that the clients never crash. (0011-NP-CLIE-019)
    """
    if party_count == "Single":
        spam_trader_count = 1
    else:
        spam_trader_count = 5

    no_of_txnx_to_pump_in = 4
    # First set the param value
    set_spam_pow_numberofTxPerBlock(3)
    set_spam_pow_increase_difficulty(0)

    set_spam_protection_max_delegations(3)
    set_spam_protection_max_votes(3)
    set_spam_protection_max_proposals(3)

    max_txns_per_block = int(networkMod.return_network_param("spam.pow.numberOfTxPerBlock"))
    max_votes = int(networkMod.return_network_param("spam.protection.max.votes"))
    max_delegations = int(networkMod.return_network_param("spam.protection.max.delegations"))
    max_proposals = int(networkMod.return_network_param("spam.protection.max.proposals"))

    tokens_to_delegate = settings.context[network_params]["spam.protection.delegation.min.tokens"]
    node_details = networkMod.get_node_details()
    node_ids = [node_detail["id"] for node_detail in node_details]

    spam_user = []
    spam_traders = networkMod.stakeholders(
        settings.context,
        ("clie_spam_proposer", spam_trader_count, governMod.token_threshold(type="Asset")),
        deposit=True,
        force_new=True,
    )
    for i in range(len(spam_traders)):
        spam_user.append(spam_traders[i][0])

    # Create a proposal for the voter to vote
    _asset = governMod.Asset(closeTimeOffSec=58, enactTimeOffSec=60)  # needs to exceed epoch
    _asset.propose(proposer=spam_user[0], no_vote=True, state="Open", ref="CLIE-tests")
    assert _asset.current_proposal.id is not None and _asset.current_proposal.event is not None

    # Set the epoch length as per the requirement
    utils.reset_epoch(context, "60s")
    epoch_start_time = time.time()
    epoch_length = int(networkMod.return_network_param("validators.epoch.length")[:-1])
    utils.pause_for_n_blocks(n_blocks=2)

    epoch = networkMod.getEpochData().epoch.seq
    logging.info(f"Spam wallet tests start epoch {epoch}")
    target_epoch = epoch + 4
    new_epoch = True
    new_epoch_spam_trader_count = 0
    # Now , start pumping in the transactions
    while epoch <= target_epoch:
        for i in range(len(spam_user)):
            vote_results = networkMod.submit_multiple_vote_transactions(
                number_of_txns=no_of_txnx_to_pump_in,
                proposal_id=_asset.current_proposal.id,
                voter=spam_user[i],
                vote_yn="Yes",
            )
            exception_count = sum(
                "party has already submitted the maximum number of transactions of this type per epoch" in v
                for v in vote_results
            )
            if new_epoch:
                assert (
                    exception_count == no_of_txnx_to_pump_in - max_votes
                ), f"Exception count does not match - expected {no_of_txnx_to_pump_in-max_votes}, actual {exception_count}"
            else:
                assert (
                    exception_count == no_of_txnx_to_pump_in
                ), f"Exception count does not match - expected {no_of_txnx_to_pump_in}, actual {exception_count}"

            new_epoch, epoch = check_if_epoch_has_rolled(epoch=epoch, new_epoch=new_epoch, party_id=spam_traders[i][1])
            proposal_results = networkMod.submit_multiple_proposal_transactions(
                number_of_txns=no_of_txnx_to_pump_in, proposer=spam_user[i], state="Open"
            )
            exception_count = sum(
                "party has already submitted the maximum number of transactions of this type per epoch" in p
                for p in proposal_results
            )
            if new_epoch:
                assert (
                    exception_count == no_of_txnx_to_pump_in - max_proposals
                ), f"Exception count does not match - expected {no_of_txnx_to_pump_in-max_proposals}, actual {exception_count}"
            else:
                assert (
                    exception_count == no_of_txnx_to_pump_in
                ), f"Exception count does not match - expected {no_of_txnx_to_pump_in}, actual {exception_count}"

            new_epoch, epoch = check_if_epoch_has_rolled(epoch=epoch, new_epoch=new_epoch, party_id=spam_traders[i][1])
            delegation_results = networkMod.submit_multiple_delegation_transactions(
                number_of_txns=no_of_txnx_to_pump_in,
                node_ids=node_ids,
                delegator=spam_user[i],
                tokens_to_delegate=tokens_to_delegate,
            )
            exception_count = sum(
                "party has already submitted the maximum number of transactions of this type per epoch" in d
                for d in delegation_results
            )
            if new_epoch:
                assert (
                    exception_count == no_of_txnx_to_pump_in - max_delegations
                ), f"Exception count does not match - expected {no_of_txnx_to_pump_in - max_delegations}, actual {exception_count}"
            else:
                assert (
                    exception_count == no_of_txnx_to_pump_in
                ), f"Exception count does not match - expected {no_of_txnx_to_pump_in}, actual {exception_count}"

            height_register, hash_responses, wallet_warnings, trx_block_register = submit_trxs(
                number_trxs_to_send=no_of_txnx_to_pump_in,
                max_trx=max_txns_per_block,
                async_trx=False,
                trader=spam_user[i],
                all_tied=False,
            )
            assert len(wallet_warnings) <= no_of_txnx_to_pump_in - max_txns_per_block
            assert all("the transaction per block limit has been reached" in ww for ww in wallet_warnings)

            # Wait a few blocks before submitting the below order as its quite possible that the test is too quick
            # and tries to place the order in the same block as the previous transactions and get rejected
            utils.pause_for_n_blocks(n_blocks=1)

            # Check and make sure the party is not banned by the above actions by placing an order
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=7,
                price=1000,
                side="Sell",
                trader=spam_user[i],
                tforce="GTC",
                confirm_order=True,
                ord_ref="Spam Tests",
            )

            if new_epoch:
                logging.info(f"Key is - {spam_traders[i][1]}")
                new_epoch_spam_trader_count += 1
            if new_epoch_spam_trader_count == len(spam_user) and new_epoch:
                new_epoch_spam_trader_count = 0
                new_epoch = False
            # This test submits a lot of different types of transactions continuously over 4 epochs
            # In a small number of cases the transactions submitted land on either side on an epoch which causes the
            # test to be flaky , so adding logic not to pump in any transactions for 2 secs on either side of an epoch
            if epoch_start_time + epoch_length - 2 <= time.time():
                # Wait until the epoch has rolled over
                utils.pause_until_new_epoch()
                epoch_start_time = epoch_start_time + epoch_length
            new_epoch, epoch = check_if_epoch_has_rolled(epoch=epoch, new_epoch=new_epoch, party_id=spam_traders[i][1])

    # End of the test make sure the user is not banned by placing an order
    for i in range(len(spam_user)):
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=7,
            price=1000,
            side="Sell",
            trader=spam_user[i],
            tforce="GTC",
            confirm_order=True,
            ord_ref="Spam Tests",
        )
    epoch = networkMod.getEpochData().epoch.seq
    logging.info(f"Spam wallet tests end epoch {epoch}")
    assert epoch >= target_epoch, "Tests did not run to the required epoch!!!"


def submit_trxs(
    number_trxs_to_send, max_trx=None, multi_block=None, async_trx=True, np_block=None, trader=None, all_tied=True
):
    logging.info(f"Submitting trxs {number_trxs_to_send=}")
    market = settings.context["MarketID"]
    if trader is None:
        tr1 = settings.context["traders"][1]
    else:
        tr1 = trader
    return_args = {"success": False}
    met_block_reqs = False
    try_count = 0
    order_profile = [
        {
            "market": market,
            "size": 5,
            "price": 1000,
            "side": "Buy",
            "trader": tr1,
            "tforce": "GTC",
            "confirm_order": False,
        }
    ]
    now = time.time()
    while try_count <= max_block_retries and not met_block_reqs:
        spam_statistics = networkMod.get_api_spam_statistics(party_id=settings.context["pubkeys"][tr1], as_json=True)

        """
        We se spam statistics to establish the parties block height before submitting the trxs
        to ensure its > block height returned from changing the network parameter values. This gaurantees the
        wallet has picked uo the latest NP values.
        """

        if np_block is not None:
            party_height = int(spam_statistics["statistics"]["pow"]["blockStates"][-1]["blockHeight"])
            if party_height <= np_block:
                if time.time() > now + 60:
                    logging.info(f"Failed to find party height {party_height} > NP block height {np_block}")
                    return return_args
                continue

        logging.info(f"retry submit trx {get_spam_pow_numberOfTxPerBlock()}")
        try_count += 1

        if async_trx:
            logging.info(f"Submitting a batch of orders in via a work pool #{try_count}")
            trx_wallet_responses = ordersMod.submit_limit_orders_to_pool(order_profile, duplicate=number_trxs_to_send)
        else:
            trx_wallet_responses = []
            logging.info(f"Submitting a batch of orders serially #{try_count}")
            for t in range(number_trxs_to_send):
                trx_wallet_responses.append(
                    ordersMod.limit_order_submit(
                        settings.context,
                        market=market,
                        price=1000,
                        side="Buy",
                        trader=tr1,
                        tforce="GTC",
                        confirm_order=False,
                    )
                )
        return_args = parse_wallet_responses(trx_wallet_responses, max_trx, multi_block, all_tied)
        if return_args["success"]:
            break
        # Increase the amount of time to wait based on the number of retry count
        # As there have been instances where the various nodes are not in sync and need to give it some time to catch up
        # So giving the nodes some additional time to catch up will make these tests more robust
        if try_count <= max_block_retries:
            logging.info(f"Pausing for {try_count+1} blocks... #{try_count}")
            utils.pause_for_n_blocks(try_count + 1)
    assert return_args["success"]
    heights_register = return_args["heights_register"]
    hash_responses = return_args["hash_responses"]
    wallet_warnings = return_args["wallet_warnings"]
    trx_block_register = return_args["trx_block_register"]
    logging.info(f"Blocked Trxs {len(heights_register)=} {len(hash_responses)=} {len(wallet_warnings)=}")

    return heights_register, hash_responses, wallet_warnings, trx_block_register


def confirm_excess_sent_at_higher_difficulty(wallet_responses, normal_difficulty, higher_difficulty):
    # calc difficulties for each trx

    for wr in wallet_responses:
        input_data = wr[""]
        tx_id = wr[""]
        nonce = wr[""]
        block_height, leading_zeros = walletsMod.get_difficulty_level_used_in_transaction(
            input_data=None, tx_ix=None, nonce=None
        )


def parse_wallet_responses(trx_wallet_responses, max_trx=None, multi_block=None, all_tied=True):
    """
    Parse the wallet responses - build registers and establish success
    """
    logging.info(f"parse_wallet_responses {get_spam_pow_numberOfTxPerBlock()}")
    success = False
    now = time.time()
    i = 0
    while time.time() < now + 5:
        logging.info(f"Start parsing wallet responses - Iteration {i}")
        i += 1
        trx_block_register = []
        tied_height_register = []
        heights_register = []
        wallet_warnings = []
        hash_responses = []
        for idx, w in enumerate(trx_wallet_responses):
            # logging.info(f"processing Response#{idx} {w}")
            if "transactionHash" in w:
                tx_hash = w["transactionHash"]
                hash_responses.append(w)
                if tendermint.transaction_in_block(tx_hash):
                    trx_block_height = int(tendermint.return_tm_details(tx_hash)["height"])
                    trx_block_register.append(trx_block_height)

                    # return tied_block and difficulty
                    trx_pow_tied_block_height, submitted_difficulty_level = return_tied_block(w)
                    tied_height_register.append(trx_pow_tied_block_height)
                    logging.info("Processing wallet response - updating register")

                    if all_tied:
                        # if any block heights are not unique then we need to retry
                        if not trx_block_register.count(trx_block_register[0]) == len(trx_block_register):
                            logging.info(
                                f"Failed to find all trxs tied to same block height {trx_block_height} - current register[0] {trx_block_register[0]}...need to resend trxs"
                            )
                            return {"success": False}

                        # if any tied heights are not unique then we need to retry
                        if not tied_height_register.count(tied_height_register[0]) == len(tied_height_register):
                            logging.info(
                                f"Trx found tied to unique block {trx_pow_tied_block_height} - register has {tied_height_register[0]}..."
                            )
                            return {"success": False}
                    heights_register.append((trx_block_height, submitted_difficulty_level, trx_pow_tied_block_height))
                else:
                    logging.info(f"No tendermint trx in block? - retrying")
                    break
            else:
                logging.info("Processing wallet response - warning found")
                wallet_warnings.append(w)

        logging.info(f"Details for Iteration {i}")
        logging.info(f"Hash Responses {hash_responses}")
        logging.info(
            "Height Register values [(block_the txn_appeared_in, pow_difficulty, block_number_used_to_calculate_pow)"
        )
        logging.info(f"Height Register {heights_register}")
        logging.info(
            "Block Register contains the list of block numbers where the transactions were included as per Tendermint"
        )
        logging.info(f"Block Register {trx_block_register}")
        logging.info(f"Wallet warning {wallet_warnings}")

        if len(trx_block_register) == 0:
            logging.info(f"Transactions not yet in block according to tendermint. Waiting.")
            time.sleep(0.2)
            continue
        # did we update register for each trx?
        if all_tied:
            if len(hash_responses) == len(heights_register):
                success = True
        else:
            if (
                len(hash_responses) == len(heights_register)
                and len(wallet_warnings) == len(trx_wallet_responses) - max_trx
            ):
                logging.info(f"In the loop here ...")
                success = True
                break

        if multi_block and len(set(trx_block_register)) > 1:
            logging.info(f"Trxs spread over too many blocks. Did not achieve case: retrying")
            return {
                "success": False,
                "heights_register": heights_register,
                "hash_responses": hash_responses,
                "wallet_warnings": wallet_warnings,
                "trx_block_register": trx_block_register,
            }
        if len(hash_responses) < max_trx:
            return {"success": False}

        # If we find the correct number of transactions all in same block, then success and exit loop
        for i in range(len(trx_block_register)):
            if trx_block_register.count(trx_block_register[i]) == max_trx:
                success = True

        if success or len(trx_wallet_responses) == len(trx_block_register) + len(wallet_warnings):
            break

        time.sleep(0.5)

    if success:
        return {
            "success": success,
            "heights_register": heights_register,
            "hash_responses": hash_responses,
            "wallet_warnings": wallet_warnings,
            "trx_block_register": trx_block_register,
        }
    else:
        return {"success": False}


def return_tied_block(trx):
    tx_id = trx["transaction"]["pow"]["tid"]
    nonce = trx["transaction"]["pow"].get("nonce", 0)
    input_data = trx["transaction"]["input_data"]
    logging.info(f"getting trx difficulty level {tx_id=} {nonce=} {input_data=}")
    return walletsMod.get_difficulty_level_used_in_transaction(input_data, tx_id, nonce)


def check_if_epoch_has_rolled(epoch=None, new_epoch=None, party_id=None, timeout=5):
    now = time.time()
    curr_epoch = networkMod.getEpochData().epoch.seq
    core_rest_response = api.get_rest(
        rest_base_url=settings.get_base_url()["core_rest_url"], urls=["/statistics/spam/" + party_id]
    )
    logging.info(f"Spam Stats is {core_rest_response.json()}")
    core_curr_epoch = int(core_rest_response.json()["statistics"]["epochSeq"])
    if (curr_epoch != epoch or core_curr_epoch != epoch) and not new_epoch:
        logging.info("Inside the loop")
        new_epoch = True
        utils.pause_for_n_blocks(n_blocks=2)
        while time.time() <= now + timeout:
            core_rest_response = api.get_rest(
                rest_base_url=settings.get_base_url()["core_rest_url"], urls=["/statistics/spam/" + party_id]
            )
            core_curr_epoch = int(core_rest_response.json()["statistics"]["epochSeq"])
            if curr_epoch != core_curr_epoch:
                time.sleep(0.2)
            else:
                logging.info(f"Epoch has rolled {curr_epoch=} and {core_curr_epoch=}")
                return new_epoch, curr_epoch
        assert False, f"Epoch not rolled over correctly {curr_epoch=} vs {core_curr_epoch}"
    return new_epoch, epoch

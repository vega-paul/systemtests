import inspect
import json
import time
import pytest
from typing import Union

import settings
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.walletMod import walletsMod as Wallet
from modules.utils import utils, tendermint
from modules.vegacapsule import network
from modules.marketTrad import marketsTrading
from settings import *
import logging
from decorators import timefunc
import random
import base64

# spam https://github.com/vegaprotocol/specs-internal/blob/master/protocol/0062-SPAM-spam_protection.md


@pytest.fixture()
@timefunc
def delegator_more_than_spam():
    logging.info("%s %s setup-start %s" % ("*" * 30, inspect.currentframe().f_code.co_name, "*" * 30))
    more_than_min_spam_tokens = int(settings.context[network_params]["spam.protection.delegation.min.tokens"]) * 5
    stakeholder_type = ("delegator_more_than_spam", 1, more_than_min_spam_tokens)
    responses = networkMod.stakeholders(settings.context, stakeholder_type, force_new=False, deposit=False)
    try:
        networkMod.undelegate_all_for_trader(responses[0][0])
    except Exception as e:
        # This is the case where we're re-running test cases
        if "party has already proposed the maximum number of delegation requests per epoch" in str(e):
            utils.pause_until_new_epoch()
            networkMod.undelegate_all_for_trader(responses[0][0])
        else:
            raise
    settings.context["delegator_more_than_spam"] = responses[0]
    logging.info("%s %s setup-end %s" % ("*" * 30, inspect.currentframe().f_code.co_name, "*" * 30))


@pytest.fixture()
@timefunc
def proposer_less_than_spam():
    logging.info("%s %s setup-start %s" % ("*" * 30, inspect.currentframe().f_code.co_name, "*" * 30))
    less_than_min_spam_tokens = int(settings.context[network_params]["spam.protection.proposal.min.tokens"]) - 1
    stakeholder_type = ("proposer_less_than_spam", 1, less_than_min_spam_tokens)
    responses = networkMod.stakeholders(settings.context, stakeholder_type, force_new=False, deposit=False)
    settings.context["proposer_less_than_spam"] = responses[0]
    logging.info("%s %s setup-end %s" % ("*" * 30, inspect.currentframe().f_code.co_name, "*" * 30))


@pytest.fixture()
@timefunc
def voter_less_than_spam():
    logging.info("%s %s setup-start %s" % ("*" * 30, inspect.currentframe().f_code.co_name, "*" * 30))
    less_than_min_spam_tokens = int(settings.context[network_params]["spam.protection.voting.min.tokens"]) - 1
    stakeholder_type = ("voter_less_than_spam", 1, less_than_min_spam_tokens)
    responses = networkMod.stakeholders(settings.context, stakeholder_type, force_new=False, deposit=False)
    settings.context["voter_less_than_spam"] = responses[0]
    logging.info("%s %s setup-end %s" % ("*" * 30, inspect.currentframe().f_code.co_name, "*" * 30))


@pytest.fixture()
@timefunc
def delegator_less_than_one_token():
    logging.info("%s %s setup-start %s" % ("*" * 30, inspect.currentframe().f_code.co_name, "*" * 30))
    less_than_one_token = (10**18) - 1
    stakeholder_type = ("delegator_less_than_one_token", 1, less_than_one_token)
    responses = networkMod.stakeholders(settings.context, stakeholder_type, force_new=False, deposit=False)
    settings.context["delegator_less_than_one_token"] = responses[0]
    logging.info("%s %s setup-end %s" % ("*" * 30, inspect.currentframe().f_code.co_name, "*" * 30))
    return responses[0]


@pytest.fixture(scope="module", autouse=True)
@timefunc
def setup_spam_proposer():
    networkMod.stakeholders(
        settings.context,
        ("spam_proposer", 1, governMod.token_threshold(type="Asset")),
        deposit=True,
    )

    utils.reset_epoch(settings.context, epoch_len="5s")
    if not governMod.network_param_equals(
        "spam.protection.proposal.min.tokens",
        settings.context[network_params]["spam.protection.proposal.min.tokens"],
    ):
        governMod.param_change(
            settings.context,
            "spam.protection.proposal.min.tokens",
            settings.context[network_params]["spam.protection.proposal.min.tokens"],
        )
    if not governMod.network_param_equals(
        "spam.protection.voting.min.tokens",
        settings.context[network_params]["spam.protection.voting.min.tokens"],
    ):
        governMod.param_change(
            settings.context,
            "spam.protection.voting.min.tokens",
            settings.context[network_params]["spam.protection.voting.min.tokens"],
        )

    settings.context["spam_np_proposer"] = settings.context["spam_proposer"][0]
    settings.context = settings.context


@pytest.mark.spam
@pytest.mark.full
def test_reject_max_delegation(delegator_more_than_spam):
    """
    More than 360 delegation changes in one epoch (or, respectively,
     the value of spam.protection.max.delegation) (0062-SPAM-001)
     Need to ensure than all trx do not go into same block but are
     submitted in same epoch

    We can't guarantee 4 hashes back (via the wallet) from 3+1 trx as sometimes the first 3 make it into the same block.
    So we should gather all possible hashes for the 4 delegations, if we get 4 then make sure 1 hash is not in a block (via TM API),
     if we get three then all ok.
    """

    # PRE block spam check
    node_details = networkMod.get_node_details()
    delegator = settings.context["delegator_more_than_spam"][0]
    tokens_to_delegate = settings.context[network_params]["spam.protection.delegation.min.tokens"]
    max_delegations = int(settings.context[network_params]["spam.protection.max.delegations"])
    node_id = node_details[0]["id"]

    if not utils.reset_epoch(settings.context, epoch_len="30s"):
        utils.pause_until_new_epoch()  # start trx in new epoch

    threads = [
        utils.ThreadWithResult(
            target=networkMod.submit_delegation_trx,
            args=(
                settings.context,
                node_id,
                delegator,
                tokens_to_delegate,
                None,
                None,
                False,
            ),
        )  # Do not confirm del in parallel threads
        for i in range(3)
    ]

    start_epoch = networkMod.getEpochData().epoch.seq

    start_threads = [t.start() for t in threads]
    join_threads = [t.join() for t in threads]
    result_threads = [t.result for t in threads]
    # Wait once in the parent, for all three to be present.
    networkMod.wait_for_delegation(context, node_id, utils.trader_lookup(delegator), 3 * int(tokens_to_delegate))
    block_heights = [tendermint.return_tm_details(result["txHash"])["height"] for result in result_threads]
    logging.info(f"Block data for threads {block_heights}")

    curr_epoch = networkMod.getEpochData().epoch.seq
    assert curr_epoch == start_epoch, f"Cannot continue test - epoch has rolled {start_epoch} {curr_epoch}"
    response = networkMod.submit_delegation_trx(
        settings.context,
        node_id,
        delegator,
        tokens_to_delegate,
        confirm_delegation=False,
    )
    assert "txHash" not in response, f"Delegation trx in new block within same epoch has hash - this is unexpected"
    assert (
        "party has already submitted the maximum number of transactions of this type per epoch" in response
    ), f"Did not find expected wallet error in {response}"


@pytest.mark.spam
@pytest.mark.full
def test_reject_min_delegation_tokens(delegator_less_than_one_token):
    """
    Delegating while having less than one vega (10^18 of our smallest unit) (spam.protection.delegation.min.tokens)
    (0062-SPAM-002)
    """
    node_details = networkMod.get_node_details()

    staking_bridge = network.StakingBridge()
    tokens_staked = staking_bridge.stakingBridgeBalance(
        delegator_less_than_one_token[2], delegator_less_than_one_token[1]
    )
    node_id = node_details[0]["id"]
    delegate_resp = networkMod.submit_delegation_trx(
        context=settings.context,
        node_id=node_id,
        trader=delegator_less_than_one_token[0],
        amount=str(tokens_staked),
        confirm_delegation=False,
        wallet_err="the network blocked the transaction through the spam protection: party has insufficient associated governance tokens in their staking account to submit delegation request",
    )


@pytest.mark.spam
@pytest.mark.full
@timefunc
def test_spam_proposal_under_min_votes(proposer_less_than_spam):
    """
    Making a proposal when having less than 100.000 vega (spam.protection.proposal.min.tokens) (0062-SPAM-003)
    """
    low_stakeholder = settings.context["proposer_less_than_spam"][0]
    _asset = governMod.Asset()
    _asset.propose(proposer=low_stakeholder, wallet_exception_expected=True)
    assert (
        "the network blocked the transaction through the spam protection: party has insufficient associated governance tokens in their staking account to submit proposal request"
        in _asset.current_proposal.wallet_exception,
        f"Did not find expected wallet error in {_asset.current_proposal.wallet_exception}",
    )


@pytest.mark.full
@pytest.mark.spam
@timefunc
def test_spam_reduce_min_tokens_this_epoch(proposer_less_than_spam):
    """
    Reducing the value of network parameter spam.protection.proposal.min.tokens will reduce the number of parties rejected in the next epoch.(0062-SPAM-014)
    """
    np_proposer = settings.context["spam_np_proposer"][0]
    proposer_less_than_spam = settings.context["proposer_less_than_spam"][0]
    if not governMod.network_param_equals("validators.epoch.length", "20s"):
        param_response = governMod.param_change(settings.context, "validators.epoch.length", "20s")
        assert param_response.event["proposal"]["state"] == "STATE_ENACTED"

    utils.pause_until_new_epoch()  # epochs now at 20s

    _asset = governMod.Asset()
    logging.info(f"Going to submit proposal with {proposer_less_than_spam}")
    nps = networkMod.GetNetworkParams()
    paramVal = [x["value"] for x in nps["networkParameters"] if x["key"] == "spam.protection.proposal.min.tokens"]
    logging.info(f"balance of spam.protection.proposal.min.tokens {paramVal}")
    staking_bridge = network.StakingBridge()
    eth_account = settings.context["proposer_less_than_spam"][2]
    pub_wallet = settings.context["proposer_less_than_spam"][1]
    party_bal = staking_bridge.stakingBridgeBalance(eth_account, pub_wallet)
    logging.info(f"balance of party is {party_bal}")
    _asset.propose(
        proposer=proposer_less_than_spam, state="Open", wallet_exception_expected=True
    )  # expected to fail spam
    assert (
        "the network blocked the transaction through the spam protection: party has insufficient associated governance tokens in their staking account to submit proposal request"
        in _asset.current_proposal.wallet_exception,
        f"Did not find expected wallet error in {_asset.current_proposal.wallet_exception}",
    )

    # adjust spam proposal and voting params to allow next proposal through spam in next epoch

    proposal = governMod.param_change(
        settings.context,
        "spam.protection.proposal.min.tokens",
        str(int(settings.context[network_params]["spam.protection.proposal.min.tokens"]) - 1),
    )
    assert proposal.enacted
    proposal = governMod.param_change(
        settings.context,
        "spam.protection.voting.min.tokens",
        str(int(settings.context[network_params]["spam.protection.proposal.min.tokens"]) - 1),
    )
    assert proposal.enacted
    utils.pause_until_new_epoch()

    # proposer should be able to pass spam check and propose to Declined state in this epoch as
    # min token (proposal and voting)  was reduced previous epoch
    _asset = governMod.Asset()
    _asset.propose(
        proposer=proposer_less_than_spam,
        state="Rejected",
        proposal_exception_expected=True,
    )
    assert "PROPOSAL_ERROR_INSUFFICIENT_TOKENS" in _asset.current_proposal.rejection_reason
    utils.reset_epoch(settings.context, settings.context[network_params]["validators.epoch.length"])
    governMod.param_change(
        settings.context,
        "spam.protection.proposal.min.tokens",
        settings.context[network_params]["spam.protection.proposal.min.tokens"],
    )
    governMod.param_change(
        settings.context,
        "spam.protection.voting.min.tokens",
        settings.context[network_params]["spam.protection.voting.min.tokens"],
    )


@pytest.mark.spam
@pytest.mark.full
def test_exceed_spam_protection_max_proposals_within_epoch():
    """
    Making more than 3 proposals in one epoch (spam.protection.max.proposals) (0062-SPAM-004)
    """
    if not governMod.network_param_equals("spam.protection.max.proposals", "3"):
        governMod.param_change(settings.context, "spam.protection.max.proposals", "3", reset_param=True)
    utils.reset_epoch(settings.context, "30s")

    max = networkMod.return_network_param("spam.protection.max.proposals")
    proposer = settings.context["spam_np_proposer"][0]
    start_epoch = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()
    logging.info(f"Submitting {max} proposals in epoch {start_epoch}")

    max = 3
    count = 1
    while count <= max:
        proposal_response = governMod.just_propose_market(settings.context, proposer, "Open")
        utils.pause_for_n_blocks(1)
        count += 1
    utils.pause_for_n_blocks(1)  # ensure TRX expected to fail is in its own block
    proposal_response = governMod.just_propose_market(
        settings.context, proposer, "Open", wallet_exception_expected=True
    )
    assert (
        "the transaction will break the network's spam rules" in proposal_response,
        f"Did not find expected wallet error in {proposal_response}",
    )


@pytest.mark.spam
@pytest.mark.full
def test_spam_inadequate_vote_tokens(voter_less_than_spam):
    """
    Voting with less than 100 vega (spam.protection.voting.min.tokens) (0062-SPAM-005)
    """
    utils.pause_until_new_epoch()
    proposer = settings.context["spam_np_proposer"][0]
    voter = settings.context["voter_less_than_spam"][0]
    _asset = governMod.Asset()
    utils.pause_until_new_epoch()
    _asset.propose(proposer=proposer, no_vote=True)
    assert _asset.current_proposal.id is not None and _asset.current_proposal.event is not None
    _asset.current_proposal.vote(
        voter_profile=[voter],
        vote_profile=["Y"],
        confirm_vote=False,
        vote_wallet_exception={"0": True},
    )
    assert (
        "the network blocked the transaction through the spam protection: party has insufficient associated governance tokens in their staking account to submit votes"
        in _asset.current_proposal.vote_wallet_exception,
        f"Did not find expected wallet error in {_asset.current_proposal.wallet_exception}",
    )


@pytest.mark.spam
@pytest.mark.full
def test_spam_voting_exceeds_max_votes():
    """
    Voting more than 3 times on one proposal (spam.protection.max.votes) (0062-SPAM-006)
    Above thresholds are exceeded in one block, leading to a post-block-reject (0062-SPAM-007)
    Any rejection due to spam protection is reported to the user upon transaction submission detailing which criteria the key exceeded / not met (0062-SPAM-013)
    """
    settings.context = settings.context
    if not governMod.network_param_equals("spam.protection.max.votes", "3"):
        governMod.param_change(settings.context, "spam.protection.max.votes", "3")
    utils.reset_epoch(settings.context, "20s")
    max_votes = networkMod.return_network_param("spam.protection.max.votes")
    proposer = settings.context["spam_np_proposer"][0]
    voter = proposer
    _asset = governMod.Asset(closeTimeOffSec=58, enactTimeOffSec=60)  # needs to exceed epoch
    ref = utils.stringRand(10)
    utils.pause_until_new_epoch()  # propose and submit votes all in one epoch
    _asset.propose(proposer=proposer, no_vote=True, state="Open", ref=ref)
    assert _asset.current_proposal.id is not None and _asset.current_proposal.event is not None
    start_epoch = networkMod.getEpochData().epoch.seq
    start_block = networkMod.get_api_statistics().statistics.block_height
    logging.info(f"Submitting {max_votes} votes in epoch {start_epoch} block {start_block}")

    # governMod.GetProposalByRef(settings.context, ref)
    vote_profile = [
        {"id": _asset.current_proposal.id, "voter": voter, "vote_yn": "Yes"},
        {"id": _asset.current_proposal.id, "voter": voter, "vote_yn": "Yes"},
        {"id": _asset.current_proposal.id, "voter": voter, "vote_yn": "Yes"},
        {"id": _asset.current_proposal.id, "voter": voter, "vote_yn": "Yes"},
    ]

    blocK_retry = 0
    max_retries = 3
    while blocK_retry < max_retries:
        pool = utils.return_pool(workers=4)
        results = [
            pool.apply_async(
                governMod.just_submit_vote,
                (settings.context, v["id"], v["voter"], v["vote_yn"]),
            )
            for v in vote_profile
        ]
        utils.wait_next_block(start_block=start_block)
        vote_results = [p.get() for p in results]
        logging.info(
            f"Retry {blocK_retry} async vote submit complete in block {networkMod.get_api_statistics().statistics.block_height}"
        )
        # ensure only max votes appear in the event as above this threshold they were rejected - one vote should fail

        found_failure = False
        vote_not_spam_same_block = 0
        spam_vote = None

        for trx in vote_results:
            if "Application error" not in trx:
                tx_hash = trx["txHash"]
                trx_found = utils.scan_events(
                    busEventTypeDict.get("Vote")["Name"],
                    search_list=[tx_hash],
                    tmout=time.time() + 5,
                    prop=_asset.current_proposal.id,
                    rows_reqd=1,
                )
            else:
                trx_found = []
            if len(trx_found) == 0:
                if not found_failure:
                    assert (
                        "party has already submitted the maximum number of transactions of this type per epoch" in trx
                    )
                    found_failure = True
                    spam_vote = trx
                else:
                    raise AssertionError(f"Found multiple missing votes from vote events")
            else:
                block_found = json.loads(trx_found[0])["block"]
                if blocK_retry == 0:
                    prev_block_found = block_found
                if block_found != prev_block_found:
                    break
                else:
                    vote_not_spam_same_block += 1  # trx is in same block as previous
        if vote_not_spam_same_block == 3:
            break
        else:
            blocK_retry += 1

    assert vote_not_spam_same_block == 3, f"3 votes did not succeed in this epoch"
    assert found_failure, f"Spam vote not found in this epoch"


@pytest.mark.spam
@pytest.mark.pow
@pytest.mark.full
def test_submitting_multiple_transactions_reusing_proof_of_work_are_rejected(context, market):
    """
    Reusing the same PoW for several messages is detected and leads to a blocking of the account (0072-SPPW-002)
    """
    # Param Change
    governMod.param_change(context=context, keyChange="spam.pow.numberOfTxPerBlock", valChange="2")

    spam_pow_transactions_per_block = int(networkMod.return_network_param("spam.pow.numberOfTxPerBlock"))
    assert spam_pow_transactions_per_block == 2

    utils.pause_until_new_epoch()
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a random transaction ID and calculate nonce to reuse
    tx_id = utils.get_new_transaction_identifier()
    logging.info(f"Transaction ID is {tx_id}")
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash,
        txID=tx_id,
        difficulty=pow_difficulty,
        hashFunction="sha3_24_rounds",
    )

    # Log in to wallet ready to sign transactions
    wallet_name = context["valid_proposer"][0][0]
    pub_key = context["valid_proposer"][0][1]
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200

    # Try and submit 2 transaction with the same transaction id and nonce i.e. reuse the proof of work data
    # The first transaction should be added to a block and the next one shouldn't
    for i in range(0, 2):
        rand_number = str(random.randint(10, 99))
        input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(
            proposal_id=INVALID_TEST_PROPOSAL_ID + rand_number,
            block_height=block_height,
            chain_id=chain_id,
        )

        # Generate the signature for the input data
        base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
        r = wcli.signtx(base64_input_data, pub_key)
        hex_signature = json.loads(r.text)["hexSignature"]

        resp = Wallet.submit_transaction(
            input_data=input_data,
            signature=hex_signature,
            pub_key=pub_key,
            tx_id=tx_id,
            nonce=nonce,
        )
        logging.info(f"Tran No {i} Resp code is {resp.code} Resp is {resp}")

        utils.pause_for_n_blocks(n_blocks=3)
        txn_block = tendermint.transaction_in_block(str(resp.tx_hash))
        logging.info(f"Txn no {i} Txn block of transaction {str(resp.tx_hash)} is {txn_block}")

        if i == 0:
            assert (
                txn_block
            ), f"Expected transaction with hash {str(resp.tx_hash)} to be added to block, but hasn't been."
        else:
            assert txn_block is False

    utils.pause_until_new_epoch()

    # Try and submit 2 more transaction with the same transaction id and nonce i.e. reuse the proof of work data
    # None of the transactions will be added to the block as the proof of work transaction id has already been used
    for i in range(0, 2):
        rand_number = str(random.randint(10, 99))
        input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(
            proposal_id=INVALID_TEST_PROPOSAL_ID + rand_number,
            block_height=block_height,
            chain_id=chain_id,
        )

        # Generate the signature for the input data
        base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
        r = wcli.signtx(base64_input_data, pub_key)
        hex_signature = json.loads(r.text)["hexSignature"]

        resp = Wallet.submit_transaction(
            input_data=input_data,
            signature=hex_signature,
            pub_key=pub_key,
            tx_id=tx_id,
            nonce=nonce,
        )

        logging.info(f"Second Round - Tran No {i} Resp code is {resp.code} Resp is {resp}")

        utils.pause_for_n_blocks(n_blocks=3)
        txn_block = tendermint.transaction_in_block(str(resp.tx_hash))
        logging.info(f"Second Round - Txn no {i} Txn block of transaction {str(resp.tx_hash)} is {txn_block}")
        assert txn_block is False, f"Transaction hash {str(resp.tx_hash)} not expected in block,but found {txn_block}"

    utils.pause_until_new_epoch()

    # Place an order to make sure the party is NOT banned from placing transactions.
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=7,
        price=1000,
        side="Sell",
        trader=context["valid_proposer"][0][0],
        tforce="GTC",
        confirm_order=True,
    )


@pytest.mark.spam
@pytest.mark.pow
@pytest.mark.full
def test_submitting_multiple_transactions_reusing_tx_id_but_different_nonce_are_rejected(context, market):
    """
    Reusing a transaction identifier in a way that several transactions with the same ID end up in the same block
    is detected and leads to a blocking of the account (0072-SPPW-005)
    """
    # Param Change
    governMod.param_change(context=context, keyChange="spam.pow.numberOfTxPerBlock", valChange="2")

    spam_pow_transactions_per_block = int(networkMod.return_network_param("spam.pow.numberOfTxPerBlock"))
    assert spam_pow_transactions_per_block == 2

    utils.pause_until_new_epoch()
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a random transaction ID and calculate nonce to reuse
    tx_id = utils.get_new_transaction_identifier()
    logging.info(f"Transaction ID is {tx_id}")
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash,
        txID=tx_id,
        difficulty=pow_difficulty,
        hashFunction="sha3_24_rounds",
        multiple_nonce=True,
    )

    # Log in to wallet ready to sign transactions
    wallet_name = context["valid_proposer"][0][0]
    pub_key = context["valid_proposer"][0][1]
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200

    # Try and submit 2 transaction with the same transaction id and nonce i.e. reuse the proof of work data
    # The first transaction should be added to a block and the next one shouldn't
    for i in range(0, 2):
        rand_number = str(random.randint(10, 99))
        input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(
            proposal_id=INVALID_TEST_PROPOSAL_ID + rand_number,
            block_height=block_height,
            chain_id=chain_id,
        )

        # Generate the signature for the input data
        base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
        r = wcli.signtx(base64_input_data, pub_key)
        hex_signature = json.loads(r.text)["hexSignature"]

        resp = Wallet.submit_transaction(
            input_data=input_data,
            signature=hex_signature,
            pub_key=pub_key,
            tx_id=tx_id,
            nonce=nonce[i],
        )
        logging.info(f"Tran No {i} Resp code is {resp.code} Resp is {resp}")

        utils.pause_for_n_blocks(n_blocks=3)
        txn_block = tendermint.transaction_in_block(str(resp.tx_hash))
        logging.info(f"Txn no {i} Txn block of transaction {str(resp.tx_hash)} is {txn_block}")

        if i == 0:
            assert (
                txn_block
            ), f"Expected transaction with hash {str(resp.tx_hash)} to be added to block, but hasn't been."
        else:
            assert txn_block is False

    utils.pause_until_new_epoch()

    # Try and submit 2 more transaction with the same transaction id and nonce i.e. reuse the proof of work data
    # None of the transactions will be added to the block as the proof of work transaction id has already been used
    transaction_hash = []

    for i in range(0, 2):
        rand_number = str(random.randint(10, 99))
        input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(
            proposal_id=INVALID_TEST_PROPOSAL_ID + rand_number,
            block_height=block_height,
            chain_id=chain_id,
        )

        # Generate the signature for the input data
        base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
        r = wcli.signtx(base64_input_data, pub_key)
        hex_signature = json.loads(r.text)["hexSignature"]

        resp = Wallet.submit_transaction(
            input_data=input_data,
            signature=hex_signature,
            pub_key=pub_key,
            tx_id=tx_id,
            nonce=nonce[i],
        )

        logging.info(f"Second Round - Tran No {i} Resp code is {resp.code} Resp is {resp}")

        utils.pause_for_n_blocks(n_blocks=3)
        txn_block = tendermint.transaction_in_block(str(resp.tx_hash))
        logging.info(f"Second Round - Txn no {i} Txn block of transaction {str(resp.tx_hash)} is {txn_block}")
        assert txn_block is False, f"Transaction hash {str(resp.tx_hash)} not expected in block,but found {txn_block}"

    utils.pause_until_new_epoch()

    # Place an order to make sure the party is NOT banned from placing transactions.
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=7,
        price=1000,
        side="Sell",
        trader=context["valid_proposer"][0][0],
        tforce="GTC",
        confirm_order=True,
    )


@pytest.mark.parametrize(
    "epoch_length, ban_duration, sleep_time",
    [
        ("140s", 30, 2),
        # ('1776s', 37, 2)
    ],
)
@pytest.mark.wallet_v1
@pytest.mark.spam
@pytest.mark.full
def test_spam_blocked_for_duration(context, epoch_length, ban_duration, sleep_time, setup_spam_proposer):
    """
    If 50% of a parties votes/transactions are post-block-rejected, it is blocked for 4 Epochs and unblocked afterwards again (0062-SPAM-008)
    Parties that continue spamming are blocked and eventually unblocked again (0062-SPAM-011)
    A blocked account is unblocked after the maximum of 1/48 of an Epoch or 30 seconds. (0072-SPPW-006)
    It is possible for spam transactions to fill a block (0062-SPAM-010)
    """

    # 4 proposals from same party (concurrently)
    # 2 will be blocked and 2 accepted
    # so party is blocked for the maximum of 1/48 of an Epoch or 30 seconds

    # Wait for a new epoch to start the test, else the spam.protection.max.proposals will interfere with the tests
    utils.pause_until_new_epoch()

    proposer = context["spam_np_proposer"][0]
    logging.info(f"{proposer=}")

    if not governMod.network_param_equals("spam.protection.max.proposals", "2"):
        governMod.param_change(context, "spam.protection.max.proposals", "2")

    utils.reset_epoch(context, epoch_len=epoch_length)

    logging.info(f"Submitting multiple proposals in epoch...")
    market_profile = [
        {
            "proposer": proposer,
            "state": "Open",
            "proposal_exception_expected": "Spam",
            "ref": "1_possible_spam",
        },
        {
            "proposer": proposer,
            "state": "Open",
            "proposal_exception_expected": "Spam",
            "ref": "2_possible_spam",
        },
        {
            "proposer": proposer,
            "state": "Open",
            "proposal_exception_expected": "Spam",
            "ref": "3_possible_spam",
        },
        {
            "proposer": proposer,
            "state": "Open",
            "proposal_exception_expected": "Spam",
            "ref": "4_possible_spam",
        },
    ]

    retries = 10
    try_count = 1
    # In this case, we need the following things to be true:
    # - A party which is not currently over their max proposals per epoch
    # - That party to submit at least one valid proposal in a block.
    # - That party to submit at least as many proposals in the same block which are deemed invalid, due to being over
    # that party's per-epoch limit
    # This will cause them to be banned for 4 epochs for submitting too many proposals in a block, which is a subtly
    # different case to the case where proposals are rejected for too many per epoch, and the party is not banned, just
    # rejected/ignored for current epoch.
    # We will attempt this as follows:
    # Submit 4 proposals. We hope they will all be in the same block, but they may not. There are several ways these
    # proposals may actually be spread, some of which will trigger the banning, and some of which will trigger the
    # normal case where proposals are simply rejected (without a txHash) because they are over the regular per-epoch
    # limit, for the rest of the current epoch.
    # Valid: Block 1: All 4 proposals. Result Banned.
    # Valid: Block 1: 1 proposal, Block 2: 3 proposals. Result: Banned.
    # Invalid: Block 1: 3 proposals, Block 2: 1 proposal. Result: Not banned (33% props invalid in block 1).
    # Invalid: Block 1: 2 proposals, Block 2: 2 proposals. Result: Not banned (spam rejections on proposals 3&4).
    # Invalid: Any case with proposals spread over 3 or 4 blocks. Result: Not banned (spam rejections on proposals 3&4).

    success = False
    ban_timestamp = None
    while try_count <= retries and not success:
        pool = utils.return_pool(workers=4)
        pool_wallet_response = utils.submit_to_pool(context, governMod.just_propose_market, market_profile, pool=pool)
        assert len(pool_wallet_response) == 4, f"Not all proposal responses were returned {pool_wallet_response}"
        if scenario_achieved(pool_wallet_response):
            ban_timestamp = time.time()
            success = True
            break
        try_count += 1

        utils.pause_until_new_epoch()

    if not ban_timestamp:
        ban_timestamp = time.time()

    assert success, f"Failed to get proposals in the right blocks. See logs for more details."

    # party should be blocked for 4 epochs
    logging.info(f"Checking {proposer=} is banned from submitting proposal for the next {ban_duration} seconds")

    # get the unix time now
    now = time.time()

    # this is the ban duration that will be used to timeout
    timeout = ban_duration + 5

    while time.time() <= now + timeout:
        proposal_response = governMod.just_propose_market(
            context,
            proposer,
            "Open",
            wallet_exception_expected=True,
            proposal_exception_expected="Spam",
        )

        if "party is banned from submitting proposal until the earlier between" in proposal_response:
            continue
        else:
            break

    logging.info(f"ban_duration - tolerance: {ban_duration - 3}")
    logging.info(f"time.time() - ban_timestamp - 3: {time.time() - ban_timestamp}")
    logging.info(f"ban_duration + tolarance: {ban_duration + 3}")
    assert (
        ban_duration - 3 < time.time() - ban_timestamp < ban_duration + 3
    ), f"Ban not according to ban duration plus/minus tolerance."


def scenario_achieved(pool_wallet_response):
    # To work out which scenario happened, we should bear in mind:
    # If a proposal returns a tx_hash and that hash can be found in tendermint, it was in a block.
    # If a proposal returns a tx_hash and that hash cannot be found in tendermint, it was spam_rejected (wrong reason)
    # Therefore, if we do not receive a tx_hash or it cannot be found in tendermint, we know it was spam rejected
    # (wrong reason) and can infer success/failure from that. Otherwise, we can query the exact block a transction
    # made it into, and judge which scenario we achieved.
    # Given they may be split across multiple blocks, we need to retry over a couple seconds, since the second block
    # may not have been created yet.
    now = time.time()
    while time.time() < now + 2:
        blocks = []
        for w in pool_wallet_response:
            if "txHash" in w:
                tx_hash = w["txHash"]
                if tendermint.transaction_in_block(tx_hash):
                    blocks.append(int(tendermint.return_tm_details(tx_hash)["height"]))
        if len(blocks) == 0:
            logging.info(f"Transactions not yet in block. Waiting.")
            time.sleep(0.2)
            continue
        if len(set(blocks)) > 2:
            logging.info(f"Proposals spread over too many blocks. Did not achieve case: {blocks}")
            # Can return immediately. We definitely failed.
            return False
        if len(blocks) == 2:
            logging.info(f"Only two proposals made it into the block. Did not achieve case: {blocks}")
            return False
        block_1 = min(blocks)
        block_2 = max(blocks)
        if block_1 == block_2 and len(blocks) == 4:
            logging.info(f"Four proposals in one block. Succeeded.")
            return True
        if blocks.count(block_1) == 3:
            logging.info(f"Only 3 proposals in first block. Did not achieve case: {blocks}")
            return False
        if blocks.count(block_2) == 3:
            logging.info(f"Case achieved, 3 proposals in second block: {blocks}")
            return True
        # Any other cases, try again for a moment, it may become clearer.
        logging.info(
            f"Not sure what happened yet, got these blocks {blocks} for the transactions. Sleep and try again."
        )
        time.sleep(0.2)
    return False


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
    proposer = settings.context["spam_np_proposer"][0]
    voter = proposer
    _asset = governMod.Asset(closeTimeOffSec=58, enactTimeOffSec=60)  # needs to exceed epoch
    _asset.propose(proposer=proposer, no_vote=True, state="Open", ref="CLIE-tests")
    assert _asset.current_proposal.id is not None and _asset.current_proposal.event is not None

    utils.pause_until_new_epoch()  # submit votes all in one epoch
    # utils.pause_for_n_blocks()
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
    # utils.pause_for_n_blocks()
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
    proposer = settings.context["spam_np_proposer"][0]

    # Submit 10 proposals simultaneously
    utils.pause_until_new_epoch()
    # utils.pause_for_n_blocks()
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
    # utils.pause_for_n_blocks()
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
def test_submit_more_delegations_than_spam_protection_max_delegations(context, market):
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

    tokens_to_delegate = settings.context[network_params]["spam.protection.delegation.min.tokens"]
    max_delegations = int(networkMod.return_network_param("spam.protection.max.delegations"))
    delegator = settings.context["spam_np_proposer"][0]

    node_details = networkMod.get_node_details()
    node_id = node_details[0]["id"]

    # Submit 10 proposals simultaneously
    utils.pause_until_new_epoch()
    # utils.pause_for_n_blocks()
    start_epoch = networkMod.getEpochData().epoch.seq
    delegation_results_1 = networkMod.submit_multiple_delegation_transactions_to_pool(
        number_of_txns=no_of_txnx_to_pump_in,
        node_id=node_id,
        delegator=delegator,
        tokens_to_delegate=tokens_to_delegate,
    )
    logging.info(f"Parallel Proposal submission result is{delegation_results_1}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in d
        for d in delegation_results_1
    )
    logging.info(f"Parallel Proposal submission Exception count is {exception_count}")
    assert (
        exception_count == no_of_txnx_to_pump_in - max_delegations
    ), f"Exception count does not match - expected {no_of_txnx_to_pump_in - max_delegations}, actual {exception_count}"
    # Assert that we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over"

    # Submit 10 proposals serially
    utils.pause_until_new_epoch()
    # utils.pause_for_n_blocks()
    start_epoch = networkMod.getEpochData().epoch.seq
    delegation_results_2 = networkMod.submit_multiple_delegation_transactions(
        number_of_txns=no_of_txnx_to_pump_in,
        node_id=node_id,
        delegator=delegator,
        tokens_to_delegate=tokens_to_delegate,
    )
    logging.info(f"Serial Proposal submission result is {delegation_results_2}")
    exception_count = sum(
        "party has already submitted the maximum number of transactions of this type per epoch" in d
        for d in delegation_results_2
    )
    logging.info(f"Serial Proposal submission Exception count is {exception_count}")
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


@pytest.mark.spam_pre
@pytest.mark.spam
@pytest.mark.full
def test_spam_party_pre_block_banned_for_exceeding_max_votes_can_trade(context, traders):
    """
    If a party is banned for too many voting-rejections, it still can send trading related transactions which are not banned.
    (0062-SPAM-025)
    """

    if not governMod.network_param_equals("spam.protection.max.votes", "3"):
        governMod.param_change(context, "spam.protection.max.votes", "3")

    if not utils.reset_epoch(context, "40s"):
        utils.pause_until_new_epoch()  # propose and submit votes all in one epoch

    max_votes = 3
    proposer = context["spam_np_proposer"][0]

    _market = governMod.propose_market_open_state(context, proposer, closeTimeOffset=35, enactTimeOffset=40)
    _market_for_trade = governMod.propose_market_open_state(context, proposer)

    voter = governMod.Voter(context["spam_np_proposer"][0], context["spam_np_proposer"][1])

    # vote on proposal and ban voter on _market_for_trade
    governMod.submit_and_confirm_votes(max_votes, _market_for_trade.id, voter.wallet_name, "Yes")
    governMod.submit_vote_and_check_rejected(context, _market_for_trade.id, voter)

    # vote on proposal and ban voter on _market
    governMod.submit_and_confirm_votes(max_votes, _market.id, voter.wallet_name, "Yes")
    governMod.submit_vote_and_check_rejected(context, _market.id, voter)

    governMod.wait_for_proposal_state(_market_for_trade.id, state="STATE_ENACTED", wait=30)

    # Additional orders needed on top of the default ones from submit_orders_to_add_price_liquidity
    # in order to reach multiple orders with best bid price and best offer price
    order_profile_dict = [
        {
            "market": _market_for_trade.id,
            "size": 5,
            "price": 900,
            "side": "Buy",
            "trader": voter.wallet_name,
            "tforce": "GTC",
        },
        {
            "market": _market_for_trade.id,
            "size": 5,
            "price": 1200,
            "side": "Sell",
            "trader": traders[0],
            "tforce": "GTC",
        },
        {
            "market": _market_for_trade.id,
            "size": 5,
            "price": 1001,
            "side": "Buy",
            "trader": voter.wallet_name,
            "tforce": "GTC",
        },
        {
            "market": _market_for_trade.id,
            "size": 5,
            "price": 1001,
            "side": "Sell",
            "trader": traders[0],
            "tforce": "GTC",
        },
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # wait for market orders to be filled
    ordersMod.wait_for_order_status(order_ref=results[2][0], status="STATUS_FILLED")

    # check that voter is still banned
    governMod.submit_vote_and_check_rejected(context, _market.id, voter)


@pytest.mark.spam_pre
@pytest.mark.spam
@pytest.mark.full
def test_spam_party_pre_block_banned_not_rejected_after_ban_lifted(context):
    """
    If the ban of a party ends because the epoch ends, transactions from that party are no longer rejected.
    (0062-SPAM-015, 0062-SPAM-016)

    Also check that the ban lasts the whole epoch.

    If a party gets banned, the ban ends due to the epoch ending, and it gets banned again at the beginning of the new epoch,
    the ban still lasts the entire time (until the next epoch end), i.e., the ban-expiration timer is reset.
    (0062-SPAM-017)
    """

    if not governMod.network_param_equals("spam.protection.max.votes", "3"):
        governMod.param_change(context, "spam.protection.max.votes", "3")

    if not utils.reset_epoch(context, "45s"):
        utils.pause_until_new_epoch()  # propose and submit votes all in one epoch

    max_votes = 3
    proposer = context["spam_np_proposer"][0]

    # market proposal should be open over 2 epochs
    _market = governMod.propose_market_open_state(context, proposer, closeTimeOffset=80, enactTimeOffset=85)

    voter = governMod.Voter(context["spam_np_proposer"][0], context["spam_np_proposer"][1])

    # first ban a voter
    governMod.submit_and_confirm_votes(max_votes, _market.id, voter.wallet_name, "Yes")
    governMod.check_voter_banned(context, _market.id, voter, ban_duration_seconds=30)

    utils.pause_until_new_epoch()

    # first check that voter is no longer banned in this epoch
    governMod.submit_and_confirm_votes(max_votes, _market.id, voter.wallet_name, "Yes")
    # then get voter banned again and check that the ban last at least for the specifed duration
    governMod.check_voter_banned(context, _market.id, voter, ban_duration_seconds=30)


from timeit import default_timer as timer


@pytest.mark.spam_pre
@pytest.mark.spam
@pytest.mark.full
def test_spam_party_pre_block_banned_multiple_times_not_rejected_after_ban_lifted_due_end_of_epoch(context):
    """
    If a party gets banned several times during an epoch, all banns last for the defined time or until the epoch ends
    (try with at least three banns).
    (0062-SPAM-018)
    """

    if not governMod.network_param_equals("spam.protection.max.votes", "3"):
        governMod.param_change(context, "spam.protection.max.votes", "3")

    if not utils.reset_epoch(context, "40s"):
        utils.pause_until_new_epoch()  # propose and submit votes all in one epoch

    max_votes = 3
    proposer = context["spam_np_proposer"][0]

    start_time = timer()

    market_proposals = [
        governMod.propose_market_open_state(context, proposer, closeTimeOffset=95, enactTimeOffset=100),
        governMod.propose_market_open_state(context, proposer, closeTimeOffset=95, enactTimeOffset=100),
        governMod.propose_market_open_state(context, proposer, closeTimeOffset=95, enactTimeOffset=100),
    ]

    voter = governMod.Voter(context["spam_np_proposer"][0], context["spam_np_proposer"][1])

    def create_market_proposal_ban_voter_check_voter_banned(_market):
        governMod.submit_and_confirm_votes(max_votes, _market.id, voter.wallet_name, "Yes")
        # this will help to reduce the flakiness of the test with timing
        elapsed_time = timer() - start_time
        governMod.check_voter_banned(context, _market.id, voter, ban_duration_seconds=29 - elapsed_time)

    threads = []
    for market in market_proposals:
        t = utils.ThreadWithResult(target=create_market_proposal_ban_voter_check_voter_banned, args=(market,))
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    utils.pause_until_new_epoch()

    # check that voter can vote again - ban was lifted in new epoch
    for market in market_proposals:
        governMod.submit_and_confirm_votes(1, market.id, voter.wallet_name, "Yes")


@pytest.mark.spam_pre
@pytest.mark.spam
@pytest.mark.full
def test_spam_party_pre_block_banned_only_on_same_transaction_type(context):
    """
    A ban only affects transactions of the type that caused the ban, i.e., a voting ban only affects further votes.
    (0062-SPAM-019)
    """
    if not governMod.network_param_equals("spam.protection.max.votes", "3"):
        governMod.param_change(context, "spam.protection.max.votes", "3")

    if not governMod.network_param_equals("spam.protection.max.proposals", "3"):
        governMod.param_change(settings.context, "spam.protection.max.proposals", "3", reset_param=True)

    max_votes = 3

    proposer_voter_wallet_name = context["spam_np_proposer"][0]

    if not utils.reset_epoch(context, "20s"):
        utils.pause_until_new_epoch()  # propose and submit votes all in one epoch

    _market = governMod.propose_market_open_state(context, proposer_voter_wallet_name)

    voter = governMod.Voter(context["spam_np_proposer"][0], context["spam_np_proposer"][1])

    # get banned fot voting too much
    governMod.submit_and_confirm_votes(max_votes, _market.id, proposer_voter_wallet_name, "Yes")
    governMod.submit_vote_and_check_rejected(context, _market.id, voter)

    # still able to propose a new market
    governMod.propose_market_open_state(context, proposer_voter_wallet_name)

    utils.pause_until_new_epoch()

    # propose 3 markets
    governMod.propose_market_open_state(context, proposer_voter_wallet_name)
    governMod.propose_market_open_state(context, proposer_voter_wallet_name)
    _market = governMod.propose_market_open_state(context, proposer_voter_wallet_name)

    # this proposal should get user banned
    _proposal = governMod.Market(context, proposer=proposer_voter_wallet_name)
    _proposal.propose(
        proposer=proposer_voter_wallet_name,
        state="Open",
        ref=utils.stringRand(10),
        no_vote=True,
        wallet_exception_expected=True,
    )

    # user can still vote on other proposal
    governMod.submit_and_confirm_votes(2, _market.id, proposer_voter_wallet_name, "Yes")

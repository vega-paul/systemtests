import inspect
import json
import threading
import time
import pytest
import uuid

import settings
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.walletMod import walletsMod as Wallet
from modules.marketTrad import marketsTrading
from modules.utils import utils, tendermint
from modules.vegacapsule import network
from settings import *
import logging
from decorators import timefunc
import random
import base64


# spam https://github.com/vegaprotocol/specs-internal/blob/master/protocol/0062-SPAM-spam_protection.md



@pytest.fixture()
@timefunc
def delegator_more_than_spam():
    logging.info("%s %s setup-start %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))
    more_than_min_spam_tokens = int(settings.context[network_params]['spam.protection.delegation.min.tokens']) * 5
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
    settings.context['delegator_more_than_spam'] = responses[0]
    logging.info("%s %s setup-end %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))


@pytest.fixture()
@timefunc
def proposer_less_than_spam():
    logging.info("%s %s setup-start %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))
    less_than_min_spam_tokens = int(settings.context[network_params]['spam.protection.proposal.min.tokens']) - 1
    stakeholder_type = ("proposer_less_than_spam", 1, less_than_min_spam_tokens)
    responses = networkMod.stakeholders(settings.context, stakeholder_type, force_new=False, deposit=False)
    settings.context['proposer_less_than_spam'] = responses[0]
    logging.info("%s %s setup-end %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))


@pytest.fixture()
@timefunc
def voter_less_than_spam():
    logging.info("%s %s setup-start %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))
    less_than_min_spam_tokens = int(settings.context[network_params]['spam.protection.voting.min.tokens']) - 1
    stakeholder_type = ("voter_less_than_spam", 1, less_than_min_spam_tokens)
    responses = networkMod.stakeholders(settings.context, stakeholder_type, force_new=False, deposit=False)
    settings.context['voter_less_than_spam'] = responses[0]
    logging.info("%s %s setup-end %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))




@pytest.fixture()
@timefunc
def delegator_less_than_one_token():
    logging.info("%s %s setup-start %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))
    less_than_one_token = (10 ** 18) - 1
    stakeholder_type = ("delegator_less_than_one_token", 1, less_than_one_token)
    responses = networkMod.stakeholders(settings.context, stakeholder_type, force_new=False, deposit=False)
    settings.context['delegator_less_than_one_token'] = responses[0]
    logging.info("%s %s setup-end %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))
    return responses[0]


@pytest.fixture(scope="module", autouse=True)
@timefunc
def setup_spam_proposer():
    networkMod.stakeholders(settings.context, ('spam_proposer', 1, governMod.token_threshold(type='Asset')),
                            deposit=True)

    utils.reset_epoch(settings.context, epoch_len='5s')
    if not governMod.network_param_equals('spam.protection.proposal.min.tokens',
                                         settings.context[network_params]['spam.protection.proposal.min.tokens']):
        governMod.param_change(settings.context, 'spam.protection.proposal.min.tokens',
                               settings.context[network_params]['spam.protection.proposal.min.tokens'])
    if not governMod.network_param_equals('spam.protection.voting.min.tokens',
                                         settings.context[network_params]['spam.protection.voting.min.tokens']):
        governMod.param_change(settings.context, 'spam.protection.voting.min.tokens',
                               settings.context[network_params]['spam.protection.voting.min.tokens'])

    settings.context['spam_np_proposer'] = settings.context['spam_proposer'][0]
    settings.context = settings.context


@pytest.mark.spam
@pytest.mark.full
def test_reject_max_delegation(delegator_more_than_spam):
    """
    More than 360 delegation changes in one epoch (or, respectively,
     the value of spam.protection.max.delegation) (0062-SPAM-001)
     Need to ensure than all trx do not go into same block but are
     submitted in same epoch

     We cant guarantee 4 hashes back (via the wallet) from 3+1 trx as sometimes the first 3 make it into the same block.
    So we should gather all possible hashes for the 4 delegations, if we get 4 then make sure 1 hash is not in a block (via TM API),
     if we get three then all ok.
    """

    # PRE block spam check
    node_details = networkMod.get_node_details()
    delegator = settings.context['delegator_more_than_spam'][0]
    tokens_to_delegate = settings.context[network_params]['spam.protection.delegation.min.tokens']
    max_delegations = int(settings.context[network_params]['spam.protection.max.delegations'])
    node_id = node_details[0]['id']
    token = network.Token()

    utils.reset_epoch(settings.context, epoch_len='30s')

    hashs_collected = []

    success=False
    now = time.time()
    timeout = 5*60
    while not success and time.time() < now + timeout:
        threads = [utils.ThreadWithResult(target=networkMod.Delegate_Submission,
                                          args=(settings.context,
                                                node_id,
                                                delegator,
                                                tokens_to_delegate,
                                                None,
                                                None,
                                                False)) # Do not confirm del in parallel threads
                   for i in range(3)]

        utils.pause_until_new_epoch()  # start trx in new epoch
        start_epoch = networkMod.getEpochData().epoch.seq

        start_threads = [t.start() for t in threads]
        join_threads = [t.join() for t in threads]
        result_threads = [t.result for t in threads]
        # Wait once in the parent, for all three to be present.
        networkMod.wait_for_delegation(context, node_id, utils.trader_lookup(delegator), 3 * int(tokens_to_delegate))
        block_heights = [tendermint.return_tm_details(result['txHash'])['height'] for result in result_threads]
        logging.info(f"Block data for threads {block_heights}")
        success = all(x == block_heights[0] for x in block_heights)
        if not success:
            logging.info(f"Failed attempt at setting up spam test. Wait for new epoch to try again. Block heights were: {block_heights}")
            networkMod.undelegate_all_for_trader(delegator)
            utils.pause_until_new_epoch()

    assert success, f"Cannot continue test - Unable to produce 3x delegations in same block. Last attempt was: {block_heights}"

    curr_epoch = networkMod.getEpochData().epoch.seq
    assert curr_epoch == start_epoch, f"Cannot continue test - epoch has rolled {start_epoch} {curr_epoch}"
    response = networkMod.Delegate_Submission(settings.context, node_id,
                                              delegator, tokens_to_delegate,
                                              confirm_delegation=False)
    assert 'txHash' not in response, f'Delegation trx in new block within same epoch has hash - this is unexpected'
    assert response == '{"error":"party has already proposed the maximum number of delegation requests per epoch"}'


@pytest.mark.spam
@pytest.mark.full
def test_reject_min_delegation_tokens(delegator_less_than_one_token):
    """
    Delegating while having less than one vega (10^18 of our smallest unit) (spam.protection.delegation.min.tokens)
    (0062-SPAM-002)
    """
    node_details = networkMod.get_node_details()

    staking_bridge = network.StakingBridge()
    tokens_staked = staking_bridge.stakingBridgeBalance(delegator_less_than_one_token[2],
                                                        delegator_less_than_one_token[1])
    node_id = node_details[0]['id']
    delegate_resp = networkMod.Delegate_Submission(
        context=settings.context,
        node_id=node_id,
        trader=delegator_less_than_one_token[0],
        amount=str(tokens_staked),
        wallet_err='{"error":"party has insufficient associated governance tokens in their staking account to submit delegation request"}'
    )


@pytest.mark.spam
@pytest.mark.full
@timefunc
def test_spam_proposal_under_min_votes(proposer_less_than_spam):
    """
    Making a proposal when having less than 100.000 vega (spam.protection.proposal.min.tokens) (0062-SPAM-003)
    """
    low_stakeholder = settings.context['proposer_less_than_spam'][0]
    _asset = governMod.Asset()
    _asset.propose(proposer=low_stakeholder, wallet_exception_expected=True)
    assert _asset.current_proposal.wallet_exception == '{"error":"party has insufficient associated governance tokens in their staking account to submit proposal request"}'


@pytest.mark.full
@pytest.mark.spam
@timefunc
def test_spam_reduce_min_tokens_this_epoch(proposer_less_than_spam):
    """
    Reducing the value of network parameter spam.protection.proposal.min.tokens will reduce the number of parties rejected in the next epoch.(0062-SPAM-014)
    """
    np_proposer = settings.context['spam_np_proposer'][0]
    proposer_less_than_spam = settings.context['proposer_less_than_spam'][0]
    if not governMod.network_param_equals('validators.epoch.length', '20s'):
        param_response = governMod.param_change(settings.context, 'validators.epoch.length', '20s')
        assert param_response.event["proposal"]["state"] == 'STATE_ENACTED'

    utils.pause_until_new_epoch()  # epochs now at 20s

    _asset = governMod.Asset()
    logging.info(f'Going to submit proposal with {proposer_less_than_spam}')
    nps = networkMod.GetNetworkParams()
    paramVal = [x["value"] for x in nps["networkParameters"] if x["key"] == 'spam.protection.proposal.min.tokens']
    logging.info(f"balance of spam.protection.proposal.min.tokens {paramVal}")
    staking_bridge = network.StakingBridge()
    eth_account = settings.context['proposer_less_than_spam'][2]
    pub_wallet = settings.context['proposer_less_than_spam'][1]
    party_bal = staking_bridge.stakingBridgeBalance(eth_account, pub_wallet)
    logging.info(f"balance of party is {party_bal}")
    _asset.propose(proposer=proposer_less_than_spam, state='Open',
                   wallet_exception_expected=True)  # expected to fail spam
    assert _asset.current_proposal.wallet_exception == '{"error":"party has insufficient associated governance tokens in their staking account to submit proposal request"}'

    # adjust spam proposal and voting params to allow next proposal through spam in next epoch

    proposal = governMod.param_change(settings.context, 'spam.protection.proposal.min.tokens',
                                      str(int(
                                          settings.context[network_params]['spam.protection.proposal.min.tokens']) - 1))
    assert proposal.enacted
    proposal = governMod.param_change(settings.context, 'spam.protection.voting.min.tokens',
                                      str(int(
                                          settings.context[network_params]['spam.protection.proposal.min.tokens']) - 1))
    assert proposal.enacted
    utils.pause_until_new_epoch()

    # proposer should be able to pass spam check and propose to Declined state in this epoch as
    # min token (proposal and voting)  was reduced previous epoch
    _asset = governMod.Asset()
    _asset.propose(proposer=proposer_less_than_spam, state='Rejected', proposal_exception_expected=True)
    assert 'PROPOSAL_ERROR_INSUFFICIENT_TOKENS' in _asset.current_proposal.rejection_reason
    utils.reset_epoch(settings.context, settings.context[network_params]['validators.epoch.length'])
    governMod.param_change(settings.context, 'spam.protection.proposal.min.tokens',
                           settings.context[network_params]['spam.protection.proposal.min.tokens'])
    governMod.param_change(settings.context, 'spam.protection.voting.min.tokens',
                           settings.context[network_params]['spam.protection.voting.min.tokens'])


@pytest.mark.spam
@pytest.mark.full
def test_exceed_spam_protection_max_proposals_within_epoch():
    """
    Making more than 3 proposals in one epoch (spam.protection.max.proposals) (0062-SPAM-004)
    """
    if not governMod.network_param_equals('spam.protection.max.proposals', '3'):
        governMod.param_change(settings.context, 'spam.protection.max.proposals', '3')
    utils.reset_epoch(settings.context, '30s')

    max = networkMod.return_network_param('spam.protection.max.proposals')
    proposer = settings.context['spam_np_proposer'][0]
    start_epoch = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()
    logging.info(f"Submitting {max} proposals in epoch {start_epoch}")

    max = 3
    count = 1
    while count <= max:
        proposal_response = governMod.just_propose_market(settings.context, proposer, 'Open')
        utils.pause_for_n_blocks(1)
        count +=1
    proposal_response = governMod.just_propose_market(settings.context, proposer, 'Open',
                                                      wallet_exception_expected=True)
    assert '{"error":"party has already proposed the maximum number of proposal requests per epoch"}' in proposal_response


@pytest.mark.spam
@pytest.mark.full
def test_spam_inadequate_vote_tokens(voter_less_than_spam):
    """
    Voting with less than 100 vega (spam.protection.voting.min.tokens) (0062-SPAM-005)
    """
    utils.pause_until_new_epoch()
    proposer = settings.context['spam_np_proposer'][0]
    voter = settings.context['voter_less_than_spam'][0]
    _asset = governMod.Asset()
    utils.pause_until_new_epoch()
    _asset.propose(proposer=proposer, no_vote=True)
    assert _asset.current_proposal.id is not None and _asset.current_proposal.event is not None
    _asset.current_proposal.vote(voter_profile=[voter], vote_profile=['Y'], confirm_vote=False,
                                vote_wallet_exception={'0':True})
    assert _asset.current_proposal.vote_wallet_exception == '{"error":"party has insufficient associated governance tokens in their staking account to submit votes"}'


@pytest.mark.spam
@pytest.mark.full
def test_spam_voting_exceeds_max_votes():
    """
    Voting more than 3 times on one proposal (spam.protection.max.votes) (0062-SPAM-006)
    Above thresholds are exceeded in one block, leading to a post-block-reject (0062-SPAM-007)
    Any rejection due to spam protection is reported to the user upon transaction submission detailing which criteria the key exceeded / not met (0062-SPAM-013)
    """
    settings.context = settings.context
    if not governMod.network_param_equals('spam.protection.max.votes', '3'):
        governMod.param_change(settings.context, 'spam.protection.max.votes', '3')
    utils.reset_epoch(settings.context, '20s')
    max_votes = networkMod.return_network_param('spam.protection.max.votes')
    proposer = settings.context['spam_np_proposer'][0]
    voter = proposer
    _asset = governMod.Asset(closeTimeOffSec=58, enactTimeOffSec=60)  # needs to exceed epoch
    ref = utils.stringRand(10)
    utils.pause_until_new_epoch()  # propose and submit votes all in one epoch
    _asset.propose(proposer=proposer, no_vote=True, state='Open', ref=ref)
    assert _asset.current_proposal.id is not None and _asset.current_proposal.event is not None
    start_epoch = networkMod.getEpochData().epoch.seq
    start_block = networkMod.get_api_statistics().statistics.block_height
    logging.info(f"Submitting {max_votes} votes in epoch {start_epoch} block {start_block}")

    # governMod.GetProposalByRef(settings.context, ref)
    vote_profile = [{'id': _asset.current_proposal.id, 'voter': voter, 'vote_yn': 'Yes'},
                    {'id': _asset.current_proposal.id, 'voter': voter, 'vote_yn': 'Yes'},
                    {'id': _asset.current_proposal.id, 'voter': voter, 'vote_yn': 'Yes'},
                    {'id': _asset.current_proposal.id, 'voter': voter, 'vote_yn': 'Yes'}]

    blocK_retry = 0
    max_retries = 3
    while blocK_retry< max_retries:
        pool = utils.return_pool(workers=4)
        results = [pool.apply_async(governMod.just_submit_vote, (settings.context, v['id'], v['voter'], v['vote_yn'])) for v in vote_profile]
        utils.wait_next_block(start_block=start_block)
        vote_results = [p.get() for p in results]
        logging.info(f"Retry {blocK_retry} async vote submit complete in block {networkMod.get_api_statistics().statistics.block_height}")
        # ensure only max votes appear in the event as above this threshold they were rejected - one vote should fail

        found_failure = False
        vote_not_spam_same_block = 0
        spam_vote = None
        trx_hash_found = None

        for trx in vote_results:
            tx_hash = trx['txHash']
            trx_found = utils.scan_events(busEventTypeDict.get("Vote")["Name"],
                                          search_list=[tx_hash],
                                          tmout=time.time() + 5,
                                          prop=_asset.current_proposal.id,
                                          rows_reqd=1)
            if len(trx_found) == 0:
                if not found_failure:
                    found_failure = True
                    spam_vote = trx
                else:
                    raise AssertionError(f"Found multiple missing votes from vote events")
            else:
                block_found = json.loads(trx_found[0])['block']
                if blocK_retry == 0:
                    prev_block_found = block_found
                if block_found != prev_block_found:
                    break
                else:
                    vote_not_spam_same_block += 1 #trx is in same block as previous
        if vote_not_spam_same_block == 3:
            break
        else:
            blocK_retry += 1

    assert vote_not_spam_same_block == 3, f"3 votes did not succeed in this epoch"
    assert found_failure, f"Spam vote not found in this epoch"



@pytest.mark.spam
@pytest.mark.full
def test_spam_blocked_for_4_epochs():
    """
    If 50% of a parties votes/transactions are post-block-rejected, it is blocked for 4 Epochs and unblocked afterwards again (0062-SPAM-008)
    Parties that continue spamming are blocked and eventually unblocked again (0062-SPAM-011)
    A blocked account is unblocked after 4 epochs. (0072-SPPW-006)
    It is possible for spam transactions to fill a block (0062-SPAM-010)
    """

    # 4 proposals from same party (concurrently)
    # 2 will be blocked and 2 accepted
    # so party is blocked for 4 epochs

    proposer = settings.context['spam_np_proposer'][0]
    if not governMod.network_param_equals('spam.protection.max.proposals', '2'):
        governMod.param_change(settings.context, 'spam.protection.max.proposals', '2')
    # Want a 10s epoch for the test. Should give us plenty of time so that 1-2 important blocks are in the same epoch.
    utils.reset_epoch(settings.context, '10s')

    logging.info(f"Submitting multiple proposals in epoch...")
    market_profile = [
        {"proposer": proposer, "state": "Open", "proposal_exception_expected": 'Spam', 'ref': '1_possible_spam'},
        {"proposer": proposer, "state": "Open", "proposal_exception_expected": 'Spam', 'ref': '2_possible_spam'},
        {"proposer": proposer, "state": "Open", "proposal_exception_expected": 'Spam', 'ref': '3_possible_spam'},
        {"proposer": proposer, "state": "Open", "proposal_exception_expected": 'Spam', 'ref': '4_possible_spam'}]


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
    while try_count <= retries and not success:
        pool = utils.return_pool(workers=4)
        pool_wallet_response = utils.submit_to_pool(settings.context, governMod.just_propose_market, market_profile, pool=pool)
        assert len(pool_wallet_response) == 4, f"Not all proposal responses were returned {pool_wallet_response}"
        if scenario_achieved(pool_wallet_response):
            success = True
            break
        try_count += 1
        utils.pause_until_new_epoch()

    assert success, f"Failed to get proposals in the right blocks. See logs for more details."
    utils.pause_until_new_epoch()

    # party should be blocked for 4 epochs
    logging.info(f"Checking {proposer=} is banned from submitting proposal in the next 4 epochs")
    for epoch_count in range(4):
        logging.info(f"Checking if spam proposer can make proposals in next epoch#{epoch_count}...")
        proposal_response = governMod.just_propose_market(settings.context, proposer, 'Open',
                                                          wallet_exception_expected=True,
                                                          proposal_exception_expected='Spam')
        assert "party is banned from submitting proposal in the current epoch" in proposal_response
        logging.info(f"Confirmed {proposer=} is banned from submitting proposal in the epoch")
        utils.pause_until_new_epoch()  # end epoch

    proposal_response = governMod.just_propose_market(settings.context, proposer, 'Open')
    assert 'txHash' in proposal_response, f"Invalid proposal return for {proposer=} {proposal_response} - is party still blocked?"


@pytest.mark.spam
@pytest.mark.full
@pytest.mark.pow
def test_too_many_transactions_in_same_block_with_pow_difficulty_switched_off(context, market):
    """
    Linking too many transactions to the same block is detected and leads to a blocking of that account
    (if the increasing difficulty is turned off) (0072-SPPW-003)
    """
    # Create a trader to pump in the orders
    marketsTrading.traders(context, count=1, deposit=False, trader_type='spam_trader_1')

    # Update the required network params for the test
    spam_pow_transaction_per_block = 3
    governMod.param_change(context=context, keyChange="spam.pow.numberOfTxPerBlock",
                           valChange=str(spam_pow_transaction_per_block))

    governMod.param_change(context=context, keyChange="validators.epoch.length",
                           valChange="10s")

    pow_difficulty_param_value = 0
    governMod.param_change(context=context, keyChange="spam.pow.increaseDifficulty",
                           valChange=str(pow_difficulty_param_value))

    # Wait for a fresh epoch to start the tests
    utils.pause_until_new_epoch()

    # Pump in the orders
    order_profile_dict = [
        {"market": context["MarketID"], 'size': 1, 'price': 995, 'side': 'Sell',
         'trader': context["spam_trader_1"][0],
         'tforce': 'GTC', 'confirm_order': False, 'confirm_status': False},
        {"market": context["MarketID"], 'size': 2, 'price': 996, 'side': 'Sell',
         'trader': context["spam_trader_1"][0],
         'tforce': 'GTC', 'confirm_order': False, 'confirm_status': False},
        {"market": context["MarketID"], 'size': 3, 'price': 997, 'side': 'Sell',
         'trader': context["spam_trader_1"][0],
         'tforce': 'GTC', 'confirm_order': False, 'confirm_status': False},
        {"market": context["MarketID"], 'size': 4, 'price': 998, 'side': 'Sell',
         'trader': context["spam_trader_1"][0],
         'tforce': 'GTC', 'confirm_order': False, 'confirm_status': False},
    ]

    retries = 10
    try_count = 1

    success = False
    while try_count <= retries and not success:
        pool = utils.return_pool(workers=4)
        order_list = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict, pool=pool)
        valid_orders_count = 0
        for i in range(0, len(order_list)):
            order = ordersMod.Get_Order_ByRef(ref_id=order_list[i][0], timeout=3, assert_response=False)
            logging.info(f"Order details are {order}")
            if order != {}:
                valid_orders_count += 1
        if valid_orders_count == spam_pow_transaction_per_block:
            success = True
            break
        try_count += 1
        utils.pause_until_new_epoch()

    assert success, f"Failed to get orders in the right blocks. See logs for more details."

    # Assert if the total number of transactions is equal to the network param
    assert valid_orders_count == spam_pow_transaction_per_block, f"Expected {spam_pow_transaction_per_block} orders , received {valid_orders_count} orders"
    utils.pause_until_new_epoch()

    # Check and ensure the party is banned for 4 epochs
    for i in range(0, 4):
        wallet_exception = ordersMod.limit_order_submit(context,
                                                        market=context["MarketID"],
                                                        size=6,
                                                        price=1000,
                                                        side="Sell",
                                                        trader=context["spam_trader_1"][0],
                                                        tforce="GTC",
                                                        confirm_order=False
                                                        )
        assert wallet_exception == '{"error":"party is banned from sending transactions"}'
        utils.pause_until_new_epoch()

    # Now that 4 epochs are over, check and ensure the party can successfully place transactions
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=context["MarketID"],
                                                           size=7,
                                                           price=1000,
                                                           side="Sell",
                                                           trader=context["spam_trader_1"][0],
                                                           tforce="GTC",
                                                           confirm_order=True
                                                           )


@pytest.mark.spam
@pytest.mark.pow
@pytest.mark.full
def test_too_many_transactions_in_same_block_with_pow_difficulty_switched_on(context, market):
    """
    Linking too many transactions with a low difficulty level to a block is detected and leads to blocking of the account
    (if increasing difficulty is turned on) (0072-SPPW-004)
    """
    # Create a trader to pump in the orders
    marketsTrading.traders(context, count=1, deposit=True, trader_type='spam_trader_1')

    # Update the required network params for the test
    spam_pow_transaction_per_block = 3
    governMod.param_change(context=context, keyChange="spam.pow.numberOfTxPerBlock",
                           valChange=str(spam_pow_transaction_per_block))

    governMod.param_change(context=context, keyChange="validators.epoch.length",
                           valChange="10s")

    pow_difficulty_param_value = 1
    governMod.param_change(context=context, keyChange="spam.pow.increaseDifficulty",
                           valChange=str(pow_difficulty_param_value))

    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Log in to the spam trader's wallet ready to sign transactions
    wallet_name = context["spam_trader_1"][0]
    pub_key = context["pubkeys"][wallet_name]
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(wallet_name, good_pass)
    assert r.status_code == 200

    # Wait for a fresh epoch to start the tests
    utils.pause_until_new_epoch()

    # There is a good chance that all the orders might not be submitted / get through in the same block
    # So retry 5 times before failing test
    test_success = False
    for count in range(5):
        # Create a random transaction ID and calculate the nonce to reuse
        # Calculate the nonce based on exact difficulty level for this test
        tx_id_list = []
        nonce_list = []
        pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
        logging.info(f"PoW Difficulty Level is {pow_difficulty}")
        for i in range(0, 4):
            tx_id = utils.get_new_transaction_identifier()
            tx_id_list.append(tx_id)
            logging.info(f"Transaction ID is {tx_id}")
            # Perform proof of work calculations to get the nonce value
            nonce, hash_data = Wallet.proof_of_work(blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty,
                                                    hashFunction="sha3_24_rounds", exact_nonce=True)
            nonce_list.append(nonce)

        transaction_hash = []
        order_reference = f"{uuid.uuid4()}-"
        for i in range(4):
            input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(context=context,
                                                                                     block_height=block_height,
                                                                                     chain_id=chain_id,
                                                                                     txn_type_to_prepare="ORDER",
                                                                                     order_ref=order_reference+str(i))

            # Generate the signature for the input data
            base64_input_data = base64.b64encode(input_data_serialised).decode('ASCII')
            r = wcli.signtx(base64_input_data, pub_key)
            hex_signature = json.loads(r.text)["hexSignature"]

            resp = Wallet.submit_transaction(input_data=input_data, signature=hex_signature,
                                             pub_key=pub_key, tx_id=tx_id_list[i],
                                             nonce=nonce_list[i])
            logging.info(f"Tran No {i} Resp code is {resp.code} Resp is {resp}")
            transaction_hash.append(str(resp.tx_hash))

        utils.pause_until_new_epoch()

        # Iterate and count the number of valid orders that have made to the block
        valid_orders_count = 0
        for i in range(4):
            order = ordersMod.Get_Order_ByRef(ref_id=order_reference+str(i), timeout=3, assert_response=False)
            logging.info(f"Order details are {order}")
            if order != {}:
                valid_orders_count += 1

        # Check if only 3 of the 4 orders from above have gone through, else try again
        if valid_orders_count != spam_pow_transaction_per_block:
            continue

        # Assert if the total number of transactions is equal to the network param
        assert valid_orders_count == spam_pow_transaction_per_block, f"Expected {spam_pow_transaction_per_block} orders , received {valid_orders_count} orders"
        test_success = True
        break

    if not test_success:
        assert False, f"Test failure due to test unable to submit all orders in the same block"

    # Check and ensure the party is banned for 4 epochs
    for i in range(4):
        wallet_exception = ordersMod.limit_order_submit(context,
                                                        market=context["MarketID"],
                                                        size=6,
                                                        price=1000,
                                                        side="Sell",
                                                        trader=context["spam_trader_1"][0],
                                                        tforce="GTC",
                                                        confirm_order=False
                                                        )
        assert wallet_exception == '{"error":"party is banned from sending transactions"}'
        utils.pause_until_new_epoch()

    # Now that 4 epochs are over, check and ensure the party can successfully place transactions
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=context["MarketID"],
                                                           size=7,
                                                           price=1000,
                                                           side="Sell",
                                                           trader=context["spam_trader_1"][0],
                                                           tforce="GTC",
                                                           confirm_order=True
                                                           )


@pytest.mark.spam
@pytest.mark.pow
@pytest.mark.full
def test_submitting_multiple_transactions_reusing_proof_of_work_are_rejected(context, market):
    """
    Reusing the same PoW for several messages is detected and leads to a blocking of the account (0072-SPPW-002)
    """
    # Param Change
    governMod.param_change(context=context, keyChange="spam.pow.numberOfTxPerBlock",
                           valChange="2")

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
    nonce, hash_data = Wallet.proof_of_work(blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty,
                                            hashFunction="sha3_24_rounds")

    # Log in to wallet ready to sign transactions
    wallet_name = context["valid_proposer"][0][0]
    pub_key = context["valid_proposer"][0][1]
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(wallet_name, good_pass)
    assert r.status_code == 200

    # Try and submit 2 transaction with the same transaction id and nonce i.e. reuse the proof of work data
    # The first transaction should be added to a block and the next one shouldn't
    for i in range(0, 2):
        rand_number = str(random.randint(10, 99))
        input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(proposal_id=INVALID_TEST_PROPOSAL_ID + rand_number,
                                                                                 block_height=block_height, chain_id=chain_id)

        # Generate the signature for the input data
        base64_input_data = base64.b64encode(input_data_serialised).decode('ASCII')
        r = wcli.signtx(base64_input_data, pub_key)
        hex_signature = json.loads(r.text)["hexSignature"]

        resp = Wallet.submit_transaction(input_data=input_data, signature=hex_signature, pub_key=pub_key, tx_id=tx_id,
                                  nonce=nonce)
        logging.info(f"Tran No {i} Resp code is {resp.code} Resp is {resp}")

        utils.pause_for_n_blocks(n_blocks=3)
        txn_block = tendermint.transaction_in_block(str(resp.tx_hash))
        logging.info(f"Txn no {i} Txn block of transaction {str(resp.tx_hash)} is {txn_block}")

        if i == 0:
            assert txn_block, f"Expected transaction with hash {str(resp.tx_hash)} to be added to block, but hasn't been."
        else:
            assert txn_block is False

    utils.pause_until_new_epoch()

    # Try and submit 2 more transaction with the same transaction id and nonce i.e. reuse the proof of work data
    # None of the transactions will be added to the block as the proof of work transaction id has already been used
    for i in range(0, 2):
        rand_number = str(random.randint(10, 99))
        input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(proposal_id=INVALID_TEST_PROPOSAL_ID + rand_number,
                                                                                 block_height=block_height, chain_id=chain_id)

        # Generate the signature for the input data
        base64_input_data = base64.b64encode(input_data_serialised).decode('ASCII')
        r = wcli.signtx(base64_input_data, pub_key)
        hex_signature = json.loads(r.text)["hexSignature"]

        resp = Wallet.submit_transaction(input_data=input_data, signature=hex_signature, pub_key=pub_key, tx_id=tx_id,
                                  nonce=nonce)

        logging.info(f"Second Round - Tran No {i} Resp code is {resp.code} Resp is {resp}")

        utils.pause_for_n_blocks(n_blocks=3)
        txn_block = tendermint.transaction_in_block(str(resp.tx_hash))
        logging.info(f"Second Round - Txn no {i} Txn block of transaction {str(resp.tx_hash)} is {txn_block}")
        assert txn_block is False, f"Transaction hash {str(resp.tx_hash)} not expected in block,but found {txn_block}"

    utils.pause_until_new_epoch()

    # Place an order to make sure the party is NOT banned from placing transactions.
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=context["MarketID"],
                                                           size=7,
                                                           price=1000,
                                                           side="Sell",
                                                           trader=context["valid_proposer"][0][0],
                                                           tforce="GTC",
                                                           confirm_order=True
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
    governMod.param_change(context=context, keyChange="spam.pow.numberOfTxPerBlock",
                           valChange="2")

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
    nonce, hash_data = Wallet.proof_of_work(blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty,
                                                hashFunction="sha3_24_rounds", multiple_nonce=True)

    # Log in to wallet ready to sign transactions
    wallet_name = context["valid_proposer"][0][0]
    pub_key = context["valid_proposer"][0][1]
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(wallet_name, good_pass)
    assert r.status_code == 200

    # Try and submit 2 transaction with the same transaction id and nonce i.e. reuse the proof of work data
    # The first transaction should be added to a block and the next one shouldn't
    for i in range(0, 2):
        rand_number = str(random.randint(10, 99))
        input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(proposal_id=INVALID_TEST_PROPOSAL_ID + rand_number,
                                                                          block_height=block_height, chain_id=chain_id)

        # Generate the signature for the input data
        base64_input_data = base64.b64encode(input_data_serialised).decode('ASCII')
        r = wcli.signtx(base64_input_data, pub_key)
        hex_signature = json.loads(r.text)["hexSignature"]

        resp = Wallet.submit_transaction(input_data=input_data, signature=hex_signature, pub_key=pub_key, tx_id=tx_id,
                                  nonce=nonce[i])
        logging.info(f"Tran No {i} Resp code is {resp.code} Resp is {resp}")

        utils.pause_for_n_blocks(n_blocks=3)
        txn_block = tendermint.transaction_in_block(str(resp.tx_hash))
        logging.info(f"Txn no {i} Txn block of transaction {str(resp.tx_hash)} is {txn_block}")

        if i == 0:
            assert txn_block, f"Expected transaction with hash {str(resp.tx_hash)} to be added to block, but hasn't been."
        else:
            assert txn_block is False

    utils.pause_until_new_epoch()

    # Try and submit 2 more transaction with the same transaction id and nonce i.e. reuse the proof of work data
    # None of the transactions will be added to the block as the proof of work transaction id has already been used
    transaction_hash = []

    for i in range(0, 2):
        rand_number = str(random.randint(10, 99))
        input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(proposal_id=INVALID_TEST_PROPOSAL_ID + rand_number,
                                                                          block_height=block_height, chain_id=chain_id)

        # Generate the signature for the input data
        base64_input_data = base64.b64encode(input_data_serialised).decode('ASCII')
        r = wcli.signtx(base64_input_data, pub_key)
        hex_signature = json.loads(r.text)["hexSignature"]

        resp = Wallet.submit_transaction(input_data=input_data, signature=hex_signature, pub_key=pub_key, tx_id=tx_id,
                                  nonce=nonce[i])

        logging.info(f"Second Round - Tran No {i} Resp code is {resp.code} Resp is {resp}")

        utils.pause_for_n_blocks(n_blocks=3)
        txn_block = tendermint.transaction_in_block(str(resp.tx_hash))
        logging.info(f"Second Round - Txn no {i} Txn block of transaction {str(resp.tx_hash)} is {txn_block}")
        assert txn_block is False, f"Transaction hash {str(resp.tx_hash)} not expected in block,but found {txn_block}"

    utils.pause_until_new_epoch()

    # Place an order to make sure the party is NOT banned from placing transactions.
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=context["MarketID"],
                                                           size=7,
                                                           price=1000,
                                                           side="Sell",
                                                           trader=context["valid_proposer"][0][0],
                                                           tforce="GTC",
                                                           confirm_order=True
                                                           )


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
            if 'txHash' in w:
                tx_hash = w['txHash']
                if tendermint.transaction_in_block(tx_hash):
                    blocks.append(int(tendermint.return_tm_details(tx_hash)['height']))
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
        logging.info(f"Not sure what happened yet, got these blocks {blocks} for the transactions. Sleep and try again.")
        time.sleep(0.2)
    return False




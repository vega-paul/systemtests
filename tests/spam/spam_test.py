import inspect
import threading
import time
import pytest

import settings
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.utils import utils, tendermint
from modules.vegacapsule import network
from settings import *
import logging
from decorators import timefunc


# spam https://github.com/vegaprotocol/specs-internal/blob/master/protocol/0062-SPAM-spam_protection.md

@pytest.fixture(scope="function", autouse=True)
@timefunc
def reset_epoch():
    if not governMod.CheckNetworkParam('validators.epoch.length', '5s'):
        governMod.param_change(settings.context, 'validators.epoch.length', '5s')


@pytest.fixture()
@timefunc
def delegator_less_than_spam():
    logging.info("%s %s setup-start %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))
    less_than_min_spam_tokens = int(settings.context[network_params]['spam.protection.delegation.min.tokens']) - 1
    stakeholder_type = ("delegator_less_than_spam", 1, less_than_min_spam_tokens)
    responses = networkMod.stakeholders(settings.context, stakeholder_type, force_new=False, deposit=False)
    settings.context['delegator_less_than_spam'] = responses[0]
    logging.info("%s %s setup-start %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))


@pytest.fixture()
@timefunc
def delegator_more_than_spam():
    logging.info("%s %s setup-start %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))
    more_than_min_spam_tokens = int(settings.context[network_params]['spam.protection.delegation.min.tokens']) * 5
    stakeholder_type = ("delegator_more_than_spam", 1, more_than_min_spam_tokens)
    responses = networkMod.stakeholders(settings.context, stakeholder_type, force_new=False, deposit=False)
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
def voter_more_than_spam():
    logging.info("%s %s setup-start %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))
    more_than_min_spam_tokens = int(settings.context[network_params]['spam.protection.voting.min.tokens']) + 1
    stakeholder_type = ("voter_more_than_spam", 1, more_than_min_spam_tokens)
    responses = networkMod.stakeholders(settings.context, stakeholder_type, force_new=False, deposit=False)
    settings.context['voter_more_than_spam'] = responses[0]
    logging.info("%s %s setup-end %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))


@pytest.fixture()
@timefunc
def proposer_more_than_spam():
    logging.info("%s %s setup-start %s" % ('*' * 30, inspect.currentframe().f_code.co_name, '*' * 30))
    more_than_min_spam_tokens = int(settings.context[network_params]['spam.protection.proposal.min.tokens']) + 1
    stakeholder_type = ("proposer_more_than_spam", 1, more_than_min_spam_tokens)
    responses = networkMod.stakeholders(settings.context, stakeholder_type, force_new=False, deposit=False)
    settings.context['proposer_more_than_spam'] = responses[0]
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
    networkMod.stakeholders(settings.context, ('valid_proposer', 1, governMod.token_threshold(type='Asset')),
                            deposit=True)

    utils.reset_epoch(settings.context, epoch_len='5s')
    if not governMod.CheckNetworkParam('spam.protection.proposal.min.tokens',
                                       settings.context[network_params]['spam.protection.proposal.min.tokens']):
        governMod.param_change(settings.context, 'spam.protection.proposal.min.tokens',
                               settings.context[network_params]['spam.protection.proposal.min.tokens'])
    if not governMod.CheckNetworkParam('spam.protection.voting.min.tokens',
                                       settings.context[network_params]['spam.protection.voting.min.tokens']):
        governMod.param_change(settings.context, 'spam.protection.voting.min.tokens',
                               settings.context[network_params]['spam.protection.voting.min.tokens'])

    settings.context['valid_np_proposer'] = settings.context['valid_proposer'][0]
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
    So we should gather all possible hashs for the 4 delegations, if we get 4 then make sure 1 hash is not in a block (via TM API),
     if we get three then all ok.
    """

    # PRE block spam check
    node_details = networkMod.get_node_details()
    delegator = settings.context['delegator_more_than_spam'][0]
    tokens_to_delegate = settings.context[network_params]['spam.protection.delegation.min.tokens']
    max_delegations = int(settings.context[network_params]['spam.protection.max.delegations'])
    ruser, node_wallet_pk = networkMod.wallet_return_token(1)
    node_id = [n['id'] for n in node_details if n['pubKey'] == node_wallet_pk][0]
    token = network.Token()

    utils.reset_epoch(settings.context, epoch_len='30s')

    hashs_collected = []

    threads = [utils.ThreadWithResult(target=networkMod.Delegate_Submission, args=(settings.context,
                                                                                   node_id,
                                                                                   delegator,
                                                                                   tokens_to_delegate,
                                                                                   None,
                                                                                   None,
                                                                                   True)) for i in range(3)]

    utils.pause_until_new_epoch()  # start trx in new epoch
    start_epoch = networkMod.getEpochData().epoch.seq
    utils.wait_next_block()

    start_threads = [t.start() for t in threads]
    join_threads = [t.join() for t in threads]
    result_threads = [t.result for t in threads]
    utils.wait_next_block(no_of_blocks=1) # need to wait a bit to ensure TM can response ok to hash requests
    block_heights = [tendermint.return_tm_details(result['txHash'])['height'] for result in result_threads]
    logging.info(f"Block data for threads {block_heights}")
    assert all(x == block_heights[0] for x in
               block_heights), f"Cannot continue test - 3x delegations were not included in same block {block_heights}"

    # wait for next block but same epoch
    utils.wait_next_block()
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
    ruser, node_wallet_pk = networkMod.wallet_return_token(1)
    node_id = [n['id'] for n in node_details if n['pubKey'] == node_wallet_pk][0]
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
    np_proposer = settings.context['valid_np_proposer'][0]
    proposer_less_than_spam = settings.context['proposer_less_than_spam'][0]
    if not governMod.CheckNetworkParam('validators.epoch.length', '20s'):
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
def test_exceed_spam_protection_max_proposals_within_epoch(proposer_more_than_spam):
    """
    Making more than 3 proposals in one epoch (spam.protection.max.proposals) (0062-SPAM-004)
    """

    if not governMod.CheckNetworkParam('spam.protection.max.proposals', '3'):
        governMod.param_change(settings.context, 'spam.protection.max.proposals', '3')
    utils.reset_epoch(settings.context, '40s')
    utils.pause_until_new_epoch()
    max = networkMod.return_network_param('spam.protection.max.proposals')
    _asset = governMod.Asset()
    start_epoch = networkMod.getEpochData().epoch.seq
    logging.info(f"Submitting {max} proposals in epoch {start_epoch}")

    proposal_dict = [{'state': "Open", 'asset_name': 'spam_asset1', 'create_new': True},
                     {'state': "Open", 'asset_name': 'spam_asset2', 'create_new': True},
                     {'state': "Open", 'asset_name': 'spam_asset3', 'create_new': True}]

    submit_to_pool = utils.submit_to_pool(settings.context, astsMod.create_asset, proposal_dict)
    assert len(submit_to_pool) == 3

    utils.wait_next_block()
    _asset.propose(proposer=settings.context['valid_proposer'][0][0], wallet_exception_expected=True)
    assert _asset.current_proposal.wallet_response == '{"error":"party has already proposed the maximum number of proposal requests per epoch"}'
    utils.pause_until_new_epoch()
    utils.reset_epoch(settings.context, '5s')


@pytest.mark.spam
@pytest.mark.full
def test_spam_inadequate_vote_tokens(voter_less_than_spam):
    """
    Voting with less than 100 vega (spam.protection.voting.min.tokens) (0062-SPAM-005)
    """
    utils.pause_until_new_epoch()
    proposer = settings.context['valid_np_proposer'][0]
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
def test_spam_voting_exceeds_max_votes(voter_more_than_spam):
    """
    Voting more than 3 times on one proposal (spam.protection.max.votes) (0062-SPAM-006)
    Above thresholds are exceeded in one block, leading to a post-block-reject (0062-SPAM-007)
    Any rejection due to spam protection is reported to the user upon transaction submission detailing which criteria the key exceeded / not met (0062-SPAM-013)
    """
    settings.context = settings.context
    if not governMod.CheckNetworkParam('spam.protection.max.votes', '3'):
        governMod.param_change(settings.context, 'spam.protection.max.votes', '3')
    utils.reset_epoch(settings.context, '20s')
    max_votes = networkMod.return_network_param('spam.protection.max.votes')
    proposer = settings.context['valid_np_proposer'][0]
    voter = proposer
    _asset = governMod.Asset(closeTimeOffSec=58, enactTimeOffSec=60)  # needs to exceed epoch
    ref = utils.stringRand(10)
    utils.pause_until_new_epoch()  # propose and submit votes all in one epoch
    _asset.propose(proposer=proposer, no_vote=True, state='Open', ref=ref)
    assert _asset.current_proposal.id is not None and _asset.current_proposal.event is not None
    start_epoch = networkMod.getEpochData().epoch.seq
    start_block = networkMod.get_api_statistics().statistics.block_height
    logging.info(f"Submitting {max_votes} votes in epoch {start_epoch} block {start_block}")

    governMod.GetProposalByRef(settings.context, ref)
    vote_profile = [{'id': _asset.current_proposal.id, 'voter': voter, 'vote_yn': 'Yes'},
                    {'id': _asset.current_proposal.id, 'voter': voter, 'vote_yn': 'Yes'},
                    {'id': _asset.current_proposal.id, 'voter': voter, 'vote_yn': 'Yes'},
                    {'id': _asset.current_proposal.id, 'voter': voter, 'vote_yn': 'Yes'}]

    utils.wait_next_block(start_block=start_block)

    pool_response = utils.submit_to_pool(settings.context, governMod.just_submit_vote, vote_profile)

    # ensure only max votes appear in the event as above this threshold they were rejected - one vote should fail
    found_failure = False
    vote_not_spam = 0
    spam_vote = None
    for trx in pool_response:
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
            vote_not_spam += 1
    assert vote_not_spam == 3, f"3 votes did not succeed in this epoch"
    assert found_failure, f"Spam vote not found in this epoch"

    excess_trx_hash = spam_vote['txHash']
    vote_scan = utils.find_tx_error_event_by_hash(excess_trx_hash)
    assert len(vote_scan) > 0, f"No spam post event produced on tx_error"
    utils.reset_epoch(settings.context, '5s')


@pytest.mark.spam
@pytest.mark.full
def test_spam_blocked_for_4_epochs(reset_epoch):
    """
    If 50% of a parties votes/transactions are post-block-rejected, it is blocked for 4 Epochs and unblocked afterwards again (0062-SPAM-008)
    Parties that continue spamming are blocked and eventually unblocked again (0062-SPAM-011)
    It is possible for spam transactions to fill a block (0062-SPAM-010)
    """

    # 4 proposals from same party (concurrently)
    # 2 will be blocked and 2 accepted
    # so party is blocked for 4 epochs

    utils.reset_epoch(settings.context, '45s')

    proposer = settings.context['valid_np_proposer'][0]
    party = settings.context['valid_np_proposer'][1]

    if not governMod.CheckNetworkParam('spam.protection.max.proposals', '2'):
        governMod.param_change(settings.context, 'spam.protection.max.proposals', '2')

    utils.pause_until_new_epoch()

    logging.info(f"Submitting multiple proposals in epoch...")
    market_profile = [
        {"proposer": proposer, "state": "Open", "proposal_exception_expected": False, 'ref': '1_not_spam'},
        {"proposer": proposer, "state": "Open", "proposal_exception_expected": False, 'ref': '2_not_spam'},
        {"proposer": proposer, "state": "Open", "proposal_exception_expected": 'Spam', 'ref': '3_spam'},
        {"proposer": proposer, "state": "Open", "proposal_exception_expected": 'Spam', 'ref': '4_spam'}]
    pool_response = utils.submit_to_pool(settings.context, governMod.just_propose_market, market_profile)
    assert len(pool_response) == 4, f"Not all proposal responses where returned {pool_response}"
    assert len([txt for txt in pool_response if
                txt.get('tx_error', None) is not None]) == 2, f"we didnt see 2 transactions captured by spam"

    utils.pause_until_new_epoch()

    # party should be blocked for 4 epochs
    logging.info(f"Checking party {party} party is banned from submitting proposal in the next 4 epochs")
    for epoch_count in range(4):
        logging.info(f"Epoch {epoch_count}...")
        proposal_response = governMod.just_propose_market(settings.context, proposer, 'Open',
                                                          wallet_exception_expected=True)
        assert proposal_response[
                   'wallet_exception'] == '{"error":"party is banned from submitting proposal in the current epoch"}', f"Party proposal was excepted by core in this epoch?"
        logging.info(f"Confirmed party {party} party is banned from submitting proposal in the current epoch")
        utils.pause_until_new_epoch()  # end epoch

    proposal_response = governMod.just_propose_market(settings.context, proposer, 'Open')

    utils.reset_epoch(settings.context, '5s')

    assert proposal_response[
               'wallet_exception'] is None, f"Invalid proposal return for party {party} {proposal_response} - is party still blocked?"
    assert governMod.GetProposalByID(propID=proposal_response['id'])['data']['proposal'][
               'partyId'] == party, f"Proposal returned does not contain unblocked party {party}"

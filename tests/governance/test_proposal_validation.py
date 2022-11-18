import json
import logging

from modules.assetsMod import astsMod
import pytest
import requests
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from modules.apiMod.apiMod import get_api
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.walletMod import walletsMod
from modules.govMod import governMod
from settings import *
from data_node.api.v2 import trading_data_pb2 as trd_v2
from modules.utils import utils
from decorators import *
from modules.govMod.governMod import NetworkParam, Market, wait_for_proposal_state, UpdateMarket

api = get_api()


@timefunc
@pytest.fixture(autouse=True, scope='module')
def proposals_setup(context):
    marketsTrading.traders(context, 3, trader_type='no_tokens')
    min_proposal_token = governMod.token_threshold(type='NetworkParam')
    min_proposer = governMod.minimum_proposer_stake(type='NetworkParam')
    stake_holder_profiles = [
        ('threshold_proposer', 4, min_proposal_token),
        ('threshold_voter', 3, min_proposal_token),
        ('less_threshold_voter', 2, min_proposal_token - (1 * (10 ** 18))),
        ('less_stake_proposer', 1, min_proposer - (1 * (10 ** 18)))
    ]
    logs = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context['threshold_proposer_traders'] = [x[0] for x in context['threshold_proposer']]
    context['threshold_voter_traders'] = [x[0] for x in context['threshold_voter']]
    context['less_threshold_voter_traders'] = [x[0] for x in context['less_threshold_voter']]
    context['less_stake_proposer_traders'] = [x[0] for x in context['less_stake_proposer']]
    context['np_min_proposal_token'] = min_proposal_token


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.proposals
def test_reached_threshold_proposer(context):
    """
    As a user, I can create a new proposal,
    assuming my staking balance matches or exceeds
    minProposerBalance network param for my proposal type
    0028-GOVE-001
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='governance.proposal.updateNetParam.minEnact',
                            valChange="5s")
    proposal.propose(proposer)
    assert proposal.enacted
    utils.pause_until_new_epoch()
    assert governMod.CheckNetworkParam('governance.proposal.updateNetParam.minEnact', "5s")

    low_proposer = context['less_stake_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='reward.staking.delegation.maxPayoutPerParticipant', valChange='0')
    proposal.propose(low_proposer, state='Rejected', proposal_exception_expected=True)
    assert 'PROPOSAL_ERROR_INSUFFICIENT_TOKENS' in proposal.rejection_reason
    assert 'proposer have insufficient governance token' in proposal.error_details


@pytest.mark.full
@pytest.mark.proposals
def test_list_open_proposals(context):
    """
    As a user, I can list the open proposals on the network
    0028-GOVE-002
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='reward.staking.delegation.payoutDelay', valChange='0s')
    proposal.propose(proposer, state='Open')
    req = trd_v2.ListGovernanceDataRequest()
    req.proposal_state = 2
    governMod.wait_for_proposal_state(prop_id=proposal.id)
    resp = api.grpc_stub_trd_data_v2.ListGovernanceData(req)
    proposals = MessageToJson(resp, including_default_value_fields=True)
    assert proposal.id in proposals


@pytest.mark.full
@pytest.mark.proposals
def test_list_voted_proposals(context):
    """
    As a user, I can get a list of all proposals I voted for
    0028-GOVE-003
    0028-GOVE-004

    As the vega network, if a proposal is accepted and the duration required before
    change takes effect is reached, the changes are applied (0028-GOVE-026)
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='reward.staking.delegation.minimumValidatorStake', valChange='0')
    proposal.propose(proposer, state='Enacted')
    req = trd_v2.ListGovernanceDataRequest(proposer_party_id=context['pubkeys'][proposer])
    resp = api.grpc_stub_trd_data_v2.ListGovernanceData(req)
    proposals = MessageToJson(resp, including_default_value_fields=True)
    assert proposal.id in proposals


@pytest.mark.full
@pytest.mark.proposals
def test_vote_n_decline(
        context
):
    """
    New proposal is proposed - Single No Vote
    sets the state to Declined
    0028-GOVE-005
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange='4')
    proposal.propose(proposer, state='Declined', vote_profile='N')
    wait_for_proposal_state(prop_id=proposal.id, state="STATE_DECLINED")


@pytest.mark.full
@pytest.mark.proposals
def test_vote_yn_proposal_declined(
        context
):
    """
    New proposal has 1 Yes Vote and 1 No Vote.
    proposal should be in state Declined when reaching enactment time.
    0028-GOVE-005
    """
    proposer = context['threshold_proposer_traders'][0]
    voter = context['threshold_proposer_traders'][1]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange='4')
    proposal.propose(proposer, state='Declined', voter_profile=[proposer, voter],
                     vote_profile=['Y', 'N'])
    wait_for_proposal_state(prop_id=proposal.id, state="STATE_DECLINED")


@pytest.mark.full
@pytest.mark.proposals
def test_vote_yyn_proposal_pass(
        context
):
    """
    New proposal nas 2 Yes Votes and 1 No vote.
    Proposal should be Enacted by the network.
    0028-GOVE-014
    """
    proposer = context['threshold_proposer_traders'][0]
    voter = context['threshold_proposer_traders'][1]
    voter2 = context['threshold_proposer_traders'][2]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'])
    proposal.propose(proposer, state='Enacted', voter_profile=[proposer, voter, voter2],
                     vote_profile=['Y', 'Y', 'N'])

    wait_for_proposal_state(prop_id=proposal.id, state="STATE_ENACTED")


@pytest.mark.full
@pytest.mark.proposals
def test_vote_y_under_min_tokens(
        context
):
    """
    New proposal has Yes vote from party with not enough tokens
    proposal is declined
    0028-GOVE-005
    """
    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['less_threshold_voter_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange='4')
    proposal.propose(proposer, state='Declined', voter_profile=[voter1],
                     vote_profile=['Y'])

    wait_for_proposal_state(prop_id=proposal.id, state="STATE_DECLINED")


@pytest.mark.full
@pytest.mark.proposals
def test_votePassed(
        context
):
    """
    Vote is submitted on Passed Proposal.
    Vote is not included in total count.
    0028-GOVE-005
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='reward.staking.delegation.competitionLevel', valChange='1.1')
    proposal.propose(proposer, state='Passed')
    assert not governMod.CheckVoteForProposalId(context, proposer, proposal.id, "no")


@pytest.mark.full
@pytest.mark.proposals
def test_multi_vote_yn_open(
        context
):
    """
    Same partyId votes both Y and N on the Open Proposal.
    Last N vote is only stored for the partyId.
    0028-GOVE-005
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange='4')
    proposal.propose(proposer, state='Declined', voter_profile=[proposer, proposer],
                     vote_profile=['Y', 'N'])

    wait_for_proposal_state(prop_id=proposal.id, state="STATE_DECLINED")
    assert not governMod.CheckVoteForProposalId(context, proposer, proposal.id, "yes")


@pytest.mark.full
@pytest.mark.proposals
def test_vote_twice_y_same_user(
        context
):
    """
    Same partyId votes Y twice on the same Proposal.
    Single vote is only recorded.
    0028-GOVE-005
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'])
    proposal.propose(proposer, state='Enacted', voter_profile=[proposer, proposer],
                     vote_profile=['Y', 'Y'])

    wait_for_proposal_state(prop_id=proposal.id, state="STATE_ENACTED")
    assert (
        governMod.GetVoteCountForProposalId(context, propId=proposal.id, partyId=proposer, vote="yes") == 1,
    ), f"Cant find yes vote on data-node for {proposal.id}/{proposer}"


@pytest.mark.full
@pytest.mark.proposals
def test_vote_y_tainted_key(
        context
):
    """
    Votes Yes on an Open New proposal,
    with the tainted key in the wallet.
    Vote is declined
    0028-GOVE-005
    """
    wcli = walletsMod.WalletClient(get_base_url()["walletserver"])
    trader = marketsTrading.traders(context, count=1, deposit=True, new_trader_set=True, trader_type='tainted')[0]
    assert wcli.login(trader, good_wallet_pass()).status_code == 200
    taint_key = context["pubkeys"][trader]
    wcli.taintkey(taint_key, good_wallet_pass())
    logging.info(f"{taint_key} has been tainted")
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange='4')
    proposal.propose(proposer, voter_profile=[trader], vote_profile=['Y'], state='Declined',
                     vote_wallet_exception={'0': True}
                     )
    assert "couldn\'t sign transaction: the public key is tainted" in proposal.vote_wallet_exception
    wait_for_proposal_state(prop_id=proposal.id, state="STATE_DECLINED")


@pytest.mark.full
@pytest.mark.proposals
def test_proposal_vote_y_taintKey(
        context
):
    """
    Votes Yes on an Open New proposal,
    User then taints the key in the wallet.
    Proposal is Enacted
    0028-GOVE-005
    0028-GOVE-008
    """
    proposer = context['threshold_proposer_traders'][0]
    voter_to_taint = context['threshold_proposer_traders'][3]
    wcli = walletsMod.WalletClient(get_base_url()["walletserver"])
    assert wcli.login(voter_to_taint, good_wallet_pass()).status_code == 200

    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'])
    proposal.propose(proposer, state='Open')

    proposal.vote(vote_profile=['Y'], voter_profile=[voter_to_taint],
                  vote_closure_time=proposal.closeTimeOffset)
    assert proposal.vote_wallet_exception is None, f"Vote failed {proposal.vote_wallet_exception}"
    wcli.taintkey(voter_to_taint, good_wallet_pass())
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=proposal.id, max_wait=60)


@pytest.mark.full
@pytest.mark.proposals
def test_get_all_proposals(context):
    """
    Returns all of the Proposals on the Network.
    """
    gpe = Empty()
    resp = api.grpc_stub_trd_data_v2.ListGovernanceData(gpe)
    assert len(resp.connection.edges) > 0


@pytest.mark.full
@pytest.mark.proposals
def test_vote_add_stake_before_vote_close(
        context
):
    """
    0028-GOVE-007
    New proposal has 2 Yes Votes from small VEGA token
    holders. Voter stake balances are are topped up
    before voting closes. proposal should be Enacted.
    0028-GOVE-018
    When calculating the participation rate of an auction,
    the participation rate of the votes takes in to account
    the total supply of the governance asset
    """
    under_threshold = governMod.token_threshold(type='NetworkParam') - (1 * (10 ** 18))
    voter_stake_profiles = [
        ('voter_with_less_reqd_participation', 2, under_threshold)]
    networkMod.stakeholders(context, stakeholder_type=voter_stake_profiles)
    context['voter_with_less_reqd_participation_traders'] = [x[0] for x in
                                                             context['voter_with_less_reqd_participation']]
    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['voter_with_less_reqd_participation_traders'][0]
    voter2 = context['voter_with_less_reqd_participation_traders'][1]

    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=30, enactTimeOffset=32)
    proposal.propose(proposer, state='Open')

    proposal.vote(voter_profile=[voter1, voter2], vote_profile=['Y', 'Y'], vote_closure_time=10)

    # we add 1 token to the balance to exceed the required participation across both votes of 9.7 tokens
    stake_holder_profiles = [('voter_with_less_reqd_participation', 2,
                              int(1 * (10 ** 18)))]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles, top_up_stake=True, deposit=False)
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=proposal.id, max_wait=60)


@pytest.mark.full
@pytest.mark.proposals
def test_vote_yn_No_funds_proposal(
        context
):
    """
    New proposal has 1 Yes Vote and 1 No Vote.
    It also has a 1 Yes Vote of the trader with no VEGA funds.
    proposal should be in state Declined, on Enactment.
    0028-GOVE-015
    0028-GOVE-016
    """

    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['threshold_voter_traders'][0]
    voter2 = context['threshold_voter_traders'][1]
    voter3 = context['no_tokens'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=20, enactTimeOffset=22)
    proposal.propose(proposer, state='Open')

    proposal.vote(voter_profile=[voter1, voter2, voter3],
                  vote_profile=['Y', 'N', 'Y'],
                  vote_closure_time=10,
                  vote_wallet_exception={'2': True})
    assert proposal.vote_wallet_exception == '{"error":"party has insufficient associated governance tokens in their staking account to submit votes"}'
    assert governMod.CheckFinalProposalState(context, '', 'Declined', propId=proposal.id, max_wait=60)


@pytest.mark.npnew
def test_InvalidEnactTime(context):
    """
    Submits New proposal where closingTime is
    greater than enactmentTime.
    Proposal is not created.
    0028-GOVE-009
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=20, enactTimeOffset=19)
    proposal.propose(proposer, state='Declined', wallet_exception_expected=True)
    assert proposal.wallet_response == '{"errors":{"proposal_submission.terms.closing_timestamp":["cannot be after enactment time"]}}'


@pytest.mark.full
@pytest.mark.proposals
def test_InvalidAuctionDuration(context):
    """
    Fails to create a proposal where Auction duration is
    greater than the maximum allowed
    0028-GOVE-010
    """

    proposer = context['threshold_proposer_traders'][3]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=20, enactTimeOffset=31536021)
    proposal.propose(proposer, state='Rejected', proposal_exception_expected=True)
    assert 'PROPOSAL_ERROR_ENACT_TIME_TOO_LATE' in proposal.rejection_reason


@pytest.mark.full
@pytest.mark.proposals
def test_Vote_No_Stake_OpenProposal(
        context
):
    """
    PartyId with no stake votes No and Yes on an Open New proposal.
    Vote is rejected.
    """

    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['no_tokens'][0]
    voter2 = context['no_tokens'][1]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=20, enactTimeOffset=22)
    proposal.propose(proposer, state='Open')
    proposal.vote(voter_profile=[voter1, voter2],
                  vote_profile=['N', 'Y'],
                  vote_closure_time=10,
                  vote_wallet_exception={"0": True, "1": True})
    assert 'party has insufficient associated governance tokens in their staking account to submit votes' in proposal.vote_wallet_exception
    assert governMod.CheckFinalProposalState(context, '', 'Declined', propId=proposal.id, max_wait=60)


@pytest.mark.full
@pytest.mark.proposals
def test_Vote_No_Stake_AddFunds(
        context
):
    """
    PartyId with no stake votes No on an Open New proposal.
    PartyId adds tokens and Votes Y.
    Vote is enacted.
    0028-GOVE-017
    """

    stake_holder_profiles = [('no_tokens_increasing', 1, 0)]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)

    voter1 = context['no_tokens_increasing'][0][0]
    proposer = context['threshold_proposer_traders'][0]

    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=50, enactTimeOffset=52)
    proposal.propose(proposer, state='Open')
    proposal.vote(voter_profile=[voter1], vote_profile=['N'], vote_closure_time=10, vote_wallet_exception={"0": True})
    assert 'party has insufficient associated governance tokens in their staking account to submit votes' in proposal.vote_wallet_exception

    logging.info(f"Now topping up VEGA stake for voter party {context['no_tokens_increasing'][0][0]}")
    stake_holder_profiles = [('no_tokens_increasing', 1, governMod.token_threshold(type='NetworkParam'))]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles, top_up_stake=True, deposit=False)
    utils.pause_until_new_epoch()
    proposal.log_balance(context['no_tokens_increasing'][0][0])
    logging.info(f"Submitting vote again after stake topped up for party {context['no_tokens_increasing'][0][0]}")
    proposal.vote(
        voter_profile=[voter1],
        vote_profile=['Y'],
        vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=proposal.id, max_wait=60)


@pytest.mark.full
@pytest.mark.proposals
def test_ProposeMarketWithdrawTokens(
        context,
        fix_staking_bridge_instance
):
    """
    Proposer makes a proposal and then withdraws
    full stake tokens balance before closing time ends.
    Proposal is still Enacted with Yes votes.
    """
    voter_stake_profiles = [
        ('threshold_proposer_tb_removed', 2, governMod.token_threshold())]
    networkMod.stakeholders(context, stakeholder_type=voter_stake_profiles)

    proposer_details = context['threshold_proposer_tb_removed'][0]
    proposer = proposer_details[0]
    proposer_pubkey = proposer_details[1]
    proposer_ethkey = proposer_details[2]
    voter1 = context['threshold_voter_traders'][0]

    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=40, enactTimeOffset=42)
    proposal.propose(proposer, state='Open')

    staked_bal = fix_staking_bridge_instance.stakingBridgeBalance(proposer_ethkey, proposer_pubkey)
    logging.info(f"Proposer {proposer_pubkey} stake balance was {staked_bal}")
    receipt, txh_hash = fix_staking_bridge_instance.removeStakeFromStakingBridge(staked_bal, proposer_pubkey,
                                                                                 proposer_ethkey)
    assert receipt.status == 1
    staked_tokens = fix_staking_bridge_instance.stakingBridgeBalance(proposer_ethkey, proposer_pubkey)
    logging.info(f"Proposer {proposer_pubkey} stake balance now {staked_tokens}")
    assert staked_tokens == 0, f"Staked balance after un-staking is not zero"
    assert networkMod.confirm_stake_available(txh_hash, proposer_pubkey, exp_bal=staked_tokens)
    proposal.vote(voter_profile=[voter1], vote_profile=['Y'], vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=proposal.id, max_wait=60)


@pytest.mark.full
@pytest.mark.proposals
def test_VoteInvalidProposalID(context):
    """
    Vote is submitted on non-existing Proposal Id.
    Exception is thrown by the gRPC.
    """
    voter1 = context['threshold_voter_traders'][0]
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'])
    proposal.propose(proposer, state='Open')
    proposal.id = "P9999999999-9999999999"
    proposal.vote(voter1, vote_profile=None, vote_closure_time=10, vote_wallet_exception={'0': True})
    assert proposal.vote_wallet_exception == '{"errors":{"vote_submission.proposal_id":["should be a valid vega ID"]}}'


@pytest.mark.full
@pytest.mark.proposals
def test_VoteEnactedMarket(
        context
):
    """
    Vote has been cast on the Proposal that has already been
    Enacted. Vote is disregarded.
    0028-GOVE-017
    """
    proposer = context['threshold_proposer_traders'][0]
    voter = context['threshold_proposer_traders'][1]
    voter2 = context['threshold_proposer_traders'][2]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'])
    proposal.propose(proposer, state='Enacted', voter_profile=[proposer, voter, voter2],
                     vote_profile=['Y', 'Y', 'N'])
    wait_for_proposal_state(prop_id=proposal.id, state="STATE_ENACTED")
    proposal.vote(voter_profile=[voter], vote_profile=['N'], vote_closure_time=10)
    assert "proposal does not exist" in str(
        utils.scan_events(busEventTypeDict.get("TxErrEvent")["Name"], search_list=[proposal.id],
                          tmout=time.time() + 30)), f"Proposal error not found in TX_ERROR event"


@pytest.mark.full
@pytest.mark.proposals
def test_VoteDeclinedMarket(
        context
):
    """
    Vote has been cast on the Proposal that has already been
    Declined. Vote is disregarded.
    0028-GOVE-017
    """
    proposer = context['threshold_proposer_traders'][0]
    voter = context['threshold_proposer_traders'][1]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=15, enactTimeOffset=15)
    proposal.propose(proposer, vote_profile=['N'], voter_profile=[voter], state='Declined')

    proposal.vote(voter_profile=[voter], vote_profile=['Y'], vote_closure_time=10)
    assert "proposal does not exist" in str(
        utils.scan_events(busEventTypeDict.get("TxErrEvent")["Name"], search_list=[proposal.id],
                          tmout=time.time() + 10)), f"Proposal error not found in TX_ERROR event"


@pytest.mark.full
@pytest.mark.proposals
def test_NewMarketClosedProposal(
        context
):
    """
    New proposal has Closed without any Votes.
    The Proposal is Declined.
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=10, enactTimeOffset=12)
    proposal.propose(proposer, state='Open')

    assert governMod.CheckFinalProposalState(context, '', 'Declined', propId=proposal.id, max_wait=20)


@pytest.mark.full
@pytest.mark.proposals
def test_close_time_too_soon(
        context
):
    """
    New proposal has Closed time to close to
    governance.proposal.updateNetParam.minClose
    The Proposal is Rejected.
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=1, enactTimeOffset=10)
    proposal.propose(proposer, state='Rejected', proposal_exception_expected=True)
    assert "PROPOSAL_ERROR_CLOSE_TIME_TOO_SOON" in proposal.rejection_reason


@pytest.mark.full
@pytest.mark.proposals
def test_RejectProposalMarketExpired(
        context
):
    """
    New proposal is not created if
    the proposal closetime and enacttime is in the past.
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=-10, enactTimeOffset=-10)
    proposal.propose(proposer, state='Rejected', proposal_exception_expected=True)
    assert "PROPOSAL_ERROR_CLOSE_TIME_TOO_SOON" in proposal.rejection_reason


@pytest.mark.full
@pytest.mark.proposals
def test_Vote_WithdrawAllDuringVote(
        context,
        fix_staking_bridge_instance
):
    """
    New proposal has 1 Yes Votes from token
    holders. VOTE balance from those holders have gone to 0 during
    before voting closes.
    proposal should be Declined.
    """
    proposer = context['threshold_proposer_traders'][0]
    # Get a new stakeholder, whose tokens we can withdraw
    vote_token = governMod.token_threshold(type='NetworkParam')
    stake_holder_profiles = [
        ('voter_withdraw_tokens', 1, vote_token),
    ]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    voter_details = context['voter_withdraw_tokens'][0]
    voter = voter_details[0]
    voter_pubkey = voter_details[1]
    voter_ethkey = voter_details[2]
    staked_bal = fix_staking_bridge_instance.stakingBridgeBalance(voter_ethkey, voter_pubkey)
    logging.info(f"Voter {voter_pubkey} stake balance is {staked_bal}")
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=40, enactTimeOffset=42)
    now = time.time()
    proposal.propose(proposer, state='Open')
    proposal.vote(voter_profile=[voter], vote_profile=['Y'], vote_closure_time=10)
    receipt, txn_hash = fix_staking_bridge_instance.removeStakeFromStakingBridge(staked_bal, voter_pubkey, voter_ethkey)
    assert receipt.status == 1
    staked_tokens = fix_staking_bridge_instance.stakingBridgeBalance(voter_ethkey, voter_pubkey)
    logging.info(f"Bridge contract balance now {staked_tokens} for pubkey {voter_pubkey}")
    assert staked_tokens == 0, f"Staked balance after un-staking is not zero"
    assert networkMod.confirm_stake_available(txn_hash, voter_pubkey, exp_bal=staked_tokens)
    then = time.time()
    logging.info(f"Proposal/Vote/Remove stake elapsed time={then - now}s")
    final_state = governMod.CheckFinalProposalState(context, '', 'Declined', propId=proposal.id, max_wait=30)
    assert final_state == True


@pytest.mark.full
@pytest.mark.proposals
def test_Vote_votingClosed(
        context
):
    """
    As the vega network, all votes received before the proposal
    is active, or once the proposal voting period is finished,
    are rejected 0028-GOVE-006
    """
    proposer = context['threshold_proposer_traders'][0]
    voter = context['threshold_voter_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=20, enactTimeOffset=25)
    proposal.propose(proposer, voter_profile=[voter], vote_profile=['Y'], state='Passed',
                     confirm_vote=True)

    proposal.vote(voter_profile=[voter], vote_profile=['N'])
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=proposal.id, max_wait=10)


@pytest.mark.full
@pytest.mark.proposals
def test_WithdrawYesVoteFundsDuringVote(
        context,
        fix_staking_bridge_instance
):
    """
    New proposal has 2 Yes Votes from token
    holders. It has also 1 No Votes from token holders.
    Governance token balance from 1 Yes vote holder
    have gone to 0 before voting closes.
    proposal should be Declined.
    """

    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['threshold_voter_traders'][0]
    voter2 = context['threshold_voter_traders'][1]
    stake_holder_profiles = [('threshold_proposer_reducing', 1, governMod.token_threshold(type='NetworkParam'))]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    voter_details = context['threshold_proposer_reducing'][0]
    voter_pubkey = voter_details[1]
    voter_ethkey = voter_details[2]
    voter_3 = voter_details[0]
    staked_bal = fix_staking_bridge_instance.stakingBridgeBalance(voter_ethkey, voter_pubkey)
    logging.info(f"Voter {voter_pubkey} stake balance was {staked_bal}")
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'], closeTimeOffset=35,
                            enactTimeOffset=37)
    proposal.propose(proposer, state='Open')

    proposal.vote(voter_profile=[voter1, voter_3, voter2],
                  vote_profile=['Y', 'Y', 'N'],
                  vote_closure_time=10)

    receipt, txn_hash = fix_staking_bridge_instance.removeStakeFromStakingBridge(staked_bal, voter_pubkey, voter_ethkey)
    assert receipt.status == 1
    staked_tokens = fix_staking_bridge_instance.stakingBridgeBalance(voter_ethkey, voter_pubkey)
    logging.info(f"Proposer {voter_pubkey} stake balance now {staked_tokens}")
    assert staked_tokens == 0, f"Staked balance after un-staking is not zero"
    assert networkMod.confirm_stake_available(txn_hash, voter_pubkey, exp_bal=staked_tokens)
    assert governMod.CheckFinalProposalState(context, '', 'Declined', propId=proposal.id, max_wait=40)


@pytest.mark.full
@pytest.mark.proposals
def test_recent_vote_counts(
        context
):
    """
    As a user, I can vote multiple times for the same proposal
    if I have more than 0 governance tokens in my staking account
    Only my most recent vote is counted
    0028-GOVE-017
    """

    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['threshold_voter_traders'][0]
    voter2 = context['threshold_voter_traders'][1]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=context[network_params]['spam.protection.max.votes'],
                            closeTimeOffset=15, enactTimeOffset=15)
    proposal.propose(proposer, state='Open')

    proposal.vote(voter_profile=[voter1, voter2, voter2],
                  vote_profile=['Y', 'N', 'Y'],
                  vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=proposal.id, max_wait=25)


@pytest.mark.full
@pytest.mark.proposals
def test_graphQl_CheckMetaData():
    """
    Checks that metadata values are in New proposals.
    """
    logging.info(f"Validating graphql full proposal query....")
    query = """
  {
  proposalsConnection {
    edges {
      node {
        id
        reference
        state
        party {
          id
        }
        datetime
        terms {      
          change{
            ... on UpdateNetworkParameter {
              networkParameter {
                key
                value
              }
            }
          }
          closingDatetime
          enactmentDatetime
        }
        votes {
          no {
            totalNumber
            totalWeight
            totalTokens
          }
          yes {
            totalNumber
            totalWeight
            totalTokens
          }
        }
        rejectionReason
        errorDetails
      }
    }
  }
}
    """
    r = requests.post(get_base_url()["data_gql_node"], json={"query": query})
    json_data = json.loads(r.text)
    keyfields = ['id', 'reference', 'state', 'party', 'datetime', 'terms', 'votes', 'rejectionReason', 'errorDetails']
    terms_fields = ['change', 'closingDatetime', 'enactmentDatetime']
    votes_fields = ['totalNumber', 'totalWeight', 'totalTokens']
    for prop in json_data["data"]["proposalsConnection"]['edges']:
        prop_node = prop ['node']
        if prop_node:
            assert all([prop_node.get(field, 'missing') != 'missing' for field in keyfields])
            assert all([prop_node['terms'].get(field, 'missing') != 'missing' for field in terms_fields])
            assert all([prop_node['votes']['no'].get(field, 'missing') != 'missing' for field in votes_fields])
            assert all([prop_node['votes']['yes'].get(field, 'missing') != 'missing' for field in votes_fields])
    logging.info(f"graphql query {query} validated")


@pytest.mark.proposals
@pytest.mark.full
@pytest.mark.skip(reason='https://github.com/vegaprotocol/vega/issues/5849')
def test_proposal_impacted_by_requiredMajority_change(context):
    """
     If a new proposal "P" is sucessfully submitted to the network (passing initial validation) the
     required participation rate and majority for success are defined and copied to the proposal.
     If an independent  network parameter change proposal is enacted changing either required participation
     of majority then proposal "P" uses its own values for participation and majority; not the newly
     enacted ones. (0028-GOVE-037)

     Change of the network parameter governance.proposal.*.requiredMajority or governance.proposal.*.requiredParticipation
     will immediately change the majority (or participation) required for the proposal to pass for all proposals submitted
     in the future. Proposals that have already been submitted are not affected as they have their own copy of this value. (0028-GOVE-055)

    Change of the network parameter governance.proposal.*.requiredMajority or governance.proposal.*.requiredParticipation will immediately change the majority
    (or participation) required for the proposal to pass for all proposals submitted in the future. Proposals that have already been submitted are not affected
    as they have their own copy of this value. (0028-GOVE-055)

    """
    assert governMod.CheckNetworkParam(key='governance.proposal.market.requiredMajority', val='0.66')
    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['threshold_voter_traders'][0]
    voter2 = context['threshold_voter_traders'][1]
    voter3 = context['threshold_voter_traders'][2]
    proposal = Market(context, proposer,
                      closeTimeOffset=42, enactTimeOffset=45)
    proposal.propose(proposer, state="Open")

    # now we change the network param
    # governance.proposal.market.requiredMajority which should have no impact

    governMod.param_change(context, keyChange='governance.proposal.market.requiredMajority',
                           valChange="1")

    proposal.vote(voter_profile=[voter1, voter3, voter2],
                  vote_profile=['Y', 'Y', 'N'],
                  vote_closure_time=10)

    # expect this proposal to succeed as requiredMajority should only impact future proposals
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=proposal.id, max_wait=25)

    # submit proposal expected to Decline

    proposal = Market(context, proposer)
    proposal.propose(proposer, state="Open")
    proposal.vote(voter_profile=[voter1, voter3, voter2],
                  vote_profile=['Y', 'Y', 'N'],
                  vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Declined', propId=proposal.id, max_wait=25)


@pytest.mark.proposals
@pytest.mark.full
def test_network_proposals_minClose_minEnact_param_change_impact(context):
    """
    Change of the network parameter governance.proposal.*.minEnact will immediately change the minimum enactment time for all future proposals. Proposals that have already been submitted are not affected. (0028-GOVE-051)
    Change of the network parameter governance.proposal.*.minClose will immediately change the minimum vote closing time for all future proposals. Proposals that have already been submitted are not affected. (0028-GOVE-054)

    """
    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['threshold_voter_traders'][0]
    voter2 = context['threshold_voter_traders'][1]
    minClose = networkMod.return_network_param(key='governance.proposal.updateNetParam.minClose')
    minEnact = networkMod.return_network_param(key='governance.proposal.updateNetParam.minEnact')
    new_minClose = 30
    new_minEnact = 35
    closing_offset = 100
    enactment_offset = 102
    proposal = NetworkParam(context, keyChange="spam.pow.difficulty",
                            valChange=context[network_params]["spam.pow.difficulty"],
                            closeTimeOffset=closing_offset, enactTimeOffset=enactment_offset)

    proposal_open = time.time()
    proposal.propose(proposer, state='Open')
    proposal_open_elapsed = time.time() - proposal_open
    logging.info(f"proposal_open_elapsed {proposal_open_elapsed}s")

    # now enact several np proposals which should not impact the open proposal
    begin_param_change = time.time()
    governMod.param_change(context, keyChange="governance.proposal.updateNetParam.minClose",
                           valChange=str(new_minClose) + "s")
    governMod.param_change(context, keyChange="governance.proposal.updateNetParam.minEnact",
                           valChange=str(new_minEnact) + "s", closeTimeOffset=new_minClose + 2,
                           enactTimeOffset=new_minEnact + 2)
    param_change_elapsed = time.time() - begin_param_change
    logging.info(f"param change took {param_change_elapsed}s")

    time_to_wait_for_enactment = enactment_offset - (param_change_elapsed + proposal_open_elapsed) + 10  # slippage
    logging.info(f"time_to_wait_for_enactment {time_to_wait_for_enactment}s")

    proposal.vote(voter_profile=[voter1], vote_profile=['Y'])
    try:
        expected_status = "Enacted"
        assert governMod.CheckFinalProposalState(context, '', expected_status, propId=proposal.id,
                                                 max_wait=time_to_wait_for_enactment)

        # now try to submit a proposal which breaks the current np governance setting
        proposal = NetworkParam(context, keyChange="spam.pow.difficulty",
                                valChange=context[network_params]["spam.pow.difficulty"],
                                closeTimeOffset=new_minClose - 5, enactTimeOffset=new_minEnact - 5)
        expected_status = 'Rejected'
        proposal.propose(proposer, state=expected_status, proposal_exception_expected=True)
        assert 'proposal closing time too soon, expected' in proposal.error_details
    except:
        raise AssertionError(
            f"Proposal {proposal.id} did not reach expected status {expected_status} - this test is failing")
    finally:
        logging.info(f"Resetting governance.proposal.updateNetParam.minClose to {minClose}")
        logging.info(f"Resetting governance.proposal.updateNetParam.minEnact to {minEnact}")
        # we have to reset without use reset params as we need to supply specific offsets to match current values to ensure a change
        governMod.param_change(context, keyChange="governance.proposal.updateNetParam.minClose", valChange=minClose,
                               closeTimeOffset=new_minClose + 2, enactTimeOffset=new_minEnact + 2)
        context[test_level_param_changes].pop('governance.proposal.updateNetParam.minClose')
        governMod.param_change(context, keyChange="governance.proposal.updateNetParam.minEnact", valChange=minEnact,
                               closeTimeOffset=10, enactTimeOffset=new_minEnact + 2)
        context[test_level_param_changes].pop('governance.proposal.updateNetParam.minEnact')


@pytest.mark.proposals
@pytest.mark.full
def test_network_proposals_maxClose_maxEnact_param_change_impact(context):
    """
    Change of the network parameter governance.proposal.*.maxEnact will immediately change the maximum enactment time
    for all future proposals. Proposals that have already been submitted are not affected. (0028-GOVE-052)
    Change of the network parameter governance.proposal.*.maxClose will immediately change the maximum vote closing time for all future proposals. Proposals that have already been submitted are not affected. (0028-GOVE-053)

    """
    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['threshold_voter_traders'][0]
    voter2 = context['threshold_voter_traders'][1]
    maxClose = networkMod.return_network_param(key='governance.proposal.updateNetParam.maxClose')
    maxEnact = networkMod.return_network_param(key='governance.proposal.updateNetParam.maxEnact')
    enactment_offset = 50
    proposal = NetworkParam(context, keyChange="spam.pow.difficulty",
                            valChange=context[network_params]["spam.pow.difficulty"],
                            closeTimeOffset=30, enactTimeOffset=enactment_offset)

    proposal_open = time.time()
    proposal.propose(proposer, state='Open')
    proposal_open_elapsed = time.time() - proposal_open
    logging.info(f"proposal_open_elapsed {proposal_open_elapsed}s")

    # now enact several np proposals which should not impact the open proposal
    begin_param_change = time.time()
    governMod.param_change(context, keyChange="governance.proposal.updateNetParam.maxClose", valChange="12s")
    governMod.param_change(context, keyChange="governance.proposal.updateNetParam.maxEnact", valChange="20s")
    param_change_elapsed = time.time() - begin_param_change
    logging.info(f"param change took {param_change_elapsed}s")
    time_to_wait_for_enactment = enactment_offset - (param_change_elapsed + proposal_open_elapsed) + 10  # slippage
    logging.info(f"time_to_wait_for_enactment {time_to_wait_for_enactment}s")

    proposal.vote(voter_profile=[voter1], vote_profile=['Y'])
    try:
        assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=proposal.id,
                                                 max_wait=time_to_wait_for_enactment)
    except:
        logging.info(f"Proposal {proposal.id} did not reach enactment")
    finally:
        logging.info(f"Resetting governance.proposal.updateNetParam.maxClose to {maxClose}")
        logging.info(f"Resetting governance.proposal.updateNetParam.maxEnact to {maxEnact}")
        # we have to reset without use reset params as we need to supply specific offsets to match current values to ensure a change
        governMod.param_change(context, keyChange="governance.proposal.updateNetParam.maxClose", valChange=maxClose)
        context[test_level_param_changes].pop('governance.proposal.updateNetParam.maxClose')
        governMod.param_change(context, keyChange="governance.proposal.updateNetParam.maxEnact", valChange=maxEnact)
        context[test_level_param_changes].pop('governance.proposal.updateNetParam.maxEnact')


@pytest.mark.proposals
@pytest.mark.full
def test_network_proposals_minVoterBalance_param_change_impact(context):
    """
    Change of the network parameter governance.proposal.*.minVoterBalance will immediately change the minimum governance token balance required to vote
    on any proposal submitted in the future. Proposals that have already been submitted are unaffected as they have their own copy of this parameter. (0028-GOVE-056)
    """

    threshold_tokens = context['np_min_proposal_token']
    minVoterBalance = networkMod.return_network_param(key='governance.proposal.updateNetParam.minVoterBalance')
    # set min_voter_token_balance slightly above participation threshold to ensure proposal failure
    # this should not impact proposer token requirements
    governMod.param_change(context, keyChange='governance.proposal.updateNetParam.minVoterBalance',
                           valChange=str(int(threshold_tokens + 1)),
                           closeTimeOffset=20,
                           enactTimeOffset=22)
    utils.pause_until_new_epoch()

    proposer = context['threshold_proposer_traders'][0]
    voter = context['threshold_voter'][0][0]

    try:
        proposal = NetworkParam(context, keyChange="spam.pow.difficulty",
                                valChange=context[network_params]["spam.pow.difficulty"])
        # voter now has 1 less than min voter balance so we expect this proposal to fail

        expected_state = "Declined"
        # proposal.propose(proposer, voter_profile=[voter], state=expected_state)
        proposal.propose(proposer,
                         voter_profile=[voter],
                         state=expected_state,
                         proposal_exception_expected=True,
                         vote_exception_expected={"0": True})
        assert proposal.tx_error_msg == 'Vote on Proposal - vote requires more tokens than the party has'
        assert proposal.declined_reason == 'PROPOSAL_ERROR_PARTICIPATION_THRESHOLD_NOT_REACHED'
    except Exception as err:
        logging.info(f"Proposal {proposal.id} did not reach {expected_state} {err}")
    finally:
        logging.info(f"Resetting governance.proposal.updateNetParam.minVoterBalance to {minVoterBalance}")
        stake_holder_profiles = ('above_threshold_voter', 1, int(threshold_tokens + 1))
        logs = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
        context['above_threshold_voter'] = [x[0] for x in context['above_threshold_voter']]
        governMod.param_change(context, keyChange='governance.proposal.updateNetParam.minVoterBalance',
                               valChange=str(minVoterBalance),
                               proposer=proposer, voter=context['above_threshold_voter'][0])
    return


@pytest.mark.proposals
@pytest.mark.full
def test_network_proposals_minProposerBalance_param_change_impact(context):
    """
    Change of the network parameter governance.proposal.*.minProposerBalance will immediately change minimum governance
    token balance required to submit any future proposal. Proposals that have already been submitted are unaffected .
    (0028-GOVE-057)    """

    threshold_tokens = context['np_min_proposal_token']
    minProposerBalance = networkMod.return_network_param(key='governance.proposal.updateNetParam.minProposerBalance')
    # set min_proposer_token_balance slightly above participation threshold to ensure proposal failure
    # this should not impact proposer token requirements
    governMod.param_change(context, keyChange='governance.proposal.updateNetParam.minProposerBalance',
                           valChange=str(int(threshold_tokens + 1)),
                           closeTimeOffset=20,
                           enactTimeOffset=22)
    utils.pause_until_new_epoch()

    proposer = context['threshold_proposer_traders'][0]
    voter = context['threshold_voter'][0][0]

    try:
        proposal = NetworkParam(context, keyChange="spam.pow.difficulty",
                                valChange=context[network_params]["spam.pow.difficulty"])
        # voter now has 1 less than min voter balance so we expect this proposal to fail

        expected_state = "Declined"
        # proposal.propose(proposer, voter_profile=[voter], state=expected_state)
        proposal.propose(proposer,
                         voter_profile=[voter],
                         state=expected_state,
                         proposal_exception_expected=True)
        assert proposal.tx_error_msg == 'Vote on Proposal - vote requires more tokens than the party has'
        assert proposal.declined_reason == 'PROPOSAL_ERROR_PARTICIPATION_THRESHOLD_NOT_REACHED'
    except Exception as err:
        logging.info(f"Proposal {proposal.id} did not reach {expected_state} {err}")
    finally:
        logging.info(f"Resetting governance.proposal.updateNetParam.minProposerBalance to {minProposerBalance}")
        stake_holder_profiles = ('above_threshold_proposer', 1, int(threshold_tokens + 1))
        logs = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
        context['above_threshold_proposer'] = [x[0] for x in context['above_threshold_proposer']]
        governMod.param_change(context, keyChange='governance.proposal.updateNetParam.minProposerBalance',
                               valChange=str(minProposerBalance),
                               proposer=context['above_threshold_proposer'][0],
                               voter=context['above_threshold_proposer'][0])
    return


@pytest.mark.full
@pytest.mark.erc20
@pytest.mark.proposals
def test_erc20_asset_reached_threshold_proposer(context):
    """
    As a user, I can create a new erc20 asset proposal,
    assuming my staking balance matches or exceeds
    minProposerBalance network param for my proposal type
    """
    proposer = context['threshold_proposer_traders'][0]
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(name="Test Asset",
                                       sym="TEST",
                                       contract_address=None,
                                       withdraw_threshold=as_withdraw_thresh,
                                       lifetime_limit=as_life_limit,
                                       decimals=18,
                                       )
    erc20_asset.deploy_contract()
    erc20_asset.propose(proposer)

    low_proposer = context['less_stake_proposer_traders'][0]
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(name="Test Asset",
                                       sym="TEST",
                                       contract_address=None,
                                       withdraw_threshold=as_withdraw_thresh,
                                       lifetime_limit=as_life_limit,
                                       decimals=18,
                                       )
    erc20_asset.deploy_contract()
    erc20_asset.propose(low_proposer, state='Declined',
                        proposal_exception_expected=True)
    assert erc20_asset.current_proposal.event.get('proposal').get('state') == 'STATE_REJECTED'
    assert erc20_asset.current_proposal.event.get('proposal').get('reason') == 'PROPOSAL_ERROR_INSUFFICIENT_TOKENS'
    assert 'proposer have insufficient governance token' in erc20_asset.current_proposal.event.get('proposal').get(
        'errorDetails')


@pytest.mark.full
@pytest.mark.erc20
@pytest.mark.proposals
def test_erc20_asset_vote_y_under_min_tokens(
        context
):
    """
        New erc20 asset proposal has Yes vote from party with not enough tokens
        proposal is declined
    """
    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['less_threshold_voter_traders'][0]
    erc20_asset = governMod.ERC20Asset(name="Test Asset",
                                       sym="TEST")
    erc20_asset.deploy_contract()
    erc20_asset.propose(proposer, state='Declined', voter_profile=[voter1],
                        vote_profile=['Y'], proposal_exception_expected=True, wallet_exception_expected=True)


@pytest.mark.full
@pytest.mark.erc20
@pytest.mark.proposals
def test_erc20_asset_InvalidEnactTime(context):
    """
        Submits New erc20 asset proposal where closingTime is
        greater than enactmentTime.
        Proposal is not created.
    """
    proposer = context['threshold_proposer_traders'][0]
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(name="Test Asset",
                                       sym="TEST",
                                       contract_address=None,
                                       withdraw_threshold=as_withdraw_thresh,
                                       lifetime_limit=as_life_limit,
                                       decimals=18,
                                       )

    erc20_asset.deploy_contract()

    erc20_asset.propose(proposer, closeTimeOffSec=20, enactTimeOffSec=19, state='Declined',
                        wallet_exception_expected=True)
    assert json.loads(erc20_asset.current_proposal.wallet_response).get('errors').get(
        'proposal_submission.terms.closing_timestamp')[0] == 'cannot be after enactment time'


@pytest.mark.full
@pytest.mark.erc20
@pytest.mark.proposals
def test_erc20_close_time_too_soon(
        context
):
    """
        New erc20 asset proposal has Closed time to close to
        governance.proposal.updateNetParam.minClose
        The Proposal is Rejected.
    """
    proposer = context['threshold_proposer_traders'][0]

    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(name="Test Asset",
                                       sym="TEST",
                                       contract_address=None,
                                       withdraw_threshold=as_withdraw_thresh,
                                       lifetime_limit=as_life_limit,
                                       decimals=18,
                                       )
    erc20_asset.deploy_contract()
    erc20_asset.propose(proposer, closeTimeOffSec=1, enactTimeOffSec=10, validTimeOffSec=12, state='Rejected',
                        proposal_exception_expected=True, wallet_exception_expected=True)

    # assert expected wallet exception
    logging.info(
        f'Wallet exception f{erc20_asset.current_proposal.wallet_response} for erc20 asset id {context["AssetID"]} with state {erc20_asset.current_proposal.reqd_event_state}')
    assert json.loads(erc20_asset.current_proposal.wallet_response).get('errors').get(
        'proposal_submission.terms.validation_timestamp')[0] == 'cannot be after or equal to closing time'


@pytest.mark.full
@pytest.mark.proposals
def test_proposal_can_change_only_a_single_network_parameter(context, proposer):
    """
    0028-GOVE-013
    Network parameter change proposals can only propose a change to a single parameter
    """
    # these local imports and class will not be used outside the purpose of this test.
    # proto is handling the matter, but for illustration purposes a simulation is performed down below
    from vega import (
        vega_pb2 as vega
    )
    from vega.commands.v1 import commands_pb2 as cmd
    from modules.govMod.governMod import Proposal

    class NetworkParamLocal(Proposal):
        _needs_validation_timestamp = False

        def __init__(self, context,
                     keyChange1=None,
                     valChange1=None,
                     keyChange2=None,
                     valChange2=None):
            super().__init__()
            self.keyChange1 = keyChange1
            self.valChange1 = valChange1
            self.keyChange2 = keyChange2
            self.valChange2 = valChange2

        def generate_submission(self):
            return cmd.ProposalSubmission(
                terms=gov.ProposalTerms(
                    update_network_parameter=gov.UpdateNetworkParameter(
                        # force a couple of changes instead of a single one
                        changes=[vega.NetworkParameter(key=self.keyChange1, value=self.valChange1),
                                 vega.NetworkParameter(key=self.keyChange2, value=self.valChange2)]
                    ),
                ),
                rationale=gov.ProposalRationale(
                    title=f"Network Param Update: {self.keyChange}",
                    description="Update network parameter"
                )
            )

    proposal = NetworkParamLocal(context=context,
                                 keyChange1="snapshot.interval.length",
                                 valChange1='8',
                                 keyChange2='spam.protection.max.proposals',
                                 valChange2='0')
    # capture the type error when attempting the submission
    with pytest.raises(TypeError):
        proposal.propose(proposer)


@pytest.mark.full
@pytest.mark.proposals
def test_participation_rate_and_majority_success_can_be_queried_separately_via_api(context, proposer):
    """
    0028-GOVE-036
    If a new proposal is successfully submitted to the network (passing initial validation) the required participation
    rate and majority for success are defined and copied to the proposal and can be queried via APIs separately from the
    general network parameters.
    """
    proposer = proposer
    market = governMod.Market(context, proposer=proposer)
    market.propose(proposer)
    proposal_details = governMod.GetProposalByID(propID=market.id)['data']['proposal']
    # get the data values from proposal API
    participation = proposal_details["requiredParticipation"]
    majority = proposal_details["requiredMajority"]
    # compare to the values from general network parameters
    governMod.CheckNetworkParam("governance.proposal.asset.requiredMajority", majority)
    governMod.CheckNetworkParam("governance.proposal.asset.requiredParticipation", participation)


@pytest.mark.full
@pytest.mark.proposals
@pytest.mark.parametrize('bad_title, error_text', [
    ("", "required"),
    (101 * "a", "must be less than 100 characters")])
def test_proposal_with_invalid_title_is_rejected(context, proposer, bad_title, error_text):
    """
    0028-GOVE-039
    All proposals with a title field that is empty, or not between 1 and 100 characters, will be rejected
    """
    # create and propose a new market
    proposer = proposer
    market = governMod.Market(context, proposer=proposer)
    market.propose(proposer)
    # update market with bad proposal title
    updated_market = UpdateMarket(context, market.id, proposer, proposal_title=bad_title)
    with pytest.raises(AssertionError, match=error_text):
        updated_market.propose(proposer)


@pytest.mark.full
@pytest.mark.proposals
@pytest.mark.parametrize('imutable_field', [
    'market_id',
    'decimalPlaces',
    'positionDecimalPlaces',
    'settlementAsset'
])
@pytest.mark.parametrize('proto_object', [
    gov.UpdateFutureProduct(),
    gov.UpdateMarketConfiguration(),
    gov.UpdateInstrumentConfiguration()
])
def test_market_proposal_rejected_when_updating_imutable_params(context,
                                                                proposer,
                                                                imutable_field,
                                                                proto_object):
    """
    0028-GOVE-058
    Attempts to update immutable market parameter(s) cause the market change proposal to be rejected with an appropriate
    rejection message.
    immutable fields:
    -marketID
    -market decimal places
    -position decimal places
    -settlementAsset
    """
    # make sure none of the proto interfaces contain any of the immutable fields
    with pytest.raises(AttributeError):
        getattr(proto_object, imutable_field)


@pytest.mark.full
@pytest.mark.proposals
@pytest.mark.parametrize('asset_decimals, error_type', [
    (-10, ValueError),
    (2.34, ValueError),
    (-20.134, ValueError),
    ('10', TypeError)
])
def test_reject_asset_proposals_with_negative_or_float_values_for_asset_decimals(context,
                                                                                 proposer,
                                                                                 asset_decimals,
                                                                                 error_type):
    """
    0028-GOVE-059
    An asset proposal with a negative or non-integer value supplied for asset decimal places gets rejected.
    """
    asset = governMod.Asset(context, decimals=asset_decimals)
    with pytest.raises(error_type):
        asset.propose(proposer)


@pytest.mark.full
@pytest.mark.proposals
@pytest.mark.parametrize('market_decimals, position_decimals, error_type', [
    (-1, 5, ValueError),
    (1, '5', TypeError),
    ('1', 5, TypeError),
    (5, -7, AssertionError),
    (5, 7, AssertionError),
    (5, -6.99, TypeError),
    (0.14, 5, TypeError),
    (5, 34.99, TypeError)
])
def test_reject_market_proposals_with_float_values_for_precision_decimals_or_negative_values_outside_interval(context,
                                                                                                              proposer,
                                                                                                              market_decimals,
                                                                                                              position_decimals,
                                                                                                              error_type):
    """
    0028-GOVE-061
    A market proposal with a negative or non-integer value supplied for market decimal places gets rejected.
    0028-GOVE-062
    A market proposal with position decimal places not in `{-6,...,-1,0,1,2,...,6}` gets rejected

    """
    proposer = proposer
    with pytest.raises(error_type):
        market = governMod.Market(context,
                                  proposer=proposer,
                                  dec=market_decimals,
                                  pos_dec=position_decimals)
        market.propose(proposer)


@pytest.mark.full
@pytest.mark.proposals
@pytest.mark.parametrize('lambda_val, tau, mu, r, sigma', [
    pytest.param(1e-8 - 1e-9, 1, 0, 0, 0.1, id='lambda_too_low', ),
    pytest.param(1, 1, 0, 0, 0.1, id='lambda_too_high'),
    pytest.param(0.5, 0, 0, 0, 0.1, id='tau_too_low'),
    pytest.param(0.5, 1.01, 0, 0, 0.1, id='tau_too_high'),
    pytest.param(0.5, 1, -20.01, 0, 0.1, id='mu_too_low'),
    pytest.param(0.5, 1, 20.01, 0, 0.1, id='mu_too_high'),
    pytest.param(0.5, 1, 0, -20.01, 0.1, id='r_too_low'),
    pytest.param(0.5, 1, 0, 20.01, 0.1, id='r_too_high'),
    pytest.param(0.5, 1, 0, 0, 1e-4 - 1e-5, id='sigma_too_low'),
    pytest.param(0.5, 1, 0, 0, 100.01, id='sigma_too_high')
])
def test_reject_market_proposals_with_invalid_risk_param_values(context,
                                                                proposer,
                                                                lambda_val,
                                                                tau,
                                                                mu,
                                                                r,
                                                                sigma
                                                                ):
    """
    0018-RSKM-009
    Lognormal risk model has defined ranges of valid parameters and market proposals and market update proposals are
    checked against these.
    0028-GOVE-040
    Reject any proposal that defines a risk parameter outside it's intended boundaries:
        risk aversion lambda: 1e-8 <= x < 1
        tau: 0<x<=1
        mu: -20<=x<=20
        r: -20<=x<=20
        sigma: 1e-4 <= x <= 100
    """
    proposer = proposer
    with pytest.raises(AssertionError, match="must be between"):
        market = governMod.Market(context,
                                  proposer=proposer,
                                  rmod_ravp=lambda_val,
                                  rmod_tau=tau,
                                  rmodp_mu=mu,
                                  rmodp_r=r,
                                  rmodp_sgm=sigma)
        market.propose(proposer)


import json
import pytest
import requests
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson

from modules.smartContractsMod import contractMod
from modules.walletMod import walletsMod
from modules.govMod import governMod
from modules import *
from settings import *
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from modules.utils import utils
from managers import layer
from decorators import *
from modules.govMod.governMod import Asset, NetworkParam, Genesis

prep_data = layer.Prep_data()
network_params = Genesis()



@timefunc
@pytest.fixture(autouse=True, scope='module')
def proposals_setup(context):
    """
    When calculating the participation rate of an auction,
    the participation rate of the votes takes in to account
    the total supply of the governance asset
    0028-GOVE-018
    """
    # prep_data.traders(context, 3, trader_type='no_tokens')
    vote_token = governMod.token_threshold(type='np')
    stake_holder_profiles = [
        ('threshold_proposer', 4, vote_token),
        ('threshold_voter', 2, vote_token),
        ('less_threshold_voter', 2, vote_token - (1 * (10 ** 18))),
        ('lowGeneralBalance', 1, vote_token, 1)
    ]
    logs = prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context['threshold_proposer_traders'] = [x[0] for x in context['threshold_proposer']]
    context['less_threshold_voter_traders'] = [x[0] for x in context['less_threshold_voter']]
    context['threshold_voter_traders'] = [x[0] for x in context['threshold_voter']]
    context['lowGeneralBalance_traders'] = [x[0] for x in context['lowGeneralBalance']]

    return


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
    min_tokens = network_params.governance_proposal_updateNetParam_minProposerBalance

    proposal = NetworkParam(context, keyChange='governance.proposal.updateNetParam.minEnact',
                            valChange="5s")
    outcome = proposal.propose(proposer)
    assert 'STATE_ENACTED' in outcome[1]
    utils.pause_until_new_epoch()
    assert governMod.CheckNetworkParam('governance.proposal.updateNetParam.minEnact', "5s")

    stake_response = contractMod.set_stake_holder(context, int(min_tokens) - (1 * (10 ** 18)))
    low_proposer = stake_response[0]
    proposal = NetworkParam(context, keyChange='reward.staking.delegation.maxPayoutPerParticipant', valChange='0')
    outcome = proposal.propose(low_proposer, state='Rejected')
    assert 'PROPOSAL_ERROR_INSUFFICIENT_TOKENS' in outcome[1]


@pytest.mark.full
@pytest.mark.proposals
def test_list_open_proposals(context):
    """
    As a user, I can list the open proposals on the network
    0028-GOVE-002
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='reward.staking.delegation.payoutDelay', valChange='0s')
    prop_id, event = proposal.propose(proposer, state='Open')
    req = trd.GetProposalsRequest()
    req.select_in_state.value = 2
    resp = grpc_stub_trd_data().GetProposals(req)
    proposals = MessageToJson(resp, including_default_value_fields=True)
    assert prop_id in proposals


@pytest.mark.full
@pytest.mark.proposals
def test_list_voted_proposals(context):
    """
    As a user, I can get a list of all proposals I voted for
    0028-GOVE-003
    0028-GOVE-004
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='reward.staking.delegation.minimumValidatorStake', valChange='0')
    prop_id, event = proposal.propose(proposer, state='Enacted')
    req = trd.GetProposalsByPartyRequest(party_id=context['pubkeys'][proposer])
    resp = grpc_stub_trd_data().GetProposalsByParty(req)
    proposals = MessageToJson(resp, including_default_value_fields=True)
    assert prop_id in proposals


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
    prop_id, event = proposal.propose(proposer, state='Declined', vote_profile='N')
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Declined'].get("Name")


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
    prop_id, event = proposal.propose(proposer, state='Declined', voter_profile=[proposer, voter],
                                      vote_profile=['Y', 'N'])
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Declined'].get("Name")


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
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes)
    prop_id, event = proposal.propose(proposer, state='Enacted', voter_profile=[proposer, voter, voter2],
                                      vote_profile=['Y', 'Y', 'N'])
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Enacted'].get("Name")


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
    prop_id, event = proposal.propose(proposer, state='Declined', voter_profile=[proposer, voter1],
                                      vote_profile=['Y'])
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Declined'].get("Name")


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
    prop_id, event = proposal.propose(proposer, state='Passed')
    assert not governMod.CheckVoteForProposalId(context, proposer, prop_id, "no")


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
    prop_id, event = proposal.propose(proposer, state='Declined', voter_profile=[proposer, proposer],
                                      vote_profile=['Y', 'N'])
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Declined'].get("Name")

    assert not governMod.CheckVoteForProposalId(context, proposer, prop_id, "yes")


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
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes)
    prop_id, event = proposal.propose(proposer, state='Enacted', voter_profile=[proposer, proposer],
                                      vote_profile=['Y', 'Y'])
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Enacted'].get("Name"), f"Cant find Enacted proposal state on data-node"
    assert (
        governMod.GetVoteCountForProposalId(context, propId=prop_id, partyId=proposer, vote="yes") == 1,
    ), f"Cant find yes vote on data-node for {prop_id}/{proposer}"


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
    wcli = walletsMod.WalletClient(BASE_URL["walletserver"])
    trader = prep_data.traders(context, count=1, deposit=True, new_trader_set=True, trader_type='tainted')[0]
    assert wcli.login(trader, good_pass).status_code == 200
    taint_key = context["pubkeys"][trader]
    wcli.taintkey(taint_key, good_pass)
    logging.info(f"{taint_key} has been tainted")
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange='4')
    prop_id, event = proposal.propose(proposer, voter_profile=[trader], vote_profile=['Y'], state='Declined')
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Declined'].get("Name"), f"Cant find Declined proposal state on data-node"


@pytest.mark.full
@pytest.mark.proposals
def test_proposal_vote_y_taintKey(
        context
):
    """
    Votes Yes on an Open New proposal,
    User  taints the key in the wallet.
    Proposal is Enacted
    0028-GOVE-005
    0028-GOVE-008
    """
    proposer = context['threshold_proposer_traders'][0]
    voter_to_taint = context['threshold_proposer_traders'][3]
    wcli = walletsMod.WalletClient(BASE_URL["walletserver"])
    assert wcli.login(voter_to_taint, good_pass).status_code == 200

    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes)
    prop_id, event = proposal.propose(proposer, state='Open')

    vote_response = proposal.vote(prop_id, vote_profile=['Y'], voter_profile=[voter_to_taint],
                                  vote_closure_time=proposal.closeTimeOffset)
    assert vote_response, f"Vote failed {vote_response}"
    wcli.taintkey(voter_to_taint, good_pass)

    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=prop_id, max_wait=60)


@pytest.mark.full
@pytest.mark.proposals
def test_decline_lack_gen_acc(
        context
):
    """
    proposal
    is Rejected as the proposer does not
    have sufficient balance for the Liq Prov.
    """
    proposer = context['lowGeneralBalance_traders'][0]
    proposal = NetworkParam(context, keyChange='market.auction.minimumDuration', valChange='1s')
    prop_id, event = proposal.propose(proposer, state='Declined')
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Declined'].get("Name")


@pytest.mark.full
@pytest.mark.proposals
def test_get_all_proposals(context):
    """
    Returns all of the Proposals on the Network.
    """
    gpe = Empty()
    resp = grpc_stub_trd_data().GetProposals(gpe)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons["data"]) > 0


@pytest.mark.full
@pytest.mark.proposals
def test_vote_add_stake_before_vote_close(
        context
):
    """
    New proposal has 2 Yes Votes from small VEGA token
    holders. Voter stake balances are are topped up
    before voting closes. proposal should be Enacted.
    0028-GOVE-007
    """
    under_threshold = governMod.token_threshold(type='np') - (1 * (10 ** 18))
    voter_stake_profiles = [
        ('voter_with_less_reqd_participation', 2, under_threshold)]
    prep_data.stakeholders(context, stakeholder_type=voter_stake_profiles)
    context['voter_with_less_reqd_participation_traders'] = [x[0] for x in
                                                             context['voter_with_less_reqd_participation']]

    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['voter_with_less_reqd_participation_traders'][0]
    voter2 = context['voter_with_less_reqd_participation_traders'][1]

    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=30, enactTimeOffset=32)
    prop_id, event = proposal.propose(proposer, state='Open')
    proposal.vote(prop_id, voter_profile=[voter1, voter2], vote_profile=['Y', 'Y'], vote_closure_time=10)

    # we add 1 token to the balance to exceed the required participation across both votes of 9.7 tokens
    stake_holder_profiles = [('voter_with_less_reqd_participation', 2,
                              int(1 * (10 ** 18)))]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles, top_up_stake=True, deposit=False)

    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=prop_id, max_wait=60)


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
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=20, enactTimeOffset=22)
    prop_id, event = proposal.propose(proposer, state='Open')
    proposal.vote(prop_id, voter_profile=[voter1, voter2, voter3],
                  vote_profile=['Y', 'N', 'Y'],
                  vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Declined', propId=prop_id, max_wait=60)


@pytest.mark.npnew
def test_InvalidEnactTime(context):
    """
    Submits New proposal where closingTime is
    greater than enactmentTime.
    Proposal is not created.
    0028-GOVE-009
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=20, enactTimeOffset=19)
    proposal_response = proposal.propose(proposer, state='Declined')
    assert '{"errors":{"proposal_submission.terms.closing_timestamp":["cannot be after enactment time"]' in proposal_response


@pytest.mark.full
@pytest.mark.proposals
def test_InvalidAuctionDuration(context):
    """
    Fails to create a proposal where Auction duration is
    greater than the maximum allowed
    0028-GOVE-010
    """

    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=20, enactTimeOffset=31536001)
    proposal_response = proposal.propose(proposer, state='Rejected')
    assert 'PROPOSAL_ERROR_ENACT_TIME_TOO_LATE' in proposal_response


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
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=20, enactTimeOffset=22)
    prop_id, event = proposal.propose(proposer, state='Open')
    proposal.vote(prop_id, voter_profile=[voter1, voter2],
                  vote_profile=['N', 'Y'],
                  vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Declined', propId=prop_id, max_wait=60)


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

    stake_holder_profiles = [('no_tokens_increasing', 2, 0)]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)

    voter1 = context['no_tokens_increasing'][0][0]
    proposer = context['threshold_proposer_traders'][0]

    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=60, enactTimeOffset=62)
    prop_id, event = proposal.propose(proposer, state='Open')
    proposal.vote(prop_id, voter_profile=[voter1], vote_profile=['N'], vote_closure_time=10)

    stake_holder_profiles = [('no_tokens_increasing', 2, governMod.token_threshold(type='np'))]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles, top_up_stake=True, deposit=False)
    proposal.vote(prop_id, voter_profile=[voter1], vote_profile=['Y'], vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=prop_id, max_wait=60)


@pytest.mark.full
@pytest.mark.proposals
def test_ProposeMarketWithdrawTokens(
        context,
        fix_bridge_instance
):
    """
    Proposer makes a proposal and then withdraws
    full stake tokens balance before closing time ends.
    Proposal is still Enacted with Yes votes.
    """
    voter_stake_profiles = [
        ('threshold_proposer_tb_removed', 2, governMod.token_threshold())]
    prep_data.stakeholders(context, stakeholder_type=voter_stake_profiles)

    proposer_details = context['threshold_proposer_tb_removed'][0]
    proposer = proposer_details[0]
    proposer_pubkey = proposer_details[1]
    proposer_ethkey = proposer_details[2]
    voter1 = context['threshold_voter_traders'][0]

    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=40, enactTimeOffset=42)
    prop_id, event = proposal.propose(proposer, state='Open')

    staked_bal = contractMod.stakingBridgeBalance(fix_bridge_instance, proposer_ethkey, proposer_pubkey)
    logging.info(f"Proposer {proposer_pubkey} stake balance was {staked_bal}")
    assert contractMod.removeStakeFromStakingBridge(fix_bridge_instance, staked_bal, proposer_pubkey, proposer_ethkey)[
               0].status == 1
    new_staked_bal = contractMod.stakingBridgeBalance(fix_bridge_instance, proposer_ethkey, proposer_pubkey)
    logging.info(f"Proposer {proposer_pubkey} stake balance now {new_staked_bal}")
    assert new_staked_bal == 0, f"Staked balance after un-staking is not zero"
    assert contractMod.confirm_stake_balance(proposer_pubkey, exp_bal=new_staked_bal)
    proposal.vote(prop_id, voter_profile=[voter1], vote_profile=['Y'], vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=prop_id, max_wait=60)


@pytest.mark.full
@pytest.mark.proposals
def test_VoteInvalidProposalID(context):
    """
    Vote is submitted on non-existing Proposal Id.
    Exception is thrown by the gRPC.
    """
    voter1 = context['threshold_voter_traders'][0]
    propID = "P9999999999-9999999999"
    voter_response = governMod.SubmitVoteForProposal(context, voter1, propID, vote_profile=None, vote_closure_time=10)
    assert "proposal does not exist" in str(
        utils.scan_events(busEventTypeDict.get("TxErrEvent")["Name"], search_list=[propID],
                          tmout=time.time() + 30)), f"Proposal error not found in TX_ERROR event"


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
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes)
    prop_id, event = proposal.propose(proposer, state='Enacted', voter_profile=[proposer, voter, voter2],
                                      vote_profile=['Y', 'Y', 'N'])
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Enacted'].get("Name")
    proposal.vote(prop_id, voter_profile=[voter], vote_profile=['N'], vote_closure_time=10)
    assert "proposal does not exist" in str(
        utils.scan_events(busEventTypeDict.get("TxErrEvent")["Name"], search_list=[prop_id],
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
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=15, enactTimeOffset=15)
    prop_id, event = proposal.propose(proposer, vote_profile=['N'], voter_profile=[voter], state='Declined')
    proposal.vote(prop_id, voter_profile=[voter], vote_profile=['Y'], vote_closure_time=10)
    assert "proposal does not exist" in str(
        utils.scan_events(busEventTypeDict.get("TxErrEvent")["Name"], search_list=[prop_id],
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
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=10, enactTimeOffset=12)
    prop_id, event = proposal.propose(proposer, state='Open')
    assert governMod.CheckFinalProposalState(context, '', 'Declined', propId=prop_id, max_wait=20)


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
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=1, enactTimeOffset=10)
    rejection_response = proposal.propose(proposer, state='Rejected')
    assert "PROPOSAL_ERROR_CLOSE_TIME_TOO_SOON" in rejection_response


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
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=-10, enactTimeOffset=-10)
    wallet_response = proposal.propose(proposer, state='Open')
    assert "cannot be after or equal to closing time" in str(wallet_response)


@pytest.mark.full
@pytest.mark.proposals
def test_Vote_WithdrawAllDuringVote(
        context,
        fix_bridge_instance
):
    """
    New proposal has 1 Yes Votes from token
    holders. VOTE balance from those holders have gone to 0 during
    before voting closes.
    proposal should be Declined.
    """
    proposer = context['threshold_proposer_traders'][0]
    # Get a new stakeholder, whose tokens we can withdraw
    vote_token = governMod.token_threshold(type='np')
    stake_holder_profiles = [
        ('voter_withdraw_tokens', 1, vote_token),
    ]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)
    voter_details = context['voter_withdraw_tokens'][0]
    voter = voter_details[0]
    voter_pubkey = voter_details[1]
    voter_ethkey = voter_details[2]
    staked_bal = contractMod.stakingBridgeBalance(fix_bridge_instance, voter_ethkey, voter_pubkey)
    # Now we're ready to do the test.
    logging.info(f"Voter {voter_pubkey} stake balance is {staked_bal}")
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=60, enactTimeOffset=62)
    prop_id, event = proposal.propose(proposer, state='Open')
    proposal.vote(prop_id, voter_profile=[voter], vote_profile=['Y'], vote_closure_time=10)

    assert contractMod.removeStakeFromStakingBridge(fix_bridge_instance, staked_bal, voter_pubkey, voter_ethkey)[
               0].status == 1
    new_staked_bal = contractMod.stakingBridgeBalance(fix_bridge_instance, voter_ethkey, voter_pubkey)
    logging.info(f"Bridge contract balance now {new_staked_bal} for pubkey {voter_pubkey}")
    assert new_staked_bal == 0, f"Staked balance after un-staking is not zero"
    assert contractMod.confirm_stake_balance(voter_pubkey, new_staked_bal)
    assert governMod.CheckFinalProposalState(context, '', 'Declined', propId=prop_id, max_wait=60)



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
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=20, enactTimeOffset=25)
    prop_id, event = proposal.propose(proposer, voter_profile=[voter], vote_profile=['Y'], state='Passed', confirm_vote=True)
    proposal.vote(prop_id, voter_profile=[voter], vote_profile=['N'])
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=prop_id, max_wait=10)

@pytest.mark.full
@pytest.mark.proposals
def test_WithdrawYesVoteFundsDuringVote(
        context,
        fix_bridge_instance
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
    stake_holder_profiles = [('threshold_proposer_reducing', 1, governMod.token_threshold(type='np'))]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)
    voter_details = context['threshold_proposer_reducing'][0]
    voter_pubkey = voter_details[1]
    voter_ethkey = voter_details[2]
    voter_3 = voter_details[0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes',
                            valChange=network_params.spam_protection_max_votes, closeTimeOffset=30, enactTimeOffset=32)
    prop_id, event = proposal.propose(proposer, state='Open')
    proposal.vote(prop_id, voter_profile=[voter1, voter_3, voter2],
                  vote_profile=['Y', 'Y', 'N'],
                  vote_closure_time=10)

    staked_bal = contractMod.stakingBridgeBalance(fix_bridge_instance, voter_ethkey, voter_pubkey)
    logging.info(f"Voter {voter_pubkey} stake balance was {staked_bal}")
    assert contractMod.removeStakeFromStakingBridge(fix_bridge_instance, staked_bal, voter_pubkey, voter_ethkey)[
               0].status == 1
    new_staked_bal = contractMod.stakingBridgeBalance(fix_bridge_instance, voter_ethkey, voter_pubkey)
    logging.info(f"Proposer {voter_pubkey} stake balance now {new_staked_bal}")
    assert new_staked_bal == 0, f"Staked balance after un-staking is not zero"
    assert contractMod.confirm_stake_balance(voter_pubkey, exp_bal=new_staked_bal)
    assert governMod.CheckFinalProposalState(context, '', 'Declined', propId=prop_id, max_wait=30)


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
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=network_params.spam_protection_max_votes,
                            closeTimeOffset=15, enactTimeOffset=15)
    prop_id, event = proposal.propose(proposer, state='Open')
    proposal.vote(prop_id, voter_profile=[voter1, voter2, voter2],
                  vote_profile=['Y', 'N', 'Y'],
                  vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=prop_id, max_wait=25)


@pytest.mark.full
@pytest.mark.proposals
def test_graphQl_CheckMetaData():
    """
    Checks that metadata values are in New proposals.
    """
    logging.info(f"Validating graphql full proposal query....")
    query = """
    {
  proposals {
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
    """
    r = requests.post(BASE_URL["data_gql_node"], json={"query": query})
    json_data = json.loads(r.text)
    keyfields = ['id', 'reference', 'state', 'party', 'datetime', 'terms', 'votes', 'rejectionReason', 'errorDetails']
    terms_fields = ['change', 'closingDatetime', 'enactmentDatetime']
    votes_fields = ['totalNumber', 'totalWeight', 'totalTokens']
    for prop in json_data["data"].get("proposals"):
        if prop:
            assert all([prop.get(field, 'missing') != 'missing' for field in keyfields])
            assert all([prop['terms'].get(field, 'missing') != 'missing' for field in terms_fields])
            assert all([prop['votes']['no'].get(field, 'missing') != 'missing' for field in votes_fields])
            assert all([prop['votes']['yes'].get(field, 'missing') != 'missing' for field in votes_fields])
    logging.info(f"graphql query {query} validated")



import calendar
import json
from decimal import Decimal

import pytest
import requests
import pytz
import datetime
import logging
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson

from modules.smartContractsMod import stakingMod
from modules.walletMod import walletsMod
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules import *
from tests import conftest
from settings import *
from modules import exceptionHandler
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from modules.utils import utils
from managers import layer
from decorators import *
from modules.govMod.governMod import Market, NetworkParam, Genesis

prep_data = layer.Prep_data()
np = Genesis()


@timefunc
@pytest.fixture(autouse=True, scope='module')
def np_proposals_setup(context):


    vote_token = governMod.token_threshold(type='np')
    # prop_token = np.governance_proposal_updateNetParam_threshold_proposer
    stake_holder_profiles = [
        ('threshold_proposer', 4, vote_token),
        ('threshold_voter', 3, vote_token),
        ('less_threshold_voter', 2, vote_token - (1 * (10 ** 18))),
        ('lowGeneralBalance', 1, vote_token, 1)
        ]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context['threshold_proposer_traders'] = [x[0] for x in context['threshold_proposer']]
    context['less_threshold_voter_traders'] = [x[0] for x in context['less_threshold_voter']]
    context['threshold_voter_traders'] = [x[0] for x in context['threshold_voter']]
    context['lowGeneralBalance_traders'] = [x[0] for x in context['lowGeneralBalance']]

    return


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.np_proposals
def test_np_reached_threshold_proposer(context):
    """
    As a user, I can create a new proposal,
    assuming my staking balance matches or exceeds
    minProposerBalance network param for my proposal type
    0028-GOVE-001
    """
    proposer = context['threshold_proposer_traders'][0]
    min_tokens = np.governance_proposal_updateNetParam_minProposerBalance

    proposal = NetworkParam(context, keyChange='governance.proposal.updateNetParam.minEnact',
                            valChange="5s")
    outcome = proposal.propose(proposer)
    assert 'STATE_ENACTED' in outcome[1]
    utils.pause_until_new_epoch()
    assert governMod.CheckNetworkParam('governance.proposal.updateNetParam.minEnact', "5s")

    stake_response = stakingMod.set_stake_holder(context, int(min_tokens) - (1 * (10**18)))
    low_proposer = stake_response[0]
    proposal = NetworkParam(context, keyChange='reward.staking.delegation.maxPayoutPerParticipant', valChange='0')
    outcome = proposal.propose(low_proposer)
    assert 'PROPOSAL_ERROR_INSUFFICIENT_TOKENS' in outcome[2].get('proposal', {}).get('reason', {})



@pytest.mark.full
@pytest.mark.np_proposals
def test_np_list_open_proposals(context):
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
@pytest.mark.np_proposals
def test_np_list_voted_proposals(context):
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
@pytest.mark.np_proposals
def test_np_vote_n_decline(
        context
):
    """
    New NP is proposed - Single No Vote
    sets the state to Declined
    0028-GOVE-005
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange='4')
    prop_id, event = proposal.propose(proposer, state='Declined', vote_profile='N')
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Declined'].get("Name")


@pytest.mark.full
@pytest.mark.np_proposals
def test_np_vote_yn_proposal_declined(
        context
):
    """
    New NP Proposal has 1 Yes Vote and 1 No Vote.
    NP should be in state Declined, on Enactment.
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
@pytest.mark.np_proposals
def test_np_vote_yyn_proposal_pass(
        context
):
    """
    New NP Proposal nas 2 Yes Votes and 1 No vote.
    Proposal should be Enacted by the network.
    0028-GOVE-005
    """
    proposer = context['threshold_proposer_traders'][0]
    voter = context['threshold_proposer_traders'][1]
    voter2 = context['threshold_proposer_traders'][2]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=np.spam_protection_max_votes)
    prop_id, event = proposal.propose(proposer, state='Enacted', voter_profile=[proposer, voter, voter2],
                                      vote_profile=['Y', 'Y', 'N'])
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Enacted'].get("Name")


@pytest.mark.full
@pytest.mark.np_proposals
def test_np_vote_y_under_min_tokens(
        context
):
    """
    New NP Proposal has Yes vote from party with not enough tokens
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
@pytest.mark.np_proposals
def test_np_votePassed(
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
@pytest.mark.np_proposals
def test_np_multi_vote_yn_open(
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
@pytest.mark.np_proposals
def test_vote_twice_y_same_user(
        context
):
    """
    Same partyId votes Y twice on the same Proposal.
    Single vote is only recorded.
    0028-GOVE-005
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=np.spam_protection_max_votes)
    prop_id, event = proposal.propose(proposer, state='Enacted', voter_profile=[proposer, proposer],
                                      vote_profile=['Y', 'Y'])
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Enacted'].get("Name"), f"Cant find Enacted proposal state on data-node"
    assert (
        governMod.GetVoteCountForProposalId(context, propId=prop_id, partyId=proposer, vote="yes") == 1,
    ), f"Cant find yes vote on data-node for {prop_id}/{proposer}"


@pytest.mark.full
@pytest.mark.np_proposals
def test_np_vote_y_tainted_key(
        context
):
    """
    Votes Yes on an Open New NP Proposal,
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
@pytest.mark.np_proposals
def test_np_proposal_vote_y_taintKey(
        context
):
    """
    Votes Yes on an Open New NP Proposal,
    User  taints the key in the wallet.
    Proposal is Enacted
    0028-GOVE-005
    """
    proposer = context['threshold_proposer_traders'][0]
    voter_to_taint = context['threshold_proposer_traders'][3]
    wcli = walletsMod.WalletClient(BASE_URL["walletserver"])
    assert wcli.login(voter_to_taint, good_pass).status_code == 200

    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=np.spam_protection_max_votes)
    prop_id, event = proposal.propose(proposer, state='Open')

    vote_response =  proposal.vote(prop_id, vote_profile=['Y'], voter_profile=[voter_to_taint], vote_closure_time=proposal.closeTimeOffset)
    assert vote_response, f"Vote failed {vote_response}"
    wcli.taintkey(voter_to_taint, good_pass)

    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=prop_id, max_wait=60)



@pytest.mark.full
@pytest.mark.np_proposals
def test_np_decline_lack_gen_acc(
        context
):
    """
    NP Proposal
    is Rejected as the proposer does not
    have sufficient balance for the Liq Prov.
    """
    proposer = context['lowGeneralBalance_traders'][0]
    proposal = NetworkParam(context, keyChange='market.auction.minimumDuration', valChange='1s')
    prop_id, event = proposal.propose(proposer, state='Declined')
    assert governMod.GetProposalByID(prop_id)['data']['proposal']['state'] \
           == utils.proposalStateDict['Declined'].get("Name")


@pytest.mark.full
@pytest.mark.np_proposals
def test_np_get_all_proposals(context):
    """
    Returns all of the Proposals on the Network.
    """
    gpe = Empty()
    resp = grpc_stub_trd_data().GetProposals(gpe)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons["data"]) > 0


@pytest.mark.full
@pytest.mark.np_proposals
def test_np_vote_add_stake_before_vote_close(
        context
):
    """
    New NP Proposal has 2 Yes Votes from small VEGA token
    holders. Voter stake balances are are topped up
    before voting closes. NP should be Enacted.
    """
    under_threshold = governMod.token_threshold(type='np') - (1 * (10 ** 18))
    voter_stake_profiles = [
        ('voter_with_less_reqd_participation', 2, under_threshold)]
    prep_data.stakeholders(context, stakeholder_type=voter_stake_profiles)
    context['voter_with_less_reqd_participation_traders'] = [x[0] for x in context['voter_with_less_reqd_participation']]

    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['voter_with_less_reqd_participation_traders'][0]
    voter2 = context['voter_with_less_reqd_participation_traders'][1]

    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=np.spam_protection_max_votes,
                            closeTimeOffset=30, enactTimeOffset=32)
    prop_id, event = proposal.propose(proposer, state='Open')
    proposal.vote(prop_id, voter_profile=[voter1, voter2], vote_profile=['Y', 'Y'], vote_closure_time=10)

    # we add 8 token to the balance to exceed the required participation across both votes of 9.7 tokens
    stake_holder_profiles = [('voter_with_less_reqd_participation', 2,
                              int(1 * (10 ** 18)))]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles, top_up_stake=True, deposit=False)

    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=prop_id, max_wait=60)


@pytest.mark.npnew
def test_np_vote_yn_No_funds_proposal(
        context
):
    """
    New NP Proposal has 1 Yes Vote and 1 No Vote.
    It also has a 1 Yes Vote of the trader with no VEGA funds.
    NP should be in state Declined, on Enactment.
    """
    stake_holder_profiles = [
        ('no_tokens', 1, 0)]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)

    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['threshold_voter_traders'][0]
    voter2 = context['threshold_voter_traders'][1]
    voter3 = context['no_tokens'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=np.spam_protection_max_votes, closeTimeOffset=20, enactTimeOffset=22)
    prop_id, event = proposal.propose(proposer, state='Open')
    proposal.vote(prop_id, voter_profile=[voter1, voter2, voter3],
                  vote_profile=['Y', 'N', 'Y'],
                  vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Declined', propId=prop_id, max_wait=60)


@pytest.mark.npnew
def test_InvalidEnactTime(context):
    """
    Submits New NP Proposal where closingTime is
    greater than enactmentTime.
    Proposal is not created.
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=np.spam_protection_max_votes,
                            closeTimeOffset=20, enactTimeOffset=19)
    prop_id, event = proposal.propose(proposer, state='Declined')



@pytest.mark.npnew
def test_IdenticalTimestamps_Reject(context):
    """
    Submits New NP Proposal Closing and Enactment
    timestamps are valid, but all the same.
    Proposal is Rejected.
    """
    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=np.spam_protection_max_votes,
                            closeTimeOffset=20, enactTimeOffset=20)
    prop_id, event = proposal.propose(proposer, state='Declined')


@pytest.mark.npnew
def test_InvalidAuctionDuration(context):
    """
    Fails to create a NP where Auction duration is
    greater than the maximum allowed
    """

    proposer = context['threshold_proposer_traders'][0]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=np.spam_protection_max_votes,
                            closeTimeOffset=500000, enactTimeOffset=14515201)
    prop_id, event = proposal.propose(proposer, state='Declined')


@pytest.mark.npnew
def test_Vote_No_Stake_OpenProposal(
        context
):
    """
    PartyId with no stake votes No and Yes on an Open New NP Proposal.
    Vote is rejected.
    """
    stake_holder_profiles = [('no_tokens', 2, 0)]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)

    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['no_tokens'][0]
    voter2 = context['no_tokens'][1]
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=np.spam_protection_max_votes,
                            closeTimeOffset=20, enactTimeOffset=22)
    prop_id, event = proposal.propose(proposer, state='Open')
    proposal.vote(prop_id, voter_profile=[voter1, voter2],
                  vote_profile=['N', 'Y'],
                  vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Rejected', propId=prop_id, max_wait=60)


@pytest.mark.npnew
def test_Vote_No_Stake_AddFunds(
        context
):
    """
    PartyId with no stake votes No on an Open New NP Proposal.
    Vote is rejected. partyId adds tokens and Votes Y.
    Vote is accepted.
    """
    stake_holder_profiles = [('no_tokens', 2, 0)]
    proposer = context['threshold_proposer_traders'][0]
    voter1 = context['no_tokens'][0]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)
    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=np.spam_protection_max_votes,
                            closeTimeOffset=30, enactTimeOffset=32)
    prop_id, event = proposal.propose(proposer, state='Open')
    proposal.vote(prop_id, voter_profile=[voter1], vote_profile=['N'], vote_closure_time=10)

    stake_holder_profiles = [('no_tokens', 2, governMod.token_threshold(type='np'))]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles, top_up_stake=True, deposit=False)
    proposal.vote(prop_id, voter_profile=[voter1], vote_profile=['Y'], vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=prop_id, max_wait=60)


@pytest.mark.npnew
def test_np_ProposeMarketWithdrawTokens(
        context,
        fix_bridge_instance
):
    """
    Proposer makes a proposal and then withdraws
    full stake tokens balance before closing time ends.
    Proposal is still Enacted with Yes votes.
    """

    proposer_details = context['threshold_proposer'][0]
    proposer = proposer_details[0]
    proposer_pubkey = proposer_details[1]
    proposer_ethkey = proposer_details[2]
    voter1 = context['threshold_voter_traders'][0]

    proposal = NetworkParam(context, keyChange='spam.protection.max.votes', valChange=np.spam_protection_max_votes,
                            closeTimeOffset=40, enactTimeOffset=42)
    prop_id, event = proposal.propose(proposer, state='Open')


    staked_bal = stakingMod.stakingBridgeBalance(fix_bridge_instance, proposer_ethkey, proposer_pubkey)
    assert stakingMod.removeStakeFromStakingBridge(fix_bridge_instance, staked_bal, proposer_pubkey, proposer_ethkey)[0].status == 1
    new_staked_bal = stakingMod.stakingBridgeBalance(fix_bridge_instance, proposer_ethkey, proposer_pubkey)
    assert stakingMod.confirm_datanode_stake_balance(proposer_pubkey, exp_bal=new_staked_bal)
    proposal.vote(prop_id, voter_profile=[voter1], vote_profile=['Y'], vote_closure_time=10)
    assert governMod.CheckFinalProposalState(context, '', 'Enacted', propId=prop_id, max_wait=60)


def test_VoteInvalidProposalID(
        context
):
    """
    Vote is submitted on non-existing Proposal Id.
    Exception is thrown by the gRPC.
    """
    invPropId = "P9999999999-9999999999"
    assert (
            governMod.SubmitVoteForProposal(context,
                                            trader=context["valid_proposer_voter"][0], propID=invPropId, voteYN="Y"
                                            )
            is True
    )
    time.sleep(2)
    req = trd.GetProposalByIDRequest(proposal_id=invPropId)
    with pytest.raises(ValueError) as e_info:
        try:
            grpc_stub_trd_data().GetProposalByID(req)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
    assert "missing proposal id" in str(e_info.value)


def test_VoteEnactedMarket(
        context
):
    """
    Vote has been cast on the Proposal that has already been
    Enacted. Vote is disregarded.
    """
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer_voter"][0], propID=context["ProposalID_Enacted"],
                                           voteYN="Y"
                                           )
    assert not governMod.CheckVoteForProposalId(context, context["valid_proposer_voter"][0], context["ProposalID_Enacted"],
                                                "yes")


def test_VoteDeclinedMarket(
        context
):
    """
    Vote has been cast on the Proposal that has already been
    Declined. Vote is disregarded.
    """

    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer_voter"][0], propID=context["ProposalID_Declined"],
                                           voteYN="Y"
                                           )
    assert not governMod.CheckVoteForProposalId(context, context["valid_proposer_voter"][0], context["ProposalID_Declined"],
                                                "yes")


def test_NewMarketClosedProposal(
        context
):
    """
    New NP Proposal has Closed without any Votes.
    The Proposal is Declined.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.new_market_submission(context,
                                    trader=context["valid_proposer_voter"][0],
                                    ref=ref,
                                    tickSize=1,
                                    closeTimeOffSec=7,
                                    enactTimeOffSec=86400,
                                    validTimeOffSec=1,
                                    ins_code="CRYPTO:GBPUSD/NOV20",
                                    ins_name="NOV 2020 GBP vs USD future",
                                    ins_base="GBP",
                                    ins_quote="USD",
                                    f_maturity="2022-12-30T22:59:59Z",
                                    f_asset=context["AssetID_Enacted"],
                                    rmod_ravp=0.01,
                                    rmod_tau=0.00011407711613050422,
                                    rmodp_r=0.016,
                                    rmodp_sgm=0.09,
                                    rmodp_mu=0.1,
                                    dec=5,
                                    cmt_amnt=liqProvDict.get("commitment"),
                                    lpfee=liqProvDict.get("fee"),
                                    lp_sells=liqProvDict.get("shape"),
                                    lp_buys=liqProvDict.get("bshape"),
                                    )
    assert (
            governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Declined", tmout=tm + 7) is not None
    )


def test_RejectProposalMarketExpired(
        context
):
    """
    New NP Proposal is Rejected as
    the NP Expiry date is in the past.
    """
    global liqProvDict
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.new_market_submission(context,
                                    trader=context["valid_proposer_voter"][0],
                                    ref=ref,
                                    tickSize=1,
                                    closeTimeOffSec=7,
                                    enactTimeOffSec=86400,
                                    validTimeOffSec=1,
                                    ins_code="CRYPTO:GBPUSD/NOV20",
                                    ins_name="NOV 2020 GBP vs USD future",
                                    ins_base="GBP",
                                    ins_quote="USD",
                                    f_maturity="2019-12-30T22:59:59Z",
                                    f_asset=context["AssetID_Enacted"],
                                    rmod_ravp=0.01,
                                    rmod_tau=0.00011407711613050422,
                                    rmodp_r=0.016,
                                    rmodp_sgm=0.09,
                                    rmodp_mu=0.1,
                                    dec=5,
                                    cmt_amnt=liqProvDict.get("commitment"),
                                    lpfee=liqProvDict.get("fee"),
                                    lp_sells=liqProvDict.get("shape"),
                                    lp_buys=liqProvDict.get("bshape"),
                                    )
    assert (
            governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Rejected", tmout=tm + 7) is not None
    )


def test_SubmitEnactedGTCOrder(context):
    """
    A Limit order has been submitted on a newly Enacted market.
    """
    astsMod.DepositAsset(context,
                         partyId=context["valid_proposer_voter"][0],
                         pubKey=context["pubkeys"][context["valid_proposer_voter"][0]],
                         assetId=context["AssetID_Enacted"],
                         amount=1000,
                         )
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=21,
                                             price=22,
                                             side="Buy",
                                             trader=context["valid_proposer_voter"][0],
                                             tforce="GTC",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["valid_proposer_voter"][0],
                                         size=21,
                                         price=22,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )


def test_HundredYesVoteProposal(
        context
):
    """
    New NP Proposal has been submitted and
    Proposal is in state Open. 50 of
    Yes Votes have been casted.
    """
    global liqProvDict
    for i in range(100):
        voters.add(utils.stringRand(10))
    tradersDict = {}
    for voter in voters:
        pubKey = walletsMod.wallet_create_auth(voter, good_pass)
        tradersDict[voter] = pubKey
    astsMod.DepositAsset(context, tDict=tradersDict, assetId="VOTE", amount=1000)
    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.new_market_submission(context,
                                    trader=context["valid_proposer_voter"][0],
                                    ref=ref,
                                    tickSize=1,
                                    closeTimeOffSec=180,
                                    enactTimeOffSec=86000,
                                    validTimeOffSec=1,
                                    ins_code="CRYPTO:GBPUSD/AUG20",
                                    ins_name="Aug 2020 GBP vs USD future",
                                    ins_base="GBP",
                                    ins_quote="USD",
                                    f_maturity="2021-12-30T22:59:59Z",
                                    f_asset=context["AssetID_Enacted"],
                                    rmod_ravp=0.01,
                                    rmod_tau=0.00011407711613050422,
                                    rmodp_r=0.016,
                                    rmodp_sgm=0.09,
                                    rmodp_mu=0.1,
                                    dec=5,
                                    cmt_amnt=liqProvDict.get("commitment"),
                                    lpfee=liqProvDict.get("fee"),
                                    lp_sells=liqProvDict.get("shape"),
                                    lp_buys=liqProvDict.get("bshape"),
                                    )
    propId = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 180)
    for voter in voters:
        assert governMod.SubmitVoteForProposal(
            context,
            trader=voter,
            propID=propId,
            voteYN="Y",
            locate=False
        )
    assert governMod.GetVoteCountForProposalId(context, propId=propId, vote="yes") == 100
    assert governMod.GetVoteCountForProposalId(context, propId=propId, vote="no") == 0


def test_Vote_WithdrawAllDuringVote(
        context
):
    """
    New NP Proposal has 3 Yes Votes from token
    holders. VOTE balance from those holders have gone to 0 during
    before voting closes.
    NP should be Declined.
    """
    global liqProvDict

    # need 3 erc20 deposits
    # will need to withdraw erc20 also

    holders = []

    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.new_market_submission(context,
                                    trader=holders[0],
                                    ref=ref,
                                    tickSize=1,
                                    closeTimeOffSec=40,
                                    enactTimeOffSec=40,
                                    validTimeOffSec=1,
                                    ins_code="CRYPTO:GBPUSD/AUG20",
                                    ins_name="Aug 2020 GBP vs USD future",
                                    ins_base="GBP",
                                    ins_quote="USD",
                                    f_maturity="2021-12-30T22:59:59Z",
                                    f_asset=context["AssetID_Enacted"],
                                    rmod_ravp=0.01,
                                    rmod_tau=0.00011407711613050422,
                                    rmodp_r=0.016,
                                    rmodp_sgm=0.09,
                                    rmodp_mu=0.1,
                                    dec=5,
                                    cmt_amnt=liqProvDict.get("commitment"),
                                    lpfee=liqProvDict.get("fee"),
                                    lp_sells=liqProvDict.get("shape"),
                                    lp_buys=liqProvDict.get("bshape"),
                                    )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 40)
    votersList = [
        (holders[1], "Y"),
        (holders[2], "Y"),
        (holders[3], "Y"),
    ]
    for vote in votersList:
        assert governMod.SubmitVoteForProposal(context,
                                               trader=vote[0], propID=prop_id, voteYN=vote[1]
                                               )
    for trader in l_traders:
        astsMod.WithdrawAsset(context, trader=trader, assetId="VOTE", amount=100)
    assert (
            governMod.CheckFinalProposalState(context, ref=ref, state="Declined", partyId="pt_16") is not None
    )


def test_DeclineNoMajorityStake(
        context
):
    """
    New NP Proposal has Y Votes from single Token holders.
    This does not meet the criteria for the Majority Participation
    requirement from the total Token issuance.
    NP should be Declined.
    """
    global liqProvDict
    token_holder = utils.stringRand(15)
    pubKey = walletsMod.wallet_create_auth(token_holder, good_pass)
    context["pubkeys"][token_holder] = pubKey

    deposit_logs = stakingMod.ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=pubKey,
        test_eth_account=stakingMod.w3.eth.get_accounts()[1],
        main_eth_account=stakingMod.w3.eth.get_accounts()[0]
    )

    now = time.time()
    ebus_evnts = utils.scan_events(
        busEventTypeDict.get("Deposit")["Name"], tmout=now + 10, pubkey=pubKey
    )

    values = {
        'status': 'STATUS_FINALIZED',
        'partyId': bytearray(deposit_logs['vega_public_key']).hex(),
        'asset': bytearray(deposit_logs['asset_id']).hex(),
        'amount': str(deposit_logs['amount']),
        'txHash': '0x' + deposit_logs['txn_hash'],
    }
    logging.info("Searching for deposit event matching %s" % values)
    Evts = marketsTrading.EBusGetMatchingEvents(ebus_evnts,
                                                object='deposit',
                                                values=values)
    assert Evts is not [], 'No deposit STATUS_FINALIZED events found in vegatools stream'
    ref = utils.stringRand(15)
    astsMod.DepositAsset(context, partyId=ref, pubKey=pubKey, assetId="VOTE", amount=1)
    governMod.new_market_submission(context,
                                    trader=context["valid_proposer_voter"][0],
                                    ref=ref,
                                    tickSize=1,
                                    closeTimeOffSec=10,
                                    enactTimeOffSec=10,
                                    validTimeOffSec=1,
                                    ins_code="CRYPTO:GBPUSD/AUG20",
                                    ins_name="Aug 2020 GBP vs USD future",
                                    ins_base="GBP",
                                    ins_quote="USD",
                                    f_maturity="2021-12-30T22:59:59Z",
                                    f_asset=context["AssetID_Enacted"],
                                    rmod_ravp=0.01,
                                    rmod_tau=0.00011407711613050422,
                                    rmodp_r=0.016,
                                    rmodp_sgm=0.09,
                                    rmodp_mu=0.1,
                                    dec=5,
                                    cmt_amnt=liqProvDict.get("commitment"),
                                    lpfee=liqProvDict.get("fee"),
                                    lp_sells=liqProvDict.get("shape"),
                                    lp_buys=liqProvDict.get("bshape"),
                                    )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm + 10)
    votersList = [(token_holder, "Y")]
    for vote in votersList:
        assert governMod.SubmitVoteForProposal(context,
                                               trader=vote[0], propID=prop_id, voteYN=vote[1]
                                               )
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Declined") is not None


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3829")
def test_WithdrawYesVoteFundsDuringVote(
        context
):
    """
    New NP Proposal has 7 Yes Votes from 100 VOTE token
    holders. It has also 3 No Votes from 100 token holders.
    VOTE balance from 1 Yes vote holder
    have gone to 0 before voting closes.
    NP should be Enacted.
    """
    global liqProvDict
    token_holders = []
    tokens = 100
    for token_holder in range(9):
        token_holder = utils.stringRand(15)
        pubKey = walletsMod.wallet_create_auth(token_holder, good_pass)
        context["pubkeys"][token_holder] = pubKey
        deposit_logs = stakingMod.ERC20Deposit(
            bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
            token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
            wallet_public_key=pubKey,
            test_eth_account=stakingMod.w3.eth.get_accounts()[1],
            main_eth_account=stakingMod.w3.eth.get_accounts()[0],
            no_of_tokens_to_mint_override=tokens
        )
        now = time.time()
        ebus_evnts = utils.scan_events(
            busEventTypeDict.get("Deposit")["Name"], tmout=now + 10, pubkey=pubKey
        )
        values = {
            'status': 'STATUS_FINALIZED',
            'partyId': bytearray(deposit_logs['vega_public_key']).hex(),
            'asset': bytearray(deposit_logs['asset_id']).hex(),
            'amount': str(deposit_logs['amount']),
            'txHash': '0x' + deposit_logs['txn_hash'],
        }
        logging.info("Searching for deposit event matching %s" % values)
        Evts = marketsTrading.EBusGetMatchingEvents(ebus_evnts,
                                                    object='deposit',
                                                    values=values)
        assert Evts is not [], 'No deposit STATUS_FINALIZED events found in vegatools stream'
        token_holders.append(token_holder)

    ref = utils.stringRand(15)
    tm = calendar.timegm(time.gmtime())
    governMod.new_market_submission(context,
                                    trader=context["stake_holder"][0],
                                    ref=ref,
                                    tickSize=1,
                                    closeTimeOffSec=60,
                                    enactTimeOffSec=60,
                                    validTimeOffSec=1,
                                    ins_code="CRYPTO:GBPUSD/AUG20",
                                    ins_name="Aug 2020 GBP vs USD future",
                                    ins_base="GBP",
                                    ins_quote="USD",
                                    f_maturity="2021-12-30T22:59:59Z",
                                    f_asset=context["AssetID_Enacted"],
                                    rmod_ravp=0.01,
                                    rmod_tau=0.00011407711613050422,
                                    rmodp_r=0.016,
                                    rmodp_sgm=0.09,
                                    rmodp_mu=0.1,
                                    dec=5,
                                    cmt_amnt=liqProvDict.get("commitment"),
                                    lpfee=liqProvDict.get("fee"),
                                    lp_sells=liqProvDict.get("shape"),
                                    lp_buys=liqProvDict.get("bshape"),
                                    )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open")
    votersList = ['Y', 'Y', 'Y', 'Y', 'Y', 'Y', 'Y', 'N', 'N', 'N']

    for idx, vote in enumerate(votersList):
        assert governMod.SubmitVoteForProposal(context, trader=token_holders[idx], propID=prop_id, voteYN=vote[1])

    stakingMod.withdrawERC20tokens(context, tokens, token_holders[7], 7)
    assert governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Enacted", tmout=tm + 60)


# Skip because we no longer return an order event when order submission fails
@pytest.mark.skip
@pytest.mark.parametrize(
    "order_param",
    ([20, "Sell", 0, "GTC", "bestOfferPrice", 3000, "bestStaticOfferPrice"],),
    indirect=True,
)
def test_ExpiredMarketSubmitOrders(
        context, order_param
):
    """
    New NP is proposed and Enacted.
    NP expires in 60 secs after which trader
    - submits both Limit and Pegged order which
    are Rejected.
    - votes Y for the expired market.
    - cancels Rejected Pegged order
    """
    global liqProvDict
    astsMod.DepositAsset(context,
                         partyId=context["valid_proposer_voter"][0],
                         pubKey=context["pubkeys"][context["valid_proposer_voter"][0]],
                         assetId=context["AssetID_Enacted"],
                         amount=1000000,
                         )
    ref = utils.stringRand(15)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Proposal")["Val"],
        conftest.busEventTypeDict.get("Vote")["Val"],
    ]
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = pytz.utc.localize(datetime.datetime.utcnow())
    t = now + datetime.timedelta(seconds=60)
    maturity = datetime.datetime.strftime(t, fmt)
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList)
    logging.info("Step1. Submit new NP Proposal")
    governMod.new_market_submission(context,
                                    trader=context["valid_proposer_voter"][0],
                                    ref=ref,
                                    tickSize=1,
                                    closeTimeOffSec=10,
                                    enactTimeOffSec=12,
                                    validTimeOffSec=1,
                                    ins_code="CRYPTO:GBPUSD/AUG20",
                                    ins_name="Aug 2020 GBP vs USD future",
                                    ins_base="GBP",
                                    ins_quote="USD",
                                    f_maturity=maturity,
                                    f_asset=context["AssetID_Enacted"],
                                    rmod_ravp=0.01,
                                    rmod_tau=0.00011407711613050422,
                                    rmodp_r=0.016,
                                    rmodp_sgm=0.09,
                                    rmodp_mu=0.1,
                                    dec=5,
                                    cmt_amnt=liqProvDict.get("commitment"),
                                    lpfee=liqProvDict.get("fee"),
                                    lp_sells=liqProvDict.get("shape"),
                                    lp_buys=liqProvDict.get("bshape"),
                                    )
    # time.sleep(3)
    logging.info("Step2. Check proposal state changed" "to Open")
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open")
    logging.info("Step3. Succesfully Vote Y for the" "proposal")
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer_voter"][0], propID=prop_id, voteYN="Y"
                                           )
    assert governMod.FindProposalVoteOnStream(context, ebus, trader=context["valid_proposer_voter"][0], propID=prop_id,
                                              voteYN="Y")
    logging.info("Step3. Check that proposal is" " in state Enacted")
    assert (
            governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Enacted") is not None
    )
    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=prop_id,
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=context["valid_proposer_voter"][2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         )
    opeg = ordersMod.CheckOrderOnStream(context,
                                        market=prop_id,
                                        trader=order_param[2],
                                        size=order_param[0],
                                        side=order_param[1],
                                        status="Parked",
                                        ordRef=oref,
                                        tforce=order_param[3],
                                        ordtype="Limit",
                                        )
    ordref = ordersMod.Limit_Order_Submit(context,
                                          market=prop_id, size=10, price=9000, side="Sell",
                                          trader=context["valid_proposer_voter"][0], tforce="GTC"
                                          )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=prop_id,
                                         trader=context["valid_proposer_voter"][0],
                                         size=10,
                                         price=9000,
                                         status="Active",
                                         ordRef=ordref,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    time.sleep(50)
    ord_ref_1 = ordersMod.Limit_Order_Submit(context,
                                             market=prop_id, size=10, price=9000, side="Buy",
                                             trader=context["valid_proposer_voter"][0], tforce="GTC"
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=prop_id,
                                         trader=context["valid_proposer_voter"][0],
                                         size=10,
                                         price=9000,
                                         status="Rejected",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         reason="InvalidMarketId",
                                         ordtype="Limit",
                                         )
            is not None
    )
    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=prop_id,
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=context["valid_proposer_voter"][2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         )
    ordId = ordersMod.CheckOrderOnStream(context,
                                         market=prop_id,
                                         trader=context["valid_proposer_voter"][2],
                                         size=order_param[0],
                                         side=order_param[1],
                                         status="Rejected",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         reason="InvalidMarketId",
                                         )
    ordersMod.Cancel_Order(context, market=prop_id, trader=context["valid_proposer_voter"][2], orderId=opeg)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(opeg)
    assert response.get("status") == conftest.statusDict["Parked"]["Name"]
    ordersMod.Cancel_Order(context, market=prop_id, trader=context["valid_proposer_voter"][2], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Rejected"]["Name"]
    assert governMod.SubmitVoteForProposal(context,
                                           trader=context["valid_proposer_voter"][0], propID=prop_id, voteYN="Y"
                                           )


@pytest.mark.skip(reason="waiting for the implementation in Core")
def test_CloseOutMarketExpire(
        context
):
    """
    Trader has been closed out and shortly after
    the NP expires.
    There are funds in the Insurance pool account.
    """
    global liqProvDict
    ruser_4 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_4, good_pass)
    context["pubkeys"][ruser_4] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_4, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=500000
                         )
    ruser_5 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_5, good_pass)
    context["pubkeys"][ruser_5] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_5, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100
                         )
    ruser_6 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_6, good_pass)
    context["pubkeys"][ruser_6] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_6, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
                         )
    ruser_10 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_10, good_pass)
    context["pubkeys"][ruser_10] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_10, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )
    ruser_11 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_11, good_pass)
    context["pubkeys"][ruser_11] = pubKey
    astsMod.DepositAsset(context,
                         partyId=ruser_11, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
                         )
    evtBusTypeList = [
        eBusEventType.BUS_EVENT_TYPE_TRANSFER_RESPONSES,
        eBusEventType.BUS_EVENT_TYPE_SETTLE_POSITION,
        ebusEventTypeDict.get("Trade")["Val"],
        eBusEventType.BUS_EVENT_TYPE_SETTLE_DISTRESSED,
    ]
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    now = datetime.datetime.now()
    t = now + datetime.timedelta(seconds=60)
    fmaturity = datetime.datetime.strftime(t, fmt)
    marketId = governMod.propose_new_market(context,
                                            proposer=traders[1],
                                            voter=traders[2],
                                            assetId=context["AssetID_Enacted"],
                                            maturity=fmaturity,
                                            liqProv=liqProvDict,
                                            )

    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList)
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=5,
                                 price=20,
                                 side="Buy",
                                 trader=ruser_10,
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=marketId,
                                 size=5,
                                 price=20,
                                 side="Sell",
                                 trader=ruser_11,
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    for i in range(0, 2):
        ordersMod.Limit_Order_Submit(context,
                                     market=marketId,
                                     size=2,
                                     price=50,
                                     side="Sell",
                                     trader=ruser_10,
                                     tforce="GTC",
                                     )
    for i in range(0, 2):
        ordersMod.Limit_Order_Submit(context,
                                     market=marketId, size=2, price=20, side="Sell", trader=ruser_5, tforce="GTC"
                                     )
        ordersMod.Limit_Order_Submit(context,
                                     market=marketId, size=2, price=20, side="Buy", trader=ruser_4, tforce="GTC"
                                     )

    time.sleep(5)
    assert (
            marketsTrading.CheckTradesForParty(context,
                                               partyId=ruser_10, direction="buyer", nettradeType="CloseOutGood"
                                               )
            == 2
    )
    assert (
            marketsTrading.CheckTradesForParty(context,
                                               partyId=ruser_5, direction="seller", nettradeType="CloseOutBad"
                                               )
            == 1
    )
    marketsTrading.CheckNetworkOrder(context, partyId=ruser_5, side="Buy")
    marketsTrading.CheckPositionsForParty(context,
                                          ruser_5, openVolume=0, unrealisedPNL=0, realisedPNL=-102, averageEntryPrice=0
                                          )
    accountsMod.CheckTraderAcctBal(context, ruser_5, context["AssetID_Enacted"], "General", 0)
    accountsMod.CheckMarketAcctBal(
        marketId=marketId,
        acctype="Insurance",
        asset=context["AssetID_Enacted"],
        balance="38",
    )
    # AssertMarkPrice( context["MarketID_Enacted"], '20')
    AssertLastTrade(
        marketId=marketId, price="50", buyer=ruser_5, seller="network", size="4"
    )
    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvents)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=context["pubkeys"][ruser_5],
        toAcct=context["pubkeys"][ruser_5],
    )
    assert (conftest.txferTypeDict.get("Confiscated")["Name"], 38) in txfrList


@pytest.mark.skip("reason=https://github.com/vegaprotocol/vega/issues/3935")
def test_graphQl_CheckMetaData():
    """
    Checks that metadata values are in New NP Proposals.
    """
    query = """
    {
  proposals {
    reference

    state
    party { id }
terms {
      change {
        ... on NewNP {
          metadata
decimalPlaces
        }
      }
    }
  }
}
    """

    r = requests.post(conftest.envs[conftest.ENV]["gql_node"], json={"query": query})
    # print(r.status_code)
    # print(r.text)
    json_data = json.loads(r.text)
    # print(json_data)
    for prop in json_data["data"].get("proposals"):
        if prop:
            if "metadata" in prop["terms"]["change"]:
                # print(prop['terms']['change']['metadata'])
                assert all(
                    a == b
                    for a, b in zip(
                        ["asset_class:fx/crypto", "product:futures"],
                        prop["terms"]["change"]["metadata"],
                    )
                )
            else:
                print(prop["terms"]["change"])

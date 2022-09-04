import pytest
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.utils import utils
import logging


@pytest.fixture(autouse=True, scope='module')
def freeform_setup(context):
    threshold = governMod.token_threshold('NewFreeFormProposal')
    stake_holder, pub_wallet, eth_account, int_no_tokens = networkMod.set_stake_holder(context,
                                threshold,
                                already_scaled=True
                                )
    context['freeform_proposer'] = stake_holder


@pytest.mark.freeformproposals
@pytest.mark.smoke
@pytest.mark.full
def test_NewFreeFormProposal_Enacted(context):
    """
    Create a new Free Form Proposal and proposal is in status ENACTED
    Test to satisfy Acceptance Criteria 0028-GOVE-020 , 0028-GOVE-021, 0028-GOVE-023
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["freeform_proposer"]
    voter = context["freeform_proposer"]

    # Enacted Proposal
    proposal = governMod.FreeFormProposal(context, proposer, voter,
                                          description="desc")
    proposal.propose(proposer=proposer)



@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_Declined(context):
    """
    Create a new Free Form Proposal and proposal is in status Declined
    Test to satisfy Acceptance Criteria 0028-GOVE-020 , 0028-GOVE-021, 0028-GOVE-023
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["freeform_proposer"]
    voter = context["freeform_proposer"]

    # Declined Proposal
    proposal = governMod.FreeFormProposal(context, proposer, voter,
                                          description='DeclinedProposal')
    proposal.propose(proposer=proposer, state='Declined', vote_profile="N")



@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_Open(context):
    """
    Create a new Free Form Proposal and proposal is in status Open
    Test to satisfy Acceptance Criteria 0028-GOVE-020 , 0028-GOVE-021
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["freeform_proposer"]
    voter = context["freeform_proposer"]

    # Open Proposal
    proposal = governMod.FreeFormProposal(context, proposer, voter, description='OpenStatus')
    proposal.propose(proposer=proposer, state='Open')




@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_Empty_Description(context):
    """
    Create a new Free Form Proposal with Empty decsription
    Proposal successfully created with description as empty string
    Test to satisfy Acceptance Criteria 0028-GOVE-019
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["freeform_proposer"]
    voter = context["freeform_proposer"]

    # Proposal with NO description provided - proposal created with null description
    proposal = governMod.FreeFormProposal(context, proposer, voter, description='')
    proposal.propose(proposer=proposer, wallet_exception_expected=True, state='Declined')
    assert proposal.wallet_exception == '{"errors":{"proposal_submission.rationale.description":["is required"]}}'




@pytest.mark.freeformproposals
@pytest.mark.full
@pytest.mark.skip(reason='https://github.com/vegaprotocol/vega/issues/6055')
def test_NewFreeFormProposal_maxsize_check_Description(context):
    """
    A freeform governance proposal with a description field that is empty, or not between 1 and 10,000 characters, will be rejected (0028-GOVE-019)
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["freeform_proposer"]
    voter = context["freeform_proposer"]

    desc = "A" * 10001
    proposal = governMod.FreeFormProposal(context, proposer, voter,
                                          description=desc)
    proposal.propose(proposer=proposer, wallet_exception_expected=True)
    assert '{"errors":{"proposal_submission.rationale.description":["is too big"]}}' in proposal.wallet_response



@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_With_EnactedTime(context):
    """
    Create a new Free Form Proposal by providing an Enacted time
    Proposal creation fails as Enacted Time is NOT required for free form proposals
    Test to satisfy Acceptance Criteria 0028-GOVE-022
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["freeform_proposer"]
    voter = context["freeform_proposer"]

    # Proposal with Enacted Time Offset provided
    proposal = governMod.FreeFormProposal(context, proposer, voter, enactTimeOffset=12,
                                          description='freeform enactment with offset')
    proposal.propose(proposer=proposer, wallet_exception_expected=True)

    assert '{"errors":{"proposal_submission.terms.enactment_timestamp":["is not supported"]}}' in proposal.wallet_response



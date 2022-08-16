import pytest
from modules.govMod import governMod
from modules.utils import utils
import logging


@pytest.fixture(autouse=True, scope='module')
def freeform_setup(context):
    governMod.param_change(context=context, keyChange="spam.protection.max.votes", valChange="10")
    governMod.param_change(context=context, keyChange="spam.protection.max.proposals", valChange="10")



@pytest.mark.freeformproposals
@pytest.mark.smoke
@pytest.mark.full
def test_NewFreeFormProposal_Enacted(context):
    """
    Create a new Free Form Proposal and proposal is in status ENACTED
    Test to satisfy Acceptance Criteria 0028-GOVE-020 , 0028-GOVE-021, 0028-GOVE-023
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["valid_proposer"][0][0]
    voter = context["valid_proposer"][0][0]

    # Enacted Proposal
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                description="Desc")

    # Retrieve the Proposal details and assert the data
    governMod.wait_for_proposal_state(prop_id=proposal_id, state="STATE_ENACTED")

    resp = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Freeform proposal details {resp}")
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Enacted")
    check_proposal_votes(context, data=resp, partyId=voter, votes="yes")


@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_Declined(context):
    """
    Create a new Free Form Proposal and proposal is in status Declined
    Test to satisfy Acceptance Criteria 0028-GOVE-020 , 0028-GOVE-021, 0028-GOVE-023
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["valid_proposer"][0][0]
    voter = context["valid_proposer"][0][0]

    # Declined Proposal
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="N", state="Declined",
                                                description="DeclinedProposal")

    # Retrieve the Proposal details and assert the data
    governMod.wait_for_proposal_state(prop_id=proposal_id, state="STATE_DECLINED")

    resp = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Freeform proposal details {resp}")
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Declined")
    check_proposal_votes(context, data=resp, partyId=voter, votes="no")


@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_Open(context):
    """
    Create a new Free Form Proposal and proposal is in status Open
    Test to satisfy Acceptance Criteria 0028-GOVE-020 , 0028-GOVE-021
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["valid_proposer"][0][0]
    voter = context["valid_proposer"][0][0]

    # Open Proposal
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Open",
                                                closeTimeOffset=1000000, description="OpenStatus")

    # Retrieve the Proposal details and assert the data
    resp = governMod.GetProposalByID(propID=proposal_id)
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Open")


@pytest.mark.skip('To enanble after data node issue is fixed - https://github.com/vegaprotocol/data-node/issues/594')
@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_Null_Description(context):
    """
    Create a new Free Form Proposal with Null decsription
    Proposal successfully created with description
    Test to satisfy Acceptance Criteria 0028-GOVE-019
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["valid_proposer"][0][0]
    voter = context["valid_proposer"][0][0]

    # Proposal with NO description provided - proposal created with null description
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted")

    # Retrieve the Proposal details and assert the data
    resp = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Freeform proposal details {resp}")
    # Check that a proposal with description as empty string is created
    assert resp["data"]["proposal"]["terms"]["newFreeform"]["changes"]["description"] == ""
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Enacted")


@pytest.mark.skip('To enanble after data node issue is fixed - https://github.com/vegaprotocol/data-node/issues/594')
@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_Empty_Description(context):
    """
    Create a new Free Form Proposal with Empty decsription
    Proposal successfully created with description as empty string
    Test to satisfy Acceptance Criteria 0028-GOVE-019
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["valid_proposer"][0][0]
    voter = context["valid_proposer"][0][0]

    # Proposal with NO description provided - proposal created with null description
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted", description="")

    # Retrieve the Proposal details and assert the data
    resp = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Freeform proposal details {resp}")
    # Check that a proposal with description as empty string is created
    assert resp["data"]["proposal"]["terms"]["newFreeform"]["changes"]["description"] == ""
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Enacted")


@pytest.mark.skip('To enanble after data node issue is fixed - https://github.com/vegaprotocol/data-node/issues/594')
@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_255Char_Description(context):
    """
    Create a new Free Form Proposal with 255 Character decsription
    Proposal successfully created with 255 character description
    Test to satisfy Acceptance Criteria 0028-GOVE-019
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["valid_proposer"][0][0]
    voter = context["valid_proposer"][0][0]

    desc = "A" * 255
    # Proposal with 255 char description provided - proposal created with null description
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                description=desc)

    # Retrieve the Proposal details and assert the data
    resp = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Freeform proposal details {resp}")
    # Check that a proposal with 255 character description is created
    assert resp["data"]["proposal"]["terms"]["newFreeform"]["changes"]["description"] == desc
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Enacted")


@pytest.mark.skip('To enanble after data node issue is fixed - https://github.com/vegaprotocol/data-node/issues/594')
@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_256Char_Description(context):
    """
    Create a new Free Form Proposal with 256 Character decsription
    Proposal creation fails - error with description field
    Test to satisfy Acceptance Criteria 0028-GOVE-019
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["valid_proposer"][0][0]
    voter = context["valid_proposer"][0][0]

    desc = "A" * 256
    # Proposal with 256 char description provided - proposal created with null description
    resp = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                description=desc)

    logging.info(f"Response from proposal submission with 256 Character description is {resp}")
    assert '{"errors":{"proposal_submission.rationale.description":["is required"]}}' in resp


@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_With_EnactedTime(context):
    """
    Create a new Free Form Proposal by providing an Enacted time
    Proposal creation fails as Enacted Time is NOT required for free form proposals
    Test to satisfy Acceptance Criteria 0028-GOVE-022
    """
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = context["valid_proposer"][0][0]
    voter = context["valid_proposer"][0][0]

    # Proposal with Enacted Time Offset provided
    resp = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                enactTimeOffset=100, description="Desc")

    logging.info(f"Response from proposal submission with Enacted Time is {resp}")
    assert '{"errors":{"proposal_submission.terms.enactment_timestamp":["is not a valid value"]}}' in resp


def check_proposal_details(context, data=None, ref=None, state=None, partyId=None):

    if ref:
        assert data["data"]["proposal"]["reference"] == ref
    if state:
        assert (
                data["data"]["proposal"]["state"]
                == utils.proposalStateDict.get(state)["Name"]
        )
    if partyId and partyId in context["pubkeys"]:
        assert (
                data["data"]["proposal"]["party_id"]
                == context["pubkeys"][partyId]
        )
    assert data["data"]["proposal"]["id"] != ""


def check_proposal_votes(context, data=None, partyId=None, votes=None):

    if votes:
        assert (
                data["data"][votes][0]["partyId"]
                == context["pubkeys"][partyId]
        )
        if votes == "yes":
            assert (
                    data["data"][votes][0]["value"]
                    == "VALUE_YES"
            )
        elif votes == "no":
            assert (
                    data["data"][votes][0]["value"]
                    == "VALUE_NO"
            )

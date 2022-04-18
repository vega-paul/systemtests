import pytest
from managers import layer
from modules.govMod import governMod
from modules.apiMod import apiMod
from modules.utils import utils
from modules.genMod import genesis
import logging

np = genesis.Genesis()
prep_data = layer.Prep_data()


@pytest.fixture(autouse=True, scope='module')
def freeform_setup(context):
    # Change the spam protection max votes network param and reset it back at the end of the tests
    old_value_max_votes = apiMod.return_network_param("spam.protection.max.votes")
    old_value_max_proposals = apiMod.return_network_param("spam.protection.max.proposals")

    governMod.param_change(context=context, keyChange="spam.protection.max.votes", valChange="10")
    governMod.param_change(context=context, keyChange="spam.protection.max.proposals", valChange="10")
    context["param_changes"] = []
    yield
    governMod.param_change(context=context, keyChange="spam.protection.max.votes", valChange=old_value_max_votes)
    governMod.param_change(context=context, keyChange="spam.protection.max.proposals", valChange=old_value_max_proposals)


@pytest.mark.freeformproposals
@pytest.mark.smoke
@pytest.mark.full
def test_NewFreeFormProposal_Enacted(context):
    """
    Create a new Free Form Proposal and proposal is in status ENACTED
    Test to satisfy Acceptance Criteria 0028-GOVE-020 , 0028-GOVE-021, 0028-GOVE-023
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, int(np.governance_proposal_market_minProposerBalance))
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = available_stakeholders[0][0]
    voter = available_stakeholders[1][0]

    # Enacted Proposal
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                url="www.test.com", description="Desc", hash="SomeHash")

    # Retrieve the Proposal details and assert the data
    resp = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Freeform proposal details {resp}")
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Enacted")
    check_proposal_votes(context, data=resp, partyId=voter, votes="yes")


@pytest.mark.freeformproposals
@pytest.mark.full
@pytest.mark.smoke
def test_NewFreeFormProposal_Declined(context):
    """
    Create a new Free Form Proposal and proposal is in status Declined
    Test to satisfy Acceptance Criteria 0028-GOVE-020 , 0028-GOVE-021, 0028-GOVE-023
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, int(np.governance_proposal_market_minProposerBalance))
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = available_stakeholders[0][0]
    voter = available_stakeholders[1][0]

    # Declined Proposal
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="N", state="Declined",
                                                url="www.declined.com", description="DeclinedProposal", hash="DeclinedHash")

    # Retrieve the Proposal details and assert the data
    resp = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Freeform proposal details {resp}")
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Declined")
    check_proposal_votes(context, data=resp, partyId=voter, votes="no")


@pytest.mark.freeformproposals
@pytest.mark.full
@pytest.mark.smoke
def test_NewFreeFormProposal_Open(context):
    """
    Create a new Free Form Proposal and proposal is in status Open
    Test to satisfy Acceptance Criteria 0028-GOVE-020 , 0028-GOVE-021
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, int(np.governance_proposal_market_minProposerBalance))
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = available_stakeholders[0][0]
    voter = available_stakeholders[1][0]

    # Open Proposal
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Open",
                                                closeTimeOffset=1000000,
                                                url="www.open.com", description="OpenStatus", hash="OpenHash")

    # Retrieve the Proposal details and assert the data
    resp = governMod.GetProposalByID(propID=proposal_id)
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Open")


@pytest.mark.freeformproposals
@pytest.mark.full
@pytest.mark.smoke
def test_NewFreeFormProposal_Null_Description(context):
    """
    Create a new Free Form Proposal with Null decsription
    Proposal successfully created with description
    Test to satisfy Acceptance Criteria 0028-GOVE-019
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, int(np.governance_proposal_market_minProposerBalance))
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = available_stakeholders[0][0]
    voter = available_stakeholders[1][0]

    # Proposal with NO description provided - proposal created with null description
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                url="www.nodescription.com", hash="SomeHash")

    # Retrieve the Proposal details and assert the data
    resp = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Freeform proposal details {resp}")
    # Check that a proposal with description as empty string is created
    assert resp["data"]["proposal"]["terms"]["newFreeform"]["changes"]["description"] == ""
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Enacted")


@pytest.mark.freeformproposals
@pytest.mark.full
@pytest.mark.smoke
def test_NewFreeFormProposal_Empty_Description(context):
    """
    Create a new Free Form Proposal with Empty decsription
    Proposal successfully created with description as empty string
    Test to satisfy Acceptance Criteria 0028-GOVE-019
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, int(np.governance_proposal_market_minProposerBalance))
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = available_stakeholders[0][0]
    voter = available_stakeholders[1][0]

    # Proposal with NO description provided - proposal created with null description
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                url="www.nodescription.com", description="", hash="SomeHash")

    # Retrieve the Proposal details and assert the data
    resp = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Freeform proposal details {resp}")
    # Check that a proposal with description as empty string is created
    assert resp["data"]["proposal"]["terms"]["newFreeform"]["changes"]["description"] == ""
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Enacted")


@pytest.mark.freeformproposals
@pytest.mark.full
@pytest.mark.smoke
def test_NewFreeFormProposal_255Char_Description(context):
    """
    Create a new Free Form Proposal with 255 Character decsription
    Proposal successfully created with 255 character description
    Test to satisfy Acceptance Criteria 0028-GOVE-019
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, int(np.governance_proposal_market_minProposerBalance))
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = available_stakeholders[0][0]
    voter = available_stakeholders[1][0]

    desc = "A" * 255
    # Proposal with NO description provided - proposal created with null description
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                url="www.verylongdesc.com", description=desc, hash="SomeHash")

    # Retrieve the Proposal details and assert the data
    resp = governMod.GetProposalByID(propID=proposal_id)
    logging.info(f"Freeform proposal details {resp}")
    # Check that a proposal with 255 character description is created
    assert resp["data"]["proposal"]["terms"]["newFreeform"]["changes"]["description"] == desc
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Enacted")


@pytest.mark.freeformproposals
@pytest.mark.full
@pytest.mark.smoke
def test_NewFreeFormProposal_256Char_Description(context):
    """
    Create a new Free Form Proposal with 256 Character decsription
    Proposal creation fails - error with description field
    Test to satisfy Acceptance Criteria 0028-GOVE-019
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, int(np.governance_proposal_market_minProposerBalance))
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = available_stakeholders[0][0]
    voter = available_stakeholders[1][0]

    desc = "A" * 256
    # Proposal with NO description provided - proposal created with null description
    resp = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                url="www.verylongdesc.com", description=desc, hash="SomeHash")

    logging.info(f"Response from proposal submission with 256 Character description is {resp}")
    assert '{"errors":{"proposal_submission.terms.change.new_freeform.description":["is required"]}}' in resp


@pytest.mark.freeformproposals
@pytest.mark.full
@pytest.mark.smoke
def test_NewFreeFormProposal_Invalid_Hash(context):
    """
    Create a new Free Form Proposal with NO value for Hash
    Proposal creation fails as Hash is a required field
    Test to satisfy Acceptance Criteria 0028-GOVE-020
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, int(np.governance_proposal_market_minProposerBalance))
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = available_stakeholders[0][0]
    voter = available_stakeholders[1][0]

    # Proposal submission where NO URL is provided
    resp = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                url="www.somelink.com", description="Proposal with NO HASH")

    logging.info(f"Response from proposal submission with NO HASH is {resp}")
    assert '{"errors":{"proposal_submission.terms.change.new_freeform.hash":["is required"]}}' in resp


@pytest.mark.freeformproposals
@pytest.mark.full
@pytest.mark.smoke
def test_NewFreeFormProposal_Invalid_Link(context):
    """
    Create a new Free Form Proposal with NO value for URL
    Proposal creation fails as URL is a required field
    Test to satisfy Acceptance Criteria 0028-GOVE-021
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, int(np.governance_proposal_market_minProposerBalance))
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = available_stakeholders[0][0]
    voter = available_stakeholders[1][0]

    # Proposal submission where NO URL is provided
    resp = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                description="Proposal with NO URL", hash="SomeHash")

    logging.info(f"Response from proposal submission with NO URL Link is {resp}")
    assert '{"errors":{"proposal_submission.terms.change.new_freeform.url":["is required"]}}' in resp


@pytest.mark.freeformproposals
@pytest.mark.full
@pytest.mark.smoke
def test_NewFreeFormProposal_With_EnactedTime(context):
    """
    Create a new Free Form Proposal by providing an Enacted time
    Proposal creation fails as Enacted Time is NOT required for free form proposals
    Test to satisfy Acceptance Criteria 0028-GOVE-022
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, int(np.governance_proposal_market_minProposerBalance))
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Proposal - stakeholders now available")
    proposer = available_stakeholders[0][0]
    voter = available_stakeholders[1][0]

    # Proposal with Enacted Time Offset provided
    resp = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                enactTimeOffset=100,
                                                url="www.test.com", description="Desc", hash="SomeHash")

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

import grpc
from google.protobuf.empty_pb2 import Empty
import json
import pytest
from google.protobuf.json_format import MessageToJson
from modules import grpc_stub_trd_data, exceptionHandler
import logging
from managers import layer

from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.walletMod import walletsMod
from modules.assetsMod import astsMod
from modules.smartContractsMod import stakingMod
from modules.utils import utils
from settings import *
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import logging

prep_data = layer.Prep_data()


@pytest.fixture(autouse=True, scope='module')
def setup(context):
    prep_data.traders(context, count=5, deposit=True, trader_type='trader')
    # prep_data.market(context, reset=True)
    return


@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_Enacted(context):
    """
    Create a new Free Form Proposal
    and proposal is in status OPEN
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, context["spam_protection_proposal_min_tokens"])
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Prpoosal - stakeholders now available")
    proposer = available_stakeholders[0][0]
    voter = available_stakeholders[1][0]

    # Enacted Proposal
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="Y", state="Enacted",
                                                url="www.test.com", description="Desc", hash="SomeHash")

    # Retrieve the Proposal details and assert the data
    resp = governMod.GetProposalByID(propID=proposal_id)
    # Check Proposal details
    check_proposal_details(context,data=resp, state="Enacted")


@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_Declined(context):
    """
    Create a new Free Form Proposal
    and proposal is in status Declined
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, context["spam_protection_proposal_min_tokens"])
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Prpoosal - stakeholders now available")
    proposer = available_stakeholders[0][0]
    voter = available_stakeholders[1][0]

    # Declined Proposal
    proposal_id = governMod.NewFreeFormProposal(context, proposer, voter, voteVal="N", state="Declined",
                                                url="www.declined.com", description="DeclinedProposal", hash="DeclinedHash")

    # Retrieve the Proposal details and assert the data
    resp = governMod.GetProposalByID(propID=proposal_id)
    # Check Proposal details
    check_proposal_details(context, data=resp, state="Declined")


@pytest.mark.freeformproposals
@pytest.mark.full
def test_NewFreeFormProposal_Open(context):
    """
    Create a new Free Form Proposal
    and proposal is in status Open
    """
    # Create the stakeholders
    stakeholder_type = ("valid_proposer", 2, context["spam_protection_proposal_min_tokens"])
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
    logging.info("Create Freeform Prpoosal - stakeholders now available")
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


def check_proposal_details(context, data=None, ref=None, state=None, partyId=None):

    if ref:
        assert data["data"]["proposal"]["reference"] == ref
    if state:
        assert (
                data["data"]["proposal"]["state"]
                == utils.proposalStateDict.get(state)["Name"]
        )
    if partyId and partyId in context["walletsPubKeys"]:
        assert (
                data["data"]["proposal"]["party_id"]
                == context["walletsPubKeys"][partyId]
        )

    assert data["data"]["proposal"]["id"] != ""
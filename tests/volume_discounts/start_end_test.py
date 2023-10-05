import json

import pytest
from modules.networkMod import networkMod
from modules.govMod import governMod
from modules.utils import utils
from modules.voldiscMod import voldiscMod
import settings


@pytest.mark.full
@pytest.mark.volumediscount
def test_vdpr_start_end(context):
    """
    Checks that programs start on the first epoch after proposal enactment and
    that they end on the last epoch after their proposed end time.

    0084-VDPR-005
    0084-VDPR-006
    """
    # Have to have more tokens than usual to propose volume discount program
    min_proposal_token = governMod.token_threshold(type="UpdateVolumeDiscountProgram")
    stake_holder_profiles = [("proposer", 1, min_proposal_token)]
    proposer = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)[0][0]

    utils.reset_epoch(context, epoch_len="5s")

    # Propose a program
    proposal = governMod.UpdateVolumeDiscountProgram(
        context=context,
        closeTimeOffSec=10,
        enactTimeOffSec=10,
        end_of_program_offset=20,
    )
    proposal.propose(proposer, state="Enacted")

    # Wait until it has finished (20/5 = 4)
    utils.pause_until_new_epoch(no_epochs=4)

    # Find out when the proposal was enacted
    proposal_events = utils.scan_events(
        settings.busEventTypeDict.get("Proposal")["Name"],
        ref=proposal.id,
        state="STATE_ENACTED",
    )
    assert len(proposal_events) > 0
    proposal_event = json.loads(proposal_events[0])

    # The program should start in the first block of the first epoch after proposal is enacted
    proposal_epoch = utils.get_epoch_data_for_event(proposal_event).seq
    exp_start_epoch = networkMod.getEpochData(proposal_epoch + 1).epoch
    exp_start_block = exp_start_epoch.timestamps.first_block

    # And it should end at the first block of the first epoch after we reach end_of_program_timestamp
    exp_end_epoch = exp_start_epoch
    while not (proposal.end_of_program_timestamp * 1000000000 <= exp_end_epoch.timestamps.end_time):
        exp_end_epoch = networkMod.getEpochData(exp_end_epoch.seq + 1).epoch
    exp_end_epoch = networkMod.getEpochData(exp_end_epoch.seq + 1).epoch
    exp_end_block = exp_end_epoch.timestamps.first_block

    # Lets see if that matches up to reality
    start_event = voldiscMod.get_single_event("VolumeDiscountProgramStarted", proposal.id)
    start_block = utils.block_height_from_event_id(start_event["id"])
    end_event = voldiscMod.get_single_event("VolumeDiscountProgramEnded", proposal.id)
    end_block = utils.block_height_from_event_id(end_event["id"])

    assert exp_start_block == start_block
    assert exp_end_block == end_block

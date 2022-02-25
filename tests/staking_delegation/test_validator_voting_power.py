import json
import logging
import time
import pytest
from google.protobuf.empty_pb2 import Empty
from modules import grpc_stub_trd_data
from modules.apiMod import apiMod
from modules.smartContractsMod import stakingMod
from modules.utils import utils
from settings import busEventTypeDict
from managers import layer
from modules.genMod import genesis
prep_data = layer.Prep_data()
np = genesis.Genesis()


@pytest.mark.votingpower
def test_validator_voting_power(context):
    """
    Test validator voting power. Scenarios:
    1. Voting power when no delegations exist
    2. Voting power after delegations/score calculation
    3. Voting power after one undelegation
    """

    stakeholder_type = ("valid_proposer_voter", 2, int(np.validators.delegation.minAmount))
    responses = prep_data.stakeholders(context, stakeholder_type, force_new=True)
    utils.pause_until_new_epoch()
    proposers = [r[0] for r in responses]

    cur_epoch = grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq
    response = apiMod.get_api_delegations(epoch_seq=cur_epoch)
    assert response['delegations'] == [], f"Delegation found for epoch {cur_epoch}. Expected none at this stage"

    # 1. Voting power when no delegations exist. Voting power should default to 10.
    node_details = apiMod.get_node_details()
    tm_pub_keys = [n['tmPubKey'] for n in node_details]

    for tm_key in tm_pub_keys:
        api_vp = apiMod.get_api_voting_power(tm_pub_key=tm_key)
        logging.info(f"Voting power before submitting delegations: {api_vp}")
        assert api_vp[tm_key] == '10', f"Validator voting power before submitting delegations was {api_vp[tm_key]}"

    # 2. Voting power after delegations/score calculation.
    min_stake_for_proposals = int(np.validators.delegation.minAmount)
    delegation_profile = [(0, 0, min_stake_for_proposals), (1, 1, min_stake_for_proposals)]
    delegation_hashs = prep_data.pool_delegations(context, delegation_profile, proposers, a_sync=True)
    logging.info(f'Delegation hashs returned from core {delegation_hashs}')
    utils.pause_until_new_epoch()

    score_epoch = grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq

    # Ensure successful node delegation first.
    node_details = apiMod.get_node_details()
    for n in node_details:
        n_id = n["id"]
        response = apiMod.get_api_delegations(epoch_seq=score_epoch, node_id=n_id)
        logging.info(f"Epoch {score_epoch} delegations->{response}")
        assert response is not [], f"No delegation for node {n_id} on epoch {score_epoch}"

    # Wait for one more epoch to allow score calculation
    utils.pause_until_new_epoch()

    evtBusTypeList = [busEventTypeDict.get("ValidatorScore")["Name"]]
    event_voting_power = {}
    score_epoch = str(score_epoch)

    for n in node_details:
        events = utils.scan_events(evts=evtBusTypeList,
                                      tmout=time.time() + 60,
                                      epoch_seq=score_epoch,
                                      node_id=n['id'])
        assert len(events) == 1, f"Expected 1 VALIDATOR_SCORE match, got {len(events)}"
        logging.info(f"Captured VALIDATOR_SCORE event: {events}")
        event_val_score = json.loads(events[0])
        event_voting_power[n['tmPubKey']] = float(event_val_score['validatorScore']['normalisedScore']) * 10000

    for k in event_voting_power.keys():
        api_vp = apiMod.get_api_voting_power(tm_pub_key=k)
        logging.info(f"Voting power after submitting delegations: {api_vp}")
        float_diff = abs(float(api_vp[k]) - float(event_voting_power[k]))
        assert float_diff <= 1, f"Voting power mismatch for {api_vp}"

    # 3. Voting power after one undelegation
    trader = proposers[0]
    undelegate_node_id = node_details[0]['id']
    undelegate_amount = node_details[0]['stakedTotal'].encode('utf-8')
    undelegate_node_tm = node_details[0]['tmPubKey']
    ref_vp = apiMod.get_api_voting_power(undelegate_node_tm)
    logging.info(f"Reference voting power before undelegation: {ref_vp}")

    resp = stakingMod.undelegate_Submission(context, undelegate_node_id, trader, undelegate_amount)
    assert "errors" not in resp, f"Undelegate submit returned an error {resp}"
    utils.pause_until_new_epoch()

    api_vp = apiMod.get_api_voting_power(undelegate_node_tm)
    i = 0
    while api_vp == ref_vp:
        time.sleep(1)
        i += 1
        api_vp = apiMod.get_api_voting_power(undelegate_node_tm)
        if i > 20:
            assert False, f"Voting power remained {api_vp[undelegate_node_tm]} after undelegation"
    logging.info(f"Voting power after undelegating: {api_vp}")
    assert api_vp[undelegate_node_tm] == '1', f"Voting power for validator with no stake failure on {api_vp}"


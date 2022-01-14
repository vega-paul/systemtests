import json
import logging
import time
import pytest
import conftest
from google.protobuf.empty_pb2 import Empty
from CoreTesting import conftest
from CoreTesting.modules import grpc_stub_trd_data
from CoreTesting.modules.apiMod import apiMod
from CoreTesting.modules.govMod import governMod
from CoreTesting.modules.smartContractsMod import stakingMod
from CoreTesting.modules.utils import utils

LOGGER = logging.getLogger(__name__)


@pytest.mark.votingpower
def test_validator_voting_power(context):
    context['web3_instances'] = stakingMod.contract_info()

    staked_tokens = stakingMod.random_token_amount(context['web3_instances']["token"][0], fixed=10)
    stake_holders = []
    stake_holderskeys = {}
    start = time.time()
    LOGGER.info("Setup stakeholder - start %s " % time.time())
    stake_holder, test_eth_account1, no_tokens, tx_hash = stakingMod.set_stake_holder(context, staked_tokens)
    pk = context["walletsPubKeys"][stake_holder]
    LOGGER.info(f"Setup stakeholder {pk} - {(time.time() - start)} %s secs")
    stake_holderskeys[stake_holder] = pk
    stake_holders.append(stake_holder)

    epoch_len = '15s'
    params = apiMod.GetNetworkParams()
    nps = params["networkParameters"]
    validators_epoch_length = next(x['value'] for x in nps if x['key'] == 'validators.epoch.length')

    if validators_epoch_length != epoch_len:
        governMod.UpdateNetworkParam(
            context=context,
            proposer=context["stake_holders"][0],
            voter=context["stake_holders"][1],
            keyChange="validators.epoch.length",
            valChange=epoch_len,
        )
        governMod.CheckNetworkParam('validators.epoch.length', epoch_len)

    # set up staking balances
    staking_profile = [{"stake": 100000000000000000, "eth_account": 1},
                       {"stake": 200000000000000000 * 2, "eth_account": 2}]
    responses = utils.setup_stakeholders(context, staking_profile)
    utils.pause_until_new_epoch(max_wait=15)
    proposers = [r[0] for r in responses]

    delegation_profile = [{'node': 0, 'trader': 0, 'vega_tokens': 100000000000000000},
                          {'node': 1, 'trader': 1, 'vega_tokens': 200000000000000000}]

    cur_epoch = grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq
    response = apiMod.get_api_delegations(epoch_seq=cur_epoch)
    assert response['delegations'] == [], f"Delegation found for epoch {cur_epoch}. Expected none at this stage"

    # Voting power should default to 10 when no delegation exists on any node
    node_details = apiMod.get_node_details()
    tm_pub_keys = [n['tmPubKey'] for n in node_details]

    for tm_key in tm_pub_keys:
        api_vp = apiMod.get_api_voting_power(tm_pub_key=tm_key)
        LOGGER.info(f"Voting power before submitting delegations: {api_vp}")
        assert api_vp[tm_key] == '10', f"Validator voting power before submitting delegations was {api_vp[tm_key]}"

    utils.delegate_stake_to_nodes(context, delegation_profile, proposers)
    utils.pause_until_new_epoch(max_wait=15)

    score_epoch = grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq

    # Ensure successful node delegation
    node_details = apiMod.get_node_details()
    for n in node_details:
        n_id = n["id"]
        response = apiMod.get_api_delegations(epoch_seq=score_epoch, node_id=n_id)
        LOGGER.info(f"Epoch {score_epoch} delegations->{response}")
        assert response is not [], f"No delegation for node {n_id} on epoch {score_epoch}"

    # Wait for one more epoch to allow score calculation
    utils.pause_until_new_epoch(max_wait=15)

    evtBusTypeList = [conftest.busEventTypeDict.get("ValidatorScore")["Name"]]
    event_voting_power = {}
    score_epoch = str(score_epoch)

    for n in node_details:
        events = conftest.events_bus_sub(evts=evtBusTypeList,
                                         context=context,
                                         tmout=time.time() + 60,
                                         epoch_seq=score_epoch,
                                         node_id=n['id'])
        assert len(events) == 1, f"Expected 1 VALIDATOR_SCORE match, got {len(events)}"
        LOGGER.info(f"Captured VALIDATOR_SCORE event: {events}")
        event_val_score = json.loads(events[0])
        event_voting_power[n['tmPubKey']] = float(event_val_score['validatorScore']['normalisedScore']) * 10000

    for k in event_voting_power.keys():
        api_vp = apiMod.get_api_voting_power(tm_pub_key=k)
        LOGGER.info(f"Voting power after submitting delegations: {api_vp}")
        float_diff = abs(float(api_vp[k]) - float(event_voting_power[k]))
        assert float_diff <= 1, f"Voting power mismatch for {api_vp}"

    trader = proposers[0]
    undelegate_node_id = node_details[0]['id']
    undelegate_amount = node_details[0]['stakedTotal'].encode('utf-8')
    undelegate_node_tm = node_details[0]['tmPubKey']
    resp = stakingMod.undelegate_Submission(context, undelegate_node_id, trader, undelegate_amount)
    assert "errors" not in resp, f"Undelegate submit returned an error {resp}"
    utils.pause_until_new_epoch(max_wait=15, no_epochs=2)

    api_vp = apiMod.get_api_voting_power(undelegate_node_tm)
    LOGGER.info(f"Voting power after undelegating: {api_vp}")
    assert api_vp[undelegate_node_tm] == '1', f"Voting power for validator with no stake failure on {api_vp}"

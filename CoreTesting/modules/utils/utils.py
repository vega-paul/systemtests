import time
import uuid
from timeit import default_timer as get_time
from google.protobuf.empty_pb2 import Empty
from CoreTesting import conftest
from CoreTesting.modules.apiMod import apiMod
from CoreTesting.modules.smartContractsMod import stakingMod
from CoreTesting.modules import grpc_stub_trd_data
from settings import *
import logging



def propstate(in_state):
    if type(in_state) == int:
        return gov._PROPOSAL_STATE.values_by_number[in_state].name
    else:
        return proposalStateDict[in_state].get("Name")


def pause_until_new_epoch(max_wait=30, no_epochs=1):
    epoch_data = grpc_stub_trd_data().GetEpoch(Empty())
    epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000  # billionths of a second
    cur_epoch = int(epoch_data.epoch.seq)
    logging.info(f"Current epoch {cur_epoch} pausing for {no_epochs} epochs...")
    now = 0
    while now < epoch_expiry + max_wait:
        epoch_data = grpc_stub_trd_data().GetEpoch(Empty())
        epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
        new_epoch = int(epoch_data.epoch.seq)
        if (new_epoch - cur_epoch) == no_epochs:
            logging.info("Reached new epoch %s" % new_epoch)
            break
        else:
            time.sleep(1)
        now = time.time()
    assert new_epoch == cur_epoch + no_epochs, f"Did not reach epoch {cur_epoch + no_epochs}."


def stringRand(size):
    return uuid.uuid4().hex.upper()[0:size]


def delegate_stake_to_nodes(context, delegation_profile, proposers):
    logging.info("Delegate stake to nodes - start")
    start = get_time()
    all_nodes = apiMod.get_node_details()
    for delegate in delegation_profile:
        node_id = all_nodes[delegate['node']].get('id')
        trader = proposers[delegate['trader']]
        tokens = format(delegate["vega_tokens"], '.0f')
        resp = stakingMod.Delegate_Submission(context, node_id, trader, str(tokens).encode('utf-8'))
        assert "errors" not in resp, "Delegate_Submission returned an error %s" % resp
    logging.info("Delegate stake to nodes - end %s secs" % (get_time() - start))
    logging.info("\n" * 3)


def setup_stakeholders(context, staking_profile):
    logging.info("Setup stakeholders - start")
    start = get_time()

    responses = []
    for sp in staking_profile:
        result = stakingMod.set_stake_holder(context, sp["stake"], sp["eth_account"])
        responses.append(result)

    evtBusTypeList = [busEventTypeDict.get("Staking")["Name"]]
    state = 'STATUS_ACCEPTED'
    for r in responses:
        pubKey = context["walletsPubKeys"][r[0]]
        accepted_event = {
            'status': state,
            'party': pubKey,
            'amount': str(r[2]),
            'type': 'TYPE_LINK'
        }
        tx_hash = r[3]
        now = time.time()

        staking_events = conftest.events_bus_sub(
            evtBusTypeList, context=context, tmout=now + 60, pubkey=pubKey, extra=tx_hash, state=state
        )
        if len(staking_events) == 0:
            raise Exception(f"Cant find stake linking event {accepted_event}")

        if len(staking_events) > 1:
            raise Exception(f"Multiple stake linking events found {accepted_event}")
    logging.info("Setup stakeholders - end %s secs" % (get_time() - start))
    logging.info("\n" * 3)
    return responses


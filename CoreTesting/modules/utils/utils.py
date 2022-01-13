import time
import uuid
from google.protobuf.empty_pb2 import Empty
from CoreTesting.modules.apiMod import apiMod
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

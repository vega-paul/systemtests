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


def pause_until_new_epoch(max_wait=300, no_epochs=1):
    cur_epoch = int(grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq)
    logging.info(f"Current epoch {cur_epoch} pausing for next epoch....")
    now = time.time()
    while time.time() <= (now + max_wait):
        new_epoch = int(apiMod.grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq)
        if (new_epoch - cur_epoch) == no_epochs:
            logging.info("Reached new epoch %s" % new_epoch)
            break
        else:
            time.sleep(1)


def stringRand(size):
    return uuid.uuid4().hex.upper()[0:size]








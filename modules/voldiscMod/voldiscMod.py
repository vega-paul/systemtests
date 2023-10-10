import grpc
import time
import settings
import json

from modules.utils import utils
from modules.apiMod import apiMod
from data_node.api.v2 import trading_data_pb2 as trd_v2
from google.protobuf.json_format import MessageToDict


def get_current_volume_discounts(max_wait=10, expect_not_found=False):
    request = trd_v2.GetCurrentVolumeDiscountProgramRequest()
    api = apiMod.get_api().grpc_stub_trd_data_v2
    timeout = time.time() + max_wait
    while timeout >= time.time():
        try:
            response = api.GetCurrentVolumeDiscountProgram(request)
            dict_resp = MessageToDict(response)
            # check for empty
            if "currentVolumeDiscountProgram" not in dict_resp:
                time.sleep(0.2)
                continue
            return dict_resp["currentVolumeDiscountProgram"]
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                # if there are no active volume discount programs or
                # if the request is made before the volume discount program
                # is known to datanode this error is thrown
                # retry the request
                time.sleep(0.2)
                continue
            else:
                raise e

    if expect_not_found:
        return None

    assert False, "Failed to get current volume discount program"


def get_volume_discount_stats(max_wait=10, party_id=None, at_epoch=None):
    request = trd_v2.GetVolumeDiscountStatsRequest(party_id=party_id, at_epoch=at_epoch)
    api = apiMod.get_api().grpc_stub_trd_data_v2
    timeout = time.time() + max_wait
    while timeout >= time.time():
        try:
            response = api.GetVolumeDiscountStats(request)
            dict_resp = MessageToDict(response)
            return dict_resp
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                time.sleep(0.2)
            else:
                raise e
    assert False, f"Failed to get volume discount stats {party_id=} {at_epoch=}"


def get_volume_discount_program_event(
    event_name="VolumeDiscountProgramStarted",
    search_list=[],
):
    lower_event_name = event_name[0].lower() + event_name[1:]
    if len(search_list) == 0:
        search_list = [lower_event_name]

    events = utils.scan_events(
        settings.busEventTypeDict.get(event_name)["Name"],
        search_list=search_list,
    )

    assert len(events) > 0

    event = json.loads(events[-1])
    return event[lower_event_name]


def get_single_event(event_name, program_id):
    lines = utils.scan_events(
        settings.busEventTypeDict.get(event_name)["Name"],
        search_list=[program_id],
    )
    assert len(lines) == 1

    return json.loads(lines[0])

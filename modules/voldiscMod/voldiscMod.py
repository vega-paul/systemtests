import grpc
import time
import utils
import settings
import json
from modules.apiMod import apiMod
from data_node.api.v2 import trading_data_pb2 as trd_v2
from google.protobuf.json_format import MessageToDict


def get_current_volume_discounts(max_wait=10):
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

    assert False, "Failed to get current volume discount program"


def get_volume_discount_program_event(
    event_name="VolumeDiscountProgramStarted",
    search_list=[],
    expect_not_found=False,
):
    lower_event_name = event_name[0].lower() + event_name[1:]
    if len(search_list) == 0:
        search_list = [lower_event_name]

    events = utils.scan_events(
        settings.busEventTypeDict.get(event_name)["Name"],
        search_list=search_list,
    )

    if expect_not_found:
        assert len(events) == 0
        return

    assert len(events) > 0

    event = json.loads(events[0])
    return event[lower_event_name]

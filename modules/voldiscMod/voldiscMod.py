import grpc
import time
from modules.apiMod import apiMod
from data_node.api.v2 import trading_data_pb2 as trd_v2
from google.protobuf.json_format import MessageToDict


def get_current_volume_discounts(max_wait=10):
    request = trd_v2.GetCurrentVolumeDiscountProgramRequest()
    timeout = time.time() + max_wait
    api = apiMod.get_api().grpc_stub_trd_data_v2
    while timeout >= time.time():
        try:
            response = api.GetCurrentVolumeDiscountProgram(request)
            return MessageToDict(response)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                # if there are no active volume discount programs or
                # if the request is made before the volume discount program
                # is known to datanode this error is thrown
                # retry the request
                continue
            else:
                raise e
        time.sleep(0.2)

    assert False, "Failed to get current volume discount program"

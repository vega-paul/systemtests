import time
import grpc

from modules import exceptionHandler
from modules.apiMod import apiMod

import settings
from google.protobuf.json_format import MessageToDict
from data_node.api.v2 import trading_data_pb2 as trd_v2


def get_current_fees_stats_by_asset_market(market=None, assetId="AssetID", epoch_seq=None, error_on_no_response=True):
    asset = settings.context[assetId]
    request = trd_v2.GetFeesStatsRequest(asset_id=asset, market_id=market, epoch_seq=epoch_seq)
    return _get_current_fees_stats(request, error_on_no_response=error_on_no_response)


def _get_current_fees_stats(request, max_wait=10, error_on_no_response=True):
    start = time.time()
    while time.time() - start <= max_wait:
        try:
            response = apiMod.get_api().grpc_stub_trd_data_v2.GetFeesStats(request)
            response_dict = MessageToDict(response)
            if "feesStats" in response_dict:
                return response_dict
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        time.sleep(0.2)

    assert error_on_no_response, f"Fees stats not found for the request - {request=}"

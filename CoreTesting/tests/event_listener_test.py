from concurrent.futures import ThreadPoolExecutor
from CoreTesting import conftest
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import grpc
import asyncio
from google.protobuf.empty_pb2 import Empty
from CoreTesting import exceptionHandler
import json
import pytest
import time
import math
from google.protobuf.json_format import MessageToJson
import queue
_executor = ThreadPoolExecutor(2)


import logging

LOGGER = logging.getLogger(__name__)



@pytest.mark.asyncio
async def test_listener(grpc_stub_trd_data, context):
    evtBusTypeList = [
        conftest.busEventTypeDict.get("All")["Val"]]


    ebus = conftest.events_bus_sub(
        grpc_stub_trd_data, evts=evtBusTypeList, context=context
    )

    while True:
        for e in ebus:
            print(e)


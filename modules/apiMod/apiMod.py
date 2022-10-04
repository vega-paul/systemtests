
import urllib.parse
import grpc
import logging
import sys
import requests
from vega.api.v1 import corestate_pb2 as crs
from settings import BASE_URL
from data_node.api.v1 import trading_data_pb2 as trd, trading_data_pb2_grpc as trading_data_grpc
from data_node.api.v2 import trading_data_pb2 as trd_v2, trading_data_pb2_grpc as trading_data_grpc_v2
from vega.api.v1 import core_pb2_grpc as trading_grpc, corestate_pb2_grpc as crs_grpc


class API:

    def __init__(self):
        self._core_channel = None
        self._data_channel_v2 = None
        self._data_channel = None
        self.refresh_channels()
        self._crs = crs
        self._trd = trd
        self._trd_v2 = trd_v2
        self._url = None

    @property
    def url(self):
        return self._url

    @property
    def trd(self):
        return self._trd

    @property
    def trd_v2(self):
        return self._trd_v2

    @property
    def crs(self):
        return self._crs

    @property
    def grpc_stub_trd_data(self):
        return trading_data_grpc.TradingDataServiceStub(self.data_channel)

    @property
    def grpc_stub_trd_data_v2(self):
        return trading_data_grpc_v2.TradingDataServiceStub(self.data_channel_v2)

    @property
    def grpc_stub_trd_core(self):
        return trading_grpc.CoreServiceStub(self.core_channel)

    @property
    def grpc_stub_trd_corestate(self):
        return crs_grpc.CoreStateServiceStub(self.core_channel)

    @property
    def grpc_stub_trd(self):
        return trading_grpc.CoreServiceStub(self.data_channel)

    def open_data_channel(self):
        """Opens a channel to a data node."""
        # global data_channel
        logging.info(f"Establishing grpc connection with {BASE_URL['data_grpc_node']}")
        self.data_channel = grpc.insecure_channel(BASE_URL["data_grpc_node"])
        try:
            grpc.channel_ready_future(self.data_channel).result(timeout=10)
        except grpc.FutureTimeoutError as future_error:
            logging.exception(
                f"Failed to connect to data node at: {BASE_URL['data_grpc_node']}. Was this the IP/port you meant?")
            sys.exit(1)

    def open_v2_data_channel(self):
        """Opens a channel to a v2 data node"""
        self.data_channel_v2 = grpc.insecure_channel(BASE_URL["data_grpc_node"])
        try:
            grpc.channel_ready_future(self.data_channel_v2).result(timeout=10)
        except grpc.FutureTimeoutError as future_error:
            logging.exception(
                f"Failed to connect to data node at: {BASE_URL['data_grpc_node']}. Was this the IP/port you meant?")
            sys.exit(1)

    def open_core_channel(self):
        """Opens a channel to a core node."""
        self.core_channel = grpc.insecure_channel(BASE_URL["core_grpc_node"])
        try:
            grpc.channel_ready_future(self.core_channel).result(timeout=10)
        except grpc.FutureTimeoutError as future_error:
            logging.exception(
                f"Failed to connect to core node at: {BASE_URL['core_grpc_node']}. Was this the IP/port you meant?")
            sys.exit("Error connecting to server")

    def refresh_channels(self):
        """Closes the old core and data channels, and opens new ones."""
        logging.info("Restarting core and data channels.")
        if self._data_channel:
            self._data_channel.close()
        if self._data_channel_v2:
            self._data_channel_v2.close()
        if self._core_channel:
            self._core_channel.close()
        self.open_data_channel()
        self.open_v2_data_channel()
        self.open_core_channel()

    def geturl(self, url):
        return requests.get(url=url)

    def get_rest(self, rest_base_url: str, urls: list, headers={}, payload={}):
        url = urllib.parse.urljoin(rest_base_url, "/".join(urls))
        logging.info(f"REST API request url {url}")
        response = requests.request("GET", url, headers=headers, data=payload)
        logging.info(f"REST API response status {response.status_code}")
        return response

    def posturl(self, url, data):
        return requests.post(url=url, json=data)
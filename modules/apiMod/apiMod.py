
import urllib.parse
import grpc
import logging
import sys
import requests
import yaml

from vega.api.v1 import corestate_pb2 as crs
from settings import get_base_url
from data_node.api.v2 import trading_data_pb2 as trd, trading_data_pb2_grpc as trading_data_grpc
from data_node.api.v2 import trading_data_pb2 as trd_v2, trading_data_pb2_grpc as trading_data_grpc_v2
from vega.api.v1 import core_pb2_grpc as trading_grpc, corestate_pb2_grpc as crs_grpc

from gql import Client, gql
from gql.transport.aiohttp import AIOHTTPTransport
import gql.transport.exceptions as gqlExceptions

api = None


class API:

    def __init__(self):
        assert api is None, "Please call apiMod.get_api() to get the current API instance, or create if necessary"
        self.core_channel = None
        self.data_channel_v2 = None
        self.data_channel = None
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
        logging.info(f"Establishing grpc connection with {get_base_url()['data_grpc_node']}")
        self.data_channel = grpc.insecure_channel(get_base_url()["data_grpc_node"])
        try:
            grpc.channel_ready_future(self.data_channel).result(timeout=10)
        except grpc.FutureTimeoutError as future_error:
            logging.exception(
                f"Failed to connect to data node at: {get_base_url()['data_grpc_node']}. Was this the IP/port you meant?")
            sys.exit(1)

    def open_v2_data_channel(self):
        """Opens a channel to a v2 data node"""
        self.data_channel_v2 = grpc.insecure_channel(get_base_url()["data_grpc_node"])
        try:
            grpc.channel_ready_future(self.data_channel_v2).result(timeout=10)
        except grpc.FutureTimeoutError as future_error:
            logging.exception(
                f"Failed to connect to data node at: {get_base_url()['data_grpc_node']}. Was this the IP/port you meant?")
            sys.exit(1)

    def open_core_channel(self):
        """Opens a channel to a core node."""
        self.core_channel = grpc.insecure_channel(get_base_url()["core_grpc_node"])
        try:
            grpc.channel_ready_future(self.core_channel).result(timeout=10)
        except grpc.FutureTimeoutError as future_error:
            logging.exception(
                f"Failed to connect to core node at: {get_base_url()['core_grpc_node']}. Was this the IP/port you meant?")
            sys.exit("Error connecting to server")

    def refresh_channels(self):
        """Closes the old core and data channels, and opens new ones."""
        logging.info("Restarting core and data channels.")
        if self.data_channel:
            self.data_channel.close()
        if self.data_channel_v2:
            self.data_channel_v2.close()
        if self.core_channel:
            self.core_channel.close()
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

    def execute_graphql_query(query=None, input_params=None, restored_datanode=None):
        # Select your transport with a defined url endpoint
        transport = AIOHTTPTransport(url=get_base_url()["data_gql_node"])

        # Create a GraphQL client using the defined transport
        client = Client(transport=transport, fetch_schema_from_transport=False)

        query = gql(query)
        # Execute the query on the transport
        try:
            result = client.execute(query, variable_values=input_params)
        except gqlExceptions.TransportQueryError as error:
            logging.info(f"Error details {error}")
            result = "Error - " + error.errors[0]["message"]

        if restored_datanode is not None:
            transport_restored_node = AIOHTTPTransport(url=restored_datanode)
            client = Client(transport=transport_restored_node, fetch_schema_from_transport=False)
            try:
                result_restored_node = client.execute(query, variable_values=input_params)
            except gqlExceptions.TransportQueryError as error:
                logging.info(f"Error details {error}")
                result_restored_node = "Error - " + error.errors[0]["message"]

            if result != result_restored_node:
                logging.info(f"Source Datanode Result {result}, Restored Datanode Result {result_restored_node}")
            assert result == result_restored_node, f"Data Mismatch between datanodes - Actual {result}, Restored {result_restored_node}"

        logging.info(f"Query Result with new library is {result}")
        return result

    def execute_graphql_subscription(subscription=None):
        from gql.transport.websockets import WebsocketsTransport

        transport = WebsocketsTransport(url=get_base_url()["data_gql_node_wss"])

        client = Client(
            transport=transport,
            fetch_schema_from_transport=False,
        )
        run_sub = True
        subscription = subscription.replace("()", "")
        if run_sub:
            subscription = gql(subscription)

        i = 0
        if run_sub:
            for result in client.subscribe(subscription):
                logging.info(f"Results from subscription is {result}")
                break
                i += 1
                if i > 10:
                    break

    @staticmethod
    def fetch_latest_rest_bindings_file(yaml_loc, yaml_file):
        """Fetches the latest REST bindings file."""
        bindings_url = f"https://raw.github.com/vegaprotocol/vega/develop/protos/sources/data-node/{yaml_file}"
        req = requests.get(bindings_url)
        if req.status_code == 200:
            with open(f"{yaml_loc}{yaml_file}", 'w') as bindings_to_write:
                bindings_to_write.write(req.text)
            logging.info(f"Written new {bindings_url} locally for tests")
        else:
            raise AssertionError(f"Failed to pull github file {bindings_url}")

    def get_yaml(self, yaml_loc, yaml_file):
        self.fetch_latest_rest_bindings_file(yaml_loc, yaml_file)
        with open(yaml_loc + yaml_file) as file:
            rest_bindings = yaml.load(file, Loader=yaml.FullLoader)
            logging.info(f'{rest_bindings=}')
        selectors = {}
        for item in rest_bindings.get("http").get("rules"):
            selectors[item.get("selector")] = item.get("get")

        return selectors

def get_api():
    """Return a single instance of the API so that we can refresh channels from all modules at once."""
    global api
    if api is not None:
        return api
    else:
        api = API()
        return api

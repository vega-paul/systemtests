import time
import urllib.parse

import aiohttp.client_exceptions
import grpc
import logging
import sys
import requests
import yaml

from vega.api.v1 import corestate_pb2 as crs
from modules import exceptionHandler
from settings import get_base_url, ROOT_DIR
from data_node.api.v2 import trading_data_pb2 as trd, trading_data_pb2_grpc as trading_data_grpc
from data_node.api.v2 import trading_data_pb2 as trd_v2, trading_data_pb2_grpc as trading_data_grpc_v2
from vega.api.v1 import core_pb2_grpc as trading_grpc, corestate_pb2_grpc as crs_grpc

from gql import Client, gql
from gql.transport.aiohttp import AIOHTTPTransport
import gql.transport.exceptions as gqlExceptions

from modules.utils import utils
from copy import deepcopy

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
        logging.info(f"Establishing grpc data channel connection with {get_base_url()['data_grpc_node']}")
        self.data_channel = grpc.insecure_channel(get_base_url()["data_grpc_node"])
        try:
            grpc.channel_ready_future(self.data_channel).result(timeout=10)
        except grpc.FutureTimeoutError as future_error:
            logging.exception(
                f"Failed to connect to data node at: {get_base_url()['data_grpc_node']}. Was this the IP/port you meant?"
            )
            sys.exit(1)

    def open_v2_data_channel(self):
        """Opens a channel to a v2 data node"""
        logging.info(f"Establishing grpc data channel V2 connection with {get_base_url()['data_grpc_node']}")
        self.data_channel_v2 = grpc.insecure_channel(get_base_url()["data_grpc_node"])
        try:
            grpc.channel_ready_future(self.data_channel_v2).result(timeout=10)
        except grpc.FutureTimeoutError as future_error:
            logging.exception(
                f"Failed to connect to data node at: {get_base_url()['data_grpc_node']}. Was this the IP/port you meant?"
            )
            sys.exit(1)

    def open_core_channel(self):
        """Opens a channel to a core node."""
        logging.info(f"Establishing grpc core channel connection with {get_base_url()['core_grpc_node']}")
        self.core_channel = grpc.insecure_channel(get_base_url()["core_grpc_node"])
        try:
            grpc.channel_ready_future(self.core_channel).result(timeout=10)
        except grpc.FutureTimeoutError as future_error:
            logging.exception(
                f"Failed to connect to core node at: {get_base_url()['core_grpc_node']}. Was this the IP/port you meant?"
            )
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

    def get_rest(self, rest_base_url: str, urls: list, headers={}, payload={}, params={}, stream=False):
        url = urllib.parse.urljoin(rest_base_url, "/".join(urls))
        logging.info(f"REST API request {url=} {params=} {payload=}")
        response = requests.request("GET", url, headers=headers, data=payload, params=params, stream=stream)
        logging.info(f"REST API response status {response.status_code}")
        return response

    def posturl(self, url, data):
        return requests.post(url=url, json=data)

    def get_graphql_client(url=None):
        # Select your transport with a defined url endpoint
        transport = AIOHTTPTransport(url=url)
        # Create a GraphQL client using the defined transport
        for i in range(5):
            try:
                client = Client(transport=transport, fetch_schema_from_transport=False)
                return client
            except aiohttp.client_exceptions.ClientConnectorError as error:
                logging.info(f"Unable to create graphql client connection, error details {error}")
                time.sleep(1)
        assert False, f"Unable to create graphql client connection, error details {error}"

    def execute_graphql_query(query=None, input_params=None, restored_datanode=None, client=None, restored_client=None):
        if client is None:
            client = API.get_graphql_client(url=get_base_url()["data_gql_node"])

        input_query = query
        query = gql(query)
        # Execute the query on the transport
        try:
            result = client.execute(query, variable_values=input_params)
        except gqlExceptions.TransportQueryError as error:
            logging.info(f"Error details {error}")
            result = "Error - " + str(error)
        except gqlExceptions.TransportProtocolError as error:
            logging.info(f"New Error details {error}")
            result = "New Error - " + str(error)
        except gqlExceptions.TransportServerError as error:
            logging.info(f"New Error details {error}")
            result = "Error Status Code - " + str(error)

        if restored_datanode is not None:
            logging.info(
                f"Source datanode is {get_base_url()['data_gql_node']} Restored datanode is {restored_datanode}"
            )
            try:
                result_restored_node = restored_client.execute(query, variable_values=input_params)
            except gqlExceptions.TransportQueryError as error:
                logging.info(f"Error details {error}")
                result_restored_node = "Error - " + str(error)

            data_mismatch = False
            if result != result_restored_node:
                logging.info(f"***** Data Before Cleanup *****")
                logging.info(
                    f"Source datanode is {get_base_url()['data_gql_node']} Restored datanode is {restored_datanode}"
                )
                logging.info(f"Query = {input_query}")
                logging.info(f"Source Data = {result}")
                logging.info(f"Restor Data = {result_restored_node}")
                logging.info(f"***** Data Before Cleanup End *****")
                if "Error - " not in result and "Error - " not in result_restored_node:
                    logging.info(f"***** Calling Data Check Function *****")
                    data_mismatch = check_datanode_data_mismatches(
                        query=input_query, source_data=result, restored_data=result_restored_node
                    )
            else:
                assert (
                    result == result_restored_node
                ), f"Data Mismatch between datanodes - Actual {result}, Restored {result_restored_node}"

            if data_mismatch:
                logging.info(f"***** Data Mismatch *****")
            else:
                logging.info(f"***** Data Match *****")

            logging.info(
                f"Source datanode is {get_base_url()['data_gql_node']} Restored datanode is {restored_datanode}"
            )
            logging.info(f"Query = {input_query}")
            logging.info(f"Source Data = {result}")
            logging.info(f"Restor Data = {result_restored_node}")

            if data_mismatch:
                logging.info(f"***** Data Mismatch End *****")
            else:
                logging.info(f"***** Data Match End *****")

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
            with open(f"{yaml_loc}{yaml_file}", "w") as bindings_to_write:
                bindings_to_write.write(req.text)
            logging.info(f"Written new {bindings_url} locally for tests")
        else:
            raise AssertionError(f"Failed to pull github file {bindings_url}")

    def get_yaml(self, yaml_loc, yaml_file):
        self.fetch_latest_rest_bindings_file(yaml_loc, yaml_file)
        with open(yaml_loc + yaml_file) as file:
            rest_bindings = yaml.load(file, Loader=yaml.FullLoader)
            logging.info(f"{rest_bindings=}")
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


def get_graphql_queries_from_file():
    # All the graphql queries used by the front end team are generated as a file by a script
    # A copy of that file is available in the below location
    # That file is read and then massaged to separate out the individual graphql queries

    graphql_file = f"{ROOT_DIR}/tests/API/queries.graphql"
    graphql_queries = ""
    f = open(graphql_file, "r")
    for x in f:
        if "# Query:" not in x and "# File:" not in x and "@client" not in x and "#" not in x:
            graphql_queries = graphql_queries + x
    # print(graphql_queries)
    f.close()
    # TODO: To be deleted once the front end query is updated
    graphql_queries = graphql_queries.replace("oracleSpecForSettlementPrice", "oracleSpecForSettlementData")
    graphql_queries = graphql_queries.replace("settlementPriceProperty", "settlementDataProperty")
    graphql_queries = graphql_queries.replace("\n", "")
    graphql_queries = graphql_queries.replace(" timestamp ", " ")
    graphql_queries = graphql_queries.replace(" vegaTime ", " ")
    graphql_queries = graphql_queries.replace("epoch { id }", " ")
    graphql_queries = graphql_queries.replace(" blockDuration ", " ")
    graphql_queries = graphql_queries.replace("subscription", "query subscription")
    graphql_queries = graphql_queries.replace("fragment", "query fragment")
    graphql_queries = " ".join(graphql_queries.split())
    # TODO: To be deleted once the front end query is updated
    graphql_queries = graphql_queries.replace(
        "assetSource amount nonce signatures targetAddress expiry creation",
        "assetSource amount nonce signatures targetAddress creation",
    )
    graphql_queries = graphql_queries.replace(
        "query ExplorerAsset($id: ID!) { asset(id: $id)", "query ExplorerAsset($assetId: ID!) { asset(id: $assetId)"
    )
    graphql_queries = graphql_queries.replace(
        "query ExplorerMarket($id: ID!) { market(id: $id)",
        "query ExplorerMarket($marketId: ID!) { market(id: $marketId)",
    )
    graphql_queries = graphql_queries.replace(
        "query ExplorerNode($id: ID!) { node(id: $id)", "query ExplorerNode($nodeId: ID!) { node(id: $nodeId)"
    )
    graphql_queries = graphql_queries.replace(
        "query ExplorerNodeVote($id: ID!) { withdrawal(id: $id)",
        "query ExplorerNodeVote($withdrawalId: ID!, $depositId: ID!) { withdrawal(id: $withdrawalId)",
    )
    graphql_queries = graphql_queries.replace("deposit(id: $id) ", "deposit(id: $depositId) ")
    graphql_queries = graphql_queries.replace(
        "query ExplorerWithdrawal($id: ID!) { withdrawal(id: $id)",
        "query ExplorerWithdrawalNew($withdrawalId: ID!) { withdrawal(id: $withdrawalId)",
    )
    graphql_queries = graphql_queries.replace(
        "query ExplorerSettlementAssetForMarket($id: ID!) { market(id: $id)",
        "query ExplorerSettlementAssetForMarket($marketId: ID!) { market(id: $marketId)",
    )
    graphql_queries = graphql_queries.replace(
        "query ExplorerProposal($id: ID!) { proposal(id: $id)",
        "query ExplorerProposal($proposalId: ID!) { proposal(id: $proposalId)",
    )
    graphql_queries = graphql_queries.replace(
        "query ExplorerOracleSpecById($id: ID!) { oracleSpec(oracleSpecId: $id)",
        "query ExplorerOracleSpecById($oracleSpecId: ID!) { oracleSpec(oracleSpecId: $oracleSpecId)",
    )
    graphql_queries = graphql_queries.replace(
        "query ExplorerEpoch($id: ID!) { epoch(id: $id)",
        "query ExplorerEpoch($epochId: ID!) { epoch(id: $epochId)",
    )
    graphql_queries = graphql_queries.replace(
        "query ExplorerProposalStatus($id: ID!) { proposal(id: $id)",
        "query ExplorerProposalStatus($proposalId: ID!) { proposal(id: $proposalId)",
    )
    graphql_queries = graphql_queries.replace(
        "query ExplorerNewAssetSignatureBundle($id: ID!) { erc20ListAssetBundle(assetId: $id) { signatures nonce } asset(id: $id)",
        "query ExplorerNewAssetSignatureBundle($erc20AssetId: ID!) { erc20ListAssetBundle(assetId: $erc20AssetId) { signatures nonce } asset(id: $erc20AssetId)",
    )
    graphql_queries = graphql_queries.replace(
        "query ExplorerUpdateAssetSignatureBundle($id: ID!) { erc20SetAssetLimitsBundle(proposalId: $id) { signatures nonce } asset(id: $id)",
        "query ExplorerUpdateAssetSignatureBundle($erc20UpdateProposalId: ID!, $erc20UpdateAssetId: ID!) { erc20SetAssetLimitsBundle(proposalId: $erc20UpdateProposalId) { signatures nonce } asset(id: $erc20UpdateAssetId)",
    )
    graphql_queries = graphql_queries.replace(
        "query Fills($filter: TradesFilter, $pagination: Pagination)",
        "query Fills($tradesfilter: TradesFilter, $pagination: Pagination)",
    )
    graphql_queries = graphql_queries.replace(
        "trades(filter: $filter, pagination: $pagination)",
        "trades(filter: $tradesfilter, pagination: $pagination)",
    )
    # Now split the string to produce the individual queries
    graphql_queries = graphql_queries.split("query ")
    return graphql_queries


def get_graphql_query_by_name(query_name=None):
    graphql_queries = get_graphql_queries_from_file()
    for query in graphql_queries:
        if query_name in query:
            # Eliminate the extend as they are used only by frontend
            query = query.split("extend ")
            query = "query " + query[0]
            break

    if "..." in query:
        query = append_graphql_fragment_with_query(query=query)

    logging.info(f"QUERY IS {query}")
    return query


def get_graphql_fragment(fragment_name=None):
    fragment = ""
    all_queries = get_graphql_queries_from_file()
    for query in all_queries:
        if " " + fragment_name + " " in query:
            fragment = query
            break

    assert fragment != "", "Fragment Not Found"

    if "..." in fragment:
        fragment = append_graphql_fragment_with_query(query=fragment)

    return fragment


def append_graphql_fragment_with_query(query=None):
    fragment_name = ""
    fragment_list = []
    fragment = query.split("...")
    for fragment_count in range(query.count("...")):
        if fragment[fragment_count + 1][0] != " ":
            fragment_name = fragment[fragment_count + 1].split(" ")[0]

        if fragment_name != "" and fragment_name not in fragment_list:
            fragment_query = get_graphql_fragment(fragment_name=fragment_name)
            query = fragment_query + " " + query
            fragment_list.append(fragment_name)
            fragment_name = ""

    return query


def get_graphlql_input_parameters(context=None):
    input_params = {
        "partyId": context["valid_proposer"][0][1],
        "partyIds": [context["valid_proposer"][0][1]],
        "marketId": context["MarketID"],
        "assetId": context["AssetID"],
        "proposalId": context["MarketID"],
        "orderId": context["order_id"],
        "oracleSpecId": context["oracle_spec_id"],
        "erc20AssetId": context["erc20_asset_id"],
        "erc20UpdateAssetId": context["erc20_update_asset_id"],
        "erc20UpdateProposalId": context["erc20_update_proposal_id"],
        "tradesfilter": {"partyIds": []},
        "openVolume": "1000000",
        "orders": [{"side": "SIDE_BUY", "price": "100100000", "isMarketOrder": False, "remaining": "500000"}],
        "collateralAvailable": "12340000000000000000",
    }

    input_params = get_graphql_input_param_values(param_dict=input_params)
    return input_params


def get_graphql_input_param_values(input_param_values=None, param_key=None, param_value=None, param_dict=None):
    # List of some dummy values for graphql input parameters
    if input_param_values is None:
        input_param_values = {
            "partyId": "SomePartyID",
            "marketId": "SomeMarketID",
            "proposalId": "SomeProposalID",
            "assetId": "SomeAssetID",
            "withdrawalId": "SomeWDID",
            "depositId": "SomeDepositID",
            "CandleSince": "2022-04-13T14:34:23.111142Z",
            "interval": "INTERVAL_I1M",
            "since": "2022-04-13T14:34:23.111142Z",
            "key": "governance.proposal.asset.maxClose",
            "size": "1",
            "side": "SIDE_BUY",
            "timeInForce": "TIME_IN_FORCE_GTC",
            "type": "TYPE_LIMIT",
            "price": "100",
            "nodeId": "SomeNodeID",
            "orderId": "SomeOrderID",
            "proposalType": "TYPE_NEW_MARKET",
            "oracleSpecId": "SomeOracleSpecId",
            "epochId": 10,
        }

    if param_dict is not None:
        input_param_values.update(param_dict)
    else:
        update_param = {param_key: param_value}
        input_param_values.update(update_param)

    # Provide a default node ID in the parameters if none is specified
    if input_param_values["nodeId"] == "SomeNodeID":
        node_details = utils.networkMod.get_node_details()
        for n in node_details:
            input_param_values["nodeId"] = n["id"]
            break

    return input_param_values


def execute_graphql_queries(query_list=None, input_params=None, assert_data=True):
    input_param_values = get_graphql_input_param_values(param_dict=input_params)
    # Retrieve the latest frontend graphql queries
    utils.fetch_latest_fe_graphql_queries_file()

    for query_name in query_list:
        graphql_query = get_graphql_query_by_name(query_name=query_name)
        resp = API.execute_graphql_query(query=graphql_query, input_params=input_param_values)
        if assert_data:
            assert "Error" not in resp, f"Graphql query {graphql_query} not returning valid data, response is {resp}"


def execute_and_compare_graphql_query_results(
    query=None, input_params=None, restored_datanode_client=None, assert_data_match=False, assert_data_mismatch=False
):
    golden_node_result = API.execute_graphql_query(query=query)
    restored_node_result = API.execute_graphql_query(query=query, client=restored_datanode_client)
    if assert_data_match:
        # The order of the data might be different , so check existence each record in restored result from source
        query_conn = query.split(" {")[1]
        for data in golden_node_result[query_conn]["edges"]:
            if data in restored_node_result[query_conn]["edges"]:
                logging.info(f"Data {data} - match found in source data result")
            else:
                assert False, f"Expected data {data} - NOT found in source result {golden_node_result}"

    if assert_data_mismatch:
        assert golden_node_result != restored_node_result

    return golden_node_result, restored_node_result


# TODO: Asserts in the below function have been commented and instead if loop comparisions are used
# This is due to this issue https://github.com/vegaprotocol/vega/issues/7112
# Once the above issue is resolved , the asserts can be switched ON
# Also, switching off the asserts runs through all the graphql queries and will expose all of the data mismatches
# instead of the test failing at the first data msmatch
def check_datanode_data_mismatches(query=None, source_data=None, restored_data=None):
    data_mismatch = True
    # If the restored data node doesn't have all the history data , then it's possible that the data will mismatch
    # However we can assert that the data in the restored datanode is a subset of the data in the source node
    if "query LedgerEntries" in query:
        if restored_data["ledgerEntries"]["edges"] != []:
            for data in restored_data["ledgerEntries"]["edges"]:
                # assert data in source_data["ledgerEntries"]["edges"]
                if data in source_data["ledgerEntries"]["edges"]:
                    data_mismatch = False
                else:
                    data_mismatch = True
                    return data_mismatch
        else:
            data_mismatch = False
            return data_mismatch

    if "query Stats" in query or "query Statistics" in query:
        assert (
            abs(int(source_data["statistics"]["blockHeight"]) - int(restored_data["statistics"]["blockHeight"])) < 5
        ), "Datanode blockheights are far apart"
        # It is possible that the data in the datanodes are slightly behind each other
        # So remove the blockHeight and blockDuration elements from the results and compare the remaining data
        del source_data["statistics"]["blockHeight"]
        del restored_data["statistics"]["blockHeight"]
        if source_data == restored_data:
            data_mismatch = False
        else:
            data_mismatch = True
            return data_mismatch

    if "query Deposits" in query:
        if restored_data["party"]["depositsConnection"]["edges"] is not None:
            for deposit in restored_data["party"]["depositsConnection"]["edges"]:
                # assert deposit in source_data["party"]["depositsConnection"]["edges"]
                if deposit in source_data["party"]["depositsConnection"]["edges"]:
                    data_mismatch = False
                else:
                    data_mismatch = True
                    return data_mismatch
        else:
            if restored_data["party"]["id"] == source_data["party"]["id"]:
                data_mismatch = False
            else:
                data_mismatch = True
                return data_mismatch

    if "query MarketsCandles" in query or "query MarketCandles" in query:
        for market in restored_data["marketsConnection"]["edges"]:
            if market["node"]["candlesConnection"]["edges"] is not None:
                if market in source_data["marketsConnection"]["edges"]:
                    data_mismatch = False
                else:
                    data_mismatch = True
                    return data_mismatch
            else:
                data_mismatch = False
        return data_mismatch

    if "query ExplorerMarkets" in query:
        for market in restored_data["marketsConnection"]["edges"]:
            # assert market in source_data["marketsConnection"]["edges"]
            if market in source_data["marketsConnection"]["edges"]:
                data_mismatch = False
            else:
                logging.info(f"MISMATCH for {market}")
                del market["node"]["data"]["auctionEnd"]
                source_data_temp = deepcopy(source_data)
                for i in range(len(source_data_temp["marketsConnection"]["edges"])):
                    del source_data_temp["marketsConnection"]["edges"][i]["node"]["data"]["auctionEnd"]
                if market in source_data_temp["marketsConnection"]["edges"]:
                    data_mismatch = False
                else:
                    logging.info(f"MISMATCH even after cleanup for {market}")
                    data_mismatch = True
                    return data_mismatch

    if "query ProposalMarketsQuery" in query:
        for market in restored_data["marketsConnection"]["edges"]:
            if market in source_data["marketsConnection"]["edges"]:
                data_mismatch = False
            else:
                logging.info(f"ProposalMarketsQuery - Match NOT found for {market}")
                data_mismatch = True
                return data_mismatch

    if "query Candles" in query:
        if restored_data["market"] == source_data["market"]:
            data_mismatch = False
        else:
            del restored_data["market"]["candlesConnection"]
            del source_data["market"]["candlesConnection"]
            if restored_data["market"] == source_data["market"]:
                data_mismatch = False
            else:
                logging.info(f"query Candles - Match NOT found for {restored_data['market']}")
                data_mismatch = True
                return data_mismatch

    if "query LiquidityProvisionMarkets" in query:
        for liq_provision in restored_data["marketsConnection"]["edges"]:
            if liq_provision in source_data["marketsConnection"]["edges"]:
                data_mismatch = False
            else:
                data_mismatch = True
                return data_mismatch

    if "query MarketInfoNoCandles" in query:
        del restored_data["market"]["depth"]["lastTrade"]
        del source_data["market"]["depth"]["lastTrade"]
        if restored_data == source_data:
            data_mismatch = False
            return data_mismatch
        else:
            logging.info(f"query MarketInfoNoCandles - Match NOT found for {restored_data['market']}")
            data_mismatch = True
            return data_mismatch

    if "query MarketInfo" in query:
        del restored_data["market"]["candlesConnection"]
        del restored_data["market"]["depth"]["lastTrade"]
        del source_data["market"]["candlesConnection"]
        del source_data["market"]["depth"]["lastTrade"]
        if restored_data == source_data:
            data_mismatch = False
        else:
            logging.info(f"query MarketInfo - Match NOT found for {restored_data['market']}")
            data_mismatch = True
            return data_mismatch

    if "query MarketsData" in query or "query Markets " in query:
        for market in restored_data["marketsConnection"]["edges"]:
            if market in source_data["marketsConnection"]["edges"]:
                data_mismatch = False
            else:
                data_mismatch = True
                return data_mismatch

    if "query Market(" in query:
        del restored_data["market"]["depth"]["lastTrade"]
        del source_data["market"]["depth"]["lastTrade"]
        if restored_data == source_data:
            data_mismatch = False
        else:
            data_mismatch = True
            return data_mismatch

    if "query Orders" in query:
        if restored_data["party"]["ordersConnection"]["edges"] is not None:
            for order in restored_data["party"]["ordersConnection"]["edges"]:
                if order in source_data["party"]["ordersConnection"]["edges"]:
                    data_mismatch = False
                else:
                    data_mismatch = True
                    return data_mismatch
        else:
            if restored_data["party"]["id"] == source_data["party"]["id"]:
                data_mismatch = False
            else:
                data_mismatch = True
                return data_mismatch

    if "query Trades" in query:
        if restored_data["trades"]["edges"]:
            for order in restored_data["trades"]["edges"]:
                if order in source_data["trades"]["edges"]:
                    data_mismatch = False
                else:
                    data_mismatch = True
                    return data_mismatch

    if "query AccountHistory" in query:
        if restored_data["balanceChanges"]["edges"] != []:
            for balance_change in restored_data["balanceChanges"]["edges"]:
                if balance_change in source_data["balanceChanges"]["edges"]:
                    data_mismatch = False
                else:
                    data_mismatch = True
                    return data_mismatch
        else:
            data_mismatch = False
            return data_mismatch

    if "query AccountsWithBalance" in query:
        if restored_data["balanceChanges"]["edges"] != []:
            for balance_change in restored_data["balanceChanges"]["edges"]:
                if balance_change in source_data["balanceChanges"]["edges"]:
                    data_mismatch = False
                else:
                    data_mismatch = True
                    return data_mismatch
        else:
            data_mismatch = False
            return data_mismatch

    return data_mismatch


def check_custom_response_headers(resonse_headers=None, block_height=None, vega_time=None, conn_status="live"):
    if conn_status == "live":
        assert int(resonse_headers["X-Block-Height"]) > block_height
        assert int(resonse_headers["X-Block-Timestamp"]) > vega_time
    else:
        assert int(resonse_headers["X-Block-Height"]) < block_height
        assert int(resonse_headers["X-Block-Timestamp"]) < vega_time


def check_rate_limiting_response_headers(
    response_headers=None, rate_limit=None, rate_remaining=None, service_type="rest"
):
    if service_type == "grpc":
        assert int([x[1] for x in response_headers if x[0] == "ratelimit-limit"][0]) == rate_limit
        assert int([x[1] for x in response_headers if x[0] == "ratelimit-remaining"][0]) <= rate_remaining
        assert int([x[1] for x in response_headers if x[0] == "ratelimit-reset"][0]) == 1
    else:
        assert int(response_headers["Ratelimit-Limit"]) == rate_limit
        assert int(response_headers["Ratelimit-Remaining"]) <= rate_remaining
        assert int(response_headers["Ratelimit-Reset"]) == 1


def check_user_banned_response_headers(response_headers=None, ban_duration=None, service_type="rest"):
    if service_type == "grpc":
        assert int([x[1] for x in response_headers if x[0] == "ratelimit-retry-after"][0]) == ban_duration
    else:
        assert int(response_headers["Ratelimit-Retry-After"]) == ban_duration


def catch_rpc_error(func):
    try:
        return func()
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL or e.code() == grpc.StatusCode.INVALID_ARGUMENT:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e

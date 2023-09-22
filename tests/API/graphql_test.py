import json
import logging

import requests
from settings import *
from modules.utils import utils
from modules.apiMod import apiMod

from gql import Client, gql
from gql.transport.aiohttp import AIOHTTPTransport
import settings

parties_query = "query Parties {partiesConnection {edges {node {id}}}}"
parties_accounts_query = (
    "query PartiesAccount {partiesConnection {edges {node {id accountsConnection {edges {node {type}}}}}}}"
)
assets_query = "query Assets {assetsConnection {edges {node {id}}}}"
markets_query = "query Markets {marketsConnection {edges {node {id}}}}"
transfer_query = "query Transfers {transfersConnection {edges {node {id}}}}"
stop_orders_query = """query AllStopOrders{
  stopOrders  {
    edges {
      node {
        id
        ocoLinkId
        expiryStrategy
        triggerDirection
        status
        partyId
        marketId
        trigger {
          ...on StopOrderPrice {
            price
          }
          ...on StopOrderTrailingPercentOffset {
            trailingPercentOffset
          }
        }
        submission {
          marketId
          price
          size
          side
          timeInForce
          type
          reference
          postOnly
          reduceOnly
          icebergOrder {
            peakSize
            minimumVisibleSize
            reservedRemaining
          }
        }
      }
    }
  }
}"""
data_sources_query = """query OracleDataSpecs {oracleSpecsConnection {
    edges {
      node {
        dataSourceSpec {
          spec {
            id
            status
          }
        }
      }
    }
  }
}"""
data_source_query = """query OracleSpec {
  oracleSpec (oracleSpecId: "oracleSpecId_value") {
    dataSourceSpec {
      spec {
        id
        status
      }
    }
  }
}"""


def test_Assets():
    """
    Checks that assets graphQl schema
    has the correct structure.
    """
    query = """{
        assets {
          id
          name
          symbol
          quantum
          source {
            ... on BuiltinAsset {
              maxFaucetAmountMint
            }
            ... on ERC20 {
              contractAddress
            }
          }
          decimals
        }
    }
    """

    r = requests.post(get_base_url()["data_gql_node"], json={"query": query})
    json_data = json.loads(r.text)
    # print(json_data)
    for asset in json_data["data"].get("assets"):
        if asset:
            assert "id" in asset, asset
            assert "name" in asset, asset
            assert "symbol" in asset, asset
            assert "totalSupply" in asset, asset
            assert "decimals" in asset, asset
            assert "quantum" in asset, asset
            if "contractAddress" not in asset["source"]:
                assert "maxFaucetAmountMint" in asset["source"], asset
        else:
            assert False, "No assets from GraphQL query"


def test_graphql_front_end_queries(context, input_params=None, restored_datanode=None, assert_queries=True):
    try:
        utils.fetch_latest_fe_graphql_queries_file()
    except Exception:
        assert False, "Failed to fetch latest graphql queries file"

    graphql_queries = apiMod.get_graphql_queries_from_file()
    total_queries = 0
    total_queries_run = 0
    total_successful_queries = 0
    total_fragments = 0
    total_subscriptions = 0
    total_queries_skipped = 0
    failing_queries = {}

    if input_params is None:
        input_params = apiMod.get_graphql_input_param_values()

    client = apiMod.API.get_graphql_client(url=get_base_url()["data_gql_node"])

    restored_client = None
    if restored_datanode is not None:
        restored_client = apiMod.API.get_graphql_client(url=restored_datanode)
        # Since we are comparing data across datanodes, wait for a fresh epoch to start
        # Else if the test overlaps across different epochs, then the data retrieved from the datanodes will not match
        utils.pause_until_new_epoch()

    for query in graphql_queries:
        if query == "":
            continue
        # Eliminate the extend as they are used only by frontend
        query = query.split("extend ")
        query = " ".join(query[0].split())
        run_query = True
        total_queries += 1

        # Do not run subscriptions for now and fragments can't be run on their own - so exclude
        if "subscription" in query:
            run_query = False
            total_subscriptions += 1
            logging.info(f"Subscription = {query}")
        elif "fragment" in query:
            run_query = False
            total_fragments += 1
        else:
            query = "query " + query

        # Skipping the Erc20Approval and AssetListBundle queries as they are run elsewhere
        queries_to_exclude = [
            "Erc20Approval",
            "AssetListBundle",
            "ExplorerNodeVote",
            "ExplorerWithdrawal",
            "WithdrawalApproval",
        ]
        if run_query and any(x in query for x in queries_to_exclude):
            total_queries_skipped += 1
            run_query = False
            logging.info(f" Query NOt RUN = {query}")

        if "..." in query:
            settings.context["graphql_fragments"] = []
            query = apiMod.append_graphql_fragment_with_query(query=query)

        if run_query:
            total_queries_run += 1
            logging.info(f"Start ********************")
            logging.info(f"Query to be Run - {query}")

            if "subscription" in query:
                apiMod.API.execute_graphql_subscription(subscription=query)
            else:
                resp = apiMod.API.execute_graphql_query(
                    query=query,
                    input_params=input_params,
                    restored_datanode=restored_datanode,
                    client=client,
                    restored_client=restored_client,
                )

            if "Error - " not in resp:
                # Query ran successfully and returned data
                total_successful_queries += 1
            else:
                # Query did not run - error returned - Investigate
                logging.info(f"ERROR - Req is = {query}")
                logging.info(f"ERROR - Response is {resp}")
                failing_queries["FailingQuery-" + str(total_queries_run)] = query
                failing_queries["FailingQueryResp-" + str(total_queries_run)] = resp

    logging.info(f"Total Number of Queries = {total_queries}")
    logging.info(f"Total Number of Fragments = {total_fragments}")
    logging.info(f"Total Number of Subscriptions = {total_subscriptions}")
    logging.info(f"Total Number of Queries that can be RUN = {total_queries - total_fragments}")
    logging.info(f"Total Number of Queries Run = {total_queries_run}")
    logging.info(f"Total Number of Queries Returning data = {total_successful_queries}")
    logging.info(f"Total Number of Queries Skipped = {total_queries_skipped}")
    logging.info(f"Total Number of Queries NOT Run = {total_queries - total_fragments - total_queries_run}")

    if len(failing_queries) > 0:
        logging.info(f"Failing queries and responses are : {failing_queries}")
    if assert_queries:
        assert total_queries_run == total_successful_queries, (
            f"Totals don't match, queries run {total_queries_run}, "
            f"queries successfully returning data {total_successful_queries}, Failing queries are {failing_queries}"
        )


def test_gql_query_new():
    # Select your transport with a defined url endpoint
    transport = AIOHTTPTransport(url=get_base_url()["data_gql_node"])

    # Create a GraphQL client using the defined transport
    client = Client(transport=transport, fetch_schema_from_transport=False)

    # Provide a GraphQL query
    query = gql(
        """{
            assets {
              id
              name
              symbol
              quantum
              source {
                ... on BuiltinAsset {
                  maxFaucetAmountMint
                }
                ... on ERC20 {
                  contractAddress
                }
              }
              decimals
            }
        }
        """
    )

    params = {
        "interval": "INTERVAL_I1M",
        "since": "2022-04-13T14:34:23.111142Z",
        "partyId": "fb0e607b75f65f58695a41d340fc2919933842e0f787f2ce9a06a4c81174408c",
    }

    params = utils.get_graphql_input_param_values()
    query = gql(
        """ query Orders($partyId: ID!, $pagination: Pagination) {
                  party(id: $partyId) {
                    id
                    ordersConnection(pagination: $pagination) {
                      edges {
                        node {
                          id
                          side
                          size
                        }
                        cursor
                      }
                      pageInfo {
                        startCursor
                        endCursor
                        hasNextPage
                        hasPreviousPage
                      }
                    }
                  }
                }
                """
    )

    # Execute the query on the transport
    result = client.execute(query, variable_values=params)
    logging.info(f"Query Result with new library is {result}")
    print(result)


def test_gql_subscription_new():
    from gql.transport.websockets import WebsocketsTransport

    transport = WebsocketsTransport(url=get_base_url()["data_gql_node_wss"])

    client = Client(
        transport=transport,
        fetch_schema_from_transport=True,
    )

    query = gql(
        """
        subscription  {
              marketsData(marketIds: ["1841b2126eb06a75af603e841f2c75d20f30f321eb9f33427e652e377ce05d1a"]) {
                    marketId
                    markPrice
                    midPrice
              }
            }
    """
    )

    for result in client.subscribe(query):
        logging.info(f"Results from subscription is {result}")
        print(result)

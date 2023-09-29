import asyncio
from datetime import datetime
import time
import uuid
import zipfile
import glob

import pytest
from modules.networkMod import networkMod
from modules.networkMod.networkMod import HistorySegments
from modules.rewardMod import rewardMod
from modules.govMod import governMod
from modules.oraclesMod import oracleMod
from modules.teamsMod import teamsMod
from modules.vegacapsule import network
from modules.vegacapsule.network import Network
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from tests.API.graphql_test import *
import settings
from concurrent.futures import ThreadPoolExecutor
from toxiproxy import Toxiproxy
from modules.orderMod import ordersMod
import urllib.parse


api = apiMod.get_api()
selectors = None
rest_base_url = None
core_rest_base_url = None


@pytest.fixture(scope="module", autouse=True)
def dehistory_test_setup(context, pull_selectors):
    # Add 2 nodes as at the start so that there are adequate ipfs peers and the datanode ipfs network is robust
    dn_from_block_zero_1 = networkMod.add_datanode(context=context)
    dn_from_block_zero_2 = networkMod.add_datanode(context=context)

    # Retrieve the current block height to calculate expected number of history segments
    stats = networkMod.get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)

    # Retrieve the network param to calculate the expected number of history segments
    dehistory_snapshot_interval = int(networkMod.return_network_param("snapshot.interval.length"))

    # If the network has just been started , then there won't be enough / any history segments in the datanode
    # In that case wait for at least 10 history segments to be created and then continue with the test
    if curr_block_height < dehistory_snapshot_interval * 10:
        utils.pause_for_n_blocks((dehistory_snapshot_interval * 10) - curr_block_height)
    # Set the epoch length to be slightly longer so that all graphql tests finish within an epoch
    # Else if the tests overlap across different epochs, then the data retrieved from the datanodes will not match
    governMod.param_change(context, keyChange="validators.epoch.length", valChange="30s")
    global selectors
    global rest_base_url
    global core_rest_base_url
    selectors = pull_selectors
    rest_base_url = get_base_url()["data_rest_url"]
    core_rest_base_url = get_base_url()["core_rest_url"]


@pytest.fixture(scope="function", autouse=True)
def datanode_test_setup(context, clean_up_restored_datanodes):
    logging.info("Nothing to do here!!!")
    yield
    now = datetime.now()
    # Remove the nodes after each test
    for node in Network.list_nodes("full"):
        if node.get_name() in context["restored_datanodes"]:
            Network.remove_node(
                node=node,
                datanode_backup_dir="restored_datanode_backup/"
                + context["current_test_name"]
                + "_"
                + now.strftime("%m_%d_%Y_%H_%M_%S")
                + "/"
                + node.get_name(),
            )
            logging.info(f"Full node removed {node.get_name()}")
    context["restored_datanodes"] = []
    context["failed_datanodes"] = []

    # Once the nodes are removed, wait for the golden node to produce a new history segment
    utils.wait_for_new_snapshot()
    # Cancel the stop orders if any
    ordersMod.cancel_all_stop_orders()


@pytest.mark.full
@pytest.mark.network_history
def test_datanode_list_history_segments(context):
    """
    To ensure that new nodes joining the network have access to all historical data; nodes must be able to have access
    to and synchronise all historical data across the network without having to replay the full chain (0076-DANO-003)
    """
    # Retrieve the current block height to calculate expected number of history segments
    stats = networkMod.get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)

    # Retrieve the network param to calculate the expected number of history segments
    dehistory_snapshot_interval = int(networkMod.return_network_param("snapshot.interval.length"))

    # Calculate expected number of history segments
    count_of_history_segments_expected = int(curr_block_height / dehistory_snapshot_interval)

    all_history_found = False
    # Retrieve all history segments for a node
    for n in Network.list_nodes(mode="full"):
        datanode_home = n.get_datanode_home()
        logging.info(f"Data Node Home path is {datanode_home}")
        # Retrieve active peers for the data node
        active_peers = networkMod.get_active_peers_for_node(datanode_home=datanode_home)
        logging.info(f"Active peers for datanode {active_peers}")
        # Retrieve all history segments for the data node
        history_segments = network.vega_commands.datanode_decentralised_history_list_history_segments(
            node_home=datanode_home
        )
        # Check if all history segments are available without a break
        logging.info(f"History Segments retrieved are {history_segments}")
        # Assert if the number history segments retrieved matches the expected count
        # Its possible that the latest histroy segments isn't produced yet - so we may see one less history segment
        if count_of_history_segments_expected - history_segments.count("id:") <= 1:
            assert (
                count_of_history_segments_expected - history_segments.count("id:") <= 1
            ), f"Count of history segments don't match, expected {count_of_history_segments_expected}, retrieved {history_segments.count('id:')}"
            assert (
                count_of_history_segments_expected - history_segments.count("previous segment id:") <= 1
            ), f"Count of history segments don't match, expected {count_of_history_segments_expected}, retrieved {history_segments.count('previous segment id:')}"
            logging.info(f"Found the golden data node with all history segments.")
            all_history_found = True
            break

    assert all_history_found, f"All history segments for the network NOT found"


@pytest.mark.full
@pytest.mark.network_history
def test_datanode_fetch_history_segments_into_datanode(context):
    """
    Historical data must be available to load into the datanode and must not be dependent on any centralized entity.
    (0076-DANO-005)
    """
    # To troubleshoot - print history segments of all data nodes available
    networkMod.get_history_segments_of_all_datanodes()

    # Retrieve and store the network param for calculations
    dehistory_snapshot_interval = int(networkMod.return_network_param("snapshot.interval.length"))

    # Get a sample history segment from the golden node
    hist_seg_to_fetch_from = get_history_segment_to_fetch()

    # Retrieve some arbitrary number of blocks for the purpose of the test
    count_of_block_to_fetch = 4 * dehistory_snapshot_interval

    # Add a new data node
    new_datanode = networkMod.add_datanode(context=context)
    datanode_home = new_datanode.get_datanode_home()

    # List of history segments in new datanode
    history_segments = network.vega_commands.datanode_decentralised_history_list_history_segments(
        node_home=datanode_home
    )

    # Fetch i.e. download history segments into the datanode
    history_fetched = network.vega_commands.datanode_decentralised_history_fetch_history_segments(
        node_home=datanode_home, history_segment=hist_seg_to_fetch_from, block_count=count_of_block_to_fetch
    )

    logging.info(f"History Fetched into datanode {history_fetched}")
    # Verify if the history segments are downloaded / stored correctly
    assert f"finished fetching history, {count_of_block_to_fetch} blocks retrieved" in history_fetched
    assert hist_seg_to_fetch_from in history_fetched


def test_datanode_fetch_invalid_history_segments_into_datanode(context):
    # Retrieve and store the network param for calculations
    dehistory_snapshot_interval = int(networkMod.return_network_param("snapshot.interval.length"))

    # Get a sample history segment from the golden node
    hist_seg_to_fetch_from = "QmQracbu28pi44Cn5JN1eKahMyoy1AYuLiBXDwYj4W1AE8"

    # Retrieve some arbitrary number of blocks for the purpose of the test
    count_of_block_to_fetch = 4 * dehistory_snapshot_interval

    new_datanode = networkMod.add_datanode(context=context, datanode_start_block="FROM_INVALID_SEGMENT")
    datanode_home = new_datanode.get_datanode_home()

    # List of history segments in new datanode
    history_segments = network.vega_commands.datanode_decentralised_history_list_history_segments(
        node_home=datanode_home
    )

    # Fetch i.e. download history segments into the datanode
    history_fetched = network.vega_commands.datanode_decentralised_history_fetch_history_segments(
        node_home=datanode_home, history_segment=hist_seg_to_fetch_from, block_count=count_of_block_to_fetch
    )

    logging.info(f"History Fetched into datanode {history_fetched}")
    # Verify if the history segments are downloaded / stored correctly
    assert f"finished fetching history, {count_of_block_to_fetch} blocks retrieved" in history_fetched
    assert hist_seg_to_fetch_from in history_fetched

    # Stop and remove node
    Network.remove_node(new_datanode, NETWORK_HOME_PATH)


@pytest.mark.full
@pytest.mark.network_history
def test_datanode_restore_from_dehistory(context, market, proposer):
    """
    A datanode restored from decentralised history for a given block span must match exactly the state of a datanode
    that has the same block span of data created by consuming events. (0076-DANO-012)
    As the network produces more blocks the data should be stored correctly in the data-node after a data-node is
    restored from decentralized history.
    For example: Start a data-node from a given history segment for a known block height, ensure the datanode
    continues to update from that block onwards. (0076-DANO-007)
    It should not be necessary to restore the full history (i.e. from genesis block) to be able to process new blocks.
    Restoring just the most recent history segment should be sufficient for the node to process new blocks. (0076-DANO-006)
    No data is duplicated as the core emits events when catching up to the later block height.
    For example: Starting a core node at block height less than the data-node block height must result in
    no duplicated data (0076-DANO-008)
    When queried via the APIs a node restored from decentralized history should return identical results to a node
    with the same block span which has been populated by event consumption. project front end dApps. (0076-DANO-022)
    """
    # To troubleshoot - print history segments of all data nodes available
    networkMod.get_history_segments_of_all_datanodes()

    # Retrieve an order from the system to pass as input param for the graphql tests - any valid order id is good
    context["order_id"] = marketsTrading.GetOrdersByMarket(context["MarketID"])[0]["id"]

    # Add a new data node with the corresponding core vega node to start from block 0
    dn_from_block_zero = networkMod.add_datanode(context=context)

    # Add a new data node from latest history segment with corresponding core vega node to start from block zero
    dn_from_latest_core_block_zero = networkMod.add_datanode(context=context, datanode_start_block="FROM_LATEST")

    # Add a new data node from latest history segment with corresponding core vega to start from slightly old snapshot
    dn_from_latest_core_old_snapshot = networkMod.add_datanode(
        context=context, datanode_start_block="FROM_LATEST", core_node_start_block="FROM_OLD_SNAPSHOT"
    )

    # Now that we have all the different variations of datanodes up and running
    # Identify and get the golden datanode detiails
    golden_datanode_index, golden_datanode_home = networkMod.get_source_datanode_details()

    # TODO: Remove the below when the below issue has been resolved
    #  https://github.com/vegaprotocol/vegacapsule/issues/382
    networkMod.remove_failed_datanodes()

    # Now , retrieve the history segment of these nodes and compare them against the golden node
    datanode_hist_segment_count = {}
    for n in Network.list_nodes(mode="full"):
        hist_segment = networkMod.get_history_segments_from_node(datanode_home=n.get_datanode_home())
        golden_node_hist_segment = networkMod.get_history_segments_from_node(
            golden_node=True, datanode_home=golden_datanode_home
        )
        # Now compare the history segments of the restored datanode against the golden node
        networkMod.compare_history_segments_across_nodes(
            source_hist_segments=golden_node_hist_segment, target_hist_segments=hist_segment
        )
        # Check that the block height of the restored node is close to the block height of golden node
        networkMod.compare_block_heights_across_datanodes(restored_datanode=n, block_height_tolerance=50)
        datanode_hist_segment_count[n.get_name()] = len(hist_segment.history_segments)

    # Now create some data / transactions in the network
    astsMod.create_asset(context=context)
    marketsTrading.traders(context=context, count=2, deposit=True, update_balance=True, new_trader_set=True)
    governMod.market(context=context)
    context["oracle_spec_id"] = marketsTrading.get_product(market_id=context["MarketID"])[
        "dataSourceSpecForSettlementData"
    ]["id"]

    # Create a new erc20 asset for the erc20ListAssetBundle and ExplorerUpdateAssetSignatureBundle graphql to return meaningful data
    erc20_asset = astsMod.create_listed_asset(proposer=proposer)
    erc20_updated_asset = astsMod.create_listed_updated_asset(proposer=proposer)
    context["erc20_asset_id"] = erc20_asset.id
    context["erc20_update_asset_id"] = erc20_updated_asset.id
    context["erc20_update_proposal_id"] = erc20_updated_asset.current_proposal.id

    # Place an order for a trader , for the stop order to be successful
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=960,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )

    # Place a stop order for the trader so that the stop orders related graphql queries return valid data
    stop_ord_ref, stop_ord_id = ordersMod.stop_order_submit(
        market_id=context["MarketID"],
        price=1300,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce="FOK",
        expire_in_secs=300,
        rises_above_price=None,
        falls_below_price=None,
        post_only=False,
        reduce_only=True,
    )
    context["stop_order_id"] = stop_ord_id[0]

    # Create a new referral program
    update_referral_program = governMod.CreateReferralProgram()
    update_referral_program.propose(proposer)
    context["referral_program_id"] = update_referral_program.id

    referral_set = teamsMod.ReferralSet(referer=proposer, referee=context["traders"][0])
    referral_set.create_referral_code()
    context["referral_code"] = referral_set.referral_set_id

    input_params = apiMod.get_graphlql_input_parameters(context=context)

    # Let the network run for a while and create some more history segments
    dehistory_snapshot_interval = int(networkMod.return_network_param("snapshot.interval.length"))
    time.sleep(dehistory_snapshot_interval * 3)

    # Call the test to run all the existing frontend graphql queries for all the restored datanodes
    for n in Network.list_nodes(mode="full"):
        restored_dn_url = settings.get_restored_datanode_url(datanode_index=n.get_index())
        # Before running the graphql tests , compare the database row counts and table hashes
        utils.get_database_row_count_and_table_hash(
            golden_dn_index=golden_datanode_index, restored_dn_index=n.get_index()
        )
        test_graphql_front_end_queries(
            context=context, input_params=input_params, restored_datanode=restored_dn_url, assert_queries=False
        )

    # Now , retrieve the history segment of these nodes and compare them against the golden node
    for n in Network.list_nodes(mode="full"):
        hist_segment = networkMod.get_history_segments_from_node(datanode_home=n.get_datanode_home())
        golden_node_hist_segment = networkMod.get_history_segments_from_node(
            golden_node=True, datanode_home=golden_datanode_home
        )
        # Now compare the history segments of the restored datanode against the golden node
        networkMod.compare_history_segments_across_nodes(
            source_hist_segments=golden_node_hist_segment, target_hist_segments=hist_segment
        )
        # Check that the block height of the restored node is close to the block height of golden node
        networkMod.compare_block_heights_across_datanodes(restored_datanode=n, block_height_tolerance=50)
        assert len(hist_segment.history_segments) > datanode_hist_segment_count[n.get_name()]

    # To troubleshoot - print history segments of all data nodes available
    logging.info("Printing history segment at end of test.")
    networkMod.get_history_segments_of_all_datanodes()


@pytest.mark.full
@pytest.mark.network_history
def test_datanode_restore_where_core_block_greater_than_datanode_block(context):
    """
    Starting a core node at block height greater than the data-nodes block height must result in an error
    and a refusal to start (0076-DANO-014)
    """
    # Add a new data node from block 0 with corresponding core vega node to start from latest snapshot
    # meaning the core node starts at a greater height than the data node
    dn_from_block_zero_core_latest_snapshot = Network.add_node(mode="full")
    context["restored_datanodes"].append(dn_from_block_zero_core_latest_snapshot.get_name())
    dn_from_block_zero_core_latest_snapshot.start(snapshot="statesync")
    networkMod.wait_for_datanode_to_start(
        datanode_home=dn_from_block_zero_core_latest_snapshot.get_datanode_home(),
        wait=90,
        expect_failure=True,
        failure_message="couldn't connect to datanode",
    )


@pytest.mark.full
@pytest.mark.network_history
def test_datanode_restore_failure_and_datanode_will_not_start(context):
    """
    If a data-node snapshot fails during the restore the process, it should error
    and the node(s) won't start (0076-DANO-009)
    """
    # Add a new data node from an invalid history segment
    invalid_history_segment = "QmdyEP2Jk5DJRyQDJfsGQ3tLuBiTLnUKToR4UxKwJXg6b7"
    dn_from_invalid_history_segment = Network.add_node(mode="full")
    context["restored_datanodes"].append(dn_from_invalid_history_segment.get_name())
    networkMod.update_datanode_configs(
        datanode=dn_from_invalid_history_segment, to_segment=invalid_history_segment, fetch_timeout="1m0s"
    )
    # Now try and start the datanode
    dn_from_invalid_history_segment.start()
    # Data node will not come up as its trying to start from an invalid history segment id
    networkMod.wait_for_datanode_to_start(
        datanode_home=dn_from_invalid_history_segment.get_datanode_home(),
        wait=90,
        expect_failure=True,
        failure_message="couldn't connect to datanode",
    )


@pytest.mark.full
@pytest.mark.network_history
def test_datanode_history_segments_are_deterministic(context):
    """
    For a given block span, a datanode history segment must be identical across all dat-nodes in the network that are
    using the recommended hardware and OS versions (0076-DANO-010)
    History segments for the same block span must always match across the network, regardless of whether the
    producing node was itself restored from decentralized history or not. (0076-DANO-011)
    """
    # To troubleshoot - print history segments of all data nodes available
    networkMod.get_history_segments_of_all_datanodes()

    # Retrieve and store the network param for calculations
    dehistory_snapshot_interval = int(networkMod.return_network_param("snapshot.interval.length"))

    # Create a data node without dehistory and let it replay the whole chain
    new_datanode = networkMod.add_datanode(context=context)
    new_datanode_home = new_datanode.get_datanode_home()

    # Create another data node from dehistory using latest segment and let it begin processing new blocks
    new_dehistory_datanode = networkMod.add_datanode(context=context, datanode_start_block="FROM_LATEST")
    new_dehistory_datanode_home = new_dehistory_datanode.get_datanode_home()

    # Next retrieve the history segments golden node and other nodes created above
    new_datanode_history_segments = networkMod.get_history_segments_from_node(datanode_home=new_datanode_home)
    new_dehistory_history_segments = networkMod.get_history_segments_from_node(
        datanode_home=new_dehistory_datanode_home
    )
    logging.info(f"Dehistory datanode history segments - {new_dehistory_history_segments}")

    # Identify and get the golden datanode detiails and its history segments
    golden_datanode_index, golden_datanode_home = networkMod.get_source_datanode_details()
    golden_node_history_segments = networkMod.get_history_segments_from_node(
        golden_node=True, datanode_home=golden_datanode_home
    )

    # Now compare the history segments of the 2 datanodes against the golden node
    networkMod.compare_history_segments_across_nodes(
        source_hist_segments=golden_node_history_segments, target_hist_segments=new_datanode_history_segments
    )

    networkMod.compare_history_segments_across_nodes(
        source_hist_segments=golden_node_history_segments, target_hist_segments=new_dehistory_history_segments
    )

    # Count the number of history segments returned by the data nodes
    # to compare later and make sure they have increased i.e. the data nodes keep generating more history segments
    count_hist_segments_golden_node = len(golden_node_history_segments.history_segments)
    count_hist_segments_new_datanode = len(new_datanode_history_segments.history_segments)
    count_hist_segments_dehistory_datanode = len(new_dehistory_history_segments.history_segments)
    logging.info(
        f"Count of hist segments - Goldennode Count {count_hist_segments_golden_node}, "
        f"New Datanode {count_hist_segments_new_datanode}, "
        f"New Dehistory Datanode {count_hist_segments_dehistory_datanode}"
    )

    # Now create some transactions and then test and see if the history segments are the same
    astsMod.create_asset(context=context)
    marketsTrading.traders(context=context, count=2, deposit=True, update_balance=True, new_trader_set=True)
    governMod.market(context=context)

    # Now wait for at least a couple of new snapshots to be produced after the data has been created
    utils.pause_for_n_blocks(n_blocks=5 * dehistory_snapshot_interval)

    # Now that some data and snapshots has been created, compare the history segments and ensure they are the same
    new_datanode_history_segments = networkMod.get_history_segments_from_node(datanode_home=new_datanode_home)
    new_dehistory_history_segments = networkMod.get_history_segments_from_node(
        datanode_home=new_dehistory_datanode_home
    )
    logging.info(f"Dehistory datanode history segments after - {new_dehistory_history_segments}")

    # Identify and get the golden datanode detiails
    golden_datanode_index, golden_datanode_home = networkMod.get_source_datanode_details()
    golden_node_history_segments = networkMod.get_history_segments_from_node(
        golden_node=True, datanode_home=golden_datanode_home
    )

    logging.info(
        f"Count of hist segments after - Goldennode Count {count_hist_segments_golden_node}, "
        f"New Datanode {count_hist_segments_new_datanode}, "
        f"New Dehistory Datanode {count_hist_segments_dehistory_datanode}"
    )

    # Check and ensure all data nodes have generated history segments since we last checked
    assert len(golden_node_history_segments.history_segments) > count_hist_segments_golden_node
    assert len(new_datanode_history_segments.history_segments) > count_hist_segments_new_datanode
    assert len(new_dehistory_history_segments.history_segments) > count_hist_segments_dehistory_datanode

    # Now compare the history segments of the 2 datanodes against the golden node
    networkMod.compare_history_segments_across_nodes(
        source_hist_segments=golden_node_history_segments, target_hist_segments=new_datanode_history_segments
    )

    networkMod.compare_history_segments_across_nodes(
        source_hist_segments=golden_node_history_segments, target_hist_segments=new_dehistory_history_segments
    )


def get_history_segment_to_fetch():
    # Retrieve history segments from golden node
    history_segments = networkMod.get_datanode_list_of_all_history_segments()
    logging.info(f"Hist segments are {history_segments}")
    hist_segment_count = len(history_segments["segments"])
    # Grab a random history segment to fetch
    hist_seg_to_fetch = history_segments["segments"][hist_segment_count - 4]["historySegmentId"]
    logging.info(f"Hist Segment to fetch {hist_seg_to_fetch}")
    return hist_seg_to_fetch


@pytest.mark.asyncio
@pytest.mark.full
@pytest.mark.network_history
async def test_nodes_can_subscribe_for_event_bus(context):
    """
    The event bus stream is available from validators, non validators and the DataNode (0076-DANO-017)
    """
    _executor = ThreadPoolExecutor(2)
    node_event_stream = await asyncio.get_event_loop().run_in_executor(_executor, utils.core_event_bus_sub)
    data_event_stream = await asyncio.get_event_loop().run_in_executor(_executor, utils.data_event_bus_sub)

    node_passed = utils.check_can_read_from_stream(node_event_stream)
    data_passed = utils.check_can_read_from_stream(data_event_stream)

    assert node_passed and data_passed


@pytest.mark.full
@pytest.mark.network_history
def test_core_nodes_can_only_subscribe_for_event_bus():
    """
    The validator node will only accept requests for event bus subscriptions.
    All other API subscription requests will be invalid. (0076-DANO-016)
    """
    # The gRPC service only exposes the ObserveEventBus method.
    # As a direct result of this, we are testing this via the REST endpoints
    # which are exposed automatically via the gRPC rest bindings.
    observe_urls = [
        "/stream/accounts",
        "/stream/orders",
        "/stream/positions",
        "/stream/markets/depth",
        "/stream/markets/depth/updates",
        "/stream/markets/data",
        "/stream/candle/data",
        "/stream/votes",
        "/stream/trades",
        "/stream/margin/levels",
        "/stream/rewards",
        "/stream/governance",
        "/stream/delegations",
        "/stream/ledger/movements",
        "/stream/liquidity-provisions",
    ]

    event_bus_url = "/stream/event/bus"

    data_observe_url = api_v2_url + event_bus_url
    core_observe_url = event_bus_url

    # The event bus URL should work with both the data-node and core
    resp = api.get_rest(rest_base_url, [data_observe_url], stream=True)
    assert resp.status_code == 200

    resp = api.get_rest(core_rest_base_url, [core_observe_url], stream=True)
    assert resp.status_code == 200

    # But for the rest of them, we should get a not found on core
    for url in observe_urls:
        resp = api.get_rest(core_rest_base_url, [url], stream=True)
        assert resp.status_code == 404, f"{url} found on core"


@pytest.mark.datanode_loop
def test_add_node_in_loop(context):
    """
    This test will work when the below issue is resolved
    https://github.com/vegaprotocol/vegacapsule/issues/382
    """
    for i in range(5):
        datanode = networkMod.add_datanode(
            context=context, datanode_start_block="FROM_LATEST", core_node_start_block="FROM_OLD_SNAPSHOT"
        )
        logging.info(f"Datanode created is {i} {datanode.get_name()}")
        if i == 3:
            datanode_to_remove = datanode.get_name()
            logging.info(f"Datanode to be removed {datanode_to_remove}")

    # Now remove the datanode
    for node in Network.list_nodes("full"):
        if node.get_name() == datanode_to_remove:
            Network.remove_node(node=node)
            logging.info(f"Full node removed {node.get_name()}")

    # Now try and add another datanode
    datanode = networkMod.add_datanode(
        context=context, datanode_start_block="FROM_LATEST", core_node_start_block="FROM_OLD_SNAPSHOT"
    )
    logging.info(f"Datanode added after removing a node is  {datanode.get_name()}")


@pytest.mark.datanode_disconnection
@pytest.mark.full
@pytest.mark.network_history
def test_datanode_disconnection(context):
    """
    Nodes must be able to start processing new blocks having loaded the only the most recent history (0076-DANO-023)
    The DataNode must be able to handle brief network outages and disconnects from the vega node (0076-DANO-015)
    If a DataNode loses connection to a Vega node if will attempt to reconnect and if the cached data received from the
    Vega node is enough to continue working it can resume being a DataNode. (0076-DANO-019)
    The DataNode must provide its current block height and connection status on responses to client requests
    so the client can determine whether or not the data is stale. (0076-DANO-021)
    """
    curr_block_height = int(networkMod.get_api_statistics().statistics.block_height)
    curr_vega_time = int(networkMod.get_vega_time())
    logging.info(f"Vega Time is {curr_vega_time}")

    # First create a new datanode from latest dehistory
    datanode = networkMod.add_datanode(
        context=context, datanode_start_block="FROM_LATEST", core_node_start_block="FROM_OLD_SNAPSHOT"
    )

    restored_datanode_graphql_url = settings.get_restored_datanode_url(
        datanode_index=datanode.get_index(), service_type="graphql"
    )
    restored_datanode_rest_url = settings.get_restored_datanode_url(
        datanode_index=datanode.get_index(), service_type="rest"
    )
    restored_datanode_client = apiMod.API.get_graphql_client(url=restored_datanode_graphql_url)
    queries_list = [parties_query, assets_query, markets_query]

    # Check and ensure that the data in both the data nodes are in sync
    for query in queries_list:
        apiMod.execute_and_compare_graphql_query_results(
            query=query, restored_datanode_client=restored_datanode_client, assert_data_match=True
        )
        gql_response_headers = restored_datanode_client.transport.__getattribute__("response_headers")
        logging.info(f"graphQL Response headers are {gql_response_headers}")
        apiMod.check_custom_response_headers(
            resonse_headers=gql_response_headers,
            block_height=curr_block_height,
            vega_time=curr_vega_time,
            conn_status="live",
        )

    rest_result = api.get_rest(rest_base_url=restored_datanode_rest_url, urls=["/api/v2/assets"])
    logging.info(f"rest Response headers are {rest_result.headers}")
    apiMod.check_custom_response_headers(
        resonse_headers=rest_result.headers,
        block_height=curr_block_height,
        vega_time=curr_vega_time,
        conn_status="live",
    )

    # Now that the datanodes are in sync , disconnect the new datanode
    server = Toxiproxy()
    proxy = server.get_proxy("datanode-proxy-" + str(datanode.get_index()))
    proxy.disable()

    # Create some transactions / data
    astsMod.create_asset(context=context, asset_name=f"DeHist_AssetID_{uuid.uuid4()}")
    marketsTrading.traders(context=context, count=2, deposit=True, update_balance=True, new_trader_set=True)
    governMod.market(context=context, create_new=True)

    utils.pause_until_new_epoch()
    curr_block_height = int(networkMod.get_api_statistics().statistics.block_height)
    curr_vega_time = int(networkMod.get_vega_time())
    logging.info(f"Vega Time is {curr_vega_time}")

    # Now check that the data in the data nodes are out of sync as the connection has been broken
    for query in queries_list:
        apiMod.execute_and_compare_graphql_query_results(
            query=query,
            restored_datanode_client=restored_datanode_client,
            assert_data_mismatch=True,
        )
        gql_response_headers = restored_datanode_client.transport.__getattribute__("response_headers")
        logging.info(f"graphQL Response headers are {gql_response_headers}")
        apiMod.check_custom_response_headers(
            resonse_headers=gql_response_headers,
            block_height=curr_block_height,
            vega_time=curr_vega_time,
            conn_status="stale",
        )

    rest_result = api.get_rest(rest_base_url=restored_datanode_rest_url, urls=["/api/v2/assets"])
    logging.info(f"rest Response headers are {rest_result.headers}")
    apiMod.check_custom_response_headers(
        resonse_headers=rest_result.headers,
        block_height=curr_block_height,
        vega_time=curr_vega_time,
        conn_status="stale",
    )

    # Now, re enable the connection between the datanode and core
    proxy.enable()

    # Wait for an epoch for the datanode to catch up
    utils.pause_until_new_epoch()

    curr_block_height = int(networkMod.get_api_statistics().statistics.block_height)
    curr_vega_time = int(networkMod.get_vega_time())
    logging.info(f"Vega Time is {curr_vega_time}")

    # Now wait for a couple of blocks for the restored datanode to go ahead for the golden node
    utils.pause_for_n_blocks(n_blocks=2)

    # Now check if the data in the datanodes are in sync
    for query in queries_list:
        apiMod.execute_and_compare_graphql_query_results(
            query=query, restored_datanode_client=restored_datanode_client, assert_data_match=True
        )
        gql_response_headers = restored_datanode_client.transport.__getattribute__("response_headers")
        logging.info(f"graphQL Response headers are {gql_response_headers}")
        apiMod.check_custom_response_headers(
            resonse_headers=gql_response_headers,
            block_height=curr_block_height,
            vega_time=curr_vega_time,
            conn_status="live",
        )

    rest_result = api.get_rest(rest_base_url=restored_datanode_rest_url, urls=["/api/v2/assets"])
    logging.info(f"rest Response headers are {rest_result.headers}")
    apiMod.check_custom_response_headers(
        resonse_headers=rest_result.headers,
        block_height=curr_block_height,
        vega_time=curr_vega_time,
        conn_status="live",
    )


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/7529")
@pytest.mark.datanode_data_retention
@pytest.mark.full
@pytest.mark.network_history
def test_datanode_data_retention_policies(context):
    """
    Lite nodes should have enough state to provide the current state of: Assets, Parties, Accounts, Balances,
    Live Orders, Network Limits, Nodes, Delegations, Markets, Margin Levels, Network Parameters, Positions,
    Liquidity Provisions (0076-DANO-026)
    Standard nodes should retain data in accordance with the configured data retention policy (0076-DANO-027)
    Archival nodes should retain all data from the height at which they joined the network (0076-DANO-028)
    """

    # Create a new lite datanode and check the retention policies
    datanode_lite = networkMod.add_datanode(
        context=context,
        datanode_start_block="FROM_LATEST",
        core_node_start_block="FROM_OLD_SNAPSHOT",
        datanode_type="minimal",
        retention_period="1 day",
    )

    # The lite datanode node should have lite retention policies applied i.e. 1 day
    utils.check_datanode_data_retention_config_against_data_retention_policies(
        datanode_index=datanode_lite.get_index(), datanode_type="minimal"
    )

    # Now update the data retention policy to 2 minutes for testing purposes
    # Else we will have to wait for 1 day for the data to be deleted
    utils.update_database_data_retention_policy(
        datanode_index=datanode_lite.get_index(), data_retention_period="2 minutes"
    )

    # Create some transactions / data
    astsMod.create_asset(context=context, asset_name=f"DeHist_AssetID_{uuid.uuid4()}")
    marketsTrading.traders(context=context, count=2, deposit=True, update_balance=True, new_trader_set=True)
    governMod.market(context=context, create_new=True)

    # Check and ensure data is available in the history tables
    golden_datanode_index, golden_datanode_home = networkMod.get_source_datanode_details()
    utils.check_datanode_history_tables_row_count(
        golden_dn_index=golden_datanode_index, restored_dn_index=datanode_lite.get_index(), zero_row_count=False
    )

    # Wait for the data retention period - 2+1 mins in this case
    time.sleep(60 * 3)

    # Manually trigger the database data retention job to run
    utils.trigger_database_data_retention_job(datanode_index=datanode_lite.get_index())

    # Now check if the data has been deleted form the history tables
    utils.check_datanode_history_tables_row_count(
        golden_dn_index=golden_datanode_index, restored_dn_index=datanode_lite.get_index(), zero_row_count=True
    )

    # Now that the data has been purged from the history tables , check if the datanodes are in sync
    # by checking if the history segments produced by the golden and restored nodes are the same
    golden_node_list_of_hist_segments = networkMod.get_datanode_list_of_all_history_segments()
    restored_node_list_of_hist_segments = datanode_lite.get_list_of_all_history_segments()

    # Now compare the history segments of the restored datanode against the golden node
    networkMod.compare_history_segments_across_nodes(
        source_hist_segments=HistorySegments(golden_datanode_home, golden_node_list_of_hist_segments),
        target_hist_segments=HistorySegments("", restored_node_list_of_hist_segments),
    )

    # The golden node should have standard data retention policies applied
    utils.check_datanode_data_retention_config_against_data_retention_policies(
        datanode_index=golden_datanode_index, datanode_type="conservative"
    )

    # Create an archive node and make sure no retention policies are applied
    datanode_archive = networkMod.add_datanode(
        context=context,
        datanode_start_block="FROM_LATEST",
        core_node_start_block="FROM_OLD_SNAPSHOT",
        datanode_type="archive",
        retention_period="forever",
    )

    # The archive datanode node should not have retention policies applied i.e. forever
    utils.check_datanode_data_retention_config_against_data_retention_policies(
        datanode_index=datanode_archive.get_index(), datanode_type="archive"
    )


@pytest.mark.datanode_disconnect_history
@pytest.mark.full
@pytest.mark.network_history
def test_datanode_start_stop_restart_from_network_history(context):
    """
    Nodes that have been temporarily disconnected from the network should be able to load the missed history
    to get back up to the current network height (or most recently produced history) and then be able to start
    processing new blocks (0076-DANO-024)

    It must be possible to fetch history from the network whilst the node processes new blocks.
    So for example, if setting up a new Archive node, the node can keep up to date with the network whilst
    retrieving history all the way back to the first block. Once this is done the node should be able to reconcile
    the fetched history with that produced whilst the history was being retrieved such that the node will have a
    full history from the first block all the way to the networks current height. (0076-DANO-025)
    """
    # Retrieve the network param to calculate the expected number of history segments
    dehistory_snapshot_interval = int(networkMod.return_network_param("snapshot.interval.length"))

    # Identify and get the golden datanode details
    golden_datanode_index, golden_datanode_home = networkMod.get_source_datanode_details()

    # First create a new datanode from latest network history
    restored_datanode = networkMod.add_datanode(
        context=context, datanode_start_block="FROM_LATEST", core_node_start_block="FROM_OLD_SNAPSHOT"
    )

    restored_datanode_graphql_url = settings.get_restored_datanode_url(
        datanode_index=restored_datanode.get_index(), service_type="graphql"
    )

    restored_datanode_client = apiMod.API.get_graphql_client(url=restored_datanode_graphql_url)
    queries_list = [parties_query, assets_query, markets_query]

    # Check and ensure that the data in both the data nodes are in sync
    for query in queries_list:
        apiMod.execute_and_compare_graphql_query_results(
            query=query, restored_datanode_client=restored_datanode_client, assert_data_match=True
        )

    networkMod.compare_block_heights_across_datanodes(restored_datanode=restored_datanode, block_height_tolerance=50)

    # Now that the datanodes are in sync,disconnect the restored datanode so that it starts to fall behind
    server = Toxiproxy()
    proxy = server.get_proxy("datanode-proxy-" + str(restored_datanode.get_index()))
    proxy.disable()

    # Create some transactions / data
    astsMod.create_asset(context=context, asset_name="NetworkHist_AssetID")
    marketsTrading.traders(context=context, count=2, deposit=True, update_balance=True, new_trader_set=True)
    governMod.market(context=context, prefix="NetworkHist_MarketID", create_new=True)

    utils.pause_until_new_epoch()
    curr_block_height = int(networkMod.get_api_statistics().statistics.block_height)

    # Now check that the data in the data nodes are out of sync as the connection has been broken
    for query in queries_list:
        apiMod.execute_and_compare_graphql_query_results(
            query=query,
            restored_datanode_client=restored_datanode_client,
            assert_data_mismatch=True,
        )

    # Let the golden node produce some additional history segments
    utils.pause_for_n_blocks(dehistory_snapshot_interval * 3)

    restored_node_block_height_before = int(restored_datanode.statistics(as_json=True).get("blockHeight"))
    restored_node_hist_segment_count_before = len(restored_datanode.get_list_of_all_history_segments()["segments"])

    # Now that the golden node has produced some history segments and the restored datanode has been stalled
    # Fetch the newly created history segments into the restored datanode
    latest_hist_segment_to_fetch = latest_hist_segment_to_fetch = networkMod.get_latest_history_segment_from_peers(
        datanode_home=golden_datanode_home
    )
    history_fetched = network.vega_commands.datanode_decentralised_history_fetch_history_segments(
        node_home=restored_datanode.get_datanode_home(), history_segment=latest_hist_segment_to_fetch, block_count=10000
    )
    restored_node_block_height_after = int(restored_datanode.statistics(as_json=True).get("blockHeight"))
    restored_node_hist_segment_count_after = len(restored_datanode.get_list_of_all_history_segments()["segments"])

    # Assert that the restored datanode is processing new blocks when fetching network history in the background
    assert (
        restored_node_block_height_after > restored_node_block_height_before
    ), f"Data node not processing new blocks when fetching network history in background Initial Block {restored_node_block_height_before} and After Block {restored_node_block_height_after}"

    # Check that the history segment from golden node are fetched into the restored node
    assert (
        restored_node_hist_segment_count_after > restored_node_hist_segment_count_before
    ), f"History segments not fetched properly, expect {restored_node_hist_segment_count_after} > {restored_node_hist_segment_count_before}"

    # Now stop the datanode and load the fetched history segments
    restored_datanode.stop()
    # Wait for a couple of epochs for the datanode to be fully stopped
    utils.pause_until_new_epoch(no_epochs=2)

    history_load_status = network.vega_commands.datanode_decentralised_load_fetched_history_into_database(
        node_home=restored_datanode.get_datanode_home(), wipe_on_startup=False
    )

    # Update datanode config to preserve postgres data
    networkMod.update_datanode_configs(datanode=restored_datanode, wipe_on_startup=False)

    # Now, re enable the connection between the datanode and core
    proxy.enable()

    # Now start the datanode and let both the nodes run for some time , then check if they are in sync
    networkMod.restart_and_wait_for_datanode(datanode=restored_datanode)

    # Wait for another history segment to be produced
    utils.pause_for_n_blocks(dehistory_snapshot_interval)

    # Since we are stopping / starting datanode, there is a good chance that the datanode client connection that we
    # created in the beginning of this test is broken / no longer valid - so create a new datanode connection
    restored_datanode_client = apiMod.API.get_graphql_client(url=restored_datanode_graphql_url)

    # Now check if the data in the datanodes are in sync
    for query in queries_list:
        apiMod.execute_and_compare_graphql_query_results(
            query=query, restored_datanode_client=restored_datanode_client, assert_data_match=True
        )

    networkMod.compare_block_heights_across_datanodes(restored_datanode=restored_datanode, block_height_tolerance=50)

    golden_node_list_of_hist_segments = networkMod.get_datanode_list_of_all_history_segments()
    restored_node_list_of_hist_segments = restored_datanode.get_list_of_all_history_segments()

    logging.info(f"Golden Node Segments   - {golden_node_list_of_hist_segments}")
    logging.info(f"Restored Node Segments - {restored_node_list_of_hist_segments}")

    # Now compare the history segments of the restored datanode against the golden node
    networkMod.compare_history_segments_across_nodes(
        source_hist_segments=HistorySegments(golden_datanode_home, golden_node_list_of_hist_segments),
        target_hist_segments=HistorySegments(restored_datanode, restored_node_list_of_hist_segments),
    )


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/8672")
@pytest.mark.datanode_core_datadiff
@pytest.mark.full
@pytest.mark.network_history
def test_datanode_compare_restored_datanode_data_against_core(context, market, asset, traders):
    """
    Data produced in the core snapshots aligns with the data-node data proving that what is returned by data-node
    matches core state at any given block height (0076-DANO-004)
    """
    # Create a new datanode from block zero
    datanode_from_block_zero = networkMod.add_datanode(context=context)

    # Create another datanode from the latest network history and core snapshot
    datanode_from_latest_snapshot = networkMod.add_datanode(
        context=context, datanode_start_block="FROM_LATEST", core_node_start_block="FROM_OLD_SNAPSHOT"
    )

    # Wait for the datanode to process some blocks and create a new snapshot before doing the data comparison
    utils.wait_for_new_snapshot()

    # Now that the two datanodes have been created
    # stop the core node as vegatools diff tool will only work if the node is stopped to access the snapshot
    # and then compare the restored datanode data against core by running the vegatools diff command
    datanode_from_block_zero.stop()

    # Now , run the vegatools diff command
    restored_datanode_grpc_url = settings.get_restored_datanode_url(
        datanode_index=datanode_from_latest_snapshot.get_index(), service_type="grpc"
    )
    datanode_diff_results = network.vega_commands.datanode_vegatools_database_compare(
        node_home=datanode_from_block_zero.get_vega_home(), datanode_url=restored_datanode_grpc_url
    )


@pytest.mark.full
@pytest.mark.network_history
def test_datanode_rate_limiting(context):
    """
    A client may, over a short period of time, make requests at a greater frequency than the limit as long as the
    average rate over a longer period of time is not exceeded. (0076-DANO-029)
    The extent to which clients may of 'burst' requests should also be capped and specified in the datanode
    configuration file (0076-DANO-030)
    Headers or metadata should be included in each API response indicating to the client what the limits are,
    and how close they currently are to exceeding them (0076-DANO-032)
    If limits are exceeded an API appropriate error response should be returned,
    containing similar headers or metadata (0076-DANO-033)
    If the rate of denied (due to rate limiting) requests subsequently exceed the same maximum rate/burst parameters
    the client should be banned (0076-DANO-034)
    The ban denies all access to the API for a configurable length of time (0076-DANO-035)
    For that time, any requests will receive an API appropriate error response indicating that
    they are banned (0076-DANO-036)
    The rate limit for the GraphQL API should be configurable separately from the gRPC API and it's REST wrapper
    since a single GraphQL request can trigger many internal gRPC requests (0076-DANO-037)
    Where one API makes use of another (e.g. GraphQL making use of gRPC), rate limits should be enforced only once,
    on the side that faces the client (0076-DANO-038)
    """
    # First create a new datanode from latest dehistory
    datanode = networkMod.add_datanode(
        context=context,
        datanode_start_block="FROM_LATEST",
        core_node_start_block="FROM_OLD_SNAPSHOT",
        enable_rate_limiting=True,
    )

    restored_datanode_graphql_url = settings.get_restored_datanode_url(
        datanode_index=datanode.get_index(), service_type="graphql"
    )
    restored_datanode_rest_url = settings.get_restored_datanode_url(
        datanode_index=datanode.get_index(), service_type="rest"
    )
    restored_datanode_client = apiMod.API.get_graphql_client(url=restored_datanode_graphql_url)

    # Check and assert the datanode rate limiting config
    networkMod.check_datanode_rate_limiting_config(datanode=datanode)
    datanode_config = datanode.read_datanode_config()

    # Run a graphql query and assert that the rate limit headers are returned
    apiMod.execute_and_compare_graphql_query_results(
        query=parties_query, restored_datanode_client=restored_datanode_client, assert_data_match=True
    )
    gql_response_headers = restored_datanode_client.transport.__getattribute__("response_headers")
    logging.info(f"graphQL Response headers are {gql_response_headers}")

    apiMod.check_rate_limiting_response_headers(
        response_headers=gql_response_headers,
        rate_limit=int(datanode_config["Gateway"]["RateLimit"]["Rate"]),
        rate_remaining=int(datanode_config["Gateway"]["RateLimit"]["Burst"]),
        service_type="graphql",
    )

    # Run a rest api endpoint and assert that the rate limit headers are returned
    rest_result = api.get_rest(rest_base_url=restored_datanode_rest_url, urls=["/api/v2/assets"])
    logging.info(f"rest Response headers are {rest_result.headers}")

    apiMod.check_rate_limiting_response_headers(
        response_headers=rest_result.headers,
        rate_limit=int(datanode_config["API"]["RateLimit"]["Rate"]),
        rate_remaining=int(datanode_config["API"]["RateLimit"]["Burst"]),
        service_type="rest,",
    )

    # Run a gRPC endpoint and assert that the rate limit headers are returned
    grpc_response_code, grpc_response_headers = datanode.get_datanode_grpc_response_headers()
    logging.info(f"gRPC Response code is {grpc_response_code}")
    logging.info(f"gRPC Response headers are {grpc_response_headers}")
    apiMod.check_rate_limiting_response_headers(
        response_headers=grpc_response_headers,
        rate_limit=int(datanode_config["API"]["RateLimit"]["Rate"]),
        rate_remaining=int(datanode_config["API"]["RateLimit"]["Burst"]),
        service_type="grpc",
    )

    # REST endpoint
    # Try and exceed the rate limit BUT under the burst limit - this should be fine
    burst_rate = int(datanode_config["API"]["RateLimit"]["Burst"])
    for i in range(burst_rate - 10):
        rest_result = api.get_rest(rest_base_url=restored_datanode_rest_url, urls=["/api/v2/assets"])
        logging.info(f"rest Response headers are {rest_result.headers}")
        assert int(rest_result.status_code) == 200

    # Now pump in more requests and ensure that an error is returned as the rate limit has been exceeded
    for i in range(burst_rate * 10):
        rest_result = api.get_rest(rest_base_url=restored_datanode_rest_url, urls=["/api/v2/assets"])
        if int(rest_result.status_code) == 403:
            ban_start_timestamp = time.time()
            break
        if int(rest_result.status_code) == 429:
            assert int(rest_result.status_code) == 429
        else:
            logging.info(f"Status code is {rest_result.status_code} for {i}")

    assert int(rest_result.status_code) == 403
    # Now that the user has been banned - check that the ban duration is as per the config
    rest_requests_ban_duration_config = int(datanode_config["API"]["RateLimit"]["BanFor"][:-1])
    apiMod.check_user_banned_response_headers(
        response_headers=rest_result.headers,
        ban_duration=rest_requests_ban_duration_config,
        service_type="rest",
    )

    # Now check and make sure the ban is lifted after the ban duration has elapsed
    for i in range(rest_requests_ban_duration_config + 5):
        rest_result = api.get_rest(rest_base_url=restored_datanode_rest_url, urls=["/api/v2/assets"])
        if int(rest_result.status_code) == 200:
            ban_end_timestamp = time.time()
            break
        assert int(rest_result.status_code) == 429 or int(rest_result.status_code) == 403
        time.sleep(1)

    # Assert that the ban duration is correct - subject to a tolerance of 2 secs
    rest_actual_ban_duration = ban_end_timestamp - ban_start_timestamp
    assert abs(rest_actual_ban_duration - rest_requests_ban_duration_config) <= 2

    # graphQL endpoint
    burst_rate = int(datanode_config["Gateway"]["RateLimit"]["Burst"])
    for i in range(burst_rate - 10):
        _, gql_datanode_response = apiMod.execute_and_compare_graphql_query_results(
            query=parties_query, restored_datanode_client=restored_datanode_client, assert_data_match=False
        )
        assert "Error Status Code - " not in gql_datanode_response

    # Now pump in more requests and ensure that an error is returned as the rate limit has been exceeded
    for i in range(burst_rate * 5):
        _, gql_datanode_response = apiMod.execute_and_compare_graphql_query_results(
            query=parties_query, restored_datanode_client=restored_datanode_client, assert_data_match=False
        )
        if "Error Status Code - 403" in gql_datanode_response:
            ban_start_timestamp = time.time()
            break
        if "Error Status Code - 429" in gql_datanode_response:
            assert "Error Status Code - 429" in gql_datanode_response
        else:
            logging.info(f"graphql Status code is {gql_datanode_response} for {i}")

    assert "Error Status Code - 403" in gql_datanode_response
    # Now that the user has been banned - check that the ban duration is as per the config
    graphql_requests_ban_duration_config = int(datanode_config["Gateway"]["RateLimit"]["BanFor"][:-1])
    gql_response_headers = restored_datanode_client.transport.__getattribute__("response_headers")
    logging.info(f"graphql headers for 403 is {gql_response_headers}")
    for i in range(burst_rate):
        _, gql_datanode_response = apiMod.execute_and_compare_graphql_query_results(
            query=parties_query, restored_datanode_client=restored_datanode_client, assert_data_match=False
        )
        if "Error Status Code - 403" in gql_datanode_response:
            break
    gql_response_headers = restored_datanode_client.transport.__getattribute__("response_headers")
    logging.info(f"graphql headers for second 403 is {gql_response_headers}")
    # TODO: Below is not working - need to check
    # apiMod.check_user_banned_response_headers(response_headers=gql_response_headers,
    #                                           ban_duration=graphql_requests_ban_duration_config,
    #                                           service_type="graphql", )

    # Now make sure the ban is lifted
    for i in range(graphql_requests_ban_duration_config + 5):
        _, gql_datanode_response = apiMod.execute_and_compare_graphql_query_results(
            query=parties_query, restored_datanode_client=restored_datanode_client, assert_data_match=False
        )
        if "Error Status Code -" not in gql_datanode_response:
            ban_end_timestamp = time.time()
            break
        assert "Error Status Code - 429" in gql_datanode_response or "Error Status Code - 403" in gql_datanode_response
        time.sleep(1)

    # Assert that the ban duration is correct - subject to a tolerance of 2 secs
    graphql_actual_ban_duration = ban_end_timestamp - ban_start_timestamp
    assert abs(graphql_actual_ban_duration - graphql_requests_ban_duration_config) <= 2

    # gRPC endpoint
    # Try and exceed the rate limit BUT under the burst limit - this should be fine
    burst_rate = int(datanode_config["API"]["RateLimit"]["Burst"])
    for i in range(burst_rate - 10):
        grpc_response_code, grpc_response_headers = datanode.get_datanode_grpc_response_headers()
        assert "StatusCode.OK" in str(grpc_response_code)

    # Now pump in more requests and ensure that an error is returned as the rate limit has been exceeded
    for i in range(burst_rate * 5):
        grpc_response_code, grpc_response_headers = datanode.get_datanode_grpc_response_headers()
        if "StatusCode.PERMISSION_DENIED" in str(grpc_response_code):
            ban_start_timestamp = time.time()
            break
        if "StatusCode.RESOURCE_EXHAUSTED" in str(grpc_response_code):
            assert "StatusCode.RESOURCE_EXHAUSTED" in str(grpc_response_code)
        else:
            logging.info(f"gRPC Status code is {grpc_response_code} for {i}")

    assert "StatusCode.PERMISSION_DENIED" in str(grpc_response_code)
    # Now that the user has been banned - check that the ban duration is as per the config
    grpc_requests_ban_duration_config = int(datanode_config["API"]["RateLimit"]["BanFor"][:-1])
    apiMod.check_user_banned_response_headers(
        response_headers=grpc_response_headers,
        ban_duration=grpc_requests_ban_duration_config,
        service_type="grpc",
    )

    # Now check and make sure the ban is lifted after the ban duration has elapsed
    for i in range(grpc_requests_ban_duration_config + 5):
        grpc_response_code, grpc_response_headers = datanode.get_datanode_grpc_response_headers()
        if "StatusCode.OK" in str(grpc_response_code):
            ban_end_timestamp = time.time()
            break
        assert "StatusCode.PERMISSION_DENIED" in str(grpc_response_code) or "StatusCode.PERMISSION_DENIED" in str(
            grpc_response_code
        )
        time.sleep(1)

    # Assert that the ban duration is correct - subject to a tolerance of 2 secs
    grpc_actual_ban_duration = ban_end_timestamp - ban_start_timestamp
    assert abs(grpc_actual_ban_duration - grpc_requests_ban_duration_config) <= 2

    # Now make graphql request that spawn multiple gRPC requests - any nested graphql query will spawn multiple requests
    # In the below parties accounts graphql , first the system will issue a grpc request to get a list of parties
    # then iterate over that party list and get accounts for each of them
    # The code below proves that teh system allows the user to make the number of requests as per the burst config
    # without banning the user
    burst_rate = int(datanode_config["Gateway"]["RateLimit"]["Burst"])
    for i in range(burst_rate):
        _, gql_datanode_response = apiMod.execute_and_compare_graphql_query_results(
            query=parties_accounts_query, restored_datanode_client=restored_datanode_client, assert_data_match=False
        )
        assert "Error Status Code - " not in gql_datanode_response


@pytest.mark.full
@pytest.mark.network_history
def test_datanode_network_history_export_as_csv(context):
    """
    All network history retained by a node for a given block span and type must be downloadable in CSV format.(0076-DANO-040)
    """

    # First get the list of network history segment
    target_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.ListAllNetworkHistorySegments"]
    )

    response = api.get_rest(rest_base_url=rest_base_url, urls=[target_url])
    assert response.status_code == 200, f"get response code: {response.status_code}"
    as_json = response.json()

    # Pick up a network segment and retrieve the end block for the segment and the chain ID
    to_block = int(as_json["segments"][5]["toHeight"])
    chain_id = as_json["segments"][5]["chainId"]
    table_list = [
        "TABLE_BALANCES",
        "TABLE_BLOCKS",
        "TABLE_CHECKPOINTS",
        "TABLE_LEDGER",
        "TABLE_ORDERS",
        "TABLE_MARKET_DATA",
        "TABLE_POSITIONS",
        "TABLE_LIQUIDITY_PROVISIONS",
        "TABLE_MARKETS",
        "TABLE_DEPOSITS",
        "TABLE_WITHDRAWALS",
        "TABLE_BLOCKS",
        "TABLE_REWARDS",
    ]

    # Clean up the download directory to make sure there aren't any residual files from previous runs / aborted tests
    utils.clean_up_files(file_path=f"{NETWORK_HOME_PATH}/{chain_id}*.zip")
    utils.clean_up_files(file_path=f"{NETWORK_HOME_PATH}/{chain_id}*.csv")

    url = urllib.parse.urljoin(
        api_v2_url,
        selectors["datanode.api.v2.TradingDataService.ExportNetworkHistory"],
    )

    for table_name in table_list:
        if table_name == "TABLE_BLOCKS":
            from_block = int(as_json["segments"][5]["fromHeight"])
            total_blocks = to_block - from_block + 1
        else:
            from_block = 1

        target_url = url + f"?fromBlock={from_block}&toBlock={to_block}&table={table_name}"
        response = api.get_rest(rest_base_url=rest_base_url, urls=[target_url])
        assert response.status_code == 200, f"get response code: {response.status_code}"

        download_zip_file = response.headers["content-disposition"].split("=")[1]
        download_csv_file = download_zip_file.split(".")[0] + ".csv"

        with open(f"{NETWORK_HOME_PATH}/{download_zip_file}", "wb") as f:
            f.write(response.content)

        # Unzip the artifact
        with zipfile.ZipFile(f"{NETWORK_HOME_PATH}/{download_zip_file}", "r") as zip_ref:
            zip_ref.extractall(f"{NETWORK_HOME_PATH}")

        # Get the csv file name that's just been unzipped
        download_csv_file = glob.glob(f"{NETWORK_HOME_PATH}/*.csv")[0]

        # Count the total number of lines downloaded
        with open(download_csv_file, "r") as fp:
            line_count = len(fp.readlines())

        if table_name == "TABLE_BLOCKS":
            # Total number of lines should be equal to total number of blocks plus 1 to cater for the header line
            assert line_count == total_blocks + 1
        else:
            assert line_count > 0

        # Remove the zip file and clean up after ourselves
        utils.clean_up_files(file_path=f"{NETWORK_HOME_PATH}/{download_zip_file}")
        utils.clean_up_files(file_path=f"{download_csv_file}")


@pytest.mark.full
@pytest.mark.network_history
@pytest.mark.data_node_panic
def test_datanode_with_network_history_disabled(context):
    """
    Should be able to call network history related grpc end points to a datanode where network history is disabled
    """
    # First create a new datanode from latest network history but with network history disabled
    datanode = networkMod.add_datanode(
        context=context,
        enable_network_history=False,
    )

    # Generate and store the rest and gql urls for the new datanode
    datanode_rest_url = settings.get_restored_datanode_url(datanode_index=datanode.get_index(), service_type="rest")

    datanode_graphql_url = settings.get_restored_datanode_url(
        datanode_index=datanode.get_index(), service_type="graphql"
    )

    # Retrieve and store the block height to compare later in the test
    datanode_block_height = int(datanode.statistics().block_height)
    assets_target_url = selectors["datanode.api.v2.TradingDataService.ListAssets"]

    # Issue a rest call and ensure the call is successful
    rest_result = api.get_rest(rest_base_url=datanode_rest_url, urls=[assets_target_url])
    assert int(rest_result.status_code) == 200

    # Issue a resp call to network history related endpoint
    # Should return 500 as network history is disabled for this datanode
    network_history_target_url = selectors["datanode.api.v2.TradingDataService.GetNetworkHistoryStatus"]
    rest_result = api.get_rest(rest_base_url=datanode_rest_url, urls=[network_history_target_url])
    assert int(rest_result.status_code) == 500

    # Now issue a grpc call to a network history related grpc endpoint
    # Ensure that the network history not initialised error message is returned
    response = datanode.get_most_recent_history_segment()
    assert "network history service not initialised" in str(
        response.trailing_metadata()[0][1]
    ), "Expected error message not found."

    # Wait for a couple of blocks to be processed
    utils.pause_for_n_blocks(n_blocks=2)

    # Now that a network history related grpc end point has been executed, make other calls to the datanode
    # and make sure the datanode returns data meaning the datanode hasn't crashed and is up and running

    # First make a grpc call to a non network history related endpoint i.e. statistics end point
    curr_block_height = int(datanode.statistics().block_height)
    assert curr_block_height > datanode_block_height

    # Then make a rest call
    rest_result = api.get_rest(rest_base_url=datanode_rest_url, urls=[assets_target_url])
    assert int(rest_result.status_code) == 200

    # Then make a graphql call
    datanode_gql_client = apiMod.API.get_graphql_client(url=datanode_graphql_url)

    # Run a graphql query
    apiMod.execute_and_compare_graphql_query_results(
        query=parties_query, restored_datanode_client=datanode_gql_client, assert_data_match=True
    )


@pytest.mark.full
@pytest.mark.network_history
@pytest.mark.iceberg
@pytest.mark.stop_orders
def test_datanode_iceberg_and_stop_orders(context, market, traders):
    """
    All data pertaining to iceberg orders is saved and can be restored using the snapshot (0014-ORDT-035)
    API end points should be available to query initial peak size, minimum peak size, quantity,
    displayed quantity and remaining (0014-ORDT-036)
    Stop orders are saved and can be restored using the snapshot and will be triggered once the trigger conditions are met. (0014-ORDT-079)
    """
    # First create the iceberg order

    ord_ref, id = ordersMod.iceberg_order_submit(
        context,
        market=market,
        price=950,
        size=100,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
        expireInSecs=0,
        confirm_order=True,
        confirm_status=True,
        peak_size=10,
        minimum_visible_size=5,
        post_only=False,
        reduce_only=False,
    )

    # Now submit a stop order
    stop_ord_ref, stop_ord_id = ordersMod.stop_order_submit(
        falls_below=False,
        rises_above=True,
        market_id=market,
        price=980,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce="FOK",
        rises_above_price=980,
        falls_below_price=None,
        falls_below_expiry_strategy="Submit",
        confirm_datanode=True,
        confirm_status="Pending",
        post_only=False,
        reduce_only=True,
    )

    # Check that the status of the above stop order is PENDING
    ordersMod.check_stop_order_by_id_and_status(stop_order_id=stop_ord_id[0], status="Pending")

    # Then wait for a new snapshot to be created
    utils.wait_for_new_snapshot()

    # Then create a new datanode from latest network history
    datanode = networkMod.add_datanode(
        context=context,
        datanode_start_block="FROM_LATEST",
        core_node_start_block="FROM_OLD_SNAPSHOT",
        enable_rate_limiting=False,
    )

    # Then retrieve the iceberg order and check the details
    iceberg_order = datanode.get_datanode_order_by_ref(order_ref=ord_ref)
    logging.info(f"Retrieved iceberg order is {iceberg_order}")
    ordersMod.assert_iceberg_order_fields(iceberg_order=iceberg_order)

    # Check that the status of the stop order is still PENDING
    ordersMod.check_stop_order_by_id_and_status(stop_order_id=stop_ord_id[0], status="Pending")

    # Submit 2 orders to create a trade and move the price which will trigger the stop order
    ordersMod.limit_order_submit(
        context,
        market=market,
        size=10,
        price=990,
        side="Buy",
        trader=context["traders"][2],
        tforce="GTC",
    )

    ordersMod.limit_order_submit(
        context,
        market=market,
        size=10,
        price=990,
        side="Sell",
        trader=context["traders"][3],
        tforce="GTC",
    )

    # Now that the above orders produce a trade, the stop order will now be triggered
    # Check that the status of the stop order is TRIGGERED
    ordersMod.check_stop_order_by_id_and_status(stop_order_id=stop_ord_id[0], status="Triggered")


@pytest.mark.full
@pytest.mark.gov_transfers
@pytest.mark.network_history
def test_datanode_governance_transfers(context, proposer):
    """
    A datanode restored from network history will contain any recurring and one-off transfers created prior to the
    restore and these can be retrieved via APIs on the new datanode.(0028-GOVE-127)

    Active or dormant governance transfer (one-off or recurring) must be included in snapshots and data nodes which
     join the network will support retrieval of the transfer data (0028-GOVE-133)
    """

    # create data

    # setup three reward assets - deposited

    assetname = "gov_transfer_asset"
    astsMod.create_asset(context, asset_name=assetname)

    marketsTrading.traders(
        context,
        deposit=True,
        update_balance=True,
        asset_to_deposit=assetname,
        deposit_amount=100_000,
        trader_type="treasury_depositor",
    )

    rewardMod.fund_global_reward_account(
        context=context, token_amount=100, asset_id=context[assetname], from_account=context["treasury_depositor"][0]
    )

    general_funding = marketsTrading.traders(
        context,
        deposit=True,
        update_balance=True,
        asset_to_deposit=assetname,
        deposit_amount=0.00001,
        trader_type="gov_transfer_party",
    )[0]

    # active one-off
    _transfer_one_off = governMod.GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.1,
        transfer_deliver_on=int(time.time()),
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=settings.context["gov_transfer_asset"],
    )
    _transfer_one_off.propose(proposer)

    # active recurring
    _transfer_recurr = governMod.GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.1,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=context["gov_transfer_asset"],
        start_offset=2,
        end_offset=12,
    )
    _transfer_recurr.propose(proposer)

    # dormant recurring
    _transfer_recurr_dormant = governMod.GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.2,
        source_type="Reward",
        destination_type="General",
        destination=general_funding,
        asset_id=context["gov_transfer_asset"],
        start_offset=20,
        end_offset=20,
    )
    _transfer_recurr_dormant.propose(proposer)

    _transfer_one_off.confirm_transfer_persisted(status_to_find="STATUS_DONE")
    _transfer_recurr.confirm_transfer_persisted(status_to_find="STATUS_PENDING")
    _transfer_recurr_dormant.confirm_transfer_persisted(status_to_find="STATUS_PENDING")

    # Then wait for a new snapshot to be created
    utils.wait_for_new_snapshot()

    # First create a new datanode from latest dehistory
    datanode = networkMod.add_datanode(
        context=context,
        datanode_start_block="FROM_LATEST",
        core_node_start_block="FROM_OLD_SNAPSHOT",
        enable_rate_limiting=True,
    )

    restored_datanode_graphql_url = settings.get_restored_datanode_url(
        datanode_index=datanode.get_index(), service_type="graphql"
    )
    restored_datanode_client = apiMod.API.get_graphql_client(url=restored_datanode_graphql_url)

    # Run a graphql query and assert that the rate limit headers are returned
    apiMod.execute_and_compare_graphql_query_results(
        query=transfer_query, restored_datanode_client=restored_datanode_client, assert_data_match=True
    )


@pytest.mark.full
@pytest.mark.future
@pytest.mark.network_history
@pytest.mark.ethereum_oracles
def test_datanode_ethereum_oracles(context, proposer):
    """
    Oracle data sources linked to markets should be stored on snapshots and should be able to be restored from snapshots.
    The states of the oracle data sources should be maintained across any markets where they are linked to
    ethereum data sources. (0082-ETHD-042)
    """
    # First create a market with ethereum oracles

    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec()
    data_sources.ethereum_settle_spec(filter_value="5")

    _market = governMod.Market(settings.context, proposer, data_sources=data_sources)
    _market.propose(proposer)
    ordersMod.reset_market(settings.context, _market.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(_market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # Then wait for a new snapshot to be created
    utils.wait_for_new_snapshot()

    # Then create a new datanode from latest network history
    datanode = networkMod.add_datanode(
        context=context,
        datanode_start_block="FROM_LATEST",
        core_node_start_block="FROM_OLD_SNAPSHOT",
        enable_rate_limiting=False,
    )

    # Then retrieve the data sources and check the details
    restored_datanode_graphql_url = settings.get_restored_datanode_url(
        datanode_index=datanode.get_index(), service_type="graphql"
    )
    restored_datanode_client = apiMod.API.get_graphql_client(url=restored_datanode_graphql_url)

    # Run the data sources graphql query, compare and assert the data against the golden node
    apiMod.execute_and_compare_graphql_query_results(
        query=data_sources_query, restored_datanode_client=restored_datanode_client, assert_data_match=True
    )

    # Retrieve and assert the termination data source
    oracleMod.assert_datanode_data_source_status(
        ds_graphql_query=data_source_query,
        datanode_client=restored_datanode_client,
        data_spec_id=termination_ds["id"],
    )

    # Retrieve and assert the settlement data source
    oracleMod.assert_datanode_data_source_status(
        ds_graphql_query=data_source_query, datanode_client=restored_datanode_client, data_spec_id=settlement_ds["id"]
    )

    # Now terminate and settle the market and ensure the data sources are updated in the restored datanode
    data_sources.eth_send_termination_value(True)
    marketsTrading.wait_for_market_terminated(_market.id, timeout=20)

    settle_price = 30
    data_sources.eth_send_settlement_data(price=settle_price)
    marketsTrading.wait_for_market_settled(_market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market.id, including_settlement=True)

    # Make sure that the datanode is updated
    with datanode:
        marketsTrading.wait_for_market_settled(_market.id)
        marketsTrading.wait_for_oracle_spec_deactivation(_market.id, including_settlement=True)

    # Retrieve and assert the termination data source in the restored datanode is updated
    oracleMod.assert_datanode_data_source_status(
        ds_graphql_query=data_source_query,
        datanode_client=restored_datanode_client,
        data_spec_id=termination_ds["id"],
        status="STATUS_DEACTIVATED",
    )

    # Retrieve and assert the settlement data source in the restored datanode is updated
    oracleMod.assert_datanode_data_source_status(
        ds_graphql_query=data_source_query,
        datanode_client=restored_datanode_client,
        data_spec_id=settlement_ds["id"],
        status="STATUS_DEACTIVATED",
    )

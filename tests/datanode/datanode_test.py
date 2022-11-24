import logging

import pytest
import math
from modules.networkMod import networkMod
from modules.utils import utils
from modules.govMod import governMod
from modules.vegacapsule import network
from modules.vegacapsule.network import Network
from settings import *
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading


@pytest.fixture(scope='module', autouse=True)
def dehistory_test_setup(context):
    context["restored_datanodes"] = []
    yield
    for node in Network.list_nodes("full"):
        logging.info(f"Node details while tearing down {node}")
        if node.get_name() in context["restored_datanodes"]:
            Network.remove_node(node=node)
            logging.info(f"Full node removed {node}")


@pytest.mark.network_infra
@pytest.mark.dehistory
def test_datanode_list_history_segments(context):
    """
    To ensure that new nodes joining the network have access to all historical data; nodes must be able to have access
    to and synchronise all historical data across the network without having to replay the full chain (0076-DANO-003)
    """
    # Retrieve the current block height to calculate expected number of history segments
    stats = networkMod.get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)

    # Retrieve the network param to calculate the expected number of history segments
    dehistory_snapshot_interval = int(networkMod.return_network_param('snapshot.interval.length'))

    # If the network has just been started , then there won't be enough / any history segments in the datanode
    # In that case wait for at least 5 history segments to be created and then continue with the test
    if curr_block_height < dehistory_snapshot_interval * 10:
        utils.pause_for_n_blocks((dehistory_snapshot_interval * 10) - curr_block_height)
        curr_block_height = int(stats.statistics.block_height)
    # Calculate expected number of history segments
    count_of_history_segments_expected = int(curr_block_height / dehistory_snapshot_interval)

    all_history_found = False
    # Retrieve all history segments for a node
    for n in Network.list_nodes(mode='full'):
        datanode_home = n.get_datanode_home()
        logging.info(f"Data Node Home path is {datanode_home}")
        # Retrieve active peers for the data node
        active_peers = networkMod.get_active_peers_for_node(datanode_home=datanode_home)
        logging.info(f"Active peers for datanode {active_peers}")
        # Retrieve all history segments for the data node
        history_segments = network.vega_commands.datanode_decentralised_history_list_history_segments(node_home=datanode_home)
        # Check if all history segments are available without a break
        logging.info(f"History Segments retrieved are {history_segments}")
        # Assert if the number history segments retrieved matches the expected count
        # Its possible that the latest histroy segments isn't produced yet - so we may see one less history segment
        if count_of_history_segments_expected - history_segments.count("from_height") <= 1:
            assert count_of_history_segments_expected - history_segments.count("from_height") <= 1, f"Count of history segments don't match, expected {count_of_history_segments_expected}, retrieved {history_segments.count('from_height')}"
            assert count_of_history_segments_expected - history_segments.count("to_height") <= 1, f"Count of history segments don't match, expected {count_of_history_segments_expected}, retrieved {history_segments.count('to_height')}"
            logging.info(f"Found the golden data node with all history segments.")
            all_history_found = True
            break

    assert all_history_found, f"All history segments for the network NOT found"


@pytest.mark.network_infra
@pytest.mark.dehistory
def test_datanode_fetch_history_segments_into_datanode(context):
    """
    Historical data must be available to load into the datanode and must not be dependent on any centralized entity.
    (0076-DANO-005)
    """
    # Retrieve and store the network param for calculations
    dehistory_snapshot_interval = int(networkMod.return_network_param('snapshot.interval.length'))

    # Get a sample history segment from the golden node
    hist_seg_to_fetch_from = get_history_segment_to_fetch()

    # Retrieve some arbitrary number of blocks for the purpose of the test
    count_of_block_to_fetch = 4 * dehistory_snapshot_interval

    # Add a new data node
    new_datanode = Network.add_node(mode="full")
    networkMod.update_datanode_configs(datanode=new_datanode)
    datanode_home = new_datanode.get_datanode_home()
    logging.info(f"Data Node Home path is {datanode_home}")
    new_datanode.start()
    # Add the restored data node to the context so we can remove the node when tearing down
    context["restored_datanodes"].append(new_datanode.get_name())
    # Wait for the datanode to start properly before proceeding with the test
    networkMod.wait_for_datanode_to_start(datanode_home=datanode_home)
    new_datanode.wait_until_ready()

    # List of history segments in new datanode
    history_segments = network.vega_commands.datanode_decentralised_history_list_history_segments(
        node_home=datanode_home)

    # Fetch i.e. download history segments into the datanode
    history_fetched = network.vega_commands.datanode_decentralised_history_fetch_history_segments(
        node_home=datanode_home, history_segment=hist_seg_to_fetch_from, block_count=count_of_block_to_fetch)

    logging.info(f"History Fetched into datanode {history_fetched}")
    # Verify if the history segments are downloaded / stored correctly
    assert f"finished fetching history, {count_of_block_to_fetch} blocks retrieved" in history_fetched
    assert hist_seg_to_fetch_from in history_fetched

    # Stop and remove node
    Network.remove_node(new_datanode)


def test_datanode_add_new_datanode_initialise_from_dehistory(context):
    # Add a new datanode
    new_datanode = Network.add_node(mode="full")
    # Read the data node configs and update datanode configs
    datanode_config = new_datanode.read_datanode_config()

    # Make the config changes to initialise datanode from dehistory and fetch in 200 blocks
    datanode_config["AutoInitialiseFromDeHistory"] = True
    datanode_config["DeHistory"]["Initialise"]["MinimumBlockCount"] = 200
    datanode_config["DeHistory"]["Initialise"]["GrpcAPIPorts"] = [3027, 3037, 3047, 3057, 3067, 3077]
    datanode_config["DeHistory"]["Snapshot"]["WaitForCreationLockTimeout"] = "1h"

    # Save the config change
    new_datanode.write_datanode_config(new_cfg=datanode_config)
    # Start the datanode so that it replays the full chain
    logging.info(f"new data node is {new_datanode}")
    # Start the data node
    new_datanode.start()
    # Add the restored data node to the context so we can remove the node when tearing down
    context["restored_datanodes"].append(new_datanode.get_name())

    # Assert that the history segments generated by the golden node and the restored node are the same

    # Assert that the datanode is processing events and writing out history data segments

    # Finally remove the datanode
    Network.remove_node(new_datanode)


@pytest.mark.network_infra
@pytest.mark.dehistory
def test_datanode_history_segments_are_deterministic(context):
    """
    For a given block span, a datanode history segment must be identical across all dat-nodes in the network that are
    using the recommended hardware and OS versions (0076-DANO-010)
    History segments for the same block span must always match across the network, regardless of whether the
    producing node was itself restored from decentralized history or not. (0076-DANO-011)
    """
    # Retrieve and store the network param for calculations
    dehistory_snapshot_interval = int(networkMod.return_network_param('snapshot.interval.length'))

    # Create a data node without dehistory and let it replay the whole chain
    new_datanode = Network.add_node(mode="full")
    new_datanode.start()
    # Add the restored data node to the context so we can remove the node when tearing down
    context["restored_datanodes"].append(new_datanode.get_name())
    new_datanode_home = new_datanode.get_datanode_home()
    
    # Create another data node from dehistory using latest segment and let it begin processing new blocks
    new_dehistory_datanode = Network.add_node(mode="full")
    networkMod.update_datanode_configs(datanode=new_dehistory_datanode)
    # Start the data node
    new_dehistory_datanode.start()
    # Add the restored data node to the context so we can remove the node when tearing down
    context["restored_datanodes"].append(new_dehistory_datanode.get_name())
    new_dehistory_datanode_home = new_dehistory_datanode.get_datanode_home()

    # Wait for the data nodes to catch up and start processing new blocks
    new_datanode.wait_until_ready()
    new_dehistory_datanode.wait_until_ready()

    # Next retrieve the history segments golden node and other nodes created above
    new_datanode_history_segments = networkMod.get_history_segments_from_node(datanode_home=new_datanode_home)
    new_dehistory_history_segments = networkMod.get_history_segments_from_node(datanode_home=new_dehistory_datanode_home)
    # Wait for a couple of blocks before retrieving the history segments for the golden node
    # as its the source against which we will compare and will need to make sure its fully up to date
    utils.pause_for_n_blocks(n_blocks=5)
    golden_node_history_segments = networkMod.get_history_segments_from_node(golden_node=True)
    logging.info(f"Dehistory datanode history segments - {new_dehistory_history_segments}")

    # Now compare the history segments of the 2 datanodes against the golden node
    networkMod.compare_history_segments_across_nodes(source_hist_segments=golden_node_history_segments,
                                                    target_hist_segments=new_datanode_history_segments)

    networkMod.compare_history_segments_across_nodes(source_hist_segments=golden_node_history_segments,
                                                    target_hist_segments=new_dehistory_history_segments)

    # Count the number of history segments returned by the data nodes
    # to compare later and make sure they have increased i.e. the data nodes keep generating more history segments
    count_hist_segments_golden_node = len(golden_node_history_segments)
    count_hist_segments_new_datanode = len(new_datanode_history_segments)
    count_hist_segments_dehistory_datanode = len(new_dehistory_history_segments)
    logging.info(f"Count of hist segments - Goldennode Count {count_hist_segments_golden_node}, "
                 f"New Datanode {count_hist_segments_new_datanode}, "
                 f"New Dehistory Datanode {count_hist_segments_dehistory_datanode}")

    # Now create some transactions and then test and see if the history segments are the same
    astsMod.create_asset(context=context)
    marketsTrading.traders(context=context, count=2, deposit=True, update_balance=True, new_trader_set=True)
    governMod.market(context=context)

    # Now wait for at least a couple of new snapshots to be produced after the data has been created
    utils.pause_for_n_blocks(n_blocks=5 * dehistory_snapshot_interval)

    # Now that some data and snapshots has been created, compare the history segments and ensure they are the same
    new_datanode_history_segments = networkMod.get_history_segments_from_node(datanode_home=new_datanode_home)
    new_dehistory_history_segments = networkMod.get_history_segments_from_node(datanode_home=new_dehistory_datanode_home)
    # Wait for a couple of blocks before retrieving the history segments for the golden node
    # as its the source against which we will compare and will need to make sure its fully up to date
    utils.pause_for_n_blocks(n_blocks=5)
    golden_node_history_segments = networkMod.get_history_segments_from_node(golden_node=True)
    logging.info(f"Dehistory datanode history segments after - {new_dehistory_history_segments}")

    logging.info(f"Count of hist segments after - Goldennode Count {count_hist_segments_golden_node}, "
                 f"New Datanode {count_hist_segments_new_datanode}, "
                 f"New Dehistory Datanode {count_hist_segments_dehistory_datanode}")

    # Check and ensure all data nodes have generated history segments since we last checked
    assert len(golden_node_history_segments) > count_hist_segments_golden_node
    assert len(new_datanode_history_segments) > count_hist_segments_new_datanode
    assert len(new_dehistory_history_segments) > count_hist_segments_dehistory_datanode

    # Now compare the history segments of the 2 datanodes against the golden node
    networkMod.compare_history_segments_across_nodes(source_hist_segments=golden_node_history_segments,
                                                    target_hist_segments=new_datanode_history_segments)

    networkMod.compare_history_segments_across_nodes(source_hist_segments=golden_node_history_segments,
                                                    target_hist_segments=new_dehistory_history_segments)

    # Remove the newly created nodes
    Network.remove_node(new_datanode)
    Network.remove_node(new_dehistory_datanode)


def get_history_segment_to_fetch():
    # Retrieve the current block height to derive a valid history segment
    stats = networkMod.get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)
    # Determine the history segment to fetch
    # Retrieve history segments from golden node
    history_segments = networkMod.get_history_segments_from_node(golden_node=True)
    logging.info(f"Hist segments are {history_segments}")
    hist_seg_to_fetch = history_segments[len(history_segments) - 4]
    hist_seg_to_fetch = hist_seg_to_fetch.replace('"', "")
    hist_seg_to_fetch = hist_seg_to_fetch.replace("  ", " ")
    hist_seg_to_fetch = hist_seg_to_fetch.split(" ")
    logging.info(f"Hist Segment to fetch {hist_seg_to_fetch}")
    hist_seg_to_fetch = hist_seg_to_fetch[3].split(":")
    hist_seg_to_fetch = hist_seg_to_fetch[1]

    return hist_seg_to_fetch


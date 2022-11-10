import logging

import pytest
import math
from modules.networkMod import networkMod
from modules.utils import utils
from modules.govMod import governMod
from modules.vegacapsule import network
from modules.vegacapsule.network import Network
from settings import *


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
    if curr_block_height < dehistory_snapshot_interval * 5:
        utils.pause_for_n_blocks((dehistory_snapshot_interval * 5) - curr_block_height)
        curr_block_height = int(stats.statistics.block_height)
    # Calculate expected number of history segments
    count_of_history_segments_expected = int(curr_block_height / dehistory_snapshot_interval)

    all_history_found = False
    # Retrieve all history segments for a node
    for n in Network.list_nodes(mode='full'):
        datanode_home = n.get_datanode_home()
        logging.info(f"Data Node Home path is {datanode_home}")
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
    # List the history segments available for the node - should be none as its a new datanode
    datanode_home = new_datanode.get_datanode_home()
    logging.info(f"Data Node Home path is {datanode_home}")
    new_datanode.start()
    # Wait for a couple of blocks after starting the datanode
    utils.pause_for_n_blocks(n_blocks=5)

    # List of history segments in new datanode
    history_segments = network.vega_commands.datanode_decentralised_history_list_history_segments(
        node_home=datanode_home)

    # No history should be available as this is a new datanode
    assert "No decentralized history available.  Use the fetch command to fetch decentralised history" in history_segments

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
    # Assert that the history segments generated by the golden node and the restored node are the same

    # Assert that the datanode is processing events and writing out history data segments

    # Finally remove the datanode
    Network.remove_node(new_datanode)


def get_history_segments_from_node():
    # Retrieve the current block height to calculate expected number of history segments
    stats = networkMod.get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)

    # Retrieve the network param to calculate the expected number of history segments
    dehistory_snapshot_interval = int(networkMod.return_network_param('snapshot.interval.length'))
    # Calculate expected number of history segments
    count_of_history_segments_expected = int(curr_block_height / dehistory_snapshot_interval)

    # Retrieve all history segments for a node
    for n in Network.list_nodes(mode='full'):
        datanode_home = n.get_datanode_home()
        logging.info(f"Data Node Home path is {datanode_home}")
        # Retrieve all history segments for the data node
        history_segments = network.vega_commands.datanode_decentralised_history_list_history_segments(
            node_home=datanode_home)
        # Check if all history segments are available without a break
        logging.info(f"History Segments retrieved are {history_segments}")
        # Assert if the number history segments retrieved matches the expected count
        if count_of_history_segments_expected == history_segments.count("from_height"):
            assert count_of_history_segments_expected == history_segments.count("from_height")
            assert count_of_history_segments_expected == history_segments.count("to_height")
            logging.info(f"Found the golden data node with all history segments.")
            break

    history_segments = history_segments.replace("\n\n", "\n")
    history_segments = history_segments.split("\n")
    return history_segments


def get_history_segment_to_fetch():
    # Retrieve the current block height to derive a valid history segment
    stats = networkMod.get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)
    # Determine the history segment to fetch
    # Retrieve history segments from golden node
    history_segments = get_history_segments_from_node()
    logging.info(f"Hist segments are {history_segments}")
    hist_seg_to_fetch = history_segments[len(history_segments) - 5]
    hist_seg_to_fetch = hist_seg_to_fetch.replace('"', "")
    hist_seg_to_fetch = hist_seg_to_fetch.split("  ")
    logging.info(f"Hist Segment to fetch {hist_seg_to_fetch}")
    hist_seg_to_fetch = hist_seg_to_fetch[3].split(":")
    hist_seg_to_fetch = hist_seg_to_fetch[1]

    return hist_seg_to_fetch


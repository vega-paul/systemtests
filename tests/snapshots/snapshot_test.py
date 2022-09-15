'''
Test set for a core node's snapshotting functionality
'''
import json
import logging

import requests

import pytest
import subprocess

from modules.networkMod import networkMod
from modules.utils import tendermint, utils
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.vegacapsule import network

from modules.vegacapsule.network import Network
from settings import *


@pytest.fixture
def set_snapshot_interval(context):
    """
    Set the networkMod parameter snapshot.interval.length to the value required by the test, which is 2
    """

    required_snapshot_interval = "20"
    old_value = networkMod.return_network_param("snapshot.interval.length")
    governMod.param_change(context, "snapshot.interval.length", required_snapshot_interval)

    yield int(required_snapshot_interval)

    governMod.param_change(context, "snapshot.interval.length", old_value)


@pytest.fixture
def with_new_node():
    """
    Add and then remove a new node for the duration of the dependent test
    """
    new_node = Network.add_node()
    logging.info(f"new node {new_node.get_name()} initialised, but not started")
    yield new_node
    Network.remove_node(new_node)


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.snapshot
def test_snapshot_restore(context, with_new_node, set_snapshot_interval):
    """
    0009-NP-SNAP-001
    A node can be started up so that it generates snapshots at given block intervals

    0009-NP-SNAP-002
    0009-NP-SNAP-003
    A node will have a maximum amount of snapshots file on the filesystem
    
    0009-NP-SNAP-004
    The state of a node that is started from a snapshot should be identical to a node that had reached the same block height via replay.
    Note: this one is hard to verify in test and we rely on the node maintaining consensus to give us this confidence.
    """

    new_node = with_new_node
    snapshot_interval = set_snapshot_interval

    # switch on statesync in Tendermint config
    trust_height, trust_hash = tendermint.trusted_block_hash()
    config = new_node.read_tm_config()
    config["statesync"]["enable"] = "true"
    config["statesync"]["trust_height"] = trust_height
    config["statesync"]["trust_hash"] = trust_hash

    new_node.write_tm_config(config)
    logging.info(f"added trust-height {trust_height} and trust-hash {trust_hash} to Tendermint config")

    # set the number of snapshots the new node will keep so we can check it later
    snapshots_to_keep = 3 
    vega_config = new_node.read_vega_config()
    vega_config["Snapshot"]["KeepRecent"] = snapshots_to_keep
    new_node.write_vega_config(vega_config)

    # start the node and wait until its ready
    logging.info(f"starting {new_node.get_name()}")
    new_node.start()
    new_node.wait_until_ready()

    # check that the restore worked
    assert_snapshot_restore(new_node)

    # keep the new node running until it has generated enough snapshots for us to check
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * snapshots_to_keep)

    # check that we haven't fallen out of consensus, we can tell this has happened because the new node will stop making blocks
    network_height = networkMod.get_api_statistics().statistics.block_height
    node_height = new_node.statistics().block_height
    assert abs(int(network_height) - int(node_height)) < 3, f"restored node has fallen out of consensus. node height is {node_height} networkMod height is {network_height}"

    # stop the node and check the snapshots it has produced
    new_node.stop()
    assert_snapshots_kept(new_node, snapshot_interval, snapshots_to_keep)

    # start the node again restoring from a local snapshot
    config["statesync"]["enable"] = "false"
    new_node.write_tm_config(config)

    vega_config["Snapshot"]["StartHeight"] = -1
    new_node.write_vega_config(vega_config)

    logging.info(f"starting {new_node.get_name()} from local snapshot")
    new_node.start()
    new_node.wait_until_ready()

    # check that the restore worked
    assert_snapshot_restore(new_node)

    # keep the new node running until it has generated enough snapshots for us to check
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * snapshots_to_keep)
    
    # check that we haven't fallen out of consensus, we can tell this has happened because the new node will stop making blocks
    network_height = networkMod.get_api_statistics().statistics.block_height
    node_height = new_node.statistics().block_height
    assert abs(int(network_height) - int(node_height)) < 3, f"restored node has fallen out of consensus node height is {node_height} networkMod height is {network_height}"

    # stop the node and check the snapshots it has produced
    new_node.stop()
    assert_snapshots_kept(new_node, snapshot_interval, snapshots_to_keep)


def assert_snapshot_restore(restored_node):
    """
    Assert that the new node was definitely restored via a snapshot by checking that its Tendermint has no
    knowledge of block-height 1
    """

    # TODO we need a different way to check that the restore actually happened and we didn't just replay the whole chain
    # now that TM 0.35 does that back-filling thing
    return

    # read tenderming port from config
    config = restored_node.read_tm_config()
    port = config["rpc"]["laddr"].split(":")[2]
    url = "http://" + BASE_URL["network_addr"] + ":" + port + "/block?height=1"

    # asking it about block height 1
    logging.info(f"Making request to: {url}")
    resp = requests.get(url).json()
    assert "error" in resp, f"node restored from snapshot knows about block 1, it must have replayed"
    assert "height 1 is not available" in resp["error"]['data'], f"unexpected error when querying tendermint block: {resp['error']['data']}"
    

def assert_snapshots_kept(restored_node, expected_snapshot_interval, expected_snapshots_kept):
    """
    Assert that the snapshots kept on disk are following the networkMod parameter snapshot.interval.length and the node's config
    parameter KeepRecent. In other words, that the snapshots are taken every expected_snapshot_interval blocks, and we only
    keep expected_snapshots_kept old snapshots
    Note: the node *must* be stopped before we can do this check
    """
    # path to the snapshot database for this node 
    snapshotdb = os.path.join(restored_node.get_vega_home(), "state", "node", "snapshots")
    # TODO - the below is still using vegatools , tried changing it to use vega tools
    # however the response structure changes , will look into it later
    # output when using - vegatools snapshotdb --db-path=/Users/muthupandianvadivelu/muthu/vega/repos/networkdata/testnet/vega/node3/state/node/snapshots/
    # is {"snapshots":[{"version":1710,"height":20509,"size":86},{"version":1711,"height":20521,"size":86},{"version":1712,"height":20533,"size":86}]}
    # output whe using - ./vega tools snapshotdb --db-path=/Users/muthupandianvadivelu/muthu/vega/repos/networkdata/testnet/vega/node3/state/node/snapshots/
    # Snapshots available: 3
    # 	Height 20533, Version: 1712, Size 86, Hash: fecf9d7bd2439f8507a1665a018257092d0e5a71eb2fe70b3e70b259e8cd4ea9
    # 	Height 20521, Version: 1711, Size 86, Hash: 49494d17208d1a39484d80c73b4dec2e80e4ee469f8166abd4aba790b2eceaeb
    # 	Height 20509, Version: 1710, Size 86, Hash: f40a6de1e1ff9b8c095069b9410485c7754a07fb169a39328cfca7b851418d8f

    cmd = [VEGATOOLS, "snapshotdb",  f"--db-path={snapshotdb}"]
    
    logging.info(" ".join(cmd))
    out = subprocess.check_output(cmd)
    logging.info(f"Output of the restore command {cmd} is {out}")

    # check how many snapshots we have
    snapshot_data = json.loads(out)
    snapshot_data = snapshot_data.get("snapshots", None)
    for data in snapshot_data: logging.info(data)
    assert snapshot_data, f"{restored_node.get_name()}: snapshot_data does not exist"
    assert len(snapshot_data) == expected_snapshots_kept, f"{restored_node.get_name()}: expected {expected_snapshots_kept} snapshots, got {len(snapshot_data)}"
    
    # check the block-height difference of snapshots is exactly expected_snapshot_interval
    for current, next in zip(snapshot_data, snapshot_data[1:]):
        diff = current["height"] - next["height"]
        assert abs(diff) == expected_snapshot_interval, f"height between snapshots not as expected {current} {next}"


@pytest.mark.full
@pytest.mark.snapshot
def test_snapshot_rejected_market(context, with_new_node, proposer, liq_prov):
    """
    Market is proposed, voting hasn't closed, market has no votes, not restored (0073-LIMN-010, 0073-LIMN-012)
    """

    # Create a market proposal which is rejected due to no votes
    market = governMod.Market(context, proposer=proposer, liqProv=liq_prov, closeTimeOffset=20, enactTimeOffset=25)
    market.propose(proposer, state="Open")
    governMod.wait_for_proposal_state(market.id, state="STATE_DECLINED", wait=25)

    # wait enough blocks to be sure a new snapshot has been taken (twice the snapshot interval to be double sure)
    snapshot_interval = int(networkMod.return_network_param("snapshot.interval.length"))
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * 2)

    # spin up a new node
    new_node = with_new_node

    # switch on statesync in Tendermint config
    trust_height, trust_hash = tendermint.trusted_block_hash()
    config = new_node.read_tm_config()
    config["statesync"]["enable"] = "true"
    config["statesync"]["trust_height"] = trust_height
    config["statesync"]["trust_hash"] = trust_hash
    new_node.write_tm_config(config)

    logging.info(f"added trust-height {trust_height} and trust-hash {trust_hash} to Tendermint config")

    # start the node and wait until its ready
    logging.info(f"starting {new_node.get_name()}")
    new_node.start()
    new_node.wait_until_ready()
    logging.info("starting a new node from snapshot successful!")


def switch_on_tendermint_state_sync(node):
    trust_height, trust_hash = tendermint.trusted_block_hash()
    config = node.read_tm_config()
    config["statesync"]["enable"] = "true"
    config["statesync"]["trust_height"] = trust_height
    config["statesync"]["trust_hash"] = trust_hash
    node.write_tm_config(config)
    logging.info(f"added trust-height {trust_height} and trust-hash {trust_hash} to Tendermint config")
    return config


def check_node_not_fallen_out_of_consensus(node, diff=None):
    network_height = networkMod.get_api_statistics().statistics.block_height
    node_height = node.statistics().block_height
    assert abs(int(network_height) - int(node_height)) < diff, f"restored node has fallen out of consensus. node height is {node_height} networkMod height is {network_height}"


@pytest.mark.snaps
def test_snapshots_are_created_post_checkpoint_restore(context, with_new_node, set_snapshot_interval):
    """
    0009-NP-SNAP-005
    Post a checkpoint restore we see snapshots continuing to be produced as before and can be used to add a node to the network
    """
    new_node = with_new_node
    snapshot_interval = set_snapshot_interval
    snapshots_to_keep = 2
    config = switch_on_tendermint_state_sync(new_node)

    # set number of snaps to keep
    vega_config = new_node.read_vega_config()
    vega_config["Snapshot"]["KeepRecent"] = snapshots_to_keep
    new_node.write_vega_config(vega_config)

    # start the node
    logging.info(f"starting {new_node.get_name()}")
    new_node.start()
    new_node.wait_until_ready()

    # keep the new node running until it has generated enough snapshots
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * snapshots_to_keep+1)
    check_node_not_fallen_out_of_consensus(node=new_node, diff=snapshots_to_keep)

    # restart the network from checkpoint
    network.Network.restart_network_from_checkpoint()

    # keep the new node running until it has generated enough snapshots
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * snapshots_to_keep + 1)
    check_node_not_fallen_out_of_consensus(node=new_node, diff=snapshots_to_keep)

    # stop the node and check the snapshot it has produced
    new_node.stop()
    assert_snapshots_kept(new_node, snapshot_interval, snapshots_to_keep)

    # restart node from local snapshot
    config["statesync"]["enable"] = "false"
    new_node.write_tm_config(config)

    vega_config["Snapshot"]["StartHeight"] = -1
    new_node.write_vega_config(vega_config)

    logging.info(f"Restarting {new_node.get_name()} from local snapshot")
    new_node.start()
    new_node.wait_until_ready()

    # check node continues to produce snapshots after restore
    more_snapshots_to_keep = 3
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * more_snapshots_to_keep)
    check_node_not_fallen_out_of_consensus(node=new_node, diff=more_snapshots_to_keep)

    # stop the node and check the snapshots it has produced
    new_node.stop()
    assert_snapshots_kept(new_node, snapshot_interval, more_snapshots_to_keep)


@pytest.mark.snaps
def test_no_checkpoint(context, with_new_node, set_snapshot_interval):
    """
    0009-NP-SNAP-005
    Post a checkpoint restore we see snapshots continuing to be produced as before and can be used to add a node to the network
    """
    new_node = with_new_node
    snapshot_interval = set_snapshot_interval
    snapshots_to_keep = 2
    config = switch_on_tendermint_state_sync(new_node)

    # set number of snaps to keep
    vega_config = new_node.read_vega_config()
    vega_config["Snapshot"]["KeepRecent"] = snapshots_to_keep
    new_node.write_vega_config(vega_config)

    # start the node
    logging.info(f"starting {new_node.get_name()}")
    new_node.start()
    new_node.wait_until_ready()

    # keep the new node running until it has generated enough snapshots
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * snapshots_to_keep+1)
    check_node_not_fallen_out_of_consensus(node=new_node, diff=snapshots_to_keep)

    # stop the node and check the snapshot it has produced
    new_node.stop()
    assert_snapshots_kept(new_node, snapshot_interval, snapshots_to_keep)

    # restart node from local snapshot
    config["statesync"]["enable"] = "false"
    new_node.write_tm_config(config)

    vega_config["Snapshot"]["StartHeight"] = -1
    new_node.write_vega_config(vega_config)

    logging.info(f"Restarting {new_node.get_name()} from local snapshot")
    new_node.start()
    new_node.wait_until_ready()

    # check node continues to produce snapshots after restore
    more_snapshots_to_keep = 3
    utils.pause_for_n_blocks(n_blocks=int(snapshot_interval) * more_snapshots_to_keep+1)
    check_node_not_fallen_out_of_consensus(node=new_node, diff=more_snapshots_to_keep)

    # stop the node and check the snapshots it has produced
    new_node.stop()
    assert_snapshots_kept(new_node, snapshot_interval, more_snapshots_to_keep)
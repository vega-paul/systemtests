"""
Utility functions and objects for interacting with particular nodes in a vega network
"""

import logging
import time
import toml

import grpc
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
import modules.vegacapsule.commands as vegacapsule

from modules.utils import tendermint
from vegaapiclient.generated.vega.api.v1 import core_grpc as trading_grpc
from modules.apiMod import apiMod
import conftest
from modules.lnlMod import lnlMod
from settings import *


class Network:
    """
    A network of nodes
    """

    @staticmethod
    def get_node(vega_pub_key):
        """
        Return a `Node` which has the given vega public-key. If not found returns None.
        """
        for payload in vegacapsule.list_validators():

            if payload["Mode"] != 'validator':
                continue

            if payload["Vega"]["NodeWalletInfo"]["VegaWalletPublicKey"] == vega_pub_key:
                return Node(payload)

        return None  

    @staticmethod
    def list_nodes(mode=None):
        """
        Return a list of Nodes in the network with the given Mode
        """
        assert mode in {"full", "validator", None}, f"cannot list nodes of unknown mode: {mode}"
        return [ Node(n) for n in vegacapsule.list_validators() if mode is None or n["Mode"] == mode]

    @staticmethod
    def add_node(mode=None, start_node=True, from_snapshot=False):
        """
        Add a node to the network of the given Mode
        """
        if mode is None:
            mode = "validator"

        assert mode in {"full", "validator"}, f"cannot add a node of unknown mode: {mode}"

        if not from_snapshot:
            return Node(vegacapsule.add_validator(mode, start_node=start_node))

        # add it stopped so we can set the configs to state sync
        new_node = Node(vegacapsule.add_validator(mode, start_node=False))

        trust_height, trust_hash = tendermint.trusted_block_hash()
        config = new_node.read_tm_config()
        config["statesync"]["enable"] = "true"
        config["statesync"]["trust-height"] = trust_height
        config["statesync"]["trust-hash"] = trust_hash

        new_node.write_tm_config(config)
        logging.info(f"added trust-height {trust_height} and trust-hash {trust_hash} to Tendermint config")

        if start_node:
            new_node.start()

        return new_node


    @staticmethod
    def remove_node(node):
        """
        Remove the given node from the network
        """
        vegacapsule.remove_validator(node.get_name())


    @staticmethod
    def restart_network_from_checkpoint(checkpoint_file=None, immediate=False):
        """
        Restarts the vegacapsule network from checkpoint, including resetting test processes/env if/as necessary.
        parameters:
            checkpoint_file(string): Location of the checkpoint file to restart the network from. If None, wait for new
                                     checkpoint and use that.
            immediate(boolean):      Restart from latest (or specified) checkpoint if true. Otherwise wait for new
                                     checkpoint, if checkpoint_file is not set.
        """
        immediate = immediate or checkpoint_file  # If checkpoint file is specified, also no need to wait.
        latest = Network.stop_network_ready_for_checkpoint_restore(immediate, require_checkpoint=not checkpoint_file)
        checkpoint_file = checkpoint_file if checkpoint_file is not None else latest
        return Network.start_network_from_checkpoint(checkpoint_file)

    @staticmethod
    def stop_network_ready_for_checkpoint_restore(immediate=False, require_checkpoint=True):
        """
        Stops the vegacapsule network, moving the latest checkpoint to a reusable location, ready to be restarted from
        that checkpoint. Optionally waits for a new checkpoint first.
        parameters:
            immediate(boolean):      Wait for a new checkpoint if true, otherwise stop the network immediately.
        """
        if not immediate and require_checkpoint:
            lnlMod.wait_for_new_checkpoint()
        checkpoint_file = None
        if require_checkpoint:
            checkpoint_file = lnlMod.get_latest_checkpoint()
            # The restart commands wipe the directory, so have to copy this cp somewhere safe.
            checkpoint_file = lnlMod.store_checkpoint(checkpoint_file)

        logging.info(f"Ready to restart from checkpoint: {checkpoint_file}")
        # Stop the network, reset all nodes, then instruct to load checkpoint.
        vegacapsule.stop_network(nodes_only=True)  # Stop the nodes, but leave ganache running.
        return checkpoint_file

    @staticmethod
    def start_network_from_checkpoint(checkpoint_file=None, timeout=60, check_ready=True, network_nodes=[]):
        """
        Starts the vegacapsule network from checkpoint, including resetting test processes/env if/as necessary.
        parameters:
            checkpoint_file(string): Location of the checkpoint file to restart the network from.

        """
        vegacapsule.unsafe_reset_all()
        vegacapsule.restore_checkpoint(checkpoint_file=checkpoint_file)
        
        # Finally, start the network again. If network_nodes is non-empty then we restart
        # a partial network
        if len(network_nodes) != 0:
            for node in network_nodes:
                node.start()
        else:
            vegacapsule.start_network()


        if check_ready:
            conftest.restart_scanners()
            Network.wait_for_network_ready(timeout=timeout, network_nodes=network_nodes)
            
        return lnlMod.convert_to_json(checkpoint_file)

    @staticmethod
    def wait_for_network_ready(timeout=60, network_nodes=None):
        """
        Waits for the vega network to be ready to interact with.
        """
        if network_nodes is None:
            network_nodes = Network.list_nodes() # check them all


        def _network_up():
            for node in network_nodes:
                if not Network.node_up(node):
                    return False
            return True

        start = time.time()
        # First wait for all nodes in the network to be live
        while time.time() <= start + timeout:
            if _network_up():
                break
            time.sleep(1)
        assert _network_up()

        now = int(time.time() * 10000000)
        # Data node can be a little slow catching up on epoch data from during checkpoints. Give it a chance.
        while time.time() <= start + timeout:
            try:
                timestamps = apiMod.get_api_epoch_data()["timestamps"]
                now = int(time.time() * 1000000000)
                epoch_start = int(timestamps['startTime'])
                epoch_expiry = int(timestamps['expiryTime'])
                if now > epoch_start and now < epoch_expiry:
                    break
                time.sleep(0.2)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.UNAVAILABLE:
                    logging.info(f"Network not ready: Data node RPC 'UNAVAILABLE' error.")
                else:
                    logging.exception(f"Network not ready due to Data node RPC error.")
        assert now > epoch_start and now < epoch_expiry
        logging.info("Network is ready.")

    @staticmethod
    def node_up(network_node):
        """Returns whether the network is up, available, and ready to be interacted with."""
        try:
            
            stats = network_node.statistics(as_json=True)
            logging.info(stats)
            status_in_stats = "status" in stats
            if status_in_stats:
                chain_connected = stats['status'] == "CHAIN_STATUS_CONNECTED"
                block_height = int(stats['blockHeight'])
                logging.info(f"{network_node.get_name()} Chain connected: {chain_connected}. Block height > 0: {block_height}")
                if chain_connected and block_height > 0:
                    return True
            logging.info(f"{network_node.get_name()} not ready: 'status' not in reported statistics.")
            return False

        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.UNAVAILABLE:
                logging.info(f"{network_node.get_name()} Node not ready: RPC 'UNAVAILABLE' error.")
            else:
                logging.exception(f"{network_node.get_name()} Node not ready due to RPC error.")
        except KeyError:
            logging.info(f"{network_node.get_name()} Node not ready: No block height returned from statistics API.")
        except Exception as e:
            logging.exception(f"{network_node.get_name()} Error encountered while waiting for node ready")
        return False


class Node:
    """
    A node in the network, it will consist of a vega-tendermint pair if mode==validator
    or a vega-tendermint-datanode triple if mode==full
    """
    def  __init__(self, payload):
        self._payload = payload
        self._conn = None

    def core_connection(self):
        """
        Return a connection to the core rpc endpoint for this node. We only attempt to connect on the
        first time this method is called and it is cache afterwards. Unless the node is stopped and then
        it is reset.
        """
        if self._conn is not None:
            return self._conn

        logging.info(f"connecting to {self.get_name()}")
        cfg = self.read_vega_config()
        network_addr = ":".join([BASE_URL["network_addr"], str(cfg["API"]["Port"])])
        core_channel = grpc.insecure_channel(network_addr)
        grpc.channel_ready_future(core_channel).result(timeout=10)
        self._conn = trading_grpc.CoreServiceStub(core_channel)

        return self._conn

    def get_name(self):
        return self._payload["Name"]

    def get_index(self):
        return self._payload['Index']

    def get_vega_home(self):
        return self._payload["Vega"]["HomeDir"]
    
    def read_vega_config(self):
        """
        Return the vega config file for this node as a nested dictionary
        """
        cfg_path = os.path.join(self.get_vega_home(), "config", "node", "config.toml")
        return toml.load(cfg_path)

    def write_vega_config(self, new_cfg):
        """
        Write the given dictionary to the vega config file. To be used in conjunction with
        read_vega_config. Example:
        cfg = node.read_vega_config()
        cfg["field"] = new_value
        node.write_vega_config(cfg)
        """
        cfg_path = os.path.join(self.get_vega_home(), "config", "node", "config.toml")
        with open(cfg_path, "w") as f:
            f.write(toml.dumps(new_cfg))

    def get_tm_home(self):
        return self._payload["Tendermint"]["HomeDir"]

    def read_tm_config(self):
        """
        Return the tendermint config file for this node as a nested dictionary
        """
        cfg_path = os.path.join(self.get_tm_home(), "config", "config.toml")
        return toml.load(cfg_path)

    def write_tm_config(self, new_cfg):
        """
        Write the given dictionary to the tendermint config file. To be used in conjunction with
        read_tm_config. Example:
        cfg = node.read_tm_config()
        cfg["field"] = new_value
        node.write_tm_config(cfg)
        """
        cfg_path = os.path.join(self.get_tm_home(), "config", "config.toml")
        with open(cfg_path, "w") as f:
            f.write(toml.dumps(new_cfg))

    def get_vega_passphrase_file(self):
        return self._payload["Vega"]["NodeWalletPassFilePath"]

    def get_vega_wallet_recovery_phrase(self):
        return self._payload["Vega"]["NodeWalletInfo"]["VegaWalletRecoveryPhrase"]

    def get_vega_pub_key(self):
        return self._payload["Vega"]["NodeWalletInfo"]["VegaWalletPublicKey"]

    def get_ethereum_address(self):
        return self._payload["Vega"]["NodeWalletInfo"]["EthereumAddress"]

    def get_ethereum_private_key(self):
        # for all the use-cases for needing the private-key (smart contract fiddling) it will expect the key to start with 0x
        return "0x" + self._payload["Vega"]["NodeWalletInfo"]["EthereumPrivateKey"]

    def get_mode(self):
        return self._payload["Mode"]


    def start(self):
        """
        Start the node
        """
        vegacapsule.start_node(self.get_name())


    def stop(self):
        """
        Stop the node
        """
        vegacapsule.stop_node(self.get_name())
        self._conn = None


    def statistics(self, as_json=False):
        stub = self.core_connection()
        response = stub.Statistics(Empty()).statistics
        if as_json:
            response = json.loads(MessageToJson(response))
        return response


    def wait_until_ready(self):
        """
        Wait until the node is actively part of the network and has finished replaying
        """
        # given that the average blocktime of the network is 1 second we can have a max time to replay 
        # as current-block seconds since replaying *should* be quicker. In the future we could use snapshot-state-sync
        # instead which would then have a max wait time of the more constant snapshot-interval-seconds and not be dependent
        # on the overall length of the chain
        block_height = apiMod.get_api_statistics().statistics.block_height
        end_time = time.time() + block_height
        replay_finished = False
        logging.info(f"waiting for {self.get_name()} to replay chain, max timeout {block_height} seconds")
        while time.time() <= end_time and not replay_finished:
            time.sleep(1)
            stats = self.statistics()
            logging.info(f"chain status {stats.status}")
            replay_finished = stats.status == 3

        assert replay_finished, f"node {self.get_name()} took too long to replay"

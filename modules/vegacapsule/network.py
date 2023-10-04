import copy

from web3.exceptions import ContractLogicError

from decorators import timefunc

"""
Utility functions and objects for interacting with particular nodes in a vega networkMod
"""
import random
import time
from timeit import default_timer as get_time

import grpc

from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from web3 import exceptions
from hcl import load
import conftest
import modules.vegacapsule.commands as vegacapsule
import settings
from modules.acctsMod import accountsMod
from modules.apiMod.apiMod import get_api
from modules.genMod.genesis import Genesis
from modules.govMod import governMod
from modules.lnlMod import lnlMod
from modules.networkMod import networkMod
from modules.utils import tendermint, utils
from modules.vegacapsule import vega_commands
from settings import *

from vega.api.v1 import core_pb2_grpc as trading_grpc
from vega.api.v1 import corestate_pb2_grpc as trading_state_grpc
from data_node.api.v2 import trading_data_pb2 as trd_v2, trading_data_pb2_grpc as trading_data_grpc_v2

api = get_api()


class Network:
    """
    A networkMod of nodes
    """

    @staticmethod
    def get_node(node_id):
        """
        Return a `Node` which has the given vega node_id. If not found returns None.
        """
        logging.info(f"looking for capsule node with ID {node_id}")
        network_nodes = [Node(n) for n in vegacapsule.list_validators() if n["Mode"] == "validator"]
        for n in network_nodes:
            if node_id == n.get_node_id():
                return n
        return None

    @staticmethod
    def get_wallet_service():
        """
        Return a `WalletService` which can be used to control and manage the wallet-service running on the network
        """
        return WalletService(settings.CAPSULE_WALLET_SERVICE_NAME, settings.WALLET_SERVICE_HOME)

    @staticmethod
    def list_nodes(mode=None, wallet_type=None):
        """
        Return a list of Nodes in the networkMod with the given Mode
        """
        assert mode in {"full", "validator", None}, f"cannot list nodes of unknown mode: {mode}"
        assert wallet_type in {"nodewallet", "clef", None}, f"cannot list nodes of unknown wallet_type: {wallet_type}"
        nodes = [Node(n) for n in vegacapsule.list_validators() if mode is None or n["Mode"] == mode]
        if wallet_type is None:
            return nodes

        if wallet_type == "nodewallet":
            return [n for n in nodes if n.get_ethereum_clef_address() == ""]

        if wallet_type == "clef":
            return [n for n in nodes if n.get_ethereum_clef_address() != ""]

        return nodes

    @staticmethod
    def add_node(mode=None):
        """
        Add a node to the networkMod of the given Mode
        """
        if mode is None:
            mode = "validator"
        assert mode in {"full", "validator"}, f"cannot add a node of unknown mode: {mode}"

        # add it stopped so the caller can decide what to do about snapshots
        new_node = Node(vegacapsule.add_validator(mode, start_node=False))
        return new_node

    @staticmethod
    def remove_node(node, datanode_backup_dir=""):
        """
        Remove the given node from the networkMod
        """
        vegacapsule.remove_validator(node.get_name(), datanode_backup_dir)

    @staticmethod
    def restart_network_from_checkpoint(checkpoint_file=None, immediate=False):
        """
        Restarts the vegacapsule networkMod from checkpoint, including resetting test processes/env if/as necessary.
        parameters:
            checkpoint_file(string): Location of the checkpoint file to restart the networkMod from. If None, wait for new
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
            immediate(boolean):      Wait for a new checkpoint if true, otherwise stop the networkMod immediately.
        """
        if not immediate and require_checkpoint:
            lnlMod.wait_for_new_checkpoint()
        checkpoint_file = None
        if require_checkpoint:
            checkpoint_file = lnlMod.get_latest_checkpoint()
            # The restart commands wipe the directory, so have to copy this cp somewhere safe.
            checkpoint_file = lnlMod.store_checkpoint(checkpoint_file)

        logging.info(f"Ready to restart from checkpoint: {checkpoint_file}")
        # Stop the networkMod, reset all nodes, then instruct to load checkpoint.
        vegacapsule.stop_network(nodes_only=True)  # Stop the nodes, but leave ganache running.
        return checkpoint_file

    @staticmethod
    def start_network_from_checkpoint(
        checkpoint_file=None, timeout=60, check_ready=True, network_nodes=[], genesis_file=None
    ):
        """
        Starts the vegacapsule networkMod from checkpoint, including resetting test processes/env if/as necessary.
        parameters:
            checkpoint_file(string): Location of the checkpoint file to restart the networkMod from.

        """
        vegacapsule.unsafe_reset_all()
        if genesis_file is not None:
            vegacapsule.update_network_with_genesis(genesis_file)
        vegacapsule.restore_checkpoint(checkpoint_file=checkpoint_file)

        # Finally, start the network again. If network_nodes is non-empty then we restart
        # a partial network
        if len(network_nodes) != 0:
            for node in network_nodes:
                node.start()
        else:
            Network.start_network()

        if check_ready:
            Network.wait_for_network_ready(timeout=timeout, network_nodes=network_nodes)
            conftest.restart_scanners(clean=False)

        return lnlMod.convert_to_json(checkpoint_file)

    @staticmethod
    def start_network():
        for n in Network.list_nodes():
            # ensure all snapshot options are off, we can't statesync in if the network is starting up
            tm_config = n.read_tm_config()
            vega_config = n.read_vega_config()

            tm_config["statesync"]["enable"] = "false"
            vega_config["Snapshot"]["StartHeight"] = 0

            n.write_tm_config(tm_config)
            n.write_vega_config(vega_config)

        vegacapsule.start_network()

    @staticmethod
    def wait_for_network_ready(timeout=80, network_nodes=None):
        """
        Waits for the vega networkMod to be ready to interact with.
        """
        if network_nodes is None:
            network_nodes = Network.list_nodes()  # check them all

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
        Network.wait_for_data_node_ready(timeout=timeout - (time.time() - start))
        logging.info("Network is ready.")

    @staticmethod
    def wait_for_data_node_ready(timeout):
        """Waits for a data node to be alive and returning an epoch which is current."""
        start = time.time()
        # Data node can be a little slow catching up on epoch data from during checkpoints. Give it a chance.
        now = int(time.time() * 1000000000)
        epoch_start = None
        epoch_expiry = None
        while time.time() <= start + timeout:
            try:
                logging.info(f"Starting calls to data node to see if ready.")
                epoch = networkMod.get_api_epoch_data()
                timestamps = epoch["timestamps"]
                now = int(time.time() * 1000000000)
                epoch_start = int(timestamps["startTime"])
                epoch_expiry = int(timestamps["expiryTime"])
                if now > epoch_start and now < epoch_expiry:
                    logging.info(f"Data node is ready. Epoch details: {epoch}")
                    break
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.UNAVAILABLE:
                    logging.info(f"Waiting for network ready. Currently: Data node RPC 'UNAVAILABLE' error.")
                else:
                    logging.exception(f"Network not ready due to Data node RPC error.")
            time.sleep(0.2)
        assert epoch_start and epoch_expiry, f"Network did not return epoch data in {timeout} seconds."
        assert now > epoch_start and now < epoch_expiry
        logging.info(f"Network is ready. Current epoch: {epoch['seq']}, expiry: {epoch_expiry}")

    @staticmethod
    def wait_for_node_up(node, target_block_height=None, timeout=30):
        """Waits for the node is up, available, and ready to be interacted with."""
        now = time.time()
        while time.time() < now + timeout:
            if Network.node_up(node, target_block_height=target_block_height):
                break
            time.sleep(0.2)
        assert Network.node_up(
            node, target_block_height=target_block_height
        ), f"Node did not appear to be alive after {timeout} seconds."

    @staticmethod
    def node_up(network_node, target_block_height=0):
        """Returns whether the node  is up, available, and ready to be interacted with."""
        try:
            stats = network_node.statistics(as_json=True)
            logging.info(stats)
            status_in_stats = "status" in stats
            if status_in_stats:
                block_height = int(stats["blockHeight"])
                logging.info(f"{network_node.get_name()} Block height > {target_block_height}: {block_height}")
                if block_height >= target_block_height:
                    return True
            logging.info(f"{network_node.get_name()} not ready: 'status' not in reported statistics.")
            return False

        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.UNAVAILABLE:
                logging.info(f"{network_node.get_name()} Node not ready: RPC 'UNAVAILABLE' error.")
            else:
                logging.exception(f"{network_node.get_name()} Node not ready due to RPC error.")
        except grpc.FutureTimeoutError as e:
            logging.info(f"{network_node.get_name()} Node not ready: FutureTimeoutError.")
        except KeyError:
            logging.info(f"{network_node.get_name()} Node not ready: No block height returned from statistics API.")
        except Exception as e:
            logging.exception(f"{network_node.get_name()} Error encountered while waiting for node ready")
        return False

    @staticmethod
    def build_list_asset_bundle(
        asset_source,
        lifetime_limit,
        withdraw_threshold,
    ):
        """Manually build the list asset bundle using local validator binaries. (By default, you should instead use
        the API to collect the automatically prepared bundle)"""
        nonce = networkMod.make_nonce()
        nodes = Network.list_nodes(mode="validator")
        node_home = nodes[0]._payload["Vega"]["HomeDir"]
        signature_bundle = ""
        logging.info(f"Building signature bundle from validators")
        # build signature bundle using private node keys
        for n in nodes:
            private_key = (n.get_ethereum_private_key())[2:]  # remove 0x
            signature = vega_commands.vega_bridge_erc20_list_asset(
                node_home,
                asset_source,
                private_key,
                ERC20Bridge().address,
                str(nonce),
                str(lifetime_limit),
                str(withdraw_threshold),
            )
            signature_bundle += signature[2:].strip("\n")
        signature_bundle_bytes = "0x" + signature_bundle
        return signature_bundle_bytes, nonce

    @staticmethod
    def build_set_asset_limits_bundle(asset_source, threshold, lifetime_limit):
        logging.info(f"Attempting to set asset limit on erc20 Bridge...")
        nonce = networkMod.make_nonce()
        # build signature bundle using private node keys
        nodes = Network.list_nodes(mode="validator")
        signature_bundle = ""
        logging.info(f"Building signature bundle from validators")
        for n in nodes:
            node_home = n.get_vega_home()
            node_wallet_pass = n.get_vega_passphrase_file()
            signature = vega_commands.vega_bridge_erc20_set_asset_limits(
                node_home, asset_source, lifetime_limit, threshold, str(nonce), ERC20Bridge().address, node_wallet_pass
            )
            signature_bundle += signature[2:].strip("\n")
        signature_bundle_bytes = "0x" + signature_bundle
        return signature_bundle_bytes, nonce

    @staticmethod
    def current_network_genesis_as_json():
        """Returns the default genesis file used by vegacapsule as json."""
        node = Network.list_nodes()[0]
        current_network_genesis_path = pathlib.Path(node.get_tm_home(), "config/genesis.json")
        return Genesis(genesis_path=current_network_genesis_path).genesis

    @staticmethod
    def protocol_upgrade(run_config_path, release_tag):
        """Signals vegacapsule to prep for a protocol upgrade."""
        vegacapsule.protocol_upgrade(run_config_path, release_tag)

    @staticmethod
    def reset_network(config=RESET_NETWORK_CONFIG_FILENAME, reason=None):
        """Resets the network to the state originally specified in the HCL.
        reason:    Optionally specify the reason the scanners were reset, to include in the event logs to aid in
        traceability.
        """
        # TODO: https://github.com/vegaprotocol/vegacapsule/issues/268 means that we currently have to handle this
        # manually, since vegacapsule doesn't reset visor config cases.
        vegacapsule.stop_network()
        # Temp relocate the logs dir and hcl used to start the network.
        logs_dir = str(pathlib.Path(NETWORK_HOME_PATH, "logs"))
        tmp_logs_dir = str(pathlib.Path(NETWORK_HOME_PATH.parent, "tmp_logs"))

        if os.path.exists(tmp_logs_dir):
            shutil.rmtree(tmp_logs_dir)

        shutil.move(logs_dir, tmp_logs_dir)
        shutil.rmtree(settings.NETWORK_HOME_PATH, ignore_errors=True)

        # No matter what, copy the original logs back so that we can investigate all failures in the run
        try:
            # Bootstrap the new network
            vegacapsule.bootstrap(config)
            # Now need to get contract addresses and write to file, so that they can be used by ST elsewhere.
            vegacapsule.ethereum_wait()
            if not ERC20_CONTRACT_ADDRESS_FILE.parent.exists():
                os.mkdir(ERC20_CONTRACT_ADDRESS_FILE.parent)
            addresses = vegacapsule.get_smart_contract_addresses()
            with open(ERC20_CONTRACT_ADDRESS_FILE, "w+") as addr_file:
                addr_file.write(addresses)

            # Supposed to do something similar for validators:
            validators = vegacapsule.list_validators(raw=True)
            with open(pathlib.Path(NETWORK_HOME_PATH, "validators.json"), "w+") as v_file:
                v_file.write(validators)

            # Must also init multisig
            vegacapsule.multisig_init()
            # Wipe context object, since none of those pubkeys apply anymore
            # We do, however, want to save the current test name, and put it back in the clean context.
            context = settings.get_context()
            current_test_name = context["current_test_name"]
            context.clear()
            context["current_test_name"] = current_test_name
            # Must refresh urls and channels, in case the type of network changed, i.e: Data node ports, etc...
            settings.setup_base_urls()
            api.refresh_channels()
            Network.wait_for_network_ready()

        finally:
            shutil.copytree(tmp_logs_dir, logs_dir, dirs_exist_ok=True)

        # Now sort supporting test infrastructure to be OK with the new network
        Network.context_setup(context)
        conftest.restart_scanners(clean=False, reason=reason)

    @staticmethod
    def context_setup(context):
        """Do this setup in a non-fixture function, so that it can be called again by test code if we need to reset context,
        such as when the network is reset."""
        context.setdefault("pubkeys", {})
        # store all network params from datanode ListNetworkParameters which are our network startup values
        logging.info(f"Storing startup genesis network params")

        # store network params from startup genesis set
        # DEFAULT_NETWORK_INFRA_HCL_FILE

        def extract_from_capsule_config(param_str, find_param):
            if find_param == "blockchains.ethereumConfig":
                return networkMod.return_network_param("blockchains.ethereumConfig")
            param_list = param_str.split('"')[1::2]
            try:
                key_pos = [i for i, x in enumerate(param_list) if x == find_param][0]
            except IndexError:
                return None
            val_pos = key_pos + 1
            return param_list[val_pos]

        with open(settings.DEFAULT_HCL_FILE) as vc_config:
            obj = load(vc_config)
            clean_params = (
                obj["network"]["testnet"]["genesis_template"].replace("\n", "").replace("\t", "").replace("\\", "")
            )
            # iterate over hcl nps using core list
            nps = clean_params[clean_params.find("network_parameters") + 20 :]

            # we only maintain a list of default params where they exist on genesis
            di = []
            for np in networkMod.GetNetworkParams()["networkParameters"]:
                if np["key"] in clean_params:
                    default_val = extract_from_capsule_config(nps, np["key"])
                    if default_val is not None:

                        di.append({"key": np["key"], "value": default_val})

            context[network_params] = {d["key"]: d["value"] for d in di}

        context["pubkey:eth_address"] = []
        Network.add_nodes_to_context()

    @staticmethod
    def add_nodes_to_context():
        """
        Add node pubkeys to a context object.
        """
        c = settings.get_context()
        # Add pubkeys for the validators so that we can send validator transactions.
        for node in Network.list_nodes(mode="validator"):
            ruser, node_wallet_pk = networkMod.wallet_return_token(node.get_node_id())
            c["pubkeys"][ruser] = node_wallet_pk


class WalletService:
    def __init__(self, job_name, home_path):
        self.job_name = job_name
        self.home_path = home_path

    def stop(self):
        """
        Stop the wallet-service
        """
        vegacapsule.stop_job(self.job_name)

    def start(self):
        """
        Start the wallet-service
        """
        vegacapsule.start_job(self.job_name)

    def restart(self):
        """
        Restart the wallet-service
        """
        self.stop()
        self.start()

    def read_network_config(self):
        """
        Return the network config file that wallet-service is run with
        """
        network_cfg_path = os.path.join(self.home_path, "config", "wallet-service", "networks", "DV.toml")
        logging.info(f"getting wallet-service config at: {network_cfg_path}")
        return toml.load(network_cfg_path)

    def write_network_config(self, new_cfg):
        """
        Write `new_cfg` into the network config file the wallet-service is run with
        """
        network_cfg_path = os.path.join(self.home_path, "config", "wallet-service", "networks", "DV.toml")
        with open(network_cfg_path, "w") as f:
            f.write(toml.dumps(new_cfg))


class Node:
    """
    A node in the networkMod, it will consist of a vega-tendermint pair if mode==validator
    or a vega-tendermint-datanode triple if mode==full
    """

    def __init__(self, payload):
        self._payload = payload
        self._conn = None
        self._conn_state = None
        self._conn_datanode = None

    ##### Context functions allow use of:
    # with node:
    #   # call utility functions that use this node.
    def __enter__(self):
        # Replace API object
        logging.info(f"Swapping utility functions to use custom node for APIs..")
        self.old_urls = copy.deepcopy(settings.BASE_URL)
        # Edit URLS.
        core_address = self.get_core_address()
        # Currently, will explode if used for a non-data node. TODO: Add support for core-only by only conditionally
        #  changing the data node URL.
        dn_address = self.get_data_node_address()
        settings.BASE_URL["data_grpc_node"] = dn_address
        settings.BASE_URL["core_grpc_node"] = core_address

        api.refresh_channels()
        # TODO: Currently only replaces data_node and core GRPC URLs. Need to make it replace all.
        return self

    def __exit__(self, type, value, traceback):
        # Put back the old urls
        logging.info(f"Resetting utility functions to use original nodes.")
        settings.BASE_URL = self.old_urls
        api.refresh_channels()

    def core_connection(self):
        """
        Return a connection to the core rpc endpoint for this node. We only attempt to connect on the
        first time this method is called and it is cache afterwards. Unless the node is stopped and then
        it is reset.
        """
        if self._conn is not None:
            return self._conn

        logging.info(f"connecting to {self.get_name()}")
        network_addr = self.get_core_address()
        core_channel = grpc.insecure_channel(network_addr)
        grpc.channel_ready_future(core_channel).result(timeout=10)
        self._conn = trading_grpc.CoreServiceStub(core_channel)

        return self._conn

    def core_state_connection(self):
        """
        Return a connection to the core rpc endpoint for this node. We only attempt to connect on the
        first time this method is called and it is cache afterwards. Unless the node is stopped and then
        it is reset.
        """
        if self._conn_state is not None:
            return self._conn_state

        logging.info(f"connecting to {self.get_name()}")
        network_addr = self.get_core_address()
        core_channel = grpc.insecure_channel(network_addr)
        grpc.channel_ready_future(core_channel).result(timeout=10)
        self._conn_state = trading_state_grpc.CoreStateServiceStub(core_channel)

        return self._conn_state

    def get_core_address(self):
        cfg = self.read_vega_config()
        network_addr = ":".join([get_base_url()["network_addr"], str(cfg["API"]["Port"])])
        return network_addr

    def datanode_connection(self):
        """
        Return a connection to the datanode rpc endpoint for this node. We only attempt to connect on the
        first time this method is called and it is cache afterwards. Unless the node is stopped and then
        it is reset.
        """

        assert self.get_mode() == "full", f"cannot not get data-node connection for node type {self.get_mode()}"
        if self._conn_datanode is not None:
            return self._conn_datanode

        network_addr = self.get_data_node_address()
        logging.info(f"connecting to datanode {self.get_name()} at {network_addr}")
        data_channel_v2 = grpc.insecure_channel(network_addr)
        grpc.channel_ready_future(data_channel_v2).result(timeout=10)
        self._conn_datanode = trading_data_grpc_v2.TradingDataServiceStub(data_channel_v2)

        return self._conn_datanode

    def get_data_node_address(self):
        assert self.get_mode() == "full", f"cannot not get data-node connection for node type {self.get_mode()}"
        cfg = self.read_datanode_config()
        network_addr = ":".join([get_base_url()["network_addr"], str(cfg["API"]["Port"])])
        return network_addr

    def get_name(self):
        return self._payload["Name"]

    def get_index(self):
        return self._payload["Index"]

    def get_relative_index(self):
        return self._payload["RelativeIndex"]

    def get_vega_home(self):
        return self._payload["Vega"]["HomeDir"]

    def get_datanode_home(self):
        return self._payload["DataNode"]["HomeDir"]

    def read_vega_config(self):
        """
        Return the vega config file for this node as a nested dictionary
        """
        cfg_path = os.path.join(self.get_vega_home(), "config", "node", "config.toml")
        return toml.load(cfg_path)

    def get_checkpoint_dir(self):
        """
        Returns the checkpoint directory for this node.
        """
        return os.path.join(self.get_vega_home(), "state", "node", "checkpoints")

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

    def get_datanode_config_path(self):
        return self._payload["DataNode"]["ConfigFilePath"]

    def read_datanode_config(self):
        """
        Return the datanode config file for this node as a nested dictionary
        """
        return toml.load(self.get_datanode_config_path())

    def write_datanode_config(self, new_cfg):
        """
        Write the given dictionary to the datanode config file. To be used in conjunction with
        read_tm_config. Example:
        cfg = node.read_tm_config()
        cfg["field"] = new_value
        node.write_tm_config(cfg)
        """
        with open(self.get_datanode_config_path(), "w") as f:
            f.write(toml.dumps(new_cfg))

    def get_vega_passphrase_file(self):
        return self._payload["Vega"]["NodeWalletPassFilePath"]

    def get_eth_nodewallet_passphrase_file(self):
        return self._payload["Vega"]["NodeWalletInfo"]["EthereumPassFilePath"]

    def get_vega_wallet_recovery_phrase(self):
        return self._payload["Vega"]["NodeWalletInfo"]["VegaWalletRecoveryPhrase"]

    def get_vega_pub_key(self):
        return self._payload["Vega"]["NodeWalletInfo"]["VegaWalletPublicKey"]

    def get_node_id(self):
        return self._payload["Vega"]["NodeWalletInfo"]["VegaWalletID"]

    def get_ethereum_address(self):
        return self._payload["Vega"]["NodeWalletInfo"]["EthereumAddress"]

    def get_ethereum_private_key(self):
        # for all the use-cases for needing the private-key (smart contract fiddling) it will expect the key to start with 0x
        return "0x" + self._payload["Vega"]["NodeWalletInfo"]["EthereumPrivateKey"]

    def get_ethereum_clef_address(self):
        return self._payload["Vega"]["NodeWalletInfo"]["EthereumClefRPCAddress"]

    def get_mode(self):
        return self._payload["Mode"]

    def start(self, snapshot=None, height=None, vega_binary_path=None):
        """
        Start the node
        """
        assert snapshot in {None, "local", "statesync", "manual"}, f"unsupported snapshot start type {snapshot}"

        logging.info(f"starting {self.get_name()} from snapshot type {snapshot} at height {height}")
        tm_config = self.read_tm_config()
        vega_config = self.read_vega_config()
        if snapshot == "statesync":
            trust_height, trust_hash = tendermint.trusted_block_hash(block_height=height)
            tm_config["statesync"]["enable"] = "true"
            tm_config["statesync"]["trust_height"] = trust_height
            tm_config["statesync"]["trust_hash"] = trust_hash
            vega_config["Snapshot"]["StartHeight"] = 0 if height is None else height

        if snapshot == "local":
            tm_config["statesync"]["enable"] = "false"
            vega_config["Snapshot"]["StartHeight"] = 0 if height is None else height

        if snapshot == "manual":
            logging.info("caller has set custom snapshot options")

        if snapshot is None:
            # switch off all snapshot options
            tm_config["statesync"]["enable"] = "false"
            vega_config["Snapshot"]["StartHeight"] = 0

        self.write_tm_config(tm_config)
        self.write_vega_config(vega_config)
        vegacapsule.start_node(self.get_name(), vega_binary_path)

    def stop(self, keep_pre_generated=False):
        """
        Stop the node
        """
        vegacapsule.stop_node(self.get_name(), keep_pre_generated=keep_pre_generated)
        self._conn = None

    def clean(self):
        """
        Clean the vega & tendermint directories. (Calls unsafe_reset_all)
        """
        vega_commands.vega_unsafe_reset_all(self)
        vega_commands.tm_unsafe_reset_all(self)

    def statistics(self, as_json=False):
        stub = self.core_connection()
        response = stub.Statistics(Empty()).statistics
        if as_json:
            response = json.loads(MessageToJson(response))
        return response

    def stake_linkings(self, party=None, as_json=False):
        stub = self.core_state_connection()
        req = api.crs.ListPartiesStakeRequest(party=party)
        response = stub.ListPartiesStake(req).parties_stake
        if as_json:
            response = json.loads(MessageToJson(response))
        return response

    def markets(self, as_json=False):
        """
        Return this core node's view of markets. Note that this will not include settled
        historic markets since they only persist in the data node.
        """
        stub = self.core_state_connection()
        req = api.crs.ListMarketsRequest()
        response = stub.ListMarkets(req).markets
        logging.info(f"THING {response}")
        if as_json:
            response = json.loads(MessageToJson(response))
            logging.info(f"POST {response}")
        return response

    def get_most_recent_history_segment(self):
        stub = self.datanode_connection()
        try:
            response = stub.GetMostRecentNetworkHistorySegment(Empty())
            return json.loads(MessageToJson(response, including_default_value_fields=True))
        except grpc.RpcError as e:
            logging.info(f"get_most_recent_history_segment Exception is {e}")
            return e

    def get_datanode_grpc_response_headers(self):
        stub = self.datanode_connection()
        try:
            response, call = stub.GetMostRecentNetworkHistorySegment.with_call(Empty())
            return call.code, call.initial_metadata()
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.UNAVAILABLE:
                logging.info(f"Waiting for network ready. Currently: Data node RPC 'UNAVAILABLE' error.")
            else:
                logging.exception(f"Datanode not yet ready - Data node RPC error.")
            return e.code, e.initial_metadata()

    def get_list_of_all_history_segments(self, datanode_home=""):
        stub = self.datanode_connection()
        response = stub.ListAllNetworkHistorySegments(Empty())
        return json.loads(MessageToJson(response, including_default_value_fields=True))

    def get_datanode_order_by_ref(self, order_ref=None, time_out=30, assert_response=True):
        stub = self.datanode_connection()
        order = {}
        now = time.time()
        while time.time() <= now + time_out:
            try:
                request = api.trd_v2.ListOrdersRequest(
                    filter=api.trd_v2.OrderFilter(reference=str(order_ref), live_only=True)
                )
                response = stub.ListOrders(request)
                if len(response.orders.edges) == 0:
                    continue
                else:
                    order = json.loads(
                        MessageToJson(response.orders.edges[0].node, including_default_value_fields=True)
                    )
                    break
            except IndexError or grpc.RpcError:
                time.sleep(0.2)
        if assert_response:
            if len(order) == 0:
                logging.info(f"Order not found via {order_ref=}")
            assert order, f"Unable to retrieve ListOrdersRequest within {time_out=} seconds {order_ref=} {order=}"
        return order

    def wait_until_ready(self):
        """
        Wait until the node is actively part of the networkMod and has finished replaying
        """
        # given that the average blocktime of the network is 1 second we can have a max time to replay
        # as current-block seconds since replaying *should* be quicker. In the future we could use snapshot-state-sync
        # instead which would then have a max wait time of the more constant snapshot-interval-seconds and not be dependent
        # on the overall length of the chain
        target_block_height = networkMod.get_api_statistics().statistics.block_height
        end_time = time.time() + target_block_height

        # if the node falls out of consensus it will be stuck at the same block height so we given it 10 seconds
        # to move on from a block else we call it a failure
        max_block_time = 10
        last_block_height = 0
        time_at_last_block_height = time.time()

        replay_finished = False
        error_count = 0
        logging.info(f"waiting for {self.get_name()} to replay chain, max timeout {target_block_height} seconds")
        while time.time() <= end_time and not replay_finished:
            time.sleep(1)
            try:
                stats = self.statistics(as_json=True)
                block_height = stats.get("blockHeight")
                if block_height is None:
                    logging.info("no block height in statistics, node is maybe still starting")
                    error_count += 1
                    if error_count == 30:
                        assert False, f"{self.get_name()} Node not ready: no block height in statistics for 30 secs"
                    continue

                logging.info(f"node {self.get_name()} block-height {block_height} target {target_block_height}")
                replay_finished = int(block_height) >= int(target_block_height)

                if last_block_height == int(block_height):
                    assert (
                        time.time() < time_at_last_block_height + max_block_time
                    ), f"node has been stuck on block {last_block_height} got {max_block_time} seconds"
                    continue

                last_block_height = int(block_height)
                time_at_last_block_height = time.time()
            except grpc.FutureTimeoutError as e:
                logging.info(f"{self.get_name()} Node not ready: FutureTimeoutError.")
                error_count += 1
                if error_count == 30:
                    assert False, f"{self.get_name()} Node not ready: FutureTimeoutError for 30 secs"
                continue

        assert replay_finished, f"node {self.get_name()} took too long to replay"


class Token:
    """
    Class that instantiates a token
    """

    def __init__(self, erc20_token="VEGA", contract_instance=None, contract_address=None):
        assert not (contract_instance and contract_address), "Please provide one of address/instance - or none for VEGA"
        if not contract_instance:
            if not contract_address:
                contract_address = networkMod.get_ethereum_addresses(contract=erc20_token)
            self.instance = networkMod.web3_instance(contract_address, "Base_Faucet_Token_ABI")[0]
        else:
            self.instance = contract_instance
        self.address = self.instance.address
        self.token_name = erc20_token

    def transfer_eth_to_address(self, to_eth_account, tokens=0):
        """
        creates new eth account using raw trx
        trx signed by main eth account private key
        use faucet to generate tokens on main account (24hr max)
        transfer tokens from main account to new account
        """
        from_eth_acc = networkMod.get_eth_accounts()[0]
        nonce = networkMod.make_nonce()
        tx = {
            "from": from_eth_acc,
            "nonce": nonce,
            "to": to_eth_account,
            "value": get_w3().to_wei(100, "ether"),
            "gas": 6721975,
            "gasPrice": get_w3().to_wei("50", "gwei"),
        }
        signed_tx = get_w3().eth.account.sign_transaction(
            tx, private_key="0xa37f4c2a678aefb5037bf415a826df1540b330b7e471aa54184877ba901b9ef0"
        )
        txn_hash = get_w3().eth.send_raw_transaction(signed_tx.rawTransaction)
        if tokens > 0:
            balance_main_acc = self.instance.functions.balanceOf(networkMod.get_eth_accounts()[0]).call()
            dps = self.instance.functions.decimals().call()
            amt = tokens * (10**dps)
            if balance_main_acc == 0:
                # faucet tokens in from account
                self.instance.functions.faucet().transact({"from": networkMod.get_eth_accounts()[0]})
            self.instance.functions.transfer(to_eth_account, amt).transact({"from": networkMod.get_eth_accounts()[0]})
            new_balance_main_acc = self.instance.functions.balanceOf(networkMod.get_eth_accounts()[0]).call()
            new_balance_new_acc = self.instance.functions.balanceOf(to_eth_account).call()
        else:
            new_balance_main_acc = self.instance.functions.balanceOf(networkMod.get_eth_accounts()[0]).call()
            new_balance_new_acc = self.instance.functions.balanceOf(to_eth_account).call()
        logging.info(
            f"Created eth account {to_eth_account} hash {txn_hash.hex()} has {new_balance_new_acc} {self.token_name} "
            f"tokens / from acc balance now {new_balance_main_acc}"
        )
        return txn_hash.hex()

    def erc20_token_formatter(self, fixed=None):
        dps = self.instance.functions.decimals().call()
        if fixed is None:
            logging.info("Randomizing token amount")
            tokens = int(str(random.randint(1, 9)) + ("0" * dps))
        else:
            logging.info(f"Number of tokens passed in before Formatting is {fixed}")
            if str(fixed).find(".") > 0:
                dps = dps - (len(str(fixed)) - (str(fixed).find(".") + 1))
                fixed = int(str(fixed).replace(".", ""))
            tokens = int(str(fixed) + ("0" * dps))
            logging.info(f"Formatted tokens is {tokens}")
        return tokens

    def faucet_token(self, tokens, to_eth_account, main_eth_account):
        logging.info("Faucet %s tokens to eth_account %s", tokens, to_eth_account)
        try:
            txn_hash = self.instance.functions.faucet(to_eth_account, tokens).transact({"from": main_eth_account})
        except exceptions.ContractLogicError as exc:
            raise Exception(
                f"failed to faucet {tokens} [@{self.address}] from " f"{main_eth_account} to {to_eth_account}"
            ) from exc
        return txn_hash

    def issue_token(self, tokens, to_eth_account, main_eth_account):
        try:
            txn_hash = self.instance.functions.issue(to_eth_account, tokens).transact({"from": main_eth_account})
        except exceptions.ContractLogicError as exc:
            raise Exception(
                f"failed to issue {tokens} [@{self.address}] from " f"{main_eth_account} to {to_eth_account} {exc}"
            ) from exc

        txn_receipt = None
        count = 0
        while txn_receipt is None and (count < 10):
            logging.debug("No receipt")
            try:
                count += 1
                txn_receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                break
            except:
                pass
            time.sleep(0.2)
        assert txn_receipt is not None
        assert txn_receipt.status == 1, f"Receipt status is unsuccessful"
        logging.info(f"Issued {tokens} tokens to eth_account {to_eth_account}")
        return txn_receipt

    def process_approval_receipt(self, receipt):
        logging.info("Waiting for logs from approval receipt...")
        c = 0
        logs = None
        log_dict = {}
        while c < 25 and logs is None:
            logs = self.instance.events.Approval().process_receipt(receipt)
            logs_args = logs[0].get("args")
            log_dict = dict(logs_args)
            c += 1
            time.sleep(0.2)
        assert log_dict is not {}
        logging.info(f"Received logs from approval receipt...took {c} attempt(s)")
        return log_dict

    def balanceOfToken(self, to_eth_account):
        balance = self.instance.functions.balanceOf(to_eth_account).call()
        return balance

    def totalSupply(self):
        balance = self.instance.functions.totalSupply().call()
        return balance

    def transferToken(self, to_eth_account, tokens):
        self.instance.functions.transfer(self.address, tokens).transact({"from": to_eth_account})

    def getTokenWalletBalance(self, eth_account):
        """
        /// @dev This is IStake.total_staked
        /// @return total tokens staked on contract
        function total_staked() external override view returns (uint256) {
          return Ierc20(_staking_token).balanceOf(address(this));
        }
        """
        balance = self.instance.functions.balanceOf(eth_account).call()
        return balance

    def approve_transaction(self, contract_address, tokens_to_approve, ethereum_wallet, signer_key=None, timeout=10):
        """
        With erc20 token, it's very rare that you as the user iniate moving funds.
        it's usually another contract which is gonna transfer funds from your wallet to somewhere else.
        So we tell the contract of the erc20 token (e.g: DAI) that contract at address 0x....
        is allowed to transfer tokens from your eth wallet for a given amount.
        """
        txn_hash = None
        try:
            if signer_key is not None:  # Ganache, or hosted key case.
                txn = self.instance.functions.approve(contract_address, tokens_to_approve).build_transaction(
                    {
                        "from": ethereum_wallet,
                        "nonce": get_w3().eth.get_transaction_count(ethereum_wallet),
                        "gas": 75000,  # Apparently a reasonable upper limit for this transaction
                    }
                )
                signed_txn = get_w3().eth.account.sign_transaction(txn, signer_key)
                txn_hash = get_w3().eth.send_raw_transaction(signed_txn.rawTransaction)
            else:
                txn_hash = self.instance.functions.approve(contract_address, tokens_to_approve).transact(
                    {"from": ethereum_wallet}
                )
        except exceptions.ContractLogicError as exc:
            raise Exception(
                f"ContractLogicError / failed to approve {tokens_to_approve} contract {contract_address} using {ethereum_wallet} {exc}"
            ) from exc
        except Exception as error:
            raise Exception(
                f"failed to approve {tokens_to_approve} contract {contract_address} using {ethereum_wallet} {error}"
            ) from error

        approve_receipt = None
        count = 0
        while approve_receipt is None and (count < timeout):
            logging.debug("No receipt")
            try:
                count += 1
                approve_receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                break
            except exceptions.ContractLogicError as error:
                logging.info(
                    f"get_w3().eth.get_transaction_receipt {txn_hash.hex()} produces ContractLogicError {error}"
                )
                pass
            except Exception as err:
                logging.info(f"get_w3().eth.get_transaction_receipt wia{txn_hash.hex()} produces error {err}")
                pass
            time.sleep(0.2)
        assert approve_receipt is not None, f"No contract receipt found for txn_hash {txn_hash.hex()}"
        assert approve_receipt.status == 1
        logging.info(f"Contract receipt generated with completed status")
        logging.info(f"Ethereum address {ethereum_wallet} approves transfer of {tokens_to_approve} tokens")
        event = self.process_approval_receipt(approve_receipt)
        assert event["value"] == tokens_to_approve
        return approve_receipt


class StakingBridge:
    """
    Class that allows interactions with the Staking bridge contract
    """

    def __init__(self):
        """
        Instantiates an instance of the staking bridge contract
        """
        super().__init__()
        instance, address = networkMod.web3_instance(
            networkMod.get_ethereum_addresses("staking_bridge"), "Vega_Staking_Bridge_ABI"
        )
        self.instance = instance
        self.address = address

    def stakingBridgeBalance(self, target_address, vega_pub_key):
        """
        /// @dev This is IStake.stake_balance
        /// @param target Target address to check
        /// @param vega_public_key Target vega public key to check
        /// @return the number of tokens staked for that address->vega_public_key pair
        function stake_balance(address target, bytes32 vega_public_key) external override view returns (uint256) {
          return  stakes[target][vega_public_key];
        }
        """
        balance = 0
        try:
            balance = self.instance.functions.stake_balance(target_address, "0x" + vega_pub_key).call()
        except ContractLogicError as exc:
            raise Exception(f"ContractLogicError / revert error on stake_balance {exc}") from exc
        except Exception as error:
            raise Exception(f"revert error on stake_balance {error}") from error
        return balance

    def removeStakeFromStakingBridge(self, staking_amt, wallet_public_key, eth_account):
        """
        /// @notice This removes specified amount of stake of available to user
        /// @dev Emits Stake_Removed event if successful
        /// @param amount Amount of tokens to remove from staking
        /// @param vega_public_key Target Vega public key from which to deduct stake
        function remove_stake(uint256 amount, bytes32 vega_public_key) public {
        stakes[msg.sender][vega_public_key] -= amount;
        require(Ierc20(_staking_token).transfer(msg.sender, amount));
        emit Stake_Removed(msg.sender, amount, vega_public_key);
        }
        """
        logging.info(
            f"Contract function to remove {staking_amt} staked tokens from staking bridge for vega wallet {wallet_public_key}"
        )
        txn_hash = self.instance.functions.remove_stake(staking_amt, "0x" + wallet_public_key).transact(
            {"from": eth_account}
        )
        stake_receipt_status = 0
        stake_receipt = None
        count = 0
        while stake_receipt_status == 0 and (count < 10):
            logging.debug("No Receipt")
            try:
                stake_receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                stake_receipt_status = stake_receipt.status
            except:
                pass
            time.sleep(0.2)
        assert stake_receipt_status == 1, f"remove_stake failed!"
        return stake_receipt, txn_hash

    def stakeAssetToStakingBridge(
        self,
        staking_amt,
        wallet_public_key,
        target_account,
        signer_key=None,
        timeout=100,
    ):
        """
            function stake(uint256 amount, bytes32 vega_public_key) public {
          require(Ierc20(_staking_token).transferFrom(msg.sender, address(this), amount));
          stakes[msg.sender][vega_public_key] += amount;
          emit Stake_Deposited(msg.sender, amount, vega_public_key);
        }

        """
        txn_hash = None
        c = 0
        while True:
            c += 1
            if c > timeout * 5:
                break
            try:
                fnc = self.instance.functions.stake(staking_amt, "0x" + wallet_public_key)
                if signer_key is None:  # Ganache, or hosted key case.
                    txn_hash = fnc.transact({"from": target_account})
                else:
                    txn = fnc.build_transaction(
                        {
                            "from": target_account,
                            "nonce": get_w3().eth.get_transaction_count(target_account),
                            "gas": 75000,
                            # Apparently a reasonable upper limit for this transaction
                        }
                    )
                    signed_txn = get_w3().eth.account.sign_transaction(txn, signer_key)
                    txn_hash = get_w3().eth.send_raw_transaction(signed_txn.rawTransaction)
                if isinstance(txn_hash, bytes):
                    # logging.info("bytes txn_hash %s" % txn_hash)
                    break
            except exceptions.ContractLogicError as error:
                logging.info(error)
                sys.exit(1)
            time.sleep(0.2)
        stake_receipt = None
        while c < timeout * 5:
            c += 1
            try:
                stake_receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                if stake_receipt.status == 1:
                    break
            except:
                pass
            logging.debug(stake_receipt)
            time.sleep(0.2)
        assert stake_receipt.status == 1, f"get receipt for trx failed"
        logging.info(
            f"Staked {staking_amt} tokens via vega wallet {wallet_public_key} to the staking bridge from eth_account {target_account}"
        )
        return stake_receipt

    def transferStake(self, staking_amt, wallet_public_key, from_address, to_address):
        """
        /// @notice This transfers all stake from the sender's address to the "new_address"
        /// @dev Emits Stake_Transfered event if successful
        /// @param amount Stake amount to transfer
        /// @param new_address Target ETH address to recieve the stake
        /// @param vega_public_key Target Vega public key to be credited with the transfer
        function transfer_stake(uint256 amount, address new_address, bytes32 vega_public_key) public {
          stakes[msg.sender][vega_public_key] -= amount;
          stakes[new_address][vega_public_key] += amount;
          emit Stake_Transferred(msg.sender, amount, new_address, vega_public_key);
          }
        """
        txn_hash = self.instance.functions.transfer_stake(staking_amt, to_address, "0x" + wallet_public_key).transact(
            {"from": from_address}
        )
        stake_receipt_status = 0
        count = 0
        stake_receipt = None
        while stake_receipt_status == 0 and (count < 30):
            try:
                stake_receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                stake_receipt_status = stake_receipt.status
                logging.debug(stake_receipt_status)
            except:
                pass
            time.sleep(0.2)
            count += 1
        assert stake_receipt_status == 1, f"Failed to get a successful receipt status from transfer_stake"
        return stake_receipt, txn_hash


class ERC20Bridge:
    """
    Class that allows interactions with the erc20 bridge contract
    """

    def __init__(self):
        """
        Instantiates an instance of the erc20 bridge contract
        """
        super().__init__()
        instance, _ = networkMod.web3_instance(networkMod.get_ethereum_addresses("erc20_bridge_1"), "ERC20_bridge_ABI")
        self.instance = instance
        self.address = instance.address
        self.main_eth_address = networkMod.get_eth_accounts()[0]

    def list_asset(
        self,
        asset_source,
        vega_asset_id,
        lifetime_limit,
        withdraw_threshold,
        signature_bundle,
        nonce,
    ):
        """
        List a new asset on the ERC20 bridge.
        Signature bundle and nonce are as supplied by Data node list_asset API.
        """
        logging.info(f"Listing new ERC20 asset on the bridge: {asset_source}")

        try:
            txn_hash = self.instance.functions.list_asset(
                asset_source,
                "0x" + vega_asset_id,
                int(lifetime_limit),
                int(withdraw_threshold),
                int(nonce),
                signature_bundle,
            ).transact({"from": self.main_eth_address})
        except exceptions.ContractLogicError as exc:
            raise Exception(f"failed to list asset: {exc}") from exc
        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                receipt_status = receipt.status
            except:
                pass
            time.sleep(0.2)
            count += 1
        assert receipt_status == 1, f"Failed to get a successful receipt status for listing asset"
        logging.info(f"Receipt was {receipt}")
        return receipt, txn_hash

    def set_asset_limits(
        self,
        asset_source,
        withdraw_threshold,
        lifetime_limit,
        signature_bundle,
        nonce,
    ):
        """
        Set asset limits on the ERC20 bridge.
        Signature bundle and nonce are as supplied by Data node list_asset API.
        """
        logging.info(f"Setting ERC20 asset limits on the bridge: {asset_source}")

        try:
            txn_hash = self.instance.functions.set_asset_limits(
                asset_source, int(lifetime_limit), int(withdraw_threshold), int(nonce), signature_bundle
            ).transact({"from": self.main_eth_address})
        except exceptions.ContractLogicError as exc:
            raise Exception(f"failed to set asset limits asset: {exc}") from exc
        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                receipt_status = receipt.status
            except:
                pass
            time.sleep(0.2)
            count += 1
        assert receipt_status == 1, f"Failed to get a successful receipt status for listing asset"
        logging.info(f"Receipt was {receipt}")
        return receipt, txn_hash

    def remove_asset(self, asset_source):
        """
        Remove an asset on the ERC20 bridge
        """
        logging.info(f"Removing ERC20 asset from the bridge: {asset_source}")
        nonce = networkMod.make_nonce()
        # build signature bundle using private node keys
        nodes = Network.list_nodes(mode="validator")
        signature_bundle = ""
        logging.info(f"Building signature bundle from validators")
        for n in nodes:
            node_home = n.get_vega_home()
            node_wallet_pass = n.get_vega_passphrase_file()
            signature = vega_commands.vega_bridge_erc20_remove_asset(
                node_home, asset_source, nonce, self.address, node_wallet_pass
            )
            signature_bundle += signature[2:].strip("\n")
        signature_bundle_bytes = "0x" + signature_bundle
        try:
            txn_hash = self.instance.functions.remove_asset(asset_source, int(nonce), signature_bundle_bytes).transact(
                {"from": self.main_eth_address}
            )
        except exceptions.ContractLogicError as exc:
            raise Exception(f"failed to list asset: {exc}") from exc
        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                receipt_status = receipt.status
            except:
                pass
            time.sleep(0.2)
            count += 1
        assert receipt_status == 1, f"Failed to get a successful receipt status for removing asset from bridge"
        return receipt, txn_hash

    def set_global_resume(self):
        logging.info(f"Attempting to exec global resume on erc20 Bridge...")
        nonce = networkMod.make_nonce()
        # build signature bundle using private node keys
        nodes = Network.list_nodes(mode="validator")
        signature_bundle = ""
        logging.info(f"Building signature bundle from validators")
        for n in nodes:
            node_home = n.get_vega_home()
            node_wallet_pass = n.get_vega_passphrase_file()
            signature = vega_commands.vega_bridge_erc20_set_global_resume(
                node_home, str(nonce), self.address, node_wallet_pass
            )
            signature_bundle += signature[2:].strip("\n")
        signature_bundle_bytes = "0x" + signature_bundle
        try:
            txn_hash = self.instance.functions.global_resume(int(nonce), signature_bundle_bytes).transact(
                {"from": self.main_eth_address}
            )
        except exceptions.ContractLogicError as exc:
            if "bridge not stopped" in str(exc):
                return str(exc), None
            raise Exception(f"failed to set_global_resume {exc}") from exc
        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                receipt_status = receipt.status

            except:
                pass
            time.sleep(0.2)
            count += 1
        assert receipt_status == 1, f"Failed to get a successful receipt status from global_resume"

        return receipt, txn_hash

    def erc20_deposits(
        self, context, token, trader, trader_eth, amount, confirm_event=True, confirm_wallet=True, already_scaled=False
    ):
        logging.info("erc20 Token deposit - start")
        if "str" in str(type(token)):
            token = Token(token)
        erc20_asset_id = self.get_vega_asset_id(token.address).strip("0x")
        pre_deposit_balance = accountsMod.GetPartyAccountBal(context, trader, "General", erc20_asset_id)
        pubkey = context["pubkeys"][trader]
        if not already_scaled:
            deposit_amt = token.erc20_token_formatter(fixed=amount)
        else:
            deposit_amt = amount
        logging.info(f"ERC20 Deposit {deposit_amt=} from eth account {trader_eth=} to {pubkey=}")

        start = get_time()
        deposit_logs = self.erc20_deposit_workflow(
            token, wallet_public_key=pubkey, test_eth_account=trader_eth, no_of_tokens_to_mint_override=deposit_amt
        )
        if "execution reverted" in deposit_logs:  # handles reversions on contract
            return deposit_logs

        assert isinstance(deposit_logs["txn_hash"], str)
        if confirm_event:
            logging.info("Locating EEF deposit event in core events...")
            now = time.time()
            ebus_evnts = utils.scan_events(
                busEventTypeDict.get("Deposit")["Name"],
                state="STATUS_FINALIZED",
                search_list=[deposit_logs["txn_hash"]],
                tmout=now + 120,
                rows_reqd=1,
                pubkey=pubkey,
            )

            assert len(ebus_evnts) > 0, "unable to find deposit STATUS_FINALIZED event"

        if confirm_wallet:
            expected_wallet_balance = pre_deposit_balance + deposit_amt
            accountsMod.WaitUpdatePartyAccountBal(context, trader, "General", erc20_asset_id, expected_wallet_balance)
            logging.info(f"Vega wallet deposit confirmed for party {pubkey} new balance is {expected_wallet_balance}")
        logging.info("ERC20 Token deposit - end %s secs" % (get_time() - start))
        return deposit_logs, ebus_evnts

    @timefunc
    def erc20_deposit_workflow(
        self,
        token,
        wallet_public_key,
        test_eth_account,
        no_of_tokens_to_mint_override=None,
    ):
        asset_id = self.get_vega_asset_id(token.address)
        # Get balance of account [0] wallet created by ganache

        pre_issue_eth_token_balance = token.getTokenWalletBalance(test_eth_account)
        logging.info(f"Token pre-issue balance={pre_issue_eth_token_balance}")
        if no_of_tokens_to_mint_override is not None:
            tokens = no_of_tokens_to_mint_override
        else:
            tokens = token.erc20_token_formatter()  # generate random tokens#

        #  minting tokens into local wallet
        token.issue_token(tokens, test_eth_account, self.main_eth_address)
        # possible there may be already a balance at the eth address with want to issue to
        updated_token_balance = token.getTokenWalletBalance(test_eth_account)
        assert (
            updated_token_balance == pre_issue_eth_token_balance + tokens
        ), f"Ethereum wallet {test_eth_account} balance mismatch after issue {pre_issue_eth_token_balance=} {tokens=} {updated_token_balance=}"
        logging.info(f"Eth address {test_eth_account} post-issue balance={updated_token_balance}")

        # use token contract to approve the bridge to spend
        approval_receipt = token.approve_transaction(self.address, tokens, test_eth_account)
        assert approval_receipt.status == 1, "unable to get receipt for erc20 token approval"

        # use bridge contract instance to deposit tokens
        deposit_receipt, txn_hash = self.depositTokentoVegaWallet(
            token.address, tokens, wallet_public_key, test_eth_account
        )
        assert txn_hash, f"Failed to deposit ERC20 token with error: {deposit_receipt}"
        assert deposit_receipt.status == 1, "unable to get receipt for erc20 token deposit"

        event = self.instance.events.Asset_Deposited().process_receipt(deposit_receipt)
        eth_token_balance = token.getTokenWalletBalance(test_eth_account)

        logs_args = event[0].get("args")
        log_dict = dict(logs_args)
        log_dict["txn_hash"] = bytearray(txn_hash).hex()
        log_dict["asset_id"] = asset_id
        log_dict["eth_token_balance"] = eth_token_balance
        log_dict["vega_wallet_balance"] = tokens
        # check final balance on token instance for from account

        assert (
            eth_token_balance == updated_token_balance - tokens
        ), f"Token balance mismatch after deposit {eth_token_balance=} {updated_token_balance=} {tokens=}"
        return log_dict

    def erc20_withdrawals(
        self,
        context,
        token,
        trader,
        trader_eth,
        amount,
        confirm_withdrawal=True,
        already_scaled=False,
        expected_status="STATUS_FINALIZED",
        withdraw_retry=False,
        tx_err=None,
    ):
        logging.info("erc20 Token withdrawals for users - start")
        if "str" in str(type(token)):
            token = Token(token)
        erc20_asset_id = self.get_vega_asset_id(token.address)
        if erc20_asset_id[0:2] == "0x":
            erc20_asset_id = erc20_asset_id[2:]
        pre_bal = accountsMod.GetPartyAccountBal(context, trader, "General", erc20_asset_id)
        logging.info(f"Pre withdraw vega wallet balance {pre_bal}")

        # sign/confirm withdraw submission
        wth_id, found_state = networkMod.submit_vega_withdraw_asset(
            context,
            trader,
            erc20_asset_id,
            amount,
            trader_eth,
            already_scaled=already_scaled,
            expected_status=expected_status,
            tx_err=tx_err,
        )

        if tx_err is not None:
            assert wth_id == None and found_state is not None
            return wth_id, found_state

        if (expected_status == "STATUS_REJECTED" and found_state == "STATUS_REJECTED") or confirm_withdrawal == False:
            return wth_id, found_state

        pubkey = context["pubkeys"][trader]
        response_erc20_vega = networkMod.get_withdrawal_vega_approval(wth_id)
        logging.info(f"Running smart contract withdrawing {amount} from vega wallet {pubkey} to eth {trader_eth}")
        withdrawal_response = self.erc20_withdrawal_workflow(
            token,
            wallet_public_key=pubkey,
            response_erc20_vega=response_erc20_vega,
            test_eth_account=trader_eth,
            amount=amount,
            already_scaled=already_scaled,
            withdraw_retry=withdraw_retry,
        )

        scaled_withdrawal_amount = token.erc20_token_formatter(fixed=amount) if not already_scaled else amount
        assert networkMod.confirm_withdraw_success(
            context, pre_bal, scaled_withdrawal_amount, trader, "General", erc20_asset_id
        )
        withdrawal_response["withdrawal_id"] = wth_id
        return withdrawal_response

    def erc20_withdrawal_workflow(
        self,
        token,
        wallet_public_key,
        response_erc20_vega,
        test_eth_account,
        amount,
        already_scaled=False,
        withdraw_retry=False,
    ):
        function_start_time = time.time()
        amount = token.erc20_token_formatter(fixed=amount) if not already_scaled else amount
        asset_id = self.get_vega_asset_id(token.address)

        # Get pre withdrawal balance of target eth wallet created by ganache
        token_balance = token.getTokenWalletBalance(test_eth_account)
        logging.info(f"erc20Withdrawal getTokenWalletBalance returns {amount}")

        # use token contract to approve the bridge to spend
        approval_receipt = token.approve_transaction(self.address, amount, test_eth_account)
        assert approval_receipt.status == 1

        # get default_withdraw_delay from asset to control delay before we
        # run the withdraw asset function

        threshold = self.get_withdraw_threshold(token.address)
        timeout = 2
        if amount >= threshold:
            withdraw_delay = self.get_default_withdraw_delay()
            timeout = withdraw_delay + 5
            logging.info(
                f"Withdrawals - amount {amount} is > threshold {threshold} so "
                f"there will be a delay {withdraw_delay}s...."
            )

        now = time.time()
        withdraw_receipt = None

        # if withdraw_retry is set to true then we are polling until timeout
        if withdraw_retry:
            while now + timeout > time.time():
                try:
                    withdraw_receipt, txn_hash = self.withdraw_asset_to_ethereum(
                        test_eth_account=test_eth_account,
                        address=token.address,
                        amount=response_erc20_vega.amount,
                        nonce=response_erc20_vega.nonce,
                        creation=response_erc20_vega.creation,
                        signatures=response_erc20_vega.signatures,
                    )

                    logging.info(f"{withdraw_receipt=} {txn_hash=}")
                    if withdraw_receipt.status == 1:
                        break

                except ContractLogicError as e:
                    logging.info(f"Exception raised {e} - it is expected as the withdraw is above threshold")
                    assert "large withdraw is not old enough" in str(e)

                time.sleep(0.2)

        if withdraw_receipt is None:
            if withdraw_retry:
                logging.info(f"Polling for successful withdraw failed - timeout expired - trying one more time")

            withdraw_receipt, txn_hash = self.withdraw_asset_to_ethereum(
                test_eth_account=test_eth_account,
                address=token.address,
                amount=response_erc20_vega.amount,
                nonce=response_erc20_vega.nonce,
                creation=response_erc20_vega.creation,
                signatures=response_erc20_vega.signatures,
            )

        assert withdraw_receipt.status == 1, f"Withdrawal failed: {withdraw_receipt}, {txn_hash}"

        # check final balance on token instance for from account

        logging.info(f"Contract withdrawal hash {txn_hash} receipt {withdraw_receipt}")

        final_token_balance = token.getTokenWalletBalance(test_eth_account)
        logs = self.instance.events.Asset_Withdrawn().process_receipt(withdraw_receipt)
        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        log_dict["txn_hash"] = bytearray(txn_hash).hex()
        log_dict["asset_id"] = asset_id
        log_dict["function_execution_time"] = int(time.time() - function_start_time)
        assert final_token_balance > token_balance, "Eth account token balance has not been increased due to withdrawal"
        logging.info("Withdrawal from pubkey %s successful" % wallet_public_key)
        return log_dict

    def get_vega_asset_id(self, asset_source):
        asset_id = self.instance.functions.get_vega_asset_id(asset_source).call()
        hex_asset_id = asset_id.hex()
        return hex_asset_id

    def depositTokentoVegaWallet(self, asset_source, amount, wallet_public_key, eth_account):
        logging.info(f"Contract function to deposit {amount} tokens to vega wallet {wallet_public_key}")
        deposit_receipt = None
        try:
            txn_hash = self.instance.functions.deposit_asset(asset_source, amount, "0x" + wallet_public_key).transact(
                {"from": eth_account}
            )
        except exceptions.ContractLogicError as exc:
            logging.info(f"Contract error {exc}")
            return str(exc), None
        else:
            deposit_receipt_status = 0
            count = 0
            while deposit_receipt_status == 0 and (count < 15):
                try:
                    deposit_receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                    deposit_receipt_status = deposit_receipt.status
                except:
                    pass
                time.sleep(0.2)
                count += 1
            assert (
                deposit_receipt_status == 1
            ), f"Failed to get a successful receipt status from deposit_asset: {deposit_receipt}"
        return deposit_receipt, txn_hash

    def withdraw_asset_to_ethereum(self, test_eth_account, address, amount, nonce, creation, signatures):
        logging.info("Withdraw Asset signatures %s" % signatures)
        logging.info("Withdraw Asset address %s" % address)
        logging.info("Withdraw Asset amount %s" % int(amount))
        logging.info("Withdraw Asset creation %s" % int(creation))
        logging.info("Withdraw Asset nonce %s" % int(nonce))
        eth_target_address = Web3.to_checksum_address(test_eth_account)
        logging.info("Withdraw Asset eth_target_address %s" % eth_target_address)
        bytes_signature = signatures
        txn_hash = self.instance.functions.withdraw_asset(
            address, int(amount), eth_target_address, int(creation), int(nonce), bytes_signature
        ).transact({"from": test_eth_account})

        withdrawal_receipt_status = 0
        withdrawal_receipt = None
        now = time.time()
        while time.time() < now + 15:
            try:
                withdrawal_receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                withdrawal_receipt_status = withdrawal_receipt.status
            except:
                pass
            if withdrawal_receipt_status != 0:
                break
            time.sleep(0.2)
        assert withdrawal_receipt_status == 1, f"Failed to get a successful receipt status from withdraw_asset"
        return withdrawal_receipt, txn_hash

    def get_contract_deposit_trx_receipt(self, receipt):
        return self.instance.events.Stake_Deposited().process_receipt(receipt)

    def get_contract_withdrawal_trx_receipt(self, receipt):
        return self.instance.events.Stake_Removed().process_receipt(receipt)

    def get_default_withdraw_delay(self):
        default_withdraw_delay = self.instance.functions.default_withdraw_delay().call()
        return default_withdraw_delay

    def get_asset_source(self, asset_id):
        asset_source = self.instance.functions.get_asset_source(asset_id).call()
        return asset_source

    def is_asset_listed(self, asset_source):
        asset_source = self.instance.functions.is_asset_listed(asset_source).call()
        return asset_source

    def get_withdraw_threshold(self, asset_source):
        withdraw_threshold = self.instance.functions.get_withdraw_threshold(asset_source).call()
        return withdraw_threshold

    def get_asset_deposit_lifetime_limit(self, asset_source):
        limit = self.instance.functions.get_asset_deposit_lifetime_limit(asset_source).call()
        return limit

    def set_exempt_depositor(self, eth_account):
        try:
            txn_hash = self.instance.functions.exempt_depositor().transact({"from": eth_account})
        except exceptions.ContractLogicError as exc:
            if "sender already exempt" in str(exc):
                return str(exc)
            raise Exception(f"failed to exempt etheremum address {exc}") from exc

        trx_receipt = 0
        count = 0
        while trx_receipt == 0 and (count < 15):
            try:
                trx_receipt = get_w3().eth.get_transaction_receipt(txn_hash)
            except:
                pass
            time.sleep(0.2)
            count += 1
        return trx_receipt, txn_hash

    def set_revoke_exempt_depositor(self, eth_account):
        try:
            txn_hash = self.instance.functions.revoke_exempt_depositor().transact({"from": eth_account})
        except exceptions.ContractLogicError as exc:
            raise Exception(f"failed to revoke exemption etheremum address {exc}") from exc

        trx_receipt = 0
        count = 0
        while trx_receipt == 0 and (count < 15):
            try:
                trx_receipt = get_w3().eth.get_transaction_receipt(txn_hash)
            except:
                pass
            time.sleep(0.2)
            count += 1
        return trx_receipt, txn_hash

    def get_is_exempt_depositor(self, eth_address):
        exempt = self.instance.functions.is_exempt_depositor(eth_address).call()
        return exempt

    def set_withdraw_delay(self, withdrawal_delay, withdrawal_uom):
        logging.info(f"Setting withdrawal delay on erc20 Bridge {withdrawal_delay}{withdrawal_uom}...")
        nonce = networkMod.make_nonce()
        # build signature bundle using private node keys
        nodes = Network.list_nodes(mode="validator")
        signature_bundle = ""
        logging.info(f"Building signature bundle from validators")
        for n in nodes:
            node_home = n.get_vega_home()
            node_wallet_pass = n.get_vega_passphrase_file()
            signature = vega_commands.vega_bridge_erc20_set_withdraw_delay(
                node_home, str(withdrawal_delay) + withdrawal_uom, str(nonce), self.address, node_wallet_pass
            )
            signature_bundle += signature[2:].strip("\n")
        signature_bundle_bytes = "0x" + signature_bundle
        try:
            txn_hash = self.instance.functions.set_withdraw_delay(
                withdrawal_delay, int(nonce), signature_bundle_bytes
            ).transact({"from": self.main_eth_address})
        except exceptions.ContractLogicError as exc:
            raise Exception(f"failed to set_withdraw_delay {exc}") from exc

        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                receipt_status = receipt.status

            except:
                pass
            time.sleep(0.2)
            count += 1
        return receipt, txn_hash

    def set_global_stop(self):
        logging.info(f"Attempting to exec global stop on erc20 Bridge...")
        nonce = networkMod.make_nonce()
        # build signature bundle using private node keys
        nodes = Network.list_nodes(mode="validator")
        signature_bundle = ""
        logging.info(f"Building signature bundle from validators")
        for n in nodes:
            node_home = n.get_vega_home()
            node_wallet_pass = n.get_vega_passphrase_file()
            signature = vega_commands.vega_bridge_erc20_set_global_stop(
                node_home, str(nonce), self.address, node_wallet_pass
            )
            signature_bundle += signature[2:].strip("\n")
        signature_bundle_bytes = "0x" + signature_bundle
        try:
            txn_hash = self.instance.functions.global_stop(int(nonce), signature_bundle_bytes).transact(
                {"from": self.main_eth_address}
            )
        except exceptions.ContractLogicError as exc:
            raise Exception(f"failed to set_global_stop {exc}") from exc
        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                receipt_status = receipt.status

            except:
                pass
            time.sleep(0.2)
            count += 1
        assert receipt_status == 1, f"Failed to get a successful receipt status from global_stop"
        return receipt, txn_hash


class MultiSigControlContract:
    """
    Class that allows interactions with the multisig control contract
    """

    def __init__(self, eth_private_key, eth_address):
        """
        Instantiates an instance of the multisig control contract with the details of the
        of an ethereum account that will be the submitter for add/remove signer calls
        """
        instance, _ = networkMod.web3_instance(
            networkMod.get_ethereum_addresses("MultisigControl"), "MultisigControl_ABI"
        )
        self._multisig = instance

        self._priv_key = eth_private_key
        self._eth_address = self.sanitise_address(eth_address)

    def used_nonces(self):
        return self._multisig.used_nonces().call()

    @staticmethod
    def get_valid_signer_count():
        """
        Return the number of signers on the multsig control contract
        """
        instance, _ = networkMod.web3_instance(
            networkMod.get_ethereum_addresses("MultisigControl"), "MultisigControl_ABI"
        )
        return instance.functions.get_valid_signer_count().call()

    @staticmethod
    def is_valid_signer(signer):
        """
        Return whether the given signer is on the multisig control contract
        """
        instance, _ = networkMod.web3_instance(
            networkMod.get_ethereum_addresses("MultisigControl"), "MultisigControl_ABI"
        )
        signer = MultiSigControlContract.sanitise_address(signer)
        return instance.functions.is_valid_signer(signer).call()

    @staticmethod
    def sanitise_address(address):
        assert get_w3().is_address(address), f"is not a valid eth address {address}"
        return get_w3().to_checksum_address(address)

    @staticmethod
    def _send_raw_transaction(account, txn):
        """
        Sign and send the given transaction, waiting for it to be minted.
        """
        signed_txn = account.signTransaction(txn)
        get_w3().eth.send_raw_transaction(signed_txn.rawTransaction)
        txn_hash = get_w3().to_hex(get_w3().keccak(signed_txn.rawTransaction))

        logging.info("waiting for eth-transaction receipt...")
        receipt = None
        count = 0
        while count < 15:
            try:
                receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                break
            except:
                pass
            time.sleep(0.2)
            count += 1

        assert receipt.status == 1, f"ethereum transaction failed {receipt}"

    def add_signer(self, new_signer, nonce, signatures):
        """
        Call add_signer on the contract to add new_signer using the given signature bundle
        """
        new_signer = self.sanitise_address(new_signer)
        assert not self._multisig.functions.is_valid_signer(
            new_signer
        ).call(), f"trying to add signer that is already on the contract {new_signer}"
        if signatures.startswith("0x"):
            signatures = signatures[2:]

        # make sure the submitter's account exists and has some balance
        account = networkMod.ensure_eth_account_is_imported(self._priv_key, self._eth_address)

        transaction = self._multisig.functions.add_signer(
            new_signer, int(nonce), bytes.fromhex(signatures)
        ).build_transaction(
            {
                "gas": 1000000,
                "gasPrice": 0,
                "from": account.address,
                "nonce": get_w3().eth.get_transaction_count(account.address),
            }
        )
        self._send_raw_transaction(account, transaction)

        assert self._multisig.functions.is_valid_signer(
            new_signer
        ).call(), f"new_signer {new_signer} is not listed on multisig contract"

    def remove_signer(self, old_signer, nonce, signatures):
        """
        Call remove_signer on the contract to remove old_signer using the given signature bundle
        """

        # sanitise inputs
        old_signer = self.sanitise_address(old_signer)
        assert self._multisig.functions.is_valid_signer(
            old_signer
        ).call(), f"trying to remove signer that is not on the contract {old_signer}"

        if signatures.startswith("0x"):
            signatures = signatures[2:]

        # make sure the submitter's account exists and has some balance
        account = networkMod.ensure_eth_account_is_imported(self._priv_key, self._eth_address)

        transaction = self._multisig.functions.remove_signer(
            old_signer, int(nonce), bytes.fromhex(signatures)
        ).build_transaction(
            {
                "gas": 1000000,
                "gasPrice": 0,
                "from": account.address,
                "nonce": get_w3().eth.get_transaction_count(account.address),
            }
        )
        self._send_raw_transaction(account, transaction)

        assert not self._multisig.functions.is_valid_signer(
            old_signer
        ).call(), f"old_signer {old_signer} is still listed on multisig contract"

    def burn_nonce(self, nonce, submitter):
        """
        Burn an nonce before it gets used by a user. Useful in case the validators needs to prevents a malicious user to do un-permitted action.
        """
        logging.info(f"Burning nonce {nonce} on multisig control...")
        nodes = Network.list_nodes(mode="validator")
        signature_bundle = ""
        logging.info(f"Building signature bundle from validators")
        for n in nodes:
            node_home = n.get_vega_home()
            node_wallet_pass = n.get_vega_passphrase_file()
            signature = vega_commands.vega_bridge_erc20_burn_nonce(node_home, str(nonce), submitter, node_wallet_pass)
            signature_bundle += signature[2:].strip("\n")
        signature_bundle_bytes = "0x" + signature_bundle

        try:
            txn_hash = self._multisig.functions.burn_nonce(int(nonce), signature_bundle_bytes).transact(
                {"from": submitter}
            )
        except exceptions.ContractLogicError as exc:
            if "nonce already used" in str(exc):
                return str(exc)
            raise Exception(f"failed to burn_nonce {exc}") from exc
        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = get_w3().eth.get_transaction_receipt(txn_hash)
                receipt_status = receipt.status
            except:
                pass
            time.sleep(0.2)
            count += 1

        event = self._multisig.events.NonceBurnt().process_receipt(receipt)
        logs_args = event[0].get("args")
        assert logs_args.nonce == int(nonce)
        logging.info(f"{nonce} burned on multisig contract receipt {receipt}")
        return receipt, txn_hash

    @staticmethod
    def get_current_threshold():
        """
        Returns current threshold value
        """
        instance, _ = networkMod.web3_instance(
            networkMod.get_ethereum_addresses("MultisigControl"), "MultisigControl_ABI"
        )
        return instance.functions.get_current_threshold().call()

    def set_threshold(self, new_threshold: int, nonce, signature_bundle: str):
        """Updates current threshold"""
        signatures = signature_bundle[2:] if signature_bundle.startswith("0x") else signature_bundle
        # make sure the submitter's account exists and has some balance
        account = networkMod.ensure_eth_account_is_imported(self._priv_key, self._eth_address)
        transaction = self._multisig.functions.set_threshold(
            new_threshold, int(nonce), bytes.fromhex(signatures)
        ).build_transaction(
            {
                "gas": 1000000,
                "gasPrice": 0,
                "from": account.address,
                "nonce": get_w3().eth.get_transaction_count(account.address),
            }
        )
        self._send_raw_transaction(account, transaction)


class Singleton(type):
    _instances = {}

    def __call__(cls, *args, **kwargs):
        if cls not in cls._instances:
            cls._instances[cls] = super(Singleton, cls).__call__(*args, **kwargs)
        return cls._instances[cls]


class NodeDropper:
    __metaclass__ = Singleton

    def __init__(self, context):
        self._context = context
        self.dropped_nodes = []
        self.default_node_count = 5
        self.node_count = self.default_node_count

    def drop_node(self):
        self.node_count = self.node_count - 1
        governMod.param_change(
            context=self._context, keyChange="network.validators.tendermint.number", valChange=self.node_count
        )

        node_detail = networkMod.get_node_details()[-1]
        dropped_node = Network.get_node(node_detail["id"])

        n_staked_total = int(node_detail["stakedTotal"])
        if n_staked_total > 0:
            networkMod.self_undelegate(self._context, node_detail["id"], n_staked_total, already_scaled=True)
            networkMod.remove_self_stake(self._context, node_detail)

        utils.wait_for_node_removal(node_detail["id"])

        self.dropped_nodes.append((dropped_node, node_detail["pubKey"]))

        networkMod.remove_node_from_multisig_contract(dropped_node)

        return dropped_node, node_detail["pubKey"]

    def restore_all_nodes(self):
        for dropped_node in self.dropped_nodes:
            # restore network to how it was by adding it to the contract again
            networkMod.add_node_to_multisig_contract(dropped_node[0])

            node_details = networkMod.get_node_details()
            network_node_details = Network.list_nodes("validator")
            if dropped_node[1] not in [x.get("pubKey") for x in node_details]:
                utils.announce_node_to_pending(dropped_node[0], dropped_node[1], dropped_node[0].get_index())

                context = get_context()
                # delegate again so we've back to before
                networkMod.self_delegate(context, dropped_node[1].get_node_id(), 2)


class VCConfig:
    """Wraps the vegacapsule config files.
    Horrifically, we have to load this hcl as a list of lines, and operate some search/replace. This is because there is no sane python hcl2 *write-capable* library at present. Python hcl and hcl2 modules are read-only. Attempting to write with those modules corrupts the hcl contents.
    """

    def __init__(self, filepath):
        """
        Initialises the parser.
        @type filepath: basestring
        """
        self.load(filepath)

    def load(self, filepath):
        """
        Load hcl config file into the parser.
        @param filepath:
        @return:
        """
        with open(settings.DEFAULT_HCL_FILE, "r") as fp:
            self.config = fp.readlines()

    def set_node_type_count(self, node_type, count):
        """

        @param node_type:     i.e: "validators", "full"
        @param count:
        @return:
        """
        count_search_string = "count = "
        node_set_search_string = 'node_set "'
        node_indexes = {}
        count_indexes = []
        for i in range(len(self.config)):
            line = self.config[i]
            if node_set_search_string in line:
                n_type = line.split('"')[1]
                node_indexes[i] = n_type
            if count_search_string in line:
                count_indexes.append(i)
                count_split = line.split(count_search_string)
                assert (
                    node_indexes[max(node_indexes.keys())] == node_type
                ), f"Last node type seen was not correct. {count_indexes}, {node_type}"
                self.config[i] = count_split[0] + count_search_string + str(count) + "\n"
                logging.info(f"Updated hcl count with: {self.config[i]}")
                return

        raise Exception(f"Did not find {node_type} (or count info?) in {node_indexes}.")

    def save(self, filepath=None):
        """
        @param filepath:   Where to save the file path to. Saves to default temp hcl if not specified.
        @return:  Path of saved file.
        """
        if not filepath:
            filepath = pathlib.Path(pathlib.Path(settings.DEFAULT_HCL_FILE).parent, "capsule_config_tmp.hcl")

        with open(filepath, "w") as fp:
            fp.writelines(self.config)
        return str(filepath)

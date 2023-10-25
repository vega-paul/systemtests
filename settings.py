import json
import os
import shutil
import socket
import sys
import threading

from vega import (
    governance_pb2 as gov,
    vega_pb2,
    markets_pb2,
)
from vega.events.v1 import events_pb2
from vega.data.v1 import spec_pb2
from vega import data_source_pb2 as data_source
from vega.commands.v1 import validator_commands_pb2
import multiprocessing
import pathlib
import logging
import toml
from web3 import Web3
import uuid

# Below values should keep default values for local testing(e.g. with pyCharm)
NULL_BLOCK_CHAIN = os.getenv("NULL_BLOCK_CHAIN", "").lower() == "true"
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
ENV = os.getenv("SYSTEM_TESTS_ENV", "127.0.0.1")
NON_VALIDATORS = int(os.getenv("NON_VALIDATOR_NODE_COUNT", 1))
VALIDATORS = int(os.getenv("VALIDATOR_NODE_COUNT", 2))
default_home_path = f"{ROOT_DIR}/../networkdata/testnet"
NETWORK_HOME_PATH = pathlib.Path(os.getenv("NETWORK_HOME_PATH", default_home_path))
DEFAULT_HCL_FILE = f"{ROOT_DIR}/vegacapsule/capsule_config.hcl"
DEFAULT_NETWORK_INFRA_HCL_FILE = f"{ROOT_DIR}/vegacapsule/capsule_config_network_infra.hcl"
RESET_NETWORK_CONFIG_FILENAME = os.getenv("VEGACAPSULE_CONFIG_FILENAME", DEFAULT_NETWORK_INFRA_HCL_FILE)
SYSTEM_TESTS_NETWORK_PARAM_OVERRIDES = json.loads(os.getenv("SYSTEM_TESTS_NETWORK_PARAM_OVERRIDES", "{}"))
SMART_CONTRACTS_ADDR_DEFAULT = pathlib.Path(f"{NETWORK_HOME_PATH}/smartcontracts/addresses.json")
API_TOKEN_PASSPHRASE_FILE = pathlib.Path(f"{ROOT_DIR}/vegacapsule/api-token-passphrase-file")
MAINNET_TEST_CASE = os.getenv("MAINNET_TEST_CASE", "").lower() == "true"
NO_DATA_NODE_TEST_CASE = os.getenv("NO_DATA_NODE_TEST_CASE", "").lower() == "true"
VEGA_CORE_IMAGE_TAG = os.getenv("VEGA_CORE_IMAGE_TAG", "local")
VEGA_WALLET_IMAGE_TAG = os.getenv("VEGA_WALLET_IMAGE_TAG", "local")
DATA_NODE_IMAGE_TAG = os.getenv("DATA_NODE_IMAGE_TAG", "local")
# Need to save checkpoints somewhere between resets, since all network data is deleted.
CHECKPOINT_SAVE_DIR = pathlib.Path(f"{pathlib.Path(ROOT_DIR)}/checkpoints")
GENESIS_SAVE_DIR = pathlib.Path(f"{pathlib.Path(ROOT_DIR)}/genesis_files")
MAINNET_GENESIS_FILE = pathlib.Path(f"{ROOT_DIR}/vegacapsule/net_configs/mainnet/genesis.json")
RESUME_CP_DIR = pathlib.Path(f"{NETWORK_HOME_PATH}/checkpoint")
USE_CACHE = os.getenv("USE_CACHE", "").lower() == "true"
VEGACAPSULE_BIN = os.getenv("VEGACAPSULE_BIN", f"{ROOT_DIR}/vegacapsule-bin")
SLOW_BLOCK_LIMIT = float(os.getenv("SLOW_BLOCK_LIMIT", 2))
VEGA_BIN = os.getenv("VEGA_BIN", f"{NETWORK_HOME_PATH}/../vega")
VEGATOOLS_BIN = os.getenv("VEGATOOLS_BIN", f"{NETWORK_HOME_PATH}/../vegatools")
# Details about the wallet-service
WALLET_SERVICE_HOME = pathlib.Path(NETWORK_HOME_PATH, "wallet")
CAPSULE_WALLET_SERVICE_NAME = "testnet-vegawallet"
# Need to know where vega binary lives to be able to use VEGACAPSULE.
sys.path.insert(0, str(pathlib.Path(VEGA_BIN).parent.resolve().absolute()))
VEGACAPSULE_NET_ADDR = os.getenv("VEGACAPSULE_NET_ADDR", "")
VEGA_POOL_ADDR = "0" * 64
INVALID_TEST_ASSET_ID = "7c7045405979ca4287a0ac733bf76b2b180ddfacbd3f8750956ad913f93d47ac"
INVALID_TEST_PROPOSAL_ID = "b87b72b13c426cabb4fe929586dfd5eb3dd3b30ed0461269afc10679e2254d"
VEGAWALLET_BIN = f"{NETWORK_HOME_PATH}/.."
GLOBAL_REWARDS_ACCOUNT_NUMBER = "0000000000000000000000000000000000000000000000000000000000000000"
PROPOSAL_BASE_TIME = int(os.getenv("PROPOSAL_BASE_TIME", 4))
MAX_POOL_WORKERS = int(os.getenv("MAX_POOL_WORKERS", multiprocessing.cpu_count() * 2))
TEST_ORACLE_SOL_SOURCE = "TestOracle"

DATANODE_HISTORY_TABLES = [
    "blocks",
    "balances",
    "ledger",
    "orders",
    "trades",
    "market_data",
    "delegations",
    "markets",
    "deposits",
    "withdrawals",
    "margin_levels",
    "checkpoints",
    "positions",
    "liquidity_provisions",
]
DATANODE_STANDARD_DATA_RETENTION_POLICIES = [
    {"HypertableOrCaggName": "balances", "DataRetentionPeriod": "7 days"},
    {"HypertableOrCaggName": "checkpoints", "DataRetentionPeriod": "7 days"},
    {"HypertableOrCaggName": "conflated_balances", "DataRetentionPeriod": "1 year"},
    {"HypertableOrCaggName": "delegations", "DataRetentionPeriod": "7 days"},
    {"HypertableOrCaggName": "ledger", "DataRetentionPeriod": "6 months"},
    {"HypertableOrCaggName": "orders", "DataRetentionPeriod": "1 month"},
    {"HypertableOrCaggName": "trades", "DataRetentionPeriod": "1 year"},
    {"HypertableOrCaggName": "trades_candle_1_minute", "DataRetentionPeriod": "1 month"},
    {"HypertableOrCaggName": "trades_candle_5_minutes", "DataRetentionPeriod": "1 month"},
    {"HypertableOrCaggName": "trades_candle_15_minutes", "DataRetentionPeriod": "1 month"},
    {"HypertableOrCaggName": "trades_candle_1_hour", "DataRetentionPeriod": "1 year"},
    {"HypertableOrCaggName": "trades_candle_6_hours", "DataRetentionPeriod": "1 year"},
    {"HypertableOrCaggName": "trades_candle_1_day", "DataRetentionPeriod": "1 year"},
    {"HypertableOrCaggName": "market_data", "DataRetentionPeriod": "7 days"},
    {"HypertableOrCaggName": "margin_levels", "DataRetentionPeriod": "7 days"},
    {"HypertableOrCaggName": "conflated_margin_levels", "DataRetentionPeriod": "1 year"},
    {"HypertableOrCaggName": "positions", "DataRetentionPeriod": "7 days"},
    {"HypertableOrCaggName": "conflated_positions", "DataRetentionPeriod": "1 year"},
    {"HypertableOrCaggName": "liquidity_provisions", "DataRetentionPeriod": "1 day"},
    {"HypertableOrCaggName": "markets", "DataRetentionPeriod": "1 year"},
    {"HypertableOrCaggName": "deposits", "DataRetentionPeriod": "1 year"},
    {"HypertableOrCaggName": "withdrawals", "DataRetentionPeriod": "1 year"},
    {"HypertableOrCaggName": "blocks", "DataRetentionPeriod": "1 year"},
]


# Override solc_binary path before we attempt to import it in networkMod.
solc_binary_path = f"{ROOT_DIR}/solc_binary"
if not os.path.exists(solc_binary_path):
    os.mkdir(solc_binary_path)
os.environ["SOLCX_BINARY_PATH"] = solc_binary_path


def check_network(net_host, port=3003):
    logging.info(f"checking {net_host} {port}")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.connect((net_host, int(port)))
        s.shutdown(2)
        return True
    except:
        return False


def get_wallet_service_grpc_hosts():
    """
    Return a list of node addresses which the wallet service will be talking to and sending transactions to.
    """
    network_cfg = os.path.join(WALLET_SERVICE_HOME, "config.toml")
    logging.info(f"looking for wallet network config at {network_cfg}")
    nodes = toml.load(network_cfg)["API"]["GRPC"]["Hosts"]
    logging.info(f"wallet service is talking to hosts {nodes}")
    return nodes


def get_base_urls():
    ports_definition = {}
    wallet_service_grpc_hosts = []
    network_addr = "127.0.0.1"
    ganache_addr = "127.0.0.1"
    if len(VEGACAPSULE_NET_ADDR) > 0:
        logging.info(f"INFO: Using VEGACAPSULE_NET_ADDR: {VEGACAPSULE_NET_ADDR}")
        network_addr = VEGACAPSULE_NET_ADDR.strip()
        # Patch for WSL2. This is required because ganache is working in different
        # network than rest of the vega network because of docker.
        ganache_addr = "127.0.0.1" if check_network("127.0.0.1", 8545) else network_addr
    elif check_network("127.0.0.1"):
        logging.info("INFO: Detected network running on address 127.0.0.1")
        network_addr = "127.0.0.1"
        ganache_addr = network_addr

    if MAINNET_TEST_CASE:
        # The mainnet port definition. To see more details read the documentation in the
        # vegacapsule/readme.md file.
        ports_definition = {
            "data_grpc_node": 6314,
            "data_gql_node": 6614,
            "data_rest_url": 7314,
            "core_grpc_node": 3000,
            "core_rest_url": 3300,
            "tendermint_node": 26000,
            "walletserver": 1789,
            "faucetserver": 1790,
        }
    elif NO_DATA_NODE_TEST_CASE:
        ports_definition = {
            "data_grpc_node": -1,
            "data_gql_node": -1,
            "data_rest_url": -1,
            "core_grpc_node": 3002,
            "core_rest_url": 3003,
            "tendermint_node": 26657,
            "walletserver": 1789,
            "faucetserver": 1790,
        }
    else:
        # Find the data-node. Its ports move depending on how many nodes are in the network.
        # Ideally we should just ask vegacapsule what the data-nodes ports are but settings.py is
        # imported everywhere as a bottom layer, and trying to call vegacapsule here just  creates
        # import cycles. It would take a big refactor to untangle, so it is not a task for now...
        offset = None
        for i in range(0, 10):
            if check_network(network_addr, str(3008 + (i * 10))):
                offset = int(i)
                break
        if threading.current_thread().name == "MainThread":
            # Don't abort if we're on a child thread. Let whatever is destined to fail, fail later. This would indicate
            # that we previously had a network, and it is now dead for some reason. Currently, this check is run at
            # import time, which causes an infinite loop of dying worker threads if we error here.
            assert offset is not None, f"Network not running - unable to establish port offsets - check capsule"

        wallet_service_grpc_hosts = get_wallet_service_grpc_hosts()
        ports_definition = {
            "data_grpc_node": 3000 + (offset * 10) + 7,
            "data_gql_node": 3000 + (offset * 10) + 8,
            "data_rest_url": 3000 + (offset * 10) + 8,
            "core_grpc_node": 3002,
            "core_rest_url": 3003,
            "tendermint_node": 26607,
            "walletserver": 1789,
            "faucetserver": 1790,
        }

    urls = {
        "data_grpc_node": f"{network_addr}:{ports_definition['data_grpc_node']}",
        "data_gql_node": f"http://{network_addr}:{ports_definition['data_gql_node']}/graphql",
        "data_gql_node_ws": f"ws://{network_addr}:{ports_definition['data_gql_node']}/graphql",
        "data_rest_url": f"http://{network_addr}:{ports_definition['data_rest_url']}",
        "core_grpc_node": f"{network_addr}:{ports_definition['core_grpc_node']}",
        "core_rest_url": f"http://{network_addr}:{ports_definition['core_rest_url']}",
        "core_gql_node": f"http://{network_addr}:{ports_definition['data_gql_node']}/graphql",
        "tendermint_node": f"http://{network_addr}:{ports_definition['tendermint_node']}",
        "walletserver": f"http://{network_addr}:{ports_definition['walletserver']}",
        "faucetserver": f"http://{network_addr}:{ports_definition['faucetserver']}",
        "ganache_url": f"http://{ganache_addr}:8545",
        "smart_contracts": f"http://is-it-anywhere-used???",
        "walletpass": "f4uc3tw4ll3t-v3g4-p4ssphr4e3",
        "local_vegatools": f"{network_addr}:{ports_definition['data_grpc_node']}",
        "clef": f"http://{ganache_addr}:8553",
        "network_addr": network_addr,
        "wallet_service_grpc_hosts": wallet_service_grpc_hosts,
        "nullchain_url": f"http://{network_addr}:3101",
    }
    return urls


BASE_URL = None


def get_base_url():
    """Retrieves the base URLs"""
    assert BASE_URL is not None, "You have called this function before base urls are ready."
    return BASE_URL


w3 = None


def get_w3():
    assert w3 is not None, "w3 not set up. Have you called too early?"
    return w3


def setup_base_urls():
    """Allow delayed setup so that we can be sure network should be available when we call. Also means worker threads
    don't hang at import time if the network has died."""
    global BASE_URL
    BASE_URL = get_base_urls()
    global w3
    w3 = Web3(Web3.HTTPProvider(BASE_URL["ganache_url"]))


def good_wallet_pass():
    return get_base_url()["walletpass"]


def get_default_order_ref():
    return f"{context['current_test_name']}-{str(uuid.uuid4())[:8]}"


api_v2_url = "/api/v2"

ERC20_CONTRACT_ADDRESS_FILE = pathlib.Path(os.getenv("SMART_CONTRACTS_ADDRESSES", SMART_CONTRACTS_ADDR_DEFAULT))
# Unless we're testing mainnet case, we should find addresses.json
logging.warning(f"Checking for MAINNET_TEST_CASE: {os.getenv('MAINNET_TEST_CASE')}")
if not (MAINNET_TEST_CASE or "--collect-only" in sys.argv or "--co" in sys.argv):
    assert (
        ERC20_CONTRACT_ADDRESS_FILE.is_file()
    ), f"Could not locate smartcontracts addresses.json at {ERC20_CONTRACT_ADDRESS_FILE}"

# Validator Node constants
VALIDATOR_CONSTANTS = {"validator_node0_wallet": "nodewallet0", "validator_node0_nodewallet_pass": "w4ll3t-p4ssphr4e3"}


def get_vegatools():
    """Looks for vegatools. Respect, in order:
    Environment variable VEGATOOLS, explictly pointing to binary.
    'vegatools' on path
    'vegatools-linux-amd64' on path
    """
    vegatools = os.getenv("VEGATOOLS")

    if vegatools is None:
        vegatools = shutil.which("vegatools")

    if vegatools is None:
        # Linux may be using an explicitly named binary. (This is true for CI)
        vegatools = shutil.which("vegatools-linux-amd64")

    logging.info(f"Vegatools binary found at: {vegatools}")
    return vegatools


VEGATOOLS = get_vegatools()

pool_workers_default = multiprocessing.cpu_count()

max_wait = 10
max_prop_retry = 3
max_vote_retry = 3
max_ord_retry = 3
max_mint_retry = 20
bad_pass = "Iambad1$"

proposalStateDict = {
    "Unspecified": {
        "Val": gov.Proposal.STATE_UNSPECIFIED,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_UNSPECIFIED),
    },
    "Failed": {
        "Val": gov.Proposal.STATE_FAILED,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_FAILED),
    },
    "Open": {
        "Val": gov.Proposal.State.STATE_OPEN,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_OPEN),
    },
    "Passed": {
        "Val": gov.Proposal.State.STATE_PASSED,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_PASSED),
    },
    "Rejected": {
        "Val": gov.Proposal.State.STATE_REJECTED,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_REJECTED),
    },
    "Declined": {
        "Val": gov.Proposal.State.STATE_DECLINED,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_DECLINED),
    },
    "Enacted": {
        "Val": gov.Proposal.State.STATE_ENACTED,
        "Name": gov.Proposal.State.Name(gov.Proposal.STATE_ENACTED),
    },
}

statusDict = {
    "Unspecified": {
        "Val": vega_pb2.Order.Status.STATUS_UNSPECIFIED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_UNSPECIFIED),
    },
    "Stopped": {
        "Val": vega_pb2.Order.Status.STATUS_STOPPED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_STOPPED),
    },
    "Active": {
        "Val": vega_pb2.Order.Status.STATUS_ACTIVE,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_ACTIVE),
    },
    "Expired": {
        "Val": vega_pb2.Order.Status.STATUS_EXPIRED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_EXPIRED),
    },
    "Cancelled": {
        "Val": vega_pb2.Order.Status.STATUS_CANCELLED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_CANCELLED),
    },
    "Filled": {
        "Val": vega_pb2.Order.Status.STATUS_FILLED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_FILLED),
    },
    "Rejected": {
        "Val": vega_pb2.Order.Status.STATUS_REJECTED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_REJECTED),
    },
    "PartiallyFilled": {
        "Val": vega_pb2.Order.Status.STATUS_PARTIALLY_FILLED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_PARTIALLY_FILLED),
    },
    "Parked": {
        "Val": vega_pb2.Order.Status.STATUS_PARKED,
        "Name": vega_pb2.Order.Status.Name(vega_pb2.Order.Status.STATUS_PARKED),
    },
}

stopOrderStatusDict = {
    "Unspecified": {
        "Val": vega_pb2.StopOrder.Status.STATUS_UNSPECIFIED,
        "Name": vega_pb2.StopOrder.Status.Name(vega_pb2.StopOrder.Status.STATUS_UNSPECIFIED),
    },
    "Stopped": {
        "Val": vega_pb2.StopOrder.Status.STATUS_STOPPED,
        "Name": vega_pb2.StopOrder.Status.Name(vega_pb2.StopOrder.Status.STATUS_STOPPED),
    },
    "Pending": {
        "Val": vega_pb2.StopOrder.Status.STATUS_PENDING,
        "Name": vega_pb2.StopOrder.Status.Name(vega_pb2.StopOrder.Status.STATUS_PENDING),
    },
    "Expired": {
        "Val": vega_pb2.StopOrder.Status.STATUS_EXPIRED,
        "Name": vega_pb2.StopOrder.Status.Name(vega_pb2.StopOrder.Status.STATUS_EXPIRED),
    },
    "Cancelled": {
        "Val": vega_pb2.StopOrder.Status.STATUS_CANCELLED,
        "Name": vega_pb2.StopOrder.Status.Name(vega_pb2.StopOrder.Status.STATUS_CANCELLED),
    },
    "Rejected": {
        "Val": vega_pb2.StopOrder.Status.STATUS_REJECTED,
        "Name": vega_pb2.StopOrder.Status.Name(vega_pb2.StopOrder.Status.STATUS_REJECTED),
    },
    "Triggered": {
        "Val": vega_pb2.StopOrder.Status.STATUS_TRIGGERED,
        "Name": vega_pb2.StopOrder.Status.Name(vega_pb2.StopOrder.Status.STATUS_TRIGGERED),
    },
}

expiryStrategyDict = {
    "Unspecified": {
        "Val": vega_pb2.StopOrder.ExpiryStrategy.EXPIRY_STRATEGY_UNSPECIFIED,
        "Name": vega_pb2.StopOrder.ExpiryStrategy.Name(vega_pb2.StopOrder.ExpiryStrategy.EXPIRY_STRATEGY_UNSPECIFIED),
    },
    "Cancel": {
        "Val": vega_pb2.StopOrder.ExpiryStrategy.EXPIRY_STRATEGY_CANCELS,
        "Name": vega_pb2.StopOrder.ExpiryStrategy.Name(vega_pb2.StopOrder.ExpiryStrategy.EXPIRY_STRATEGY_CANCELS),
    },
    "Submit": {
        "Val": vega_pb2.StopOrder.ExpiryStrategy.EXPIRY_STRATEGY_SUBMIT,
        "Name": vega_pb2.StopOrder.ExpiryStrategy.Name(vega_pb2.StopOrder.ExpiryStrategy.EXPIRY_STRATEGY_SUBMIT),
    },
}

orderTypeDict = {
    "Unspecified": {
        "Val": vega_pb2.Order.Type.TYPE_UNSPECIFIED,
        "Name": vega_pb2.Order.Type.Name(vega_pb2.Order.Type.TYPE_UNSPECIFIED),
    },
    "Limit": {
        "Val": vega_pb2.Order.Type.TYPE_LIMIT,
        "Name": vega_pb2.Order.Type.Name(vega_pb2.Order.Type.TYPE_LIMIT),
    },
    "Market": {
        "Val": vega_pb2.Order.Type.TYPE_MARKET,
        "Name": vega_pb2.Order.Type.Name(vega_pb2.Order.Type.TYPE_MARKET),
    },
    "Network": {
        "Val": vega_pb2.Order.Type.TYPE_NETWORK,
        "Name": vega_pb2.Order.Type.Name(vega_pb2.Order.Type.TYPE_NETWORK),
    },
}

peggOrdRef = {
    "Unspecified": {
        "Val": vega_pb2.PEGGED_REFERENCE_UNSPECIFIED,
        "Name": vega_pb2.PeggedReference.Name(vega_pb2.PEGGED_REFERENCE_UNSPECIFIED),
    },
    "midPrice": {
        "Val": vega_pb2.PEGGED_REFERENCE_MID,
        "Name": vega_pb2.PeggedReference.Name(vega_pb2.PEGGED_REFERENCE_MID),
    },
    "bestBidPrice": {
        "Val": vega_pb2.PEGGED_REFERENCE_BEST_BID,
        "Name": vega_pb2.PeggedReference.Name(vega_pb2.PEGGED_REFERENCE_BEST_BID),
    },
    "bestOfferPrice": {
        "Val": vega_pb2.PEGGED_REFERENCE_BEST_ASK,
        "Name": vega_pb2.PeggedReference.Name(vega_pb2.PEGGED_REFERENCE_BEST_ASK),
    },
}

tifDict = {
    "Unspecified": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_UNSPECIFIED,
        "Name": vega_pb2.Order.TimeInForce.Name(vega_pb2.Order.TimeInForce.TIME_IN_FORCE_UNSPECIFIED),
    },
    "GTC": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GTC,
        "Name": vega_pb2.Order.TimeInForce.Name(vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GTC),
    },
    "GTT": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GTT,
        "Name": vega_pb2.Order.TimeInForce.Name(vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GTT),
    },
    "IOC": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_IOC,
        "Name": vega_pb2.Order.TimeInForce.Name(vega_pb2.Order.TimeInForce.TIME_IN_FORCE_IOC),
    },
    "FOK": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_FOK,
        "Name": vega_pb2.Order.TimeInForce.Name(vega_pb2.Order.TimeInForce.TIME_IN_FORCE_FOK),
    },
    "GFA": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GFA,
        "Name": vega_pb2.Order.TimeInForce.Name(vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GFA),
    },
    "GFN": {
        "Val": vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GFN,
        "Name": vega_pb2.Order.TimeInForce.Name(vega_pb2.Order.TimeInForce.TIME_IN_FORCE_GFN),
    },
}

sideDict = {
    "Unspecified": {
        "Val": vega_pb2.Side.SIDE_UNSPECIFIED,
        "Name": vega_pb2.Side.Name(vega_pb2.Side.SIDE_UNSPECIFIED),
    },
    "Buy": {
        "Val": vega_pb2.Side.SIDE_BUY,
        "Name": vega_pb2.Side.Name(vega_pb2.Side.SIDE_BUY),
    },
    "Sell": {
        "Val": vega_pb2.Side.SIDE_SELL,
        "Name": vega_pb2.Side.Name(vega_pb2.Side.SIDE_SELL),
    },
}

tradeTypeDict = {
    "Unspecified": {
        "Val": vega_pb2.Trade.Type.TYPE_UNSPECIFIED,
        "Name": vega_pb2.Trade.Type.Name(vega_pb2.Trade.Type.TYPE_UNSPECIFIED),
    },
    "Default": {
        "Val": vega_pb2.Trade.Type.TYPE_DEFAULT,
        "Name": vega_pb2.Trade.Type.Name(vega_pb2.Trade.Type.TYPE_DEFAULT),
    },
    "CloseOutGood": {
        "Val": vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_GOOD,
        "Name": vega_pb2.Trade.Type.Name(vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_GOOD),
    },
    "CloseOutBad": {
        "Val": vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_BAD,
        "Name": vega_pb2.Trade.Type.Name(vega_pb2.Trade.Type.TYPE_NETWORK_CLOSE_OUT_BAD),
    },
}

tradingModeDict = {
    "Unspecified": {
        "Val": markets_pb2.Market.TradingMode.TRADING_MODE_UNSPECIFIED,
        "Name": markets_pb2.Market.TradingMode.Name(markets_pb2.Market.TradingMode.TRADING_MODE_UNSPECIFIED),
    },
    "Continuous": {
        "Val": markets_pb2.Market.TradingMode.TRADING_MODE_CONTINUOUS,
        "Name": markets_pb2.Market.TradingMode.Name(markets_pb2.Market.TradingMode.TRADING_MODE_CONTINUOUS),
    },
    "BatchAuction": {
        "Val": markets_pb2.Market.TradingMode.TRADING_MODE_BATCH_AUCTION,
        "Name": markets_pb2.Market.TradingMode.Name(markets_pb2.Market.TradingMode.TRADING_MODE_BATCH_AUCTION),
    },
    "OpenAuction": {
        "Val": markets_pb2.Market.TradingMode.TRADING_MODE_OPENING_AUCTION,
        "Name": markets_pb2.Market.TradingMode.Name(markets_pb2.Market.TradingMode.TRADING_MODE_OPENING_AUCTION),
    },
    "MonitorAuction": {
        "Val": markets_pb2.Market.TradingMode.TRADING_MODE_MONITORING_AUCTION,
        "Name": markets_pb2.Market.TradingMode.Name(markets_pb2.Market.TradingMode.TRADING_MODE_MONITORING_AUCTION),
    },
}

marketStateDict = {
    "Unspecified": {
        "Val": markets_pb2.Market.State.STATE_UNSPECIFIED,
        "Name": markets_pb2.Market.State.Name(markets_pb2.Market.State.STATE_UNSPECIFIED),
    },
    "Proposed": {
        "Val": markets_pb2.Market.State.STATE_PROPOSED,
        "Name": markets_pb2.Market.State.Name(markets_pb2.Market.State.STATE_PROPOSED),
    },
    "Rejected": {
        "Val": markets_pb2.Market.State.STATE_REJECTED,
        "Name": markets_pb2.Market.State.Name(markets_pb2.Market.State.STATE_REJECTED),
    },
    "Pending": {
        "Val": markets_pb2.Market.State.STATE_PENDING,
        "Name": markets_pb2.Market.State.Name(markets_pb2.Market.State.STATE_PENDING),
    },
    "Cancelled": {
        "Val": markets_pb2.Market.State.STATE_CANCELLED,
        "Name": markets_pb2.Market.State.Name(markets_pb2.Market.State.STATE_CANCELLED),
    },
    "Active": {
        "Val": markets_pb2.Market.State.STATE_ACTIVE,
        "Name": markets_pb2.Market.State.Name(markets_pb2.Market.State.STATE_ACTIVE),
    },
    "Suspended": {
        "Val": markets_pb2.Market.State.STATE_SUSPENDED,
        "Name": markets_pb2.Market.State.Name(markets_pb2.Market.State.STATE_SUSPENDED),
    },
    "Closed": {
        "Val": markets_pb2.Market.State.STATE_CLOSED,
        "Name": markets_pb2.Market.State.Name(markets_pb2.Market.State.STATE_CLOSED),
    },
    "Terminated": {
        "Val": markets_pb2.Market.State.STATE_TRADING_TERMINATED,
        "Name": markets_pb2.Market.State.Name(markets_pb2.Market.State.STATE_TRADING_TERMINATED),
    },
    "Settled": {
        "Val": markets_pb2.Market.State.STATE_SETTLED,
        "Name": markets_pb2.Market.State.Name(markets_pb2.Market.State.STATE_SETTLED),
    },
}

auctionTriggerDict = {
    "Unspecified": {
        "Val": vega_pb2.AUCTION_TRIGGER_UNSPECIFIED,
        "Name": vega_pb2.AuctionTrigger.Name(vega_pb2.AUCTION_TRIGGER_UNSPECIFIED),
    },
    "Batch": {
        "Val": vega_pb2.AUCTION_TRIGGER_BATCH,
        "Name": vega_pb2.AuctionTrigger.Name(vega_pb2.AUCTION_TRIGGER_BATCH),
    },
    "Opening": {
        "Val": vega_pb2.AUCTION_TRIGGER_OPENING,
        "Name": vega_pb2.AuctionTrigger.Name(vega_pb2.AUCTION_TRIGGER_OPENING),
    },
    "Price": {
        "Val": vega_pb2.AUCTION_TRIGGER_PRICE,
        "Name": vega_pb2.AuctionTrigger.Name(vega_pb2.AUCTION_TRIGGER_PRICE),
    },
    "Liquidity": {
        "Val": vega_pb2.AUCTION_TRIGGER_LIQUIDITY,
        "Name": vega_pb2.AuctionTrigger.Name(vega_pb2.AUCTION_TRIGGER_LIQUIDITY),
    },
}

accTypeDict = {
    "Unspecified": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_UNSPECIFIED,
        "Name": vega_pb2.AccountType.Name(vega_pb2.AccountType.ACCOUNT_TYPE_UNSPECIFIED),
    },
    "Insurance": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_INSURANCE,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_INSURANCE),
    },
    "Settlement": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_SETTLEMENT,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_SETTLEMENT),
    },
    "Margin": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_MARGIN,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_MARGIN),
    },
    "General": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_GENERAL,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_GENERAL),
    },
    "Infra": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_FEES_INFRASTRUCTURE,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_FEES_INFRASTRUCTURE),
    },
    "Liquidity": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_FEES_LIQUIDITY,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_FEES_LIQUIDITY),
    },
    "Maker": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_FEES_MAKER,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_FEES_MAKER),
    },
    "Bond": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_BOND,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_BOND),
    },
    "External": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_EXTERNAL,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_EXTERNAL),
    },
    "Global_Insurance": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_GLOBAL_INSURANCE,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_GLOBAL_INSURANCE),
    },
    "Reward": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_GLOBAL_REWARD,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_GLOBAL_REWARD),
    },
    "Pending_Transfers": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_PENDING_TRANSFERS,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_PENDING_TRANSFERS),
    },
    "Reward_MakerPaidFees": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES),
    },
    "Reward_MakerReceivedFees": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES),
    },
    "Reward_LPFees": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_REWARD_LP_RECEIVED_FEES,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_REWARD_LP_RECEIVED_FEES),
    },
    "Reward_MarketProposer": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS),
    },
    "Holding": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_HOLDING,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_HOLDING),
    },
    "Network_Treasury": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_NETWORK_TREASURY,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_NETWORK_TREASURY),
    },
    # Network controlled liquidity provider's account, per market, to hold accrued liquidity fees
    "Aggregate_LPFees": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_LP_LIQUIDITY_FEES,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_LP_LIQUIDITY_FEES),
    },
    # Network controlled liquidity fees bonus distribution account, per market
    "Bonus": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_LIQUIDITY_FEES_BONUS_DISTRIBUTION,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_LIQUIDITY_FEES_BONUS_DISTRIBUTION),
    },
    "Vesting": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_VESTING_REWARDS,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_VESTING_REWARDS),
    },
    "Vested": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_VESTED_REWARDS,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_VESTED_REWARDS),
    },
    "RewardAveragePosition": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_REWARD_AVERAGE_POSITION,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_REWARD_AVERAGE_POSITION),
    },
    "RewardRelativeReturn": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_REWARD_RELATIVE_RETURN,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_REWARD_RELATIVE_RETURN),
    },
    "RewardReturnVolatility": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_REWARD_RETURN_VOLATILITY,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_REWARD_RETURN_VOLATILITY),
    },
    "RewardValidatorRanking": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_REWARD_VALIDATOR_RANKING,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_REWARD_VALIDATOR_RANKING),
    },
    "PendingFeeReferralReward": {
        "Val": vega_pb2.AccountType.ACCOUNT_TYPE_PENDING_FEE_REFERRAL_REWARD,
        "Name": vega_pb2.AccountType.Name(vega_pb2.ACCOUNT_TYPE_PENDING_FEE_REFERRAL_REWARD),
    },
}

txferTypeDict = {
    "Unspecified": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_UNSPECIFIED,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_UNSPECIFIED),
    },
    "MarginLow": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MARGIN_LOW,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MARGIN_LOW),
    },
    "MarginHigh": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MARGIN_HIGH,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MARGIN_HIGH),
    },
    "PayMakerFee": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MAKER_FEE_PAY,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MAKER_FEE_PAY),
    },
    "RecMakerFee": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MAKER_FEE_RECEIVE,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MAKER_FEE_RECEIVE),
    },
    "InfraPayFee": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_INFRASTRUCTURE_FEE_PAY,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_INFRASTRUCTURE_FEE_PAY),
    },
    "InfraDistFee": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_INFRASTRUCTURE_FEE_DISTRIBUTE,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_INFRASTRUCTURE_FEE_DISTRIBUTE),
    },
    "LiqDistFee": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_LIQUIDITY_FEE_DISTRIBUTE,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_LIQUIDITY_FEE_DISTRIBUTE),
    },
    "LiqPayFee": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_LIQUIDITY_FEE_PAY,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_LIQUIDITY_FEE_PAY),
    },
    "MtMLoss": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MTM_LOSS,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MTM_LOSS),
    },
    "MtMWin": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MTM_WIN,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MTM_WIN),
    },
    "Confiscated": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_MARGIN_CONFISCATED,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_MARGIN_CONFISCATED),
    },
    "Win": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_WIN,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_WIN),
    },
    "Loss": {
        "Val": vega_pb2.TransferType.TRANSFER_TYPE_LOSS,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_LOSS),
    },
    "BondLow": {
        "Val": vega_pb2.TRANSFER_TYPE_BOND_LOW,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_BOND_LOW),
    },
    "BondHigh": {
        "Val": vega_pb2.TRANSFER_TYPE_BOND_HIGH,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_BOND_HIGH),
    },
    "BondSlashing": {
        "Val": vega_pb2.TRANSFER_TYPE_BOND_SLASHING,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_BOND_SLASHING),
    },
    "PerpetualsFundingWin": {
        "Val": vega_pb2.TRANSFER_TYPE_PERPETUALS_FUNDING_WIN,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_PERPETUALS_FUNDING_WIN),
    },
    "PerpetualsFundingLoss": {
        "Val": vega_pb2.TRANSFER_TYPE_PERPETUALS_FUNDING_LOSS,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_PERPETUALS_FUNDING_LOSS),
    },
    "SLABondPenalty": {
        "Val": vega_pb2.TRANSFER_TYPE_SLA_PENALTY_BOND_APPLY,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_SLA_PENALTY_BOND_APPLY),
    },
    "ReferralRewardPaid": {
        "Val": vega_pb2.TRANSFER_TYPE_FEE_REFERRER_REWARD_PAY,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_FEE_REFERRER_REWARD_PAY),
    },
    "ReferralRewardReceived": {
        "Val": vega_pb2.TRANSFER_TYPE_FEE_REFERRER_REWARD_DISTRIBUTE,
        "Name": vega_pb2.TransferType.Name(vega_pb2.TRANSFER_TYPE_FEE_REFERRER_REWARD_DISTRIBUTE),
    },
}

proposalVoteDict = {
    "Unspecified": {
        "Val": gov.Vote.Value.VALUE_UNSPECIFIED,
        "Name": gov.Vote.Value.Name(gov.Vote.Value.VALUE_UNSPECIFIED),
    },
    "No": {
        "Val": gov.Vote.Value.VALUE_NO,
        "Name": gov.Vote.Value.Name(gov.Vote.Value.VALUE_NO),
    },
    "Yes": {
        "Val": gov.Vote.Value.VALUE_YES,
        "Name": gov.Vote.Value.Name(gov.Vote.Value.VALUE_YES),
    },
    "NO": {
        "Val": gov.Vote.Value.VALUE_NO,
        "Name": gov.Vote.Value.Name(gov.Vote.Value.VALUE_NO),
    },
    "YES": {
        "Val": gov.Vote.Value.VALUE_YES,
        "Name": gov.Vote.Value.Name(gov.Vote.Value.VALUE_YES),
    },
}

orderErrorDict = {
    "MarginCheckFailed": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_MARGIN_CHECK_FAILED,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_MARGIN_CHECK_FAILED),
    },
    "InvalidMarketId": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_INVALID_MARKET_ID,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_INVALID_MARKET_ID),
    },
    "InvalidExpiryDateTime": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_INVALID_EXPIRATION_DATETIME,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_INVALID_EXPIRATION_DATETIME),
    },
    "SelfTrading": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_SELF_TRADING,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_SELF_TRADING),
    },
    "InsufficientFeeFunds": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_INSUFFICIENT_FUNDS_TO_PAY_FEES,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_INSUFFICIENT_FUNDS_TO_PAY_FEES),
    },
    "IncorrectMarketType": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_INCORRECT_MARKET_TYPE,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_INCORRECT_MARKET_TYPE),
    },
    "InvalidTimeInForce": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_INVALID_TIME_IN_FORCE,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_INVALID_TIME_IN_FORCE),
    },
    "GFNDuringAuction": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_CANNOT_SEND_GFN_ORDER_DURING_AN_AUCTION,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_CANNOT_SEND_GFN_ORDER_DURING_AN_AUCTION),
    },
    "GFADuringContinuous": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_CANNOT_SEND_GFA_ORDER_DURING_CONTINUOUS_TRADING,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_CANNOT_SEND_GFA_ORDER_DURING_CONTINUOUS_TRADING),
    },
    "NoAmendGFAorGFN": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_CANNOT_AMEND_TO_GFA_OR_GFN,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_CANNOT_AMEND_TO_GFA_OR_GFN),
    },
    "IOCDuringAuction": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_CANNOT_SEND_IOC_ORDER_DURING_AUCTION,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_CANNOT_SEND_IOC_ORDER_DURING_AUCTION),
    },
    "FOKDuringAuction": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_CANNOT_SEND_FOK_ORDER_DURING_AUCTION,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_CANNOT_SEND_FOK_ORDER_DURING_AUCTION),
    },
    "InsufficientAssets": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE),
    },
    "MarketClosed": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_MARKET_CLOSED,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_MARKET_CLOSED),
    },
    "TooManyPeggedOrders": {
        "Val": vega_pb2.OrderError.ORDER_ERROR_TOO_MANY_PEGGED_ORDERS,
        "Name": vega_pb2.OrderError.Name(vega_pb2.ORDER_ERROR_TOO_MANY_PEGGED_ORDERS),
    },
}

proposalErrDict = {
    "CloseTimeTooSoon": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_CLOSE_TIME_TOO_SOON,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_CLOSE_TIME_TOO_SOON),
    },
    "CloseTimeTooLate": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_CLOSE_TIME_TOO_LATE,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_CLOSE_TIME_TOO_LATE),
    },
    "EnactTimeTooSoon": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_ENACT_TIME_TOO_SOON,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_ENACT_TIME_TOO_SOON),
    },
    "EnactTimeTooLate": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_ENACT_TIME_TOO_LATE,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_CLOSE_TIME_TOO_LATE),
    },
    "InsufficientTokens": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_INSUFFICIENT_TOKENS,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_INSUFFICIENT_TOKENS),
    },
    "InvalidInstrumentSecurity": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_INVALID_INSTRUMENT_SECURITY,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_INVALID_INSTRUMENT_SECURITY),
    },
    "NoProduct": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_NO_PRODUCT,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_NO_PRODUCT),
    },
    "UnsupportedProduct": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_UNSUPPORTED_PRODUCT,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_UNSUPPORTED_PRODUCT),
    },
    "NoTradingMode": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_NO_TRADING_MODE,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_NO_TRADING_MODE),
    },
    "NonSupportedTradingMode": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_UNSUPPORTED_TRADING_MODE,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_UNSUPPORTED_TRADING_MODE),
    },
    "NodeValidationFail": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_NODE_VALIDATION_FAILED,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_NODE_VALIDATION_FAILED),
    },
    "MissingBuiltinAsset": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_MISSING_BUILTIN_ASSET_FIELD,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_MISSING_BUILTIN_ASSET_FIELD),
    },
    "MissingERC20Address": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_MISSING_ERC20_CONTRACT_ADDRESS,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_MISSING_ERC20_CONTRACT_ADDRESS),
    },
    "InvalidAsset": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_INVALID_ASSET,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_INVALID_ASSET),
    },
    "FailMarketInit": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_COULD_NOT_INSTANTIATE_MARKET,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_COULD_NOT_INSTANTIATE_MARKET),
    },
    "IncompatibleTimestamps": {
        "Val": gov.ProposalError.PROPOSAL_ERROR_INCOMPATIBLE_TIMESTAMPS,
        "Name": gov.ProposalError.Name(gov.PROPOSAL_ERROR_COULD_NOT_INSTANTIATE_MARKET),
    },
}

busEventTypeDict = {
    "Unspecified": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_UNSPECIFIED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_UNSPECIFIED),
    },
    "All": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_ALL,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_ALL),
    },
    "Asset": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_ASSET,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_ASSET),
    },
    "Auction": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_AUCTION,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_AUCTION),
    },
    "Account": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_ACCOUNT,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_ACCOUNT),
    },
    "MarketCreated": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_MARKET_CREATED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_MARKET_CREATED),
    },
    "MarketUpdated": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_MARKET_UPDATED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_MARKET_UPDATED),
    },
    "MarketData": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_MARKET_DATA,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_MARKET_DATA),
    },
    "MarginLevs": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_MARGIN_LEVELS,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_MARGIN_LEVELS),
    },
    "OracleData": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_ORACLE_DATA,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_ORACLE_DATA),
    },
    "OracleSpec": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_ORACLE_SPEC,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_ORACLE_SPEC),
    },
    "PositionRes": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_POSITION_RESOLUTION,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_POSITION_RESOLUTION),
    },
    "PositionSettle": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_SETTLE_POSITION,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_SETTLE_POSITION),
    },
    "Proposal": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_PROPOSAL,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_PROPOSAL),
    },
    "Vote": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_VOTE,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_VOTE),
    },
    "ValidatorScore": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_VALIDATOR_SCORE,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_VALIDATOR_SCORE),
    },
    "ValidatorRanking": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_VALIDATOR_RANKING,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_VALIDATOR_RANKING),
    },
    "ValidatorUpdate": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_VALIDATOR_UPDATE,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_VALIDATOR_UPDATE),
    },
    "TxErrEvent": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_TX_ERROR,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_TX_ERROR),
    },
    "Distressed": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_SETTLE_DISTRESSED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_SETTLE_DISTRESSED),
    },
    "Trade": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_TRADE,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_TRADE),
    },
    "TransactionResult": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_TRANSACTION_RESULT,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_TRANSACTION_RESULT),
    },
    "Transfer": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_TRANSFER,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_TRANSFER),
    },
    "Txfer": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_LEDGER_MOVEMENTS,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_LEDGER_MOVEMENTS),
    },
    "Order": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_ORDER,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_ORDER),
    },
    "StopOrder": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_STOP_ORDER,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_STOP_ORDER),
    },
    "ExpiredOrders": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_EXPIRED_ORDERS,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_EXPIRED_ORDERS),
    },
    "LiqProvision": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_LIQUIDITY_PROVISION,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_LIQUIDITY_PROVISION),
    },
    "RiskFactor": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_RISK_FACTOR,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_RISK_FACTOR),
    },
    "Deposit": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_DEPOSIT,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_DEPOSIT),
    },
    "Withdrawal": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_WITHDRAWAL,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_WITHDRAWAL),
    },
    "NetworkParam": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_NETWORK_PARAMETER,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_NETWORK_PARAMETER),
    },
    "EpochUpdate": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_EPOCH_UPDATE,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_EPOCH_UPDATE),
    },
    "Staking": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_STAKE_LINKING,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_STAKE_LINKING),
    },
    "Delegation": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_DELEGATION_BALANCE,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_DELEGATION_BALANCE),
    },
    "KeyRotation": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_KEY_ROTATION,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_KEY_ROTATION),
    },
    "EthereumKeyRotation": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_ETHEREUM_KEY_ROTATION,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_ETHEREUM_KEY_ROTATION),
    },
    "Rewards": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_REWARD_PAYOUT_EVENT,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_REWARD_PAYOUT_EVENT),
    },
    "ERC20SignerEvent": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_ERC20_MULTI_SIG_SIGNER_EVENT,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_ERC20_MULTI_SIG_SIGNER_EVENT),
    },
    "ERC20SignerAddEvent": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_ERC20_MULTI_SIG_SIGNER_ADDED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_ERC20_MULTI_SIG_SIGNER_ADDED),
    },
    "ERC20SignerRemoveEvent": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_ERC20_MULTI_SIG_SIGNER_REMOVED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_ERC20_MULTI_SIG_SIGNER_REMOVED),
    },
    "BeginBlock": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_BEGIN_BLOCK,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_BEGIN_BLOCK),
    },
    "CreateReferralSet": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_REFERRAL_SET_CREATED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_REFERRAL_SET_CREATED),
    },
    "ApplyReferralCode": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_REFEREE_JOINED_REFERRAL_SET,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_REFEREE_JOINED_REFERRAL_SET),
    },
    "TeamCreated": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_TEAM_CREATED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_TEAM_CREATED),
    },
    "TeamUpdated": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_TEAM_UPDATED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_TEAM_UPDATED),
    },
    "ReferralProgramStarted": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_REFERRAL_PROGRAM_STARTED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_REFERRAL_PROGRAM_STARTED),
    },
    "ReferralProgramUpdated": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_REFERRAL_PROGRAM_UPDATED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_REFERRAL_PROGRAM_UPDATED),
    },
    "ReferralProgramEnded": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_REFERRAL_PROGRAM_ENDED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_REFERRAL_PROGRAM_ENDED),
    },
    "VolumeDiscountProgramStarted": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_VOLUME_DISCOUNT_PROGRAM_STARTED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_VOLUME_DISCOUNT_PROGRAM_STARTED),
    },
    "VolumeDiscountProgramUpdated": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_VOLUME_DISCOUNT_PROGRAM_UPDATED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_VOLUME_DISCOUNT_PROGRAM_UPDATED),
    },
    "VolumeDiscountProgramEnded": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_VOLUME_DISCOUNT_PROGRAM_ENDED,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_VOLUME_DISCOUNT_PROGRAM_ENDED),
    },
    "ActivityStreak": {
        "Val": events_pb2.BusEventType.BUS_EVENT_TYPE_PARTY_ACTIVITY_STREAK,
        "Name": events_pb2.BusEventType.Name(events_pb2.BUS_EVENT_TYPE_PARTY_ACTIVITY_STREAK),
    },
}

liqProvisionDict = {
    "Unspecified": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_UNSPECIFIED,
        "Name": vega_pb2.LiquidityProvision.Status.Name(vega_pb2.LiquidityProvision.Status.STATUS_UNSPECIFIED),
    },
    "Active": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_ACTIVE,
        "Name": vega_pb2.LiquidityProvision.Status.Name(vega_pb2.LiquidityProvision.Status.STATUS_ACTIVE),
    },
    "Stopped": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_STOPPED,
        "Name": vega_pb2.LiquidityProvision.Status.Name(vega_pb2.LiquidityProvision.Status.STATUS_STOPPED),
    },
    "Cancelled": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_CANCELLED,
        "Name": vega_pb2.LiquidityProvision.Status.Name(vega_pb2.LiquidityProvision.Status.STATUS_CANCELLED),
    },
    "Rejected": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_REJECTED,
        "Name": vega_pb2.LiquidityProvision.Status.Name(vega_pb2.LiquidityProvision.Status.STATUS_REJECTED),
    },
    "Undeployed": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_UNDEPLOYED,
        "Name": vega_pb2.LiquidityProvision.Status.Name(vega_pb2.LiquidityProvision.Status.STATUS_UNDEPLOYED),
    },
    "Pending": {
        "Val": vega_pb2.LiquidityProvision.Status.STATUS_PENDING,
        "Name": vega_pb2.LiquidityProvision.Status.Name(vega_pb2.LiquidityProvision.Status.STATUS_PENDING),
    },
}

oraclePropKeyType = {
    "Unspecified": {
        "Val": spec_pb2.PropertyKey.Type.TYPE_UNSPECIFIED,
        "Name": spec_pb2.PropertyKey.Type.Name(spec_pb2.PropertyKey.Type.TYPE_UNSPECIFIED),
    },
    "Empty": {
        "Val": spec_pb2.PropertyKey.Type.TYPE_EMPTY,
        "Name": spec_pb2.PropertyKey.Type.Name(spec_pb2.PropertyKey.Type.TYPE_EMPTY),
    },
    "Integer": {
        "Val": spec_pb2.PropertyKey.Type.TYPE_INTEGER,
        "Name": spec_pb2.PropertyKey.Type.Name(spec_pb2.PropertyKey.Type.TYPE_INTEGER),
    },
    "String": {
        "Val": spec_pb2.PropertyKey.Type.TYPE_STRING,
        "Name": spec_pb2.PropertyKey.Type.Name(spec_pb2.PropertyKey.Type.TYPE_STRING),
    },
    "Boolean": {
        "Val": spec_pb2.PropertyKey.Type.TYPE_BOOLEAN,
        "Name": spec_pb2.PropertyKey.Type.Name(spec_pb2.PropertyKey.Type.TYPE_BOOLEAN),
    },
    "Decimal": {
        "Val": spec_pb2.PropertyKey.Type.TYPE_DECIMAL,
        "Name": spec_pb2.PropertyKey.Type.Name(spec_pb2.PropertyKey.Type.TYPE_DECIMAL),
    },
    "Timestamp": {
        "Val": spec_pb2.PropertyKey.Type.TYPE_TIMESTAMP,
        "Name": spec_pb2.PropertyKey.Type.Name(spec_pb2.PropertyKey.Type.TYPE_TIMESTAMP),
    },
}
oracleCondOper = {
    "Unspecified": {
        "Val": spec_pb2.Condition.Operator.OPERATOR_UNSPECIFIED,
        "Name": spec_pb2.Condition.Operator.Name(spec_pb2.Condition.Operator.OPERATOR_UNSPECIFIED),
    },
    "Equals": {
        "Val": spec_pb2.Condition.Operator.OPERATOR_EQUALS,
        "Name": spec_pb2.Condition.Operator.Name(spec_pb2.Condition.Operator.OPERATOR_EQUALS),
    },
    "GtThan": {
        "Val": spec_pb2.Condition.Operator.OPERATOR_GREATER_THAN,
        "Name": spec_pb2.Condition.Operator.Name(spec_pb2.Condition.Operator.OPERATOR_GREATER_THAN),
    },
    "GtThanEqual": {
        "Val": spec_pb2.Condition.Operator.OPERATOR_GREATER_THAN_OR_EQUAL,
        "Name": spec_pb2.Condition.Operator.Name(spec_pb2.Condition.Operator.OPERATOR_GREATER_THAN_OR_EQUAL),
    },
    "LessThan": {
        "Val": spec_pb2.Condition.Operator.OPERATOR_LESS_THAN,
        "Name": spec_pb2.Condition.Operator.Name(spec_pb2.Condition.Operator.OPERATOR_LESS_THAN),
    },
    "LessThanEqual": {
        "Val": spec_pb2.Condition.Operator.OPERATOR_LESS_THAN_OR_EQUAL,
        "Name": spec_pb2.Condition.Operator.Name(spec_pb2.Condition.Operator.OPERATOR_LESS_THAN_OR_EQUAL),
    },
}

DataSourceSpecStatus = {
    "Unspecified": {
        "Val": data_source.DataSourceSpec.Status.STATUS_UNSPECIFIED,
        "Name": data_source.DataSourceSpec.Status.Name(data_source.DataSourceSpec.Status.STATUS_UNSPECIFIED),
    },
    "Active": {
        "Val": data_source.DataSourceSpec.Status.STATUS_ACTIVE,
        "Name": data_source.DataSourceSpec.Status.Name(data_source.DataSourceSpec.Status.STATUS_ACTIVE),
    },
    "Deactivated": {
        "Val": data_source.DataSourceSpec.Status.STATUS_DEACTIVATED,
        "Name": data_source.DataSourceSpec.Status.Name(data_source.DataSourceSpec.Status.STATUS_DEACTIVATED),
    },
}

vegaNodeSignatureKind = {
    "ADD_ERC20_SIGNER": {
        "Val": validator_commands_pb2.NodeSignatureKind.NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_ADDED,
        "Name": validator_commands_pb2.NodeSignatureKind.Name(
            validator_commands_pb2.NodeSignatureKind.NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_ADDED
        ),
    },
    "REMOVE_ERC20_SIGNER": {
        "Val": validator_commands_pb2.NodeSignatureKind.NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_REMOVED,
        "Name": validator_commands_pb2.NodeSignatureKind.Name(
            validator_commands_pb2.NodeSignatureKind.NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_REMOVED
        ),
    },
}

stopOrderExpiryStrategyDict = {
    "Unspecified": {
        "Val": vega_pb2.StopOrder.ExpiryStrategy.EXPIRY_STRATEGY_UNSPECIFIED,
        "Name": vega_pb2.StopOrder.ExpiryStrategy.Name(vega_pb2.StopOrder.ExpiryStrategy.EXPIRY_STRATEGY_UNSPECIFIED),
    },
    "Cancel": {
        "Val": vega_pb2.StopOrder.ExpiryStrategy.EXPIRY_STRATEGY_CANCELS,
        "Name": vega_pb2.StopOrder.ExpiryStrategy.Name(vega_pb2.StopOrder.ExpiryStrategy.EXPIRY_STRATEGY_CANCELS),
    },
    "Submit": {
        "Val": vega_pb2.StopOrder.ExpiryStrategy.EXPIRY_STRATEGY_SUBMIT,
        "Name": vega_pb2.StopOrder.ExpiryStrategy.Name(vega_pb2.StopOrder.ExpiryStrategy.EXPIRY_STRATEGY_SUBMIT),
    },
}


gov_transfer_type_dict = {
    "Unspecified": {
        "Val": gov.GovernanceTransferType.GOVERNANCE_TRANSFER_TYPE_UNSPECIFIED,
        "Name": gov.GovernanceTransferType.Name(gov.GOVERNANCE_TRANSFER_TYPE_UNSPECIFIED),
    },
    "All_Or_Nothing": {
        "Val": gov.GovernanceTransferType.GOVERNANCE_TRANSFER_TYPE_ALL_OR_NOTHING,
        "Name": gov.GovernanceTransferType.Name(gov.GOVERNANCE_TRANSFER_TYPE_ALL_OR_NOTHING),
    },
    "Best_Effort": {
        "Val": gov.GovernanceTransferType.GOVERNANCE_TRANSFER_TYPE_BEST_EFFORT,
        "Name": gov.GovernanceTransferType.Name(gov.GOVERNANCE_TRANSFER_TYPE_BEST_EFFORT),
    },
}

gov_market_state_update = {
    "Unspecified": {
        "Val": gov.MarketStateUpdateType.MARKET_STATE_UPDATE_TYPE_UNSPECIFIED,
        "Name": gov.MarketStateUpdateType.Name(gov.MARKET_STATE_UPDATE_TYPE_UNSPECIFIED),
    },
    "Terminate": {
        "Val": gov.MarketStateUpdateType.MARKET_STATE_UPDATE_TYPE_TERMINATE,
        "Name": gov.MarketStateUpdateType.Name(gov.MARKET_STATE_UPDATE_TYPE_TERMINATE),
    },
    "Suspend": {
        "Val": gov.MarketStateUpdateType.MARKET_STATE_UPDATE_TYPE_SUSPEND,
        "Name": gov.MarketStateUpdateType.Name(gov.MARKET_STATE_UPDATE_TYPE_SUSPEND),
    },
    "Resume": {
        "Val": gov.MarketStateUpdateType.MARKET_STATE_UPDATE_TYPE_RESUME,
        "Name": gov.MarketStateUpdateType.Name(gov.MARKET_STATE_UPDATE_TYPE_RESUME),
    },
}

dispatch_metric = {
    "Unspecified": {
        "Val": vega_pb2.DispatchMetric.DISPATCH_METRIC_UNSPECIFIED,
        "Name": vega_pb2.DispatchMetric.Name(vega_pb2.DISPATCH_METRIC_UNSPECIFIED),
    },
    "MakerFeesPaid": {
        "Val": vega_pb2.DispatchMetric.DISPATCH_METRIC_MAKER_FEES_PAID,
        "Name": vega_pb2.DispatchMetric.Name(vega_pb2.DISPATCH_METRIC_MAKER_FEES_PAID),
    },
    "MakerFeesReceived": {
        "Val": vega_pb2.DispatchMetric.DISPATCH_METRIC_MAKER_FEES_RECEIVED,
        "Name": vega_pb2.DispatchMetric.Name(vega_pb2.DISPATCH_METRIC_MAKER_FEES_RECEIVED),
    },
    "LPFeesReceived": {
        "Val": vega_pb2.DispatchMetric.DISPATCH_METRIC_LP_FEES_RECEIVED,
        "Name": vega_pb2.DispatchMetric.Name(vega_pb2.DISPATCH_METRIC_LP_FEES_RECEIVED),
    },
    "MarketValue": {
        "Val": vega_pb2.DispatchMetric.DISPATCH_METRIC_MARKET_VALUE,
        "Name": vega_pb2.DispatchMetric.Name(vega_pb2.DISPATCH_METRIC_MARKET_VALUE),
    },
    "AveragePosition": {
        "Val": vega_pb2.DispatchMetric.DISPATCH_METRIC_AVERAGE_POSITION,
        "Name": vega_pb2.DispatchMetric.Name(vega_pb2.DISPATCH_METRIC_AVERAGE_POSITION),
    },
    "RelativeReturn": {
        "Val": vega_pb2.DispatchMetric.DISPATCH_METRIC_RELATIVE_RETURN,
        "Name": vega_pb2.DispatchMetric.Name(vega_pb2.DISPATCH_METRIC_RELATIVE_RETURN),
    },
    "ReturnVolatility": {
        "Val": vega_pb2.DispatchMetric.DISPATCH_METRIC_RETURN_VOLATILITY,
        "Name": vega_pb2.DispatchMetric.Name(vega_pb2.DISPATCH_METRIC_RETURN_VOLATILITY),
    },
    "ValidatorRanking": {
        "Val": vega_pb2.DispatchMetric.DISPATCH_METRIC_VALIDATOR_RANKING,
        "Name": vega_pb2.DispatchMetric.Name(vega_pb2.DISPATCH_METRIC_VALIDATOR_RANKING),
    },
}


entity_scope = {
    "Unspecified": {
        "Val": vega_pb2.EntityScope.ENTITY_SCOPE_UNSPECIFIED,
        "Name": vega_pb2.EntityScope.Name(vega_pb2.ENTITY_SCOPE_UNSPECIFIED),
    },
    "Individual": {
        "Val": vega_pb2.EntityScope.ENTITY_SCOPE_INDIVIDUALS,
        "Name": vega_pb2.EntityScope.Name(vega_pb2.ENTITY_SCOPE_INDIVIDUALS),
    },
    "Team": {
        "Val": vega_pb2.EntityScope.ENTITY_SCOPE_TEAMS,
        "Name": vega_pb2.EntityScope.Name(vega_pb2.ENTITY_SCOPE_TEAMS),
    },
}

individual_scope = {
    "Unspecified": {
        "Val": vega_pb2.IndividualScope.INDIVIDUAL_SCOPE_UNSPECIFIED,
        "Name": vega_pb2.IndividualScope.Name(vega_pb2.INDIVIDUAL_SCOPE_UNSPECIFIED),
    },
    "All": {
        "Val": vega_pb2.IndividualScope.INDIVIDUAL_SCOPE_ALL,
        "Name": vega_pb2.IndividualScope.Name(vega_pb2.INDIVIDUAL_SCOPE_ALL),
    },
    "Team": {
        "Val": vega_pb2.IndividualScope.INDIVIDUAL_SCOPE_IN_TEAM,
        "Name": vega_pb2.IndividualScope.Name(vega_pb2.INDIVIDUAL_SCOPE_IN_TEAM),
    },
    "NotTeam": {
        "Val": vega_pb2.IndividualScope.INDIVIDUAL_SCOPE_NOT_IN_TEAM,
        "Name": vega_pb2.IndividualScope.Name(vega_pb2.INDIVIDUAL_SCOPE_NOT_IN_TEAM),
    },
}


distribution_strategy = {
    "Unspecified": {
        "Val": vega_pb2.DistributionStrategy.DISTRIBUTION_STRATEGY_UNSPECIFIED,
        "Name": vega_pb2.DistributionStrategy.Name(vega_pb2.DISTRIBUTION_STRATEGY_UNSPECIFIED),
    },
    "ProRata": {
        "Val": vega_pb2.DistributionStrategy.DISTRIBUTION_STRATEGY_PRO_RATA,
        "Name": vega_pb2.DistributionStrategy.Name(vega_pb2.DISTRIBUTION_STRATEGY_PRO_RATA),
    },
    "Rank": {
        "Val": vega_pb2.DistributionStrategy.DISTRIBUTION_STRATEGY_RANK,
        "Name": vega_pb2.DistributionStrategy.Name(vega_pb2.DISTRIBUTION_STRATEGY_RANK),
    },
}


network_params = "app_state.network_parameters"
test_level_param_changes = "param_changes"


context = None


def get_context():
    return context


def get_restored_datanode_url(datanode_index=None, service_type="graphql"):
    datanode_gql_url = get_base_url()["data_gql_node"]
    datanode_base_url = datanode_gql_url.split(":3")
    if service_type == "grpc":
        restored_datanode_port = str(3000 + (10 * datanode_index) + 7)
        restored_datanode_url = f"{datanode_base_url[0]}:{restored_datanode_port}"
    elif service_type == "graphql":
        restored_datanode_port = str(3000 + (10 * datanode_index) + 8)
        restored_datanode_url = f"{datanode_base_url[0]}:{restored_datanode_port}/graphql"
    elif service_type == "rest":
        restored_datanode_port = str(3000 + (10 * datanode_index) + 8)
        restored_datanode_url = f"{datanode_base_url[0]}:{restored_datanode_port}"
    return restored_datanode_url


off_book_status = [
    "STATUS_FILLED",
    "STATUS_CANCELLED",
    "STATUS_REJECTED",
    "STATUS_STOPPED",
    "STATUS_EXPIRED",
    "STATUS_PARTIALLY_FILLED",
]

ORACLE_SOURCE_JSON = "ORACLE_SOURCE_JSON"
ORACLE_SOURCE_UNSPECIFIED = "ORACLE_SOURCE_UNSPECIFIED"
ORACLE_SOURCE_OPEN_ORACLE = "ORACLE_SOURCE_OPEN_ORACLE"

COINBASE_KEY = "0xfCEAdAFab14d46e20144F48824d0C09B1a03F2BC"
COINBASE_MESSAGE = {
    "timestamp": "1660832460",
    "messages": [
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000005788505200000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034254430000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000006f3c41e00000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034554480000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000001c697000000000000000000000000000000000000000000000000000000000000000067072696365730000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000358545a0000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062cedf1c00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000000f41780000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034441490000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c00000000000000000000000000000000000000000000000000000000000877f800000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000035245500000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000005572c0000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000035a52580000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062cf049c00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000005a7b20000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034241540000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000001a3ad70000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034b4e430000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000007c0bdc0000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000044c494e4b00000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000388c518000000000000000000000000000000000000000000000000000000000000000670726963657300000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000004434f4d5000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000007bac28000000000000000000000000000000000000000000000000000000000000000670726963657300000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003554e490000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000001e23a0000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034752540000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000035cd70000000000000000000000000000000000000000000000000000000000000000670726963657300000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003534e580000000000000000000000000000000000000000000000000000000000",
    ],
    "signatures": [
        "0x77a4cf03c91662f718714c5baeea91aa1e1f53c767ad057a34844bc93e8d56a33d1060d743182927afdbcad83fb1179fdbf5efbfbacf901e2c06fc1decc02fb8000000000000000000000000000000000000000000000000000000000000001c",
        "0x286fdef55afae6a3bf74e380be7dc6d9e18dced4679d0ff22b38e7ca71a799cabe301a0ae7df6ccbe56a7657e84c037e2e8c3ec05a08c0a07cc8e1873fe88fc1000000000000000000000000000000000000000000000000000000000000001b",
        "0x911a7ac54e1decd7907aad4a2f030840760a34bd4634466c6b17bac7b5867d6ece0946f194b08be9f479d6aa6a2a0c17120ad5f605b88e45a2766ca8f30a7597000000000000000000000000000000000000000000000000000000000000001b",
        "0xad99f6564beb896c16f31145b5b3f176c7ac9ac1bba315d42ef252c460b7a0a9cd75d5e25e7d05d0616d4341a1f93c46168c487addf04414d7ab1d7b44ea4887000000000000000000000000000000000000000000000000000000000000001c",
        "0x4b9858bc1430ad00bbafef428854c18b66d1eeee66b331612e9516e019017dffe635774395a2ec600d02a216539a90cc63e0ace63a3f17ba0300461acd56f4aa000000000000000000000000000000000000000000000000000000000000001c",
        "0x721a7c5a1a6a2c98a43353f4914518aab1ea87037b36fb2f690c02cea93af88aa04032743b1542cf6989661139e87c82100369b32ef265cee92a0b23a493e8da000000000000000000000000000000000000000000000000000000000000001b",
        "0x882bc7b0c91e58ca72e5689789463fad2772de1cd4b58c3e3cde43c4a3519fb3dd4e15256dffa71504048afa784bd288570aa98a7a660c54ef147256b302281e000000000000000000000000000000000000000000000000000000000000001c",
        "0xf83fa6321f6535e4c37036f791d7154acdba98a6b57d911339af90e03bfef3104ea49fb5cb20050b6ee4d1c60a2c362a11c8538728b1b311d2316ceef822ea8b000000000000000000000000000000000000000000000000000000000000001b",
        "0x894fc98bf0623bd6520df18b15cfa3e1e10569138f3b4cd516a2a53fc1185f3bdbfcff1ce1b746042e575195eb7556fb155b7b03a2ea72745fd2463d9c3e1b97000000000000000000000000000000000000000000000000000000000000001b",
        "0x22208b890dc371a4d54ba9a3a4dbff0c56f86f025bfeddf6e8ca06ce8926bc3959c751a4e54f2a325960eda48cd0149038e13d104dc294b04e605a2ad48d1bd1000000000000000000000000000000000000000000000000000000000000001c",
        "0xb716ebaf5733a272c7c7a48ab4d99caac0d691631c4b2b7c7017667e881ec7fbc467a4f5c0ca9cf85efd04a2203849c79d63555f217e7dc336db109971fd4f4d000000000000000000000000000000000000000000000000000000000000001c",
        "0xed228d05e0bed656f481143a39f469d1a3f9f1673c51065f69b99201c22f8905ec4e90b5a344589d8037c7f1ae822eee741f5dbeabfdb7aa135d36c0f32bc4e8000000000000000000000000000000000000000000000000000000000000001c",
        "0x854a3b0277e9f2f1fbc2ed57caff803bc91014d28e261d97262a723e8e608ae96ff868a38f1250185f6101c97c205b0dfabc32c8882fc71e99f4b1495eaf1866000000000000000000000000000000000000000000000000000000000000001c",
    ],
    "prices": {
        "BTC": "23496.82",
        "ETH": "1866.22",
        "XTZ": "1.862",
        "DAI": "0.9998",
        "REP": "8.88",
        "ZRX": "0.349996",
        "BAT": "0.37061",
        "KNC": "1.7189999999999999",
        "LINK": "8.1295",
        "COMP": "59.295",
        "UNI": "8.105",
        "GRT": "0.12345",
        "SNX": "3.526",
    },
}
max_timeout_s = 60 * 3


yaml_loc = f"{ROOT_DIR}/tests/API/"
rest_bindings_file = "grpc-rest-bindings.yml"
bindings_url = f"https://raw.github.com/vegaprotocol/vega/develop/protos/sources/data-node/{rest_bindings_file}"

# unscaled SLA defaults for orders/LP
sla_default_commitment = 390500
sla_party = "sla_party"


referral_program_default_benefit_tiers = [
    {
        "minimum_running_notional_taker_volume": "10000",
        "minimum_epochs": "1",
        "referral_reward_factor": "0.001",
        "referral_discount_factor": "0.002",
    },
    {
        "minimum_running_notional_taker_volume": "20000",
        "minimum_epochs": "5",
        "referral_reward_factor": "0.002",
        "referral_discount_factor": "0.003",
    },
    {
        "minimum_running_notional_taker_volume": "30000",
        "minimum_epochs": "17",
        "referral_reward_factor": "0.003",
        "referral_discount_factor": "0.004",
    },
]


referral_program_default_benefit_tiers_assertion = [
    {
        "minimumRunningNotionalTakerVolume": "10000",
        "minimumEpochs": "1",
        "referralRewardFactor": "0.001",
        "referralDiscountFactor": "0.002",
    },
    {
        "minimumRunningNotionalTakerVolume": "20000",
        "minimumEpochs": "5",
        "referralRewardFactor": "0.002",
        "referralDiscountFactor": "0.003",
    },
    {
        "minimumRunningNotionalTakerVolume": "30000",
        "minimumEpochs": "17",
        "referralRewardFactor": "0.003",
        "referralDiscountFactor": "0.004",
    },
]

referral_program_default_staking_tiers = [
    {
        "minimum_staked_tokens": "100",
        "referral_reward_multiplier": "1",
    },
    {
        "minimum_staked_tokens": "1000",
        "referral_reward_multiplier": "2",
    },
    {
        "minimum_staked_tokens": "1000",
        "referral_reward_multiplier": "2",
    },
]

max_network_error_reties = 3
network_error_strings = ["could not get information about the last block on the network", "DeadlineExceeded"]

volume_discount_program_benefit_tiers = [
    ("1000", "0.001"),
    ("2000", "0.002"),
    ("3000", "0.003"),
]

import os
import shutil
import logging

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

LOGGER = logging.getLogger()

env = os.getenv("SYSTEM_TESTS_ENV", "127.0.0.1")
port_base = int(os.getenv("SYSTEM_TESTS_PORTBASE", 1000))
non_validators = int(os.getenv("NON_VALIDATOR_NODE_COUNT", 1))
validators = int(os.getenv("VALIDATOR_NODE_COUNT", 2))
print('SYSTEM_TESTS_PORTBASE: %s' % port_base)
print('NON_VALIDATOR_NODE_COUNT: %s' % non_validators)
print('VALIDATOR_NODE_COUNT: %s' % validators)

assert port_base > 0 and non_validators > 0 and validators > 0

BASE_URL = {
    "data_grpc_node": f"{env}:{port_base + 100 + validators * 10 + 7}",
    "data_gql_node": f"http://{env}:{port_base + 100 + validators * 10 + 8}/query",
    "data_rest_url": f"http://{env}:{port_base + 100 + validators * 10 + 9}",
    "core_grpc_node": f"{env}:{port_base + 2}",
    "core_rest_url": f"http://{env}:{port_base + 3}",
    "core_gql_node": f"http://{env}:{port_base + 4}/query",
    "walletserver": f"http://{env}:{port_base + 789}",
    "faucetserver": f"http://{env}:{port_base + 790}",
    "ganache_url": f"http://{env}:{port_base + 545}",
    "smart_contracts": f"http://{env}:{port_base + 80}",
    "walletpass": "f4uc3tw4ll3t-v3g4-p4ssphr4e3",
    "local_vegatools": f"0.0.0.0:{port_base + 100 + validators * 10 + 7}"
}

# Validator Node constants
VALIDATOR_CONSTANTS = {
    "validator_node0_wallet": "nodewallet0",
    "validator_node0_nodewallet_pass": "w4ll3t-p4ssphr4e3"
}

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

    LOGGER.info(f"Vegatools binary found at: {vegatools}")
    return vegatools

VEGATOOLS = get_vegatools()

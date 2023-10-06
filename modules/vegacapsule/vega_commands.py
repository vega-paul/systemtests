"""
Utilities for calling into vega binary
"""
import subprocess
import json

from modules.networkMod import networkMod
from settings import *
from modules.apiMod import apiMod
from modules.utils import utils


def vega_tools_snapshot(node_home: str = None, snapshot_db_path: str = None):
    """
    Calls vega tools snapshot to list all the available snapshots and their block-heights that the given node has
    on disk
    """
    command = [VEGA_BIN, "tools", "snapshot", "--output=json"]
    if snapshot_db_path is None:
        command.extend(["--home", str(node_home)])
    else:
        command.extend(["--db-path", str(snapshot_db_path)])

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    logging.info(output.stdout)
    logging.info(output.stderr)
    assert output.returncode == 0
    return json.loads(output.stdout)


def vega_datanode_last_block(node_home):
    """
    Calls a datanode utility that reads from the last-block seen by the datanode from the postgres database
    """
    command = [VEGA_BIN, "datanode", "last-block", "--home", node_home, "--output=json"]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    logging.info(output.stdout)
    logging.info(output.stderr)
    assert output.returncode == 0
    return json.loads(output.stdout)


def vega_bridge_erc20_burn_nonce(node_home, nonce, submitter, node_wallet_pass):
    """
    This function returns the hash of the trx bundle to
    Burn an nonce before it gets used by a user. Useful in case the
    validators needs to prevents a malicious user to do un-permitted action

    nonce = Vega-assigned single-use number that provides replay attack protection
    submitter = eth address of submitter
    private_key = eth_wallet_address
    """

    command = [
        VEGA_BIN,
        "bridge",
        "erc20",
        "burn_nonce",
        "--home",
        node_home,
        "--nonce",
        nonce,
        "--submitter",
        submitter,
        "--passphrase-file",
        node_wallet_pass,
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    assert output.stderr == "", f"Error retrieving sig for trx {output.stderr}"
    trx_sig = output.stdout
    return trx_sig


def vega_bridge_erc20_set_withdraw_delay(node_home, withdrawal_delay, nonce, bridge_address, node_wallet_pass):
    """
    This function returns the hash of the trx bundle to set the lifetime maximum deposit for a given asset

    withdrawal_delay = delay forced between core withdrawal creation and contract exec
    bridge_address = erc20 bridge address
    private_key = eth_wallet_address
    """

    command = [
        VEGA_BIN,
        "bridge",
        "erc20",
        "set_withdraw_delay",
        "--home",
        node_home,
        "--delay",
        withdrawal_delay,
        "--nonce",
        nonce,
        "--bridge-address",
        bridge_address,
        "--passphrase-file",
        node_wallet_pass,
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    assert output.stderr == "", f"Error retrieving sig for trx {output.stderr}"
    trx_sig = output.stdout
    return trx_sig


def vega_bridge_erc20_list_asset(
    node_home, token_address, vega_asset_id, bridge_address, nonce, lifetime_limit, threshold
):
    """
    This function returns the hash of the trx bundle to list a new asset on the bridge
    token_address = asset token address
    vega_asset_id = asset id
    bridge_address = erc20 bridge address
    nonce = Vega-assigned single-use number that provides replay attack protection
    lifetime_limit = The lifetime deposit limit for the asset
    threshold = scaled integer of new threshold for asset
    """
    wallet_passphrase = node_home + "/" + "node-vega-wallet-pass.txt"
    command = [
        VEGA_BIN,
        "bridge",
        "erc20",
        "list_asset",
        "--home",
        node_home,
        "--passphrase-file",
        wallet_passphrase,
        "--token-address",
        token_address,
        "--vega-asset-id",
        vega_asset_id,
        "--bridge-address",
        bridge_address,
        "--nonce",
        nonce,
        "--lifetime-limit",
        lifetime_limit,
        "--withdraw-threshold",
        threshold,
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    assert output.stderr == "", f"Error retrieving sig for trx {output.stderr}"
    trx_sig = output.stdout

    return trx_sig


def vega_bridge_erc20_remove_asset(node_home, token_address, nonce, bridge_address, node_wallet_pass):
    """
    This function returns the hash of the trx bundle to remove asset listed on bridge

    token_address = asset token address
    bridge_address = erc20 bridge address
    nonce = Vega-assigned single-use number that provides replay attack protection
    """
    wallet_passphrase = node_wallet_pass
    command = [
        VEGA_BIN,
        "bridge",
        "erc20",
        "remove_asset",
        "--home",
        node_home,
        "--passphrase-file",
        wallet_passphrase,
        "--nonce",
        nonce,
        "--bridge-address",
        bridge_address,
        "--token-address",
        token_address,
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    assert output.stderr == "", f"Error retrieving sig for trx {output.stderr}"
    trx_sig = output.stdout
    return trx_sig


def vega_bridge_erc20_set_global_stop(node_home, nonce, bridge_address, node_wallet_pass):
    """
    This function returns the hash of the trx bundle to trigger the global bridge stop
    that halts all withdrawals and deposits until it is resumed

    bridge_address = erc20 bridge address
    private_key = eth_wallet_address
    """

    command = [
        VEGA_BIN,
        "bridge",
        "erc20",
        "global_stop",
        "--home",
        node_home,
        "--nonce",
        nonce,
        "--bridge-address",
        bridge_address,
        "--passphrase-file",
        node_wallet_pass,
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    assert output.stderr == "", f"Error retrieving sig for trx {output.stderr}"
    trx_sig = output.stdout
    return trx_sig


def vega_bridge_erc20_set_global_resume(node_home, nonce, bridge_address, node_wallet_pass):
    """
    This function returns the hash of the trx bundle to resume bridge operations from the stopped state

    bridge_address = erc20 bridge address
    private_key = eth_wallet_address
    """

    command = [
        VEGA_BIN,
        "bridge",
        "erc20",
        "global_resume",
        "--home",
        node_home,
        "--nonce",
        nonce,
        "--bridge-address",
        bridge_address,
        "--passphrase-file",
        node_wallet_pass,
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    assert output.stderr == "", f"Error retrieving sig for trx {output.stderr}"
    trx_sig = output.stdout
    return trx_sig


def vega_bridge_erc20_set_asset_limits(
    node_home, token_address, lifetime_limit, threshold, nonce, bridge_address, node_wallet_pass
):
    """
    This function returns the hash of the trx bundle to set the lifetime maximum deposit for a given asset

    threshold = scaled integer of new threshold for asset
    bridge_address = erc20 bridge address
    token_address = asset token address
    private_key = eth_wallet_address
    """

    command = [
        VEGA_BIN,
        "bridge",
        "erc20",
        "set_asset_limits",
        "--withdraw-threshold",
        threshold,
        "--deposit-lifetime-maximum",
        lifetime_limit,
        "--home",
        node_home,
        "--nonce",
        nonce,
        "--bridge-address",
        bridge_address,
        "--token-address",
        token_address,
        "--passphrase-file",
        node_wallet_pass,
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    assert output.stderr == "", f"Error retrieving sig for trx {output.stderr}"
    trx_sig = output.stdout
    return trx_sig


def get_node_wallet_master_key(node_details=None):
    """
    Return the vega wallet master key for the node
    """
    node_home = node_details.get_vega_home()
    wallet_passphrase = node_home + "/" + "vega-wallet-pass.txt"
    wallet_name = "created-wallet"

    command = [
        VEGA_BIN,
        "wallet",
        "describe",
        "-w",
        wallet_name,
        "--home",
        node_home,
        "create",
        "--output",
        "json",
        "--passphrase-file",
        wallet_passphrase,
    ]
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    assert output.stderr == "", f"Error retrieving master key for the node {output.stderr}"
    master_key = json.loads(output.stdout)
    return master_key


def list_node_wallet_keys(node_details=None):
    """
    Return list of all pub keys for the wallet for the node
    """
    node_home = node_details.get_vega_home()
    wallet_passphrase = node_home + "/" + "vega-wallet-pass.txt"
    wallet_name = "created-wallet"

    command = [
        VEGA_BIN,
        "wallet",
        "key",
        "list",
        "--home",
        node_home,
        "create",
        "--output",
        "json",
        "--passphrase-file",
        wallet_passphrase,
        "--wallet",
        wallet_name,
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    assert output.stderr == "", f"Error retrieving key for the wallet in node {output.stderr}"
    wallet_keys = json.loads(output.stdout)
    return wallet_keys


def list_wallet_keys(node_details=None):
    """
    Return list of all pub keys for the wallet
    """
    wallet_passphrase = get_base_url()["walletpass"]

    command = [
        VEGA_BIN,
        "wallet",
        "list",
        "--home",
        f"{NETWORK_HOME_PATH}/wallet",
        "--output",
        "json",
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    assert output.stderr == "", f"Error retrieving keys for the wallet {output.stderr}"
    wallet_keys = json.loads(output.stdout)
    return wallet_keys


def generate_node_wallet_key(node_details=None):
    """
    Generate and return a new pub key for the wallet for the node
    """
    node_home = node_details.get_vega_home()
    wallet_passphrase = node_home + "/" + "vega-wallet-pass.txt"
    wallet_name = "created-wallet"

    command = [
        VEGA_BIN,
        "wallet",
        "key",
        "generate",
        "--home",
        node_home,
        "create",
        "--output",
        "json",
        "--passphrase-file",
        wallet_passphrase,
        "--wallet",
        wallet_name,
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    assert output.stderr == "", f"Error generating new key for the node {output.stderr}"
    new_wallet_key = json.loads(output.stdout)
    return new_wallet_key


def isolate_node_wallet_key(node_details=None, pubkey=None):
    """
    Isolate the new pub key generated for the wallet
    """
    node_home = node_details.get_vega_home()
    wallet_passphrase = node_home + "/" + "vega-wallet-pass.txt"
    wallet_name = "created-wallet"

    isolated_passphrase_file = os.path.join(node_home, "isolated-wallet-pass-" + utils.stringRand(10))
    assert not os.path.exists(isolated_passphrase_file), f"{isolated_passphrase_file} already exists, how?"
    with open(isolated_passphrase_file, "w") as pfile:
        pfile.write(utils.stringRand(10))

    command = [
        VEGA_BIN,
        "wallet",
        "key",
        "isolate",
        "--home",
        node_home,
        "create",
        "--output",
        "json",
        "--passphrase-file",
        wallet_passphrase,
        "--wallet",
        wallet_name,
        "-k",
        pubkey,
        "--isolated-wallet-passphrase-file",
        isolated_passphrase_file,
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    assert output.stderr == "", f"Error isolating ne pub key for the node {output.stderr}"
    isolated_wallet = json.loads(output.stdout)
    return isolated_wallet, isolated_passphrase_file


def import_node_wallet(node_details=None, wallet_path=None, wallet_passphrase=None):
    """
    Import a wallet into the node
    """
    nodewallet_passphrase = node_details.get_vega_passphrase_file()
    node_home = node_details.get_vega_home()

    if wallet_passphrase is None:
        wallet_passphrase = node_home + "/" + "vega-wallet-pass.txt"

    command = [
        VEGA_BIN,
        "nodewallet",
        "import",
        "--home",
        node_home,
        "-p",
        nodewallet_passphrase,
        "create",
        "--output",
        "json",
        "--wallet-passphrase-file",
        wallet_passphrase,
        "--wallet-path",
        wallet_path,
        "-c",
        "vega",
        "--force",
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    assert output.stderr == "", f"Error importing wallet for the node {output.stderr}"
    imported_wallet = json.loads(output.stdout)
    return imported_wallet


def import_ethereum_node_wallet(node_details=None, ethereum_key=None):
    """
    Import a wallet into the node
    """
    nodewallet_passphrase = node_details.get_vega_passphrase_file()
    node_home = node_details.get_vega_home()
    wallet_passphrase = node_home + "/" + "vega-wallet-pass.txt"
    clef_address = get_base_url()["clef"]
    command = [
        VEGA_BIN,
        "nodewallet",
        "--home",
        node_home,
        "--passphrase-file",
        nodewallet_passphrase,
        "import",
        "-c",
        "ethereum",
        "--ethereum-clef-address",
        clef_address,
        "--ethereum-clef-account",
        ethereum_key,
        "--force",
        "--output",
        "json",
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    assert output.stderr == "", f"Error importing wallet for the node {output.stderr}"
    imported_wallet = json.loads(output.stdout)
    return imported_wallet


def generate_ethereum_node_wallet(network_node):
    """
    Import a wallet into the node
    """
    nodewallet_passphrase = network_node.get_vega_passphrase_file()
    nodewallet_eth_passphrase = network_node.get_eth_nodewallet_passphrase_file()
    node_home = network_node.get_vega_home()
    wallet_passphrase = node_home + "/" + "vega-wallet-pass.txt"
    # wallet_name = "created-wallet"

    command = [
        VEGA_BIN,
        "nodewallet",
        "generate",
        "--home",
        node_home,
        "--chain",
        "ethereum",
        "--passphrase-file",
        nodewallet_passphrase,
        "--wallet-passphrase-file",
        nodewallet_eth_passphrase,
        "--output",
        "json",
        "--force",
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    assert output.stderr == "", f"Error generate new ethereum wallet for the node {output.stderr}"
    generated_wallet = json.loads(output.stdout)
    return generated_wallet


def reload_node_wallet(node_details=None, chain="ethereum"):
    """
    Reload wallet into node
    """
    logging.info(f"reloading node wallet into running node for chain {chain}")
    node_home = node_details.get_vega_home()
    command = [VEGA_BIN, "nodewallet", "reload", "--home", node_home, "-c", chain, "--output", "json"]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    logging.info(output.stdout)
    logging.info(output.stderr)
    assert output.stderr == "", f"Error reloading wallet for the node {output.stderr}"
    wallet_keys = json.loads(output.stdout)
    return wallet_keys


def rotate_node_wallet_key(
    node_details=None, old_pubkey=None, new_pubkey=None, target_height=None, tx_height=None, chain_id=None
):
    """
    Create and submit a key rotation transaction for the node
    """
    node_home = node_details.get_vega_home()
    wallet_passphrase = node_home + "/" + "vega-wallet-pass.txt"
    wallet_name = "created-wallet"

    command = [
        VEGA_BIN,
        "wallet",
        "key",
        "rotate",
        "--home",
        node_home,
        "create",
        "--output",
        "json",
        "--passphrase-file",
        wallet_passphrase,
        "--wallet",
        wallet_name,
        "--current-pubkey",
        old_pubkey,
        "--new-pubkey",
        new_pubkey,
        "--target-height",
        str(target_height),
        "--tx-height",
        str(tx_height),
        "--chain-id",
        chain_id,
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    logging.info(f"output: {output}")
    key_rotation_txn = json.loads(output.stdout)
    key_rotation_txn = key_rotation_txn["encodedTransaction"]

    # Submit the Transaction
    node_address = get_base_url()["core_grpc_node"]

    command = [
        VEGA_BIN,
        "wallet",
        "raw_transaction",
        "send",
        "--output",
        "json",
        "--node-address",
        node_address,
        key_rotation_txn,
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    logging.info(f"output: {output}")

    assert output.stderr == "", f"Error submitting key rotation transaction for the node {output.stderr}"
    res = output.stdout.splitlines()[-1]
    return json.loads(res)


def announce_node(node, from_epoch):
    """
    Call the vega binary with the details of `node` to annouce itself to become a new validator
    from the given epoch
    """

    # if we're inside the container we need the address of the outside so change the config
    cfg = node.read_vega_config()
    network_addr = get_base_url()["network_addr"]
    port = cfg["Blockchain"]["Tendermint"]["RPCAddr"].split(":")[2]
    cfg["Blockchain"]["Tendermint"]["RPCAddr"] = "tcp://" + network_addr + ":" + port
    cfg["API"]["IP"] = network_addr
    node.write_vega_config(cfg)

    command = [
        VEGA_BIN,
        "announce_node",
        "--home",
        node.get_vega_home(),
        "--passphrase-file",
        node.get_vega_passphrase_file(),
        "--output",
        "json",
        "--info-url",
        node.get_name() + ".com",
        "--name",
        node.get_name(),
        "--country",
        "atlantis",
        "--avatar-url",
        "avatar." + node.get_name() + ".com",
        "--from-epoch",
        str(from_epoch),
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    logging.info(output.stdout)
    logging.info(output.stderr)
    return output.returncode, output.stdout, output.stderr


def rotate_eth_key(node, old_address, target_block, submitter):
    """
    Call the vega binary after importing a new ethereum key to send a signed rotation command to core
    """

    # if we're inside the container we need the address of the outside so change the config
    cfg = node.read_vega_config()
    network_addr = get_base_url()["network_addr"]
    port = cfg["Blockchain"]["Tendermint"]["RPCAddr"].split(":")[2]
    cfg["Blockchain"]["Tendermint"]["RPCAddr"] = "tcp://" + network_addr + ":" + port
    cfg["API"]["IP"] = network_addr
    node.write_vega_config(cfg)

    command = [
        VEGA_BIN,
        "rotate_eth_key",
        "--home",
        node.get_vega_home(),
        "--passphrase-file",
        node.get_vega_passphrase_file(),
        "--output",
        "json",
        "--target-block",
        str(target_block),
        "--rotate-from",
        old_address,
        "--submitter-address",
        submitter,
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    logging.info(output.stdout)
    logging.info(output.stderr)
    assert output.returncode == 0
    lines = output.stdout.split("\n")
    return json.loads(lines[-2])


def vega_unsafe_reset_all(node):
    """
    Call the vega binary to reset the home directory of the supplied node.
    """

    command = [
        VEGA_BIN,
        "unsafe_reset_all",
        "--home",
        node.get_vega_home(),
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    logging.info(output.stdout)
    logging.info(output.stderr)
    assert output.returncode == 0


def tm_unsafe_reset_all(node):
    """
    Call the vega binary to reset the tm home directory of the supplied node.
    """

    command = [
        VEGA_BIN,
        "tm",
        "unsafe-reset-all",
        "--home",
        node.get_tm_home(),
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    logging.info(output.stdout)
    logging.info(output.stderr)
    assert output.returncode == 0


def vega_bridge_erc20_remove_signer(node_home, old_signer, submitter, nonce, node_wallet_pass):
    """
    Return the signatures required to remove old_signer from the multisig contract when submitted by submitter
    """

    command = [
        VEGA_BIN,
        "bridge",
        "erc20",
        "remove_signer",
        "--home",
        node_home,
        "--nonce",
        nonce,
        "--passphrase-file",
        node_wallet_pass,
        "--old-signer",
        old_signer,
        "--submitter",
        submitter,
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    assert output.stderr == "", f"Error retrieving sig for trx {output.stderr}"
    trx_sig = output.stdout
    logging.info(f"trx_sig: {trx_sig}")
    return trx_sig


def vega_bridge_erc20_add_signer(node_home, new_signer, submitter, nonce, node_wallet_pass):
    """
    Return the signatures required to add new_signer from the multisig contract when submitted by submitter
    """

    command = [
        VEGA_BIN,
        "bridge",
        "erc20",
        "add_signer",
        "--home",
        node_home,
        "--nonce",
        nonce,
        "--passphrase-file",
        node_wallet_pass,
        "--new-signer",
        new_signer,
        "--submitter",
        submitter,
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    assert output.stderr == "", f"Error retrieving sig for trx {output.stderr}"
    trx_sig = output.stdout
    logging.info(f"trx_sig: {trx_sig}")
    return trx_sig


def vega_bridge_set_threshold(node_home, new_threshold_value: int, submitter, nonce, node_wallet_pass):
    """
    Sets new threshold value for the multisig contract when submitted by submitter
    """
    command = [
        VEGA_BIN,
        "bridge",
        "erc20",
        "set_threshold",
        "--new-threshold",
        str(new_threshold_value),
        "--home",
        node_home,
        "--nonce",
        str(nonce),
        "--passphrase-file",
        node_wallet_pass,
        "--submitter",
        submitter,
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    assert output.stderr == "", f"Error retrieving sig for trx {output.stderr}"
    trx_sig = output.stdout
    logging.info(f"trx_sig: {trx_sig}")
    return trx_sig


def datanode_decentralised_history_list_history_segments(node_home):
    """
    Return History Segments available for the datanode
    """

    command = [VEGA_BIN, "datanode", "network-history", "show", "--home", node_home, "-s"]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    # Add logging to troubleshoot
    logging.info(f"Network history command output stdout {output.stdout}")
    logging.info(f"Network history command output stderr {output.stderr}")

    if (
        "datanode must be running for this command to work" not in output.stderr
        and "UNKNOWN:Bad file descriptor" not in output.stderr
    ):
        assert output.stderr == "", f"Error retrieving history segment for node {output.stderr}"
    history_segments = output.stdout
    logging.info(f"History Segments for node {node_home}: {history_segments}")
    return history_segments


def datanode_decentralised_history_fetch_history_segments(node_home, history_segment, block_count):
    """
    Fetch History Segments into the datanode
    """

    command = [VEGA_BIN, "datanode", "network-history", "fetch", history_segment, str(block_count), "--home", node_home]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    assert output.stderr == "", f"Error retrieving history segment for node {output.stderr}"
    history_segments = output.stdout
    logging.info(f"History Segments for node {node_home}: {history_segments}")
    return history_segments


def datanode_decentralised_history_list_active_peers(node_home):
    """
    Return active peers available for the datanode
    """

    command = [VEGA_BIN, "datanode", "network-history", "list-active-peers", "--home", node_home]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    assert output.stderr == "", f"Error retrieving active peers for node {output.stderr}"
    active_peers_for_node = output.stdout
    logging.info(f"Active Peers for datanode {node_home}: {active_peers_for_node}")
    return active_peers_for_node


def datanode_initialise(node_home, datanode_type="conservative"):
    """
    Initialise a new datanode
    --retention-profile options [archive|conservative|minimal]
    """
    node_statistics = networkMod.get_api_statistics()
    chain_id = node_statistics.statistics.chain_id

    command = [
        VEGA_BIN,
        "datanode",
        "init",
        chain_id,
        "--retention-profile",
        f"{datanode_type}",
        "-f",
        "--home",
        node_home,
    ]

    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    assert output.stderr == "", f"Error initialising datanode {output.stderr}"
    dn_init_output = output.stdout
    logging.info(f"Datanode init output {node_home}: {dn_init_output}")
    return dn_init_output


def datanode_decentralised_history_latest_history_segment_from_peers(node_home):
    """
    Return latest history segment from active peers available for the datanode
    """

    command = [
        VEGA_BIN,
        "datanode",
        "network-history",
        "latest-history-segment-from-peers",
        "--home",
        node_home,
        "--output=json",
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    assert output.stderr == "", f"Error retrieving latest history segment from active peers for node {output.stderr}"
    latest_hist_segment_from_peers = output.stdout
    logging.info(f"latest history segment for peer {node_home}: {latest_hist_segment_from_peers}")
    return latest_hist_segment_from_peers


def datanode_decentralised_load_fetched_history_into_database(node_home, wipe_on_startup=True):
    """
    Load network history into database
    """
    if wipe_on_startup:
        wipe_on_startup = "true"
    else:
        wipe_on_startup = "false"

    command = [
        VEGA_BIN,
        "datanode",
        "network-history",
        "load",
        "--home",
        node_home,
        "--networkhistory.wipe-on-startup=" + wipe_on_startup,
        "--force",
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    assert output.stderr == "", f"Error loading history segment data for node {output.stderr}"
    hist_segment_load_status = output.stdout
    logging.info(f"History segment load for {node_home}: {hist_segment_load_status}")
    return hist_segment_load_status


def datanode_vegatools_database_compare(node_home, datanode_url=None):
    """
    Compare data node data against core snapshot
    """
    snapshot_path = node_home + "/state/node/snapshots/"
    datanode_url = datanode_url.replace("http://", "")
    command = [
        VEGATOOLS_BIN,
        "difftool",
        "-s",
        snapshot_path,
        "-d",
        f"{datanode_url}",
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    logging.info(f"Datanode data diff output for {node_home}: {output}")

    # vegatime across core node and the datanode will be different as they are stopped one after the other
    # So exclude vegatime when comparing state across the core node and datanode
    # BUT all system test pipelines have a protocol upgrade proposal step in which the vegatools datadiff tool is run
    # So excluding the vegatime check here isn't an issue
    count_total_items_checked = output.stderr.count("completed diff for ")
    count_total_items_passed = output.stderr.count("with status 0")
    count_total_items_failed = output.stderr.count("with status 2")

    count_of_accepted_mismatches = 1
    assert "completed diff for vegaTime with status 2" in output.stderr, "Error not found for vegatime mismatch"
    if "completed diff for epoch with status 2" in output.stderr:
        count_of_accepted_mismatches += 1

    assert (
        count_total_items_failed == count_of_accepted_mismatches
    ), "Other items apart from vegatime and epoch have failed , check logs!"
    assert (
        count_total_items_checked == count_total_items_passed + count_total_items_failed
    ), "Total count of items checked don't match , check logs !!!"

    return output.stdout


def get_sem_version(binary_path):
    """
    Call vega version and parse output to return semantic version
    E.g. For `Vega CLI v99.99.0+dev.49edc3a4.modified (49edc3a42d925130759b7e93d0111ef67aa2a1e3-modified)`
    we get:  v99.99.0+dev.49edc3a4.modified
    """

    assert pathlib.Path(binary_path).exists(), f"Need {binary_path} available to run these tests."
    # However, the version might report a slightly different version number, due to compilation settings
    # i.e: Appends a hash and/or .modified if different to checked-in code.
    command = [str(binary_path), "version"]
    logging.info(f"Running command to get future version version string: " + " ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    out = output.stdout.strip()
    logging.info(out)
    logging.info(output.stderr)
    assert output.stdout != "", f"Error adding node. Stderr is: \n{output.stderr}"
    # Expecting format like:
    # Vega CLI v99.99.0+dev.49edc3a4.modified (49edc3a42d925130759b7e93d0111ef67aa2a1e3-modified)
    assert out.startswith("Vega CLI ")
    assert out.count(" ") == 3
    version_string = out.split(" ")[2]
    return version_string


def protocol_upgrade_proposal(node_home, passphrase_file, tag, height):
    """
    Call vega protocol_upgrade_proposal command on vega binary
    """
    command = [
        VEGA_BIN,
        "protocol_upgrade_proposal",
        "--home",
        node_home,
        "--passphrase-file",
        passphrase_file,
        "--vega-release-tag",
        tag,
        "--height",
        str(height),
        "--output",
        "json",
    ]
    logging.info(" ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")

    assert output.stderr == "", f"Error calling vega protocol_upgrade_proposal: {output.stderr}"
    proposal_out = output.stdout
    logging.info(f"Proposal response: {proposal_out}")
    return proposal_out

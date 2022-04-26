"""
Utilities for calling into vegacapsule to enquire about, or change the running network
"""
import json
import logging
import os
import shutil
import subprocess
import time

import conftest
from settings import *
from modules.lnlMod import lnlMod

# Need to save checkpoints somewhere between resets, since all network data is deleted.
CHECKPOINT_SAVE_DIR = pathlib.Path(f"{pathlib.Path(ROOT_DIR).parent}/checkpoints")

def list_validators():
    """
    Return a list of all the nodes with mode==validator in the network
    returns:
        list[Nodes()]: a list of validator nodes
    """
    command = [ VEGACAPSULE_BIN, "nodes", "ls", "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    output = subprocess.run(command,
        capture_output=True,
        universal_newlines=True,
        encoding='UTF-8')

    all_nodes = json.loads(output.stdout)
    nodes = list(all_nodes.values())
    nodes.sort(key=lambda n:n["Name"])
    return nodes


def add_validator(mode, start_node=True):
    """
    Adds a validator node to the set, if `based_on` is provided the new node will look like that node,
    if not provided it will be based on the first node we find.
    parameters:
        based_on(Node)  :  the node to based the new node from
        start_node(bool):  whether or not the new node will be started. If false the node is just initialised.
    """


    based_on = None
    for n in list_validators():
        if n["Mode"] == mode:
            based_on = n
            break

    assert based_on is not None, f"could not find node of mode {mode} to base new node from"

    command = [ VEGACAPSULE_BIN, "nodes", "add", "--start="+str(start_node).lower(), "--base-on", based_on["Name"], "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    output = subprocess.run(command,
        capture_output=True,
        universal_newlines=True,
        encoding='UTF-8')

    logging.info(output.stdout)
    logging.info(output.stderr)
    return json.loads(output.stdout)


def remove_validator(to_remove):
    """
    Remove the given validators from the network
    parameters:
        to_remove(Node): to be removed
    """
    command = [ VEGACAPSULE_BIN, "nodes", "remove", "--name", to_remove, "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    subprocess.check_call(command)


def start_node(to_start):
    """
    Start the given node
    parameters:
        to_start(Node): node to start
    """
    command = [ VEGACAPSULE_BIN, "nodes", "start", "--name", to_start, "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    subprocess.check_call(command)

def stop_node(to_stop):
    """
    Stop the given node
    parameters:
        to_stop(Node): node to stop
    """
    command = [ VEGACAPSULE_BIN, "nodes", "stop", "--name", to_stop, "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    output = subprocess.run(command,
        capture_output=True,
        universal_newlines=True,
        encoding='UTF-8')

    logging.info(output.stdout)
    logging.info(output.stderr)

def start_network():
    """
    Starts a vegacapsule network
    """
    command = [ VEGACAPSULE_BIN, "network", "start", "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    output = subprocess.run(command,
        capture_output=True,
        universal_newlines=True,
        encoding='UTF-8')
    logging.info(output.stdout)
    logging.info(output.stderr)
    conftest.restart_scanners()

def unsafe_reset_all():
    """
    Resets a stopped network, so that it may be started 'clean'.
    """
    command = [ VEGACAPSULE_BIN, "nodes", "unsafe-reset-all", "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    output = subprocess.run(command,
        capture_output=True,
        universal_newlines=True,
        encoding='UTF-8')
    logging.info(output.stdout)
    logging.info(output.stderr)

def stop_network():
    """
    Stops a vegacapsule network.
    """
    command = [ VEGACAPSULE_BIN, "network", "stop", "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    output = subprocess.run(command,
        capture_output=True,
        universal_newlines=True,
        encoding='UTF-8')
    logging.info(output.stdout)
    logging.info(output.stderr)


def stop_nodes():
    """
    Stops all nodes on a vegacapsule network.
    """
    command = [ VEGACAPSULE_BIN, "nodes", "stop", "--home-path", str(NETWORK_HOME_PATH), "--all"]
    logging.info(" ".join(command))
    output = subprocess.run(command,
        capture_output=True,
        universal_newlines=True,
        encoding='UTF-8')
    logging.info(output.stdout)
    logging.info(output.stderr)


def restart_network_from_checkpoint(checkpoint_file=None):
    """
    Restarts the vegacapsule network from checkpoint.
    parameters:
        checkpoint_file(string): Location of the checkpoint file to restart the network from. If None, wait for new
                                 checkpoint and use that.
    """
    if checkpoint_file is None:
        lnlMod.wait_for_new_checkpoint()
        checkpoint_file = lnlMod.get_latest_checkpoint()
        # The restart commands wipe the directory, so have to copy this cp somewhere safe.
        if not CHECKPOINT_SAVE_DIR.exists():
            os.mkdir(CHECKPOINT_SAVE_DIR)
        new_cp_file = f"{CHECKPOINT_SAVE_DIR}/{checkpoint_file.name}"
        shutil.copy(checkpoint_file, new_cp_file)
        checkpoint_file = new_cp_file

    logging.info(f"Ready to restart from checkpoint: {checkpoint_file}")
    # Stop the network, reset all nodes, then instruct to load checkpoint.
    stop_nodes()  # Stop the nodes, but leave ganache running.
    unsafe_reset_all()
    command = [ VEGACAPSULE_BIN, "nodes", "restore-checkpoint", "--checkpoint-file", f"{checkpoint_file}",
                "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    output = subprocess.run(command,
        capture_output=True,
        universal_newlines=True,
        encoding='UTF-8')

    logging.info(output.stdout)
    logging.info(output.stderr)
    # Finally, start the network again.
    start_network()
    conftest.restart_scanners()
    return lnlMod.convert_to_json(checkpoint_file)

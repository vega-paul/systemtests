"""
Utilities for calling into vegacapsule to enquire about, or change the running network
"""
import subprocess
import json
import logging
from settings import *

from .nodes import Node

MODE_VALIDATOR = "validator"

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

    
    # TODO filter ourselves until vegacapsule's output for `ls` and `ls-validators` is of the same format
    # currently the result from `add_validator` is that of `ls` so we use `ls` here so that the payload
    # data is consistent everywhere. Also `ls` returns a dict and `ls-validator` returns a list, it just can't
    # be that inconsistent.
    all_nodes = json.loads(output.stdout)
    nodes = [Node(n) for n in all_nodes.values() if n["Mode"] == MODE_VALIDATOR]
    nodes.sort(key=lambda n:n.get_name())
    return nodes


def add_validator(based_on=None, start_node=True):
    """
    Adds a validator node to the set, if `based_on` is provided the new node will look like that node,
    if not provided it will be based on the first node we find.
    parameters:
        based_on(Node)  :  the node to based the new node from
        start_node(bool):  whether or not the new node will be started. If false the node is just initialised.
    """

    if based_on is None:
        nodes = list_validators()
        assert len(nodes) > 0, "could not find a validator node to base new node from"
        based_on = nodes[0]

    name = based_on.get_name()
    command = [ VEGACAPSULE_BIN, "nodes", "add", "--start="+str(start_node).lower(), "--base-on", name, "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    output = subprocess.run(command,
        capture_output=True,
        universal_newlines=True,
        encoding='UTF-8')

    logging.info(output.stdout)
    logging.info(output.stderr)
    return Node(json.loads(output.stdout))


def remove_validator(to_remove):
    """
    Remove the given validators from the network
    parameters:
        to_remove(Node): to be removed
    """
    command = [ VEGACAPSULE_BIN, "nodes", "remove", "--name", to_remove.get_name(), "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    subprocess.check_call(command)


def start_node(to_start):
    """
    Start the given node
    parameters:
        to_start(Node): node to start
    """
    command = [ VEGACAPSULE_BIN, "nodes", "start", "--name", to_start.get_name(), "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    subprocess.check_call(command)

def stop_node(to_stop):
    """
    Stop the given node
    parameters:
        to_stop(Node): node to stop
    """

    command = [ VEGACAPSULE_BIN, "nodes", "stop", "--name", to_stop.get_name(), "--home-path", str(NETWORK_HOME_PATH) ]
    logging.info(" ".join(command))
    output = subprocess.run(command,
        capture_output=True,
        universal_newlines=True,
        encoding='UTF-8')

    logging.info(output.stdout)
    logging.info(output.stderr)

import logging
import time
import math

import pytest

from settings import VEGATOOLS
from modules.utils import tendermint, utils
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.smartContractsMod import contractMod
from modules.vegacapsule import vega_commands

from modules.vegacapsule.network import Network
from managers.layer import Prep_data
from settings import *

from .validator_utils import all_nodes_undelegate, get_epoch, wait_for_node_removal


@pytest.fixture
def require_five_nodes():

    nodes = apiMod.get_node_details()
    if len(nodes) != 5:
        pytest.skip("test requires 5 validator network")

    # assert all nodes are TM validators (any tests that change this *need* to put them back in that state again)
    for n in nodes:
        assert n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT", "5 node setup expected to have 5 TM validators"
    logging.info("network has required 5 nodes all with status VALIDATOR_NODE_STATUS_TENDERMINT")


    yield

    # now make sure everyone is still on the multisig contract
    node = Network.get_node(nodes[0]['pubKey'])
    submitter = node.get_ethereum_address()

    multisig = contractMod.MultiSigControlContract(node.get_ethereum_private_key(), submitter)

    network_nodes =  Network.list_nodes(mode='validator')
    for n in network_nodes:

        if multisig.is_valid_signer(n.get_ethereum_address()):
            continue

        # the test left an original node off the multisig contract, try to add it back in
        signer_to_add = n.get_ethereum_address()
        signature_bundle = '0x'
        logging.info(f"Building signature bundle from validators")
        nonce = contractMod.make_nonce()
        for nn in network_nodes:
            private_key = nn.get_ethereum_private_key()[2:]  # remove 0x
            signature = vega_commands.vega_bridge_erc20_remove_signer(
              nn.get_vega_home(), signer_to_add, submitter, str(nonce), private_key
        )
        signature_bundle += signature[2:].strip('\n')
        multisig.add_signer(signer_to_add, nonce, signature_bundle)

    # now check we have exactly 5 on the contract (if there are more there is no way to know who get left on!)
    assert multisig.get_valid_signer_count() == 5, f"could not restore signers on the multisig contract!!!!"


# TODO move this to a general validator package conftest
@pytest.fixture
def with_new_node(context, require_five_nodes):
    """
    Add and then remove a new node for the duration of the dependent test
    """

    if not USE_VEGACAPSULE:
        pytest.skip("skipping test, requires vegacapsule")

    new_node = Network.add_node(start_node=True, from_snapshot=True)
    logging.info(f"new node {new_node.get_name()} started from snapshot")

    validator_index = new_node.get_index() - 1 
    ruser, node_wallet_pk = contractMod.wallet_return_token(validator_index)
    context['pubkeys'][ruser] = node_wallet_pk

    yield new_node, node_wallet_pk

    logging.info("removing node")
    Network.remove_node(new_node)



@pytest.fixture
def with_new_node_cleanup(context, with_new_node):
    """
    With a new node, clean-up all traces if it may have been added as a tendermint validator during a test
    """
    

    new_node, node_wallet_pk = with_new_node
    validator_index = new_node.get_index() - 1 
    
    yield new_node, node_wallet_pk

    # stop the node, then clean up all traces
    new_node.stop()
    all_nodes = apiMod.get_node_details()
    node_detail = next((item for item in all_nodes if item["pubKey"] == node_wallet_pk), None)
    if node_detail is None:
        logging.info("node was never added, no further cleanup necessary")
        return


    # undelegate anything delegated
    n_staked_total = int(node_detail["stakedTotal"])
    if n_staked_total > 0:
        logging.info("undelegating before node removal")
        contractMod.self_undelegate(context, validator_index, n_staked_total, format_tokens=False)


    wait_for_node_removal(node_detail["id"])


@pytest.fixture
def with_delegation_restore(context):
    """
    Start a test with all node with 0 delegations, and afterwards restore the delegations to the
    default amount
    """

    if not USE_VEGACAPSULE:
        pytest.skip("skipping test, requires vegacapsule")

    pubkey_to_index = dict()
    for i, node in  enumerate(Network.list_nodes(mode="validator")):
        pubkey_to_index[node.get_vega_pub_key()] = i

    all_nodes_undelegate(context, pubkey_to_index)
    yield pubkey_to_index
    all_nodes_undelegate(context, pubkey_to_index)
    contractMod.all_nodes_self_delegate(context)
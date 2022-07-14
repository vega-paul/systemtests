import pathlib
import logging
import time

import pytest
from requests import get

from managers import layer
from modules.acctsMod import accountsMod
from modules.apiMod import apiMod
from modules.assetsMod import astsMod
from modules.bankingMod import bankingMod
from modules.genMod import genesis
from modules.govMod import governMod
from modules.lnlMod import lnlMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.smartContractsMod import contractMod
from modules.utils import utils
from modules.vegacapsule import network
from settings import *

from google.protobuf.json_format import MessageToJson
import grpc
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd, trading_data_grpc
from vegaapiclient.generated.data_node.api.v2 import trading_data as trd_v2, trading_data_grpc as trading_data_grpc_v2 
from vegaapiclient.generated.vega.api.v1 import core as trd_svc, core_grpc as trading_grpc, corestate_grpc as crs_grpc
from google.protobuf.empty_pb2 import Empty

prep_data = layer.Prep_data()
np = genesis.Genesis()
# Mark all tests in this module as being network tests.
pytestmark = pytest.mark.network_infra


@pytest.fixture
def recover_network(require_five_nodes):
    # make sure we have the asset we need to propose param changes otherwise when we restore, we'll have a mismatched context.
    prep_data.create_asset(prep_data.context)
    checkpoint_file = lnlMod.wait_for_new_checkpoint()
    checkpoint_file = lnlMod.store_checkpoint(checkpoint_file)
    yield
    network.Network.restart_network_from_checkpoint(immediate=True, checkpoint_file=checkpoint_file)
    utils.pause_until_new_epoch()


def test_restart_from_checkpoint_equal_power(context, recover_network):
    """
    0069-VCBS-047: with equal voting network does not produce blocks if only 3 validators started
    """
    set_delegation(context, apiMod.get_node_details(), 1)
    utils.reset_epoch(context, epoch_len="1m")
    utils.pause_until_new_epoch()

    # stop the network and get a checkpoint
    logging.info("0069-VCBS-047 check network does not restart when not enough voting power")
    checkpoint_file = network.Network.stop_network_ready_for_checkpoint_restore()
    checkpoint_json = lnlMod.convert_to_json(checkpoint_file)


    node_powers = []
    for node in checkpoint_json['validators']['validatorState']:
        node_id = node['validatorUpdate']['nodeId']
        pub_key = node['validatorUpdate']['vegaPubKey']
        voting_power = node['rankingScore']['votingPower']
        logging.info(f"voting power from checkpoint for node_id {node_id}: {voting_power}")
        node_powers.append((pub_key, voting_power))

    # get the three with the least voting power
    node_powers.sort(key=lambda x : x[1])
    the_chosen_nodes = node_powers[:3]

    # the nodes *should* all have equal power so it shouldn't really matter which we choose, but they
    # can fluctuate a bit and all we really need is that the total power of the chosen nodes < 70% of
    # total
    chosen = sum(n[1] for n in the_chosen_nodes)
    total = sum(n[1] for n in node_powers)
    assert chosen/total < 0.7, f"test setup requires nodes with < 70% of total power, got {chosen}/{total} = {chosen/total}" 

    network_nodes = [network.Network.get_node(x[0]) for x in the_chosen_nodes]

    # start the network and check that it never comes back up
    network.Network.start_network_from_checkpoint(checkpoint_file, check_ready=False, network_nodes=network_nodes)
    now = time.time()
    while time.time() <= now + 30:
        if any([network.Network.node_up(node) for node in network_nodes]):
            assert False, f"expected network to stay dead but it was producing blocks"
        time.sleep(1)
    logging.info("network is dead - as expected - success!")



def test_restart_from_checkpoint_unequal_power(context, recover_network):
    """
    0069-VCBS-046: voting power persists after checkpoint restore
    0069-VCBS-048: when three nodes have the biggest chunk of voting power the network can continue
    """

    # pick three nodes to be the good ones
    nodes = apiMod.get_node_details()
    the_chosen_nodes = nodes[:3]
    the_other_nodes = nodes[3:]

    # delegate 70% the total to the powerful nodes
    set_delegation(context, the_chosen_nodes, 10)
    set_delegation(context, the_other_nodes, 1)

    # need a bigger epoch so scores are more representative
    utils.reset_epoch(context, epoch_len="1m")
    utils.pause_until_new_epoch()


    # now restart with the powerful nodes
    logging.info("0069-VCBS-048 start the network with the nodes with sufficient voting power")
    checkpoint_file = network.Network.stop_network_ready_for_checkpoint_restore(False)
    network_nodes = [network.Network.get_node(x["pubKey"]) for x in the_chosen_nodes] + network.Network.list_nodes("full")

    network.Network.start_network_from_checkpoint(checkpoint_file, timeout=120, check_ready=True, network_nodes=network_nodes)
    utils.pause_until_new_epoch()

    logging.info("0069-VCBS-046  voting power persists after checkpoint restore")
    assert_voting_power_persists(lnlMod.convert_to_json(checkpoint_file))


def set_delegation(context, node_details, target):
     
    # scale it
    target = target * 1000000000000000000

    logging.info(f"aiming for {target}")
    for node_detail in node_details:
        to_stake = target - int(node_detail["stakedTotal"])
        logging.info(f"aiming for {target} {node_detail['id']} has {node_detail['stakedTotal']}")
        if to_stake == 0:
            continue

        if to_stake > 0:
            node_idx = contractMod.get_node_idx_for_node(node_detail['pubKey'])
            contractMod.self_delegate(context, node_idx, to_stake, already_scaled=True)
            continue

        if to_stake < 0:
            node_idx = contractMod.get_node_idx_for_node(node_detail['pubKey'])
            contractMod.self_undelegate(context, node_idx, abs(to_stake), already_scaled=True)
            continue


def assert_voting_power_persists(checkpoint_json):
    """
    Assert that the voting powers of each validator in the checkpoint file are restored and can be
    seen through the data-node API
    """
    logging.info("checking voting power is preserved after checkpoint restore")
   
    # read voting powers from the checkpoint file json
    node_id_to_power = dict()
    logging.info(f"{checkpoint_json}")
    for node in checkpoint_json['validators']['validatorState']:
        node_id = node['validatorUpdate']['nodeId']
        voting_power = node['rankingScore']['votingPower']
        node_id_to_power[node_id] = voting_power
        logging.info(f"voting power from checkpoint for node_id {node_id}: {voting_power}")

    epoch_data = apiMod.get_api_epoch_data(int(checkpoint_json['epoch']['seq']))
    node_details = epoch_data['validators']
    for node in node_details:
        node_id = node['id']
        voting_power = node['rankingScore']['votingPower']
        logging.info(f"voting power from data-node for {node_id}: {voting_power}")
        expected_power = node_id_to_power[node['id']]
        assert expected_power == node['rankingScore']['votingPower'], f"voting power not restored for {node_id}, want {expected_power} got{voting_power}"

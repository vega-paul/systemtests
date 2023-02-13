import time
import pytest
from google.protobuf.empty_pb2 import Empty
from modules.networkMod import networkMod
from modules.govMod import governMod
from modules.utils import utils
from modules.vegacapsule import network
from settings import *
from modules.apiMod.apiMod import get_api

api = get_api()


@pytest.mark.testdelegationsmemory
def test_delegation_memory_limit(context):
    # setup stakeholder matrix
    token = network.Token()
    staked_tokens = token.erc20_token_formatter(fixed=10)
    stake_holders = []
    stake_holderskeys = {}

    start = time.time()
    logging.info("Setup stakeholder - start %s " % time.time())
    stake_holder, test_eth_account1, no_tokens, tx_hash = networkMod.set_stake_holder(
        context, staked_tokens, already_scaled=True
    )
    pk = context["pubkeys"][stake_holder]
    logging.info(f"Setup stakeholder {pk} - {(time.time() - start)} %s secs")
    stake_holderskeys[stake_holder] = pk
    stake_holders.append(stake_holder)

    # adjust epoch len to reduce test time
    epoch_len = "1s"
    logging.info(f"Setting validators.epoch.length to {epoch_len}")
    params = networkMod.GetNetworkParams()
    nps = params["networkParameters"]
    validators_epoch_length = [x["value"] for x in nps if x["key"] == "validators.epoch.length"][0]
    if validators_epoch_length != epoch_len:
        governMod.param_change(
            context,
            proposer=context["valid_proposer"][0],
            voter=context["valid_proposer"][1],
            keyChange="validators.epoch.length",
            valChange=epoch_len,
        )
        governMod.check_network_param("validators.epoch.length", epoch_len)

    utils.pause_until_new_epoch()  # enact epoch len

    no_of_delegations = 5
    no_of_epochs = 30
    logging.info(f"Submitting {no_of_delegations} delegations for each {no_of_epochs} epochs")
    node_details = networkMod.get_node_details()[0]
    node_id = node_details["id"]
    trader = stake_holders[0]

    start_epoch = api.grpc_stub_trd_data_v2.GetEpoch(Empty()).epoch.seq
    end_epoch = start_epoch + no_of_epochs
    for submit in range(no_of_epochs):
        logging.info("Epoch %s" % api.grpc_stub_trd_data_v2.GetEpoch(Empty()).epoch.seq)
        for d in range(no_of_delegations):
            resp, del_epoch = networkMod.submit_delegation_trx(
                context, node_id, trader, str(staked_tokens).encode("utf-8")
            )
            if "txHash" not in resp:
                logging.info("submit_delegation_trx returned an error %s" % resp)
                return False
        utils.pause_until_new_epoch()  # roll epoch

    for epoch in range(start_epoch, end_epoch):
        response = networkMod.get_api_delegations(epoch_seq=epoch)
        logging.info(f"Epoch {epoch} delegations->{response}")
        assert response is not [], f"Missing delegation for {epoch}"

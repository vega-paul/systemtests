import time
import pytest
from google.protobuf.empty_pb2 import Empty
from CoreTesting.modules.smartContractsMod import stakingMod
from CoreTesting.modules.apiMod import apiMod
from CoreTesting.modules.govMod import governMod
from CoreTesting.modules.utils import utils
from CoreTesting.modules import grpc_stub_trd_data
from settings import *


@pytest.mark.testdelegationsmemory
def test_delegation_memory_limit(context):
    web3_instances = {
        'token': stakingMod.web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': stakingMod.web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    context['web3_instances'] = web3_instances

    # setup stakeholder matrix

    staked_tokens = stakingMod.random_token_amount(web3_instances["token"][0], fixed=10)
    stake_holders = []
    stake_holderskeys = {}

    start = time.time()
    logging.info("Setup stakeholder - start %s " % time.time())
    stake_holder, test_eth_account1, no_tokens, tx_hash = stakingMod.set_stake_holder(context, staked_tokens)
    pk = context["walletsPubKeys"][stake_holder]
    logging.info(f"Setup stakeholder {pk} - {(time.time() - start)} %s secs")
    stake_holderskeys[stake_holder] = pk
    stake_holders.append(stake_holder)

    # adjust epoch len to reduce test time
    epoch_len = '1s'
    logging.info(f"Setting validators.epoch.length to {epoch_len}")
    params = apiMod.GetNetworkParams()
    nps = params["networkParameters"]
    validators_epoch_length = \
        [x["value"] for x in nps if
         x["key"] == "validators.epoch.length"][0]
    if validators_epoch_length != epoch_len:
        governMod.UpdateNetworkParam(
            context,
            proposer=context["stake_holders"][0],
            voter=context["stake_holders"][1],
            keyChange="validators.epoch.length",
            valChange=epoch_len,
        )
        governMod.CheckNetworkParam('validators.epoch.length', epoch_len)

    utils.pause_until_new_epoch()  # enact epoch len

    no_of_delegations = 5
    no_of_epochs = 30
    logging.info(f"Submitting {no_of_delegations} delegations for each {no_of_epochs} epochs")
    node_details = apiMod.get_node_details()[0]
    node_id = node_details['id']
    trader = stake_holders[0]

    start_epoch = grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq
    end_epoch = start_epoch + no_of_epochs
    for submit in range(no_of_epochs):
        logging.info("Epoch %s" % grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq)
        for d in range(no_of_delegations):
            resp = stakingMod.Delegate_Submission(context, node_id, trader, str(staked_tokens).encode('utf-8'))
            if "txHash" not in resp:
                logging.info("Delegate_Submission returned an error %s" % resp)
                return False
        utils.pause_until_new_epoch()  # roll epoch

    for epoch in range(start_epoch, end_epoch):
        response = apiMod.get_api_delegations(epoch_seq=epoch)
        logging.info(f"Epoch {epoch} delegations->{response}")
        assert response is not [], f"Missing delegation for {epoch}"


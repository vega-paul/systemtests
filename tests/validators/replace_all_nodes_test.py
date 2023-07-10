"""
Test set for announcing nodes
"""
import logging

import pytest

from modules.networkMod import networkMod
from modules.lnlMod import lnlMod
from modules.rewardMod import rewardMod

from modules.vegacapsule.network import Network, Token, ERC20Bridge, MultiSigControlContract
from modules.utils import utils
from .validator_utils import get_set_change_epoch
import settings
from modules.apiMod.apiMod import get_api

from contextlib import contextmanager

api = get_api()


def all_connections_to_datanode():
    """
    Make all connections to the datanode.

    Given the tests will be removing node0 from the node set we need to point our global channels
    and the wallet service to the datanode as that is the only node that stays consistent throughout
    the changes.
    """

    cfg = Network.list_nodes(mode="full")[0].read_vega_config()
    base_urls = settings.get_base_url()
    network_addr = ":".join([base_urls["network_addr"], str(cfg["API"]["Port"])])
    base_urls["core_grpc_node"] = network_addr

    # get the wallet service and update its network cfg to send tx to the datanode
    service = Network.get_wallet_service()

    cfg = service.read_network_config()
    cfg["API"]["GRPC"]["Hosts"] = [network_addr]
    logging.info(f"new cfg: {cfg}")
    service.write_network_config(cfg)

    service.restart()

    # refresh the channels
    api.refresh_channels()


@pytest.fixture(autouse=True, scope="function")
def setup_full_network_change(context):
    # make some stakeholders we can use to request signatures
    min_tokens = int(networkMod.return_network_param("spam.protection.minMultisigUpdates"))
    networkMod.stakeholders(context, ("signature_issuers", 2, min_tokens), force_new=False)

    # point all persistent connections away from node0 and to the datanode
    all_connections_to_datanode()


@pytest.mark.network_infra
@pytest.mark.validators
def test_withdrawal_after_node_swap(context, new_node_generator, reset_network):
    """
    0069-VCBS-069
    Demote one of the original validators and replace with a new validator. Update the multisig to include the new validator.
    Ensure multisig threshold is set to '999' (require all signatures). Attempt a withdrawal.

    0069-VCBS-071
    Replace a validator with a new node via promotion/demotion. Ensure that rewards are paid out at the end of the epoch
    if the multisig is updated to match the new validator.
    """

    rewardMod.setup_rewards_trader()

    # make a new node to replace it
    original_node = Network.list_nodes(mode="validator")[-1]
    new_node = new_node_generator()["network_node"]
    swap_nodes(original_node, new_node)

    # check we can make a withdrawal
    with multisig_threshold(999):
        perform_deposit_and_withdrawal()

    # check the new node gets rewards given their multisig has been updated
    utils.pause_until_new_epoch()
    start_epoch = networkMod.getEpochData().epoch.seq
    rewardMod.fund_global_reward_account(context=context, token_amount=100)
    utils.pause_until_new_epoch()
    assert rewardMod.assert_reward_received(party_id=new_node.get_vega_pub_key(), epoch_seq=start_epoch) > 0


@pytest.mark.network_infra
@pytest.mark.validators
def test_full_network_swap(context, new_node_generator, reset_network):
    """
    0069-VCBS-070
    On a network with n original validators, gradually replace (via demotion of existing node and promotion of a new node)
    and stop all of the original validators. (Original nodes not even participating as ersatz or pending).
    Ensure that consensus continues, and that asset withdrawals are possible.

    0069-VCBS-080
    Restart from checkpoint all validator nodes are still correct.
    """

    all_connections_to_datanode()

    nodes = Network.list_nodes(mode="validator")
    original_node_ids = [n.get_node_id() for n in nodes]
    new_node_ids = []

    for n in nodes:
        # make a new node to replace it
        new_node = new_node_generator()["network_node"]
        new_node_ids.append(new_node.get_node_id())
        swap_nodes(n, new_node)

    logging.info("checking that all original validators are gone, and new ones are in")
    for node_id in new_node_ids:
        assert networkMod.get_node_details(node=node_id) is not None
    for node_id in original_node_ids:
        utils.wait_for_node_removal(node_id)

    # remove all the nodes from vegacapsule, I want to be sure that the old nodes are having no
    # affect at all. Unfortunately this vegacapsule bug:
    # https://github.com/vegaprotocol/vegacapsule/issues/382
    # means we cannot add new nodes in after we've removed, so we will have to full network reset
    for node in nodes:
        Network.remove_node(node)

    with multisig_threshold(999):
        perform_deposit_and_withdrawal()

    # update genesis file
    lnlMod.sync_genesis_with_network()

    # network restart
    Network.restart_network_from_checkpoint()

    # check all the new nodes and only the new nodes are in the node
    node_details = networkMod.get_node_details()
    assert len(node_details) == len(new_node_ids)
    for detail in node_details:
        assert (
            detail["id"] in new_node_ids
        ), f"expected {detail['id']} to be in node details after checkpoint restore, it was not"
        assert (
            detail["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT"
        ), f"expected {detail['id']} to be in a tendermint node, it was not"


def perform_deposit_and_withdrawal():
    """
    Perform a deposit and then a withdrawal
    """

    context = settings.get_context()
    bridge = ERC20Bridge()
    token = Token("VEGA")

    trader, _ = utils.setup_quick_user(context)
    trader_eth = networkMod.get_eth_accounts()[8]
    amount_to_mint = 100
    deposit_logs, _ = bridge.erc20_deposits(context, token, trader, trader_eth, amount_to_mint, True, True)
    assert isinstance(deposit_logs["txn_hash"], str), f"ERC20 Deposit to Vega failed - no hash {deposit_logs=}"

    trader_eth = networkMod.get_eth_accounts()[9]
    withdrawal_logs = bridge.erc20_withdrawals(context, token, trader, trader_eth, amount_to_mint)
    assert isinstance(withdrawal_logs["txn_hash"], str)
    assert withdrawal_logs["amount"] == token.erc20_token_formatter(amount_to_mint)
    logging.info("ERC20 Deposit and Withdrawal via ERC20 bridge successful")


def swap_nodes(original_node, new_node):
    """
    Takes an existing node and a new;y added node, and jumps through all the hoops
    to get existing_node demoted from the tendermint set and replaced by new_node

    This included updating the multisig control contract.
    """
    logging.info(f"node {original_node.get_name()} is being replaced by {new_node.get_name()}")
    context = settings.get_context()
    details = networkMod.get_node_details(node=original_node.get_node_id())
    networkMod.self_undelegate(
        context, original_node.get_node_id(), tokens=details["stakedByOperator"], already_scaled=True
    )

    utils.announce_node_to_pending(new_node, new_node.get_vega_pub_key(), new_node.get_index())
    networkMod.self_delegate(context, new_node.get_node_id(), 10)

    utils.pause_until_new_epoch()

    details = networkMod.get_node_details(node=new_node.get_node_id())
    networkMod.wait_for_node_status(new_node.get_node_id(), "VALIDATOR_NODE_STATUS_TENDERMINT")

    swap_epoch = get_set_change_epoch(new_node.get_node_id())

    eth_private_key, eth_address = networkMod.eth_generate_keypair()
    contract = MultiSigControlContract(eth_private_key, eth_address)

    proposers = [s[1] for s in context["signature_issuers"]]
    networkMod.issues_signatures_submission(
        context,
        original_node.get_node_id(),
        "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_REMOVED",
        eth_address,
        proposers[0],
    )
    networkMod.issues_signatures_submission(
        context,
        new_node.get_node_id(),
        "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_ADDED",
        eth_address,
        proposers[1],
    )
    resp = networkMod.get_erc20_multisig_signer_removed_bundles(
        original_node.get_node_id(), eth_address, swap_epoch, confirm_sig_length=True
    )
    logging.info(f"Returned removed bundles is = {resp}")
    bundle = resp["bundles"]["edges"][0]["node"]

    signer_to_remove = original_node.get_ethereum_address()
    contract.remove_signer(signer_to_remove, bundle["nonce"], bundle["signatures"])
    assert not contract.is_valid_signer(signer_to_remove)

    resp = networkMod.get_erc20_multisig_signer_added_bundles(
        new_node.get_node_id(), eth_address, swap_epoch, confirm_sig_length=True
    )
    logging.info(f"Returned added bundles is = {resp}")
    bundle = resp["bundles"]["edges"][0]["node"]

    signer_to_add = new_node.get_ethereum_address()
    contract.add_signer(signer_to_add, bundle["nonce"], bundle["signatures"])
    assert contract.is_valid_signer(signer_to_add)


@contextmanager
def multisig_threshold(value):
    """
    Allow wrapping code within the context of a change threshold value on the multisig
    contract
    """
    try:
        old_value = MultiSigControlContract.get_current_threshold()
        networkMod.set_multisig_threshold(value)
        yield
    finally:
        networkMod.set_multisig_threshold(old_value)

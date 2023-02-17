import pytest

from modules.networkMod import networkMod
from modules.utils import utils
from modules.govMod import governMod
from modules.vegacapsule import network
from modules.vegacapsule.network import Network
from settings import *
from .validator_utils import get_previous_epoch, get_epoch


@pytest.mark.validators
@pytest.mark.network_infra
def test_multisig_scores(context, with_dropped_node):
    """
    0069-VCBS-012 Tendermint validators missing signature test 1

    0069-VCBS-013 not on contract and is a top signer score of 0

    0069-VCBS-050 not on contract not a top signer score of 1
    """
    # the dropped node will be reannounce and then known as the new node
    new_node, node_wallet_pk = with_dropped_node

    validator_index = new_node.get_index()
    new_node_id = utils.announce_node_to_pending(new_node, node_wallet_pk, validator_index)

    networkMod.self_delegate(context, new_node_id, 100000)

    utils.wait_for_node_types(5, 0, 0)
    utils.pause_until_new_epoch()  # we need to pause for another epoch because we look at the previous and the promoted node may still be pending in that epoch

    # check multisig score is 0 because its not on the contract but everyone elses is 1 because they are
    logging.info("0069-VCBS-012 Tendermint validators missing signature test 1")
    epoch_data = get_previous_epoch()
    for validator in epoch_data["validators"]:
        expected_score = "1"
        if validator["pubKey"] == node_wallet_pk:
            expected_score = "0"
        logging.info(validator)
        assert (
            validator["rewardScore"]["multisigScore"] == expected_score
        ), f"multisig score for {validator['id']} {validator['rewardScore']['multisigScore']}, expected {expected_score}"

    logging.info("0069-VCBS-013 not on contract and is a top signer score of 0")
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="4")
    utils.pause_until_new_epoch()
    epoch_data = get_previous_epoch()
    sorted_by_scores = [v for v in epoch_data["validators"]]
    sorted_by_scores.sort(key=lambda v: float(v["rewardScore"]["validatorScore"]))
    for i in range(1, 5):
        validator = sorted_by_scores[i]
        expected_score = "1"
        if validator["pubKey"] == node_wallet_pk:
            expected_score = "0"
        assert (
            validator["rewardScore"]["multisigScore"] == expected_score
        ), f"multisig score for {validator['id']} {validator['rewardScore']['multisigScore']}, expected {expected_score}"

    # undelegate all so that it'll be the worst performer
    logging.info("0069-VCBS-050 not on contract not a top signer score of 1")
    node_detail = networkMod.get_node_details(node=new_node_id)
    n_staked_total = int(node_detail["stakedTotal"])
    if n_staked_total > 0:
        networkMod.self_undelegate(context, node_detail["id"], n_staked_total, already_scaled=True)

    utils.pause_until_new_epoch()
    epoch_data = get_previous_epoch()
    sorted_by_scores = [v for v in epoch_data["validators"]]
    sorted_by_scores.sort(key=lambda v: float(v["rewardScore"]["validatorScore"]))

    for n in sorted_by_scores:
        logging.info(f"node id {n['id']} score {n['rewardScore']}")
    lowest_score = sorted_by_scores[0]
    assert (
        lowest_score["id"] == new_node_id
    ), f"expected node {new_node_id} to have the lowest reward score but it did not"
    assert lowest_score["rewardScore"]["multisigScore"] == "1"


@pytest.mark.validators
@pytest.mark.big_network
@pytest.mark.network_infra
def test_multisig_forced_remove(context, require_five_nodes):
    """
    0069-VCBS-051 Test that if we remove a node's eth key from the multisig contract that it'll get a score of zero
    """
    # pick any node it doesn't matter
    node_detail = networkMod.get_node_details()[-1]
    node = Network.get_node(node_detail["id"])
    try:
        logging.info(f"removing nodeID {node_detail['id']} from smart contract")
        nonce = networkMod.remove_node_from_multisig_contract(node)

        # wait for event from core
        utils.wait_for_signer_event(node.get_ethereum_address(), "TYPE_REMOVED", nonce)

        # wait for it to be process and appear in the previous epoch
        utils.pause_until_new_epoch()
        epoch_data = get_previous_epoch()

        for v in epoch_data["validators"]:
            logging.info(f"{v['id']} has scores {v['rewardScore']}")
        for v in epoch_data["validators"]:
            logging.info("")
            if v["pubKey"] == node_detail["pubKey"]:
                assert v["rewardScore"]["multisigScore"] == "0"
    finally:
        networkMod.add_node_to_multisig_contract(node)


@pytest.mark.validators
@pytest.mark.network_infra
def test_multisig_scores_swap_with_sigs(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-011
    Tendermint validators excess signature
    """

    node_generator = new_node_generator

    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, initial_only=False, tokens=10, already_scaled=False)

    node_to_demote = networkMod.get_node_details()[-1]
    logging.info(f"node_id {node_to_demote['id']} chosen for demotion")

    # change network parameters and delegations such that out node to demote is under the necessary threshold
    networkMod.self_undelegate(context, node_to_demote["id"], 5, already_scaled=False)
    governMod.param_change(context, "reward.staking.delegation.minimumValidatorStake", "7000000000000000000")
    utils.pause_until_new_epoch()

    # check ranking score of node to demote is zero
    node_to_demote = networkMod.get_node_details(node_to_demote["id"])
    ranking_score = node_to_demote["rankingScore"]
    logging.info(f"ranking score of node to demote {ranking_score}")
    assert (
        ranking_score["rankingScore"] == "0"
    ), f"expected ranking score of node to be 0 due to insufficient stake, got {ranking_score}"

    # now announce a new nodes that can replace our node_to_demote
    new_node = node_generator()
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    ruser = utils.inverse_trader_lookup(context, pubkey=new_node["pubKey"])
    networkMod.submit_delegation_trx(context, new_node["id"], ruser, "7000000000000000000")
    utils.pause_until_new_epoch()

    logging.info(f"checking that {node_to_demote['id']} was demoted and {new_node['id']} was promoted")
    tm_nodes, ez_nodes, _ = utils.wait_for_node_types(5, 1, 0)
    assert (
        ez_nodes[0]["id"] == node_to_demote["id"]
    ), f"expected {node_to_demote['id']} to be demoted but instead {ez_nodes[0]['id']} did"

    demoted_epoch_seq = get_demotion_epoch(node_to_demote["id"])
    assert demoted_epoch_seq is not None, f"could not find epoch where {node_to_demote['id']} was demoted"
    utils.pause_until_new_epoch()

    # now check that all tenderming validators have a multisig score of 0
    epoch_data = get_previous_epoch()
    for validator in epoch_data["validators"]:
        if validator["id"] == node_to_demote["id"]:
            continue

        logging.info(f"checking {validator['id']}for zero multisig score {validator['rewardScore']}")
        assert (
            validator["rewardScore"]["multisigScore"] == "0"
        ), f"multisig score for {validator['id']} {validator['rewardScore']['multisigScore']}, expected 0"

    # all existing tendermint validators should be able to remove the demoted node so check that they can request signatures
    to_remove = Network.get_node(node_to_demote["id"])
    for node_details in tm_nodes:
        submitter = Network.get_node(node_details["id"])
        if submitter.get_ethereum_clef_address() != "":
            # generate a key pair for the clef node to use
            eth_priv_key, eth_address = networkMod.eth_generate_keypair()
        else:
            eth_address = submitter.get_ethereum_address()
            eth_priv_key = submitter.get_ethereum_private_key()

        r = networkMod.issues_signatures_submission(
            context,
            node_to_demote["id"],
            "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_REMOVED",
            eth_address,
            node_details["pubKey"],
        )
        assert "txHash" in r, f"issue signatures tx rejected by network: {r}"

        # ask the data-node for the sig bundle
        resp = networkMod.get_erc20_multisig_signer_removed_bundles(
            node_to_demote["id"], eth_address, demoted_epoch_seq
        )
        assert resp is not None
        logging.info(f"resp: {resp}")
        edges = resp["bundles"]["edges"]
        assert len(edges) == 1
        logging.info(f"edges {edges}")

        # use the signatures to remove from the bundle
        bundle = edges[0]["node"]
        signatures = bundle["signatures"]
        nonce = bundle["nonce"]

    # all the signature bundles have the same nonce so once one has removed it we cannot test the others work
    remove_with_datanode_bundle(to_remove, eth_address, eth_priv_key, signatures, nonce)

    # the promoted node will be able to add themselves onto the contract so we check can get that bundle from the data-node
    # issue command to get signatures
    submitter = new_node["network_node"]
    eth_address = submitter.get_ethereum_address()
    eth_priv_key = submitter.get_ethereum_private_key()

    networkMod.issues_signatures_submission(
        context, new_node["id"], "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_ADDED", eth_address, new_node["pubKey"]
    )

    resp = networkMod.get_erc20_multisig_signer_added_bundles(new_node["id"], eth_address, demoted_epoch_seq)
    assert resp is not None
    edges = resp["bundles"]["edges"]
    assert len(edges) == 1
    logging.info(f"edged {edges}")

    # submit the bundle to the contract
    bundle = edges[0]["node"]
    add_with_datanode_bundle(new_node["network_node"], eth_address, eth_priv_key, bundle["signatures"], bundle["nonce"])


def get_demotion_epoch(node_id):
    """
    Find the epoch in which `node_id` was demoted to an ERSATZ validator, if it can not be found None is returned.
    """
    current_seq = int(get_epoch()["seq"])

    # we look in the past 10 epochs
    for i in range(0, 10):
        epoch_data = get_epoch(current_seq - i)

        demoted = [v for v in epoch_data["validators"] if v["id"] == node_id]

        ranking_score = demoted[0]["rankingScore"]
        logging.info(f"epoch {epoch_data['seq']}: found {ranking_score}")
        if (
            ranking_score["previousStatus"] == "VALIDATOR_NODE_STATUS_TENDERMINT"
            and ranking_score["status"] == "VALIDATOR_NODE_STATUS_ERSATZ"
        ):
            demoted_on = str(int(epoch_data["seq"]) - 1)
            logging.info(f"node demoted at the end of epoch {demoted_on}")
            return demoted_on

    return None


def remove_with_datanode_bundle(to_remove, submitter_address, submitter_key, signatures, nonce):
    """
    Talks to the multisig control contract to remove `to_remove` using the signatures and nonce provided
    automatically from the data-node
    """
    logging.info(f"removing node {to_remove.get_name()} from the multisig contract with {submitter_address}")
    signer_to_remove = to_remove.get_ethereum_address()

    logging.info(f"nonce {nonce} signatures {signatures}")
    contract = network.MultiSigControlContract(submitter_key, submitter_address)
    contract.remove_signer(signer_to_remove, nonce, signatures)
    assert not contract.is_valid_signer(signer_to_remove)
    logging.info(
        f"eth-address {signer_to_remove} successfully removed from the multisig control contract, nonce: {nonce}"
    )


def add_with_datanode_bundle(to_add, submitter_address, submitter_key, signatures, nonce):
    """
    Talks to the multisig control contract to add `to_add` using the signatures and nonce provided
    automatically from the data-node
    """

    logging.info(f"adding node {to_add.get_name()} to the multisig contract with {submitter_address}")
    signer_to_add = to_add.get_ethereum_address()
    logging.info(f"submitter {submitter_address} signer_to_add {signer_to_add}")
    logging.info(f"nonce {nonce} signatures {signatures}")

    contract = network.MultiSigControlContract(submitter_key, submitter_address)
    contract.add_signer(signer_to_add, nonce, signatures)
    assert contract.is_valid_signer(signer_to_add)
    logging.info(f"eth-address {signer_to_add} successfully added to the multisig control contract, nonce: {nonce}")

import time

import pytest
import secrets

from modules.networkMod import networkMod
from modules.utils import utils
from modules.govMod import governMod
from modules.vegacapsule import network
from modules.vegacapsule.network import Network
from settings import *
from .validator_utils import get_previous_epoch, get_epoch, get_set_change_epoch


@pytest.fixture(autouse=True, scope="module")
def setup_signature_issuers(context):
    min_tokens = int(networkMod.return_network_param("spam.protection.minMultisigUpdates"))

    # 7 stakeholders one for each original node + 1 for a pretend node + 1 for a announced node
    networkMod.stakeholders(context, ("signature_issuers", 7, min_tokens), force_new=False)


@pytest.mark.validators
@pytest.mark.network_infra
def test_issue_signatures_no_topology_change(context, require_five_nodes):
    """
    0069-VCBS-068
    Part1
    Test that with no changes to the network topology, no one can request any add/remove signatures
    for any node id, including a fake node-id for a node that doesn't exist
    """
    proposers = [s[1] for s in context["signature_issuers"]]

    # generate a fake node ID and add that to the list to check we can't ask for a signature
    # for a node that doesn't at all exist
    nodeids = [n["id"] for n in networkMod.get_node_details()] + [secrets.token_hex(32)]

    # nothing has changed on the network, everyone is on the contract, we should not be able to issue signatures
    # note we pause for an epoch because of spam protection stopping us from asking too many times
    assert_no_signatures_available(context, nodeids, "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_ADDED", proposers)
    utils.pause_until_new_epoch()
    assert_no_signatures_available(context, nodeids, "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_REMOVED", proposers)


@pytest.mark.validators
@pytest.mark.network_infra
def test_issue_signatures(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-068
    Part 2
    Test that when a node is promoted and another is demoted, that signatures can be issues to update the
    contract *only* for those nodes who swapped. Once the contract has been resolved also check that new signatures
    cannot be issued.
    """
    node_generator = new_node_generator
    proposers = [s[1] for s in context["signature_issuers"]]

    # now announce a new node an make a promotion/demotion happen
    new_node = node_generator()
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    networkMod.self_delegate(context, new_node["id"], 10000, already_scaled=False)
    utils.pause_until_new_epoch()

    tm, ez, _ = utils.wait_for_node_types(5, 1, 0)
    assert new_node["id"] in [n["id"] for n in tm], f"expected {new_node['id']} to be promoted, it was not"
    demoted_node = ez[0]
    demoted_epoch = get_set_change_epoch(demoted_node["id"])

    # all nodes plus a fake nodeid
    node_ids = [n["id"] for n in networkMod.get_node_details()] + [secrets.token_hex(32)]

    logging.info(f"checking that no remove signatures can be issued for any other node other than {demoted_node['id']}")
    to_check = node_ids.copy()
    to_check.remove(demoted_node["id"])
    assert_no_signatures_available(context, to_check, "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_REMOVED", proposers)
    utils.pause_until_new_epoch()

    # check that we cannot get signatures for nodes that haven't been added
    logging.info(f"checking that no add signatures can be issued for any other node other than {new_node['id']}")
    to_check = node_ids.copy()
    to_check.remove(new_node["id"])
    assert_no_signatures_available(context, to_check, "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_ADDED", proposers)
    utils.pause_until_new_epoch()

    logging.info("asking for add and remove signatures for the correct node ids...")
    nonces = set()
    for p in proposers:
        eth_private_key, eth_address = networkMod.eth_generate_keypair()
        networkMod.issues_signatures_submission(
            context, demoted_node["id"], "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_REMOVED", eth_address, p
        )
        resp = networkMod.get_erc20_multisig_signer_removed_bundles(
            ez[0]["id"], eth_address, demoted_epoch, confirm_sig_length=True
        )
        bundle = resp["bundles"]["edges"][0]["node"]
        remove_nonce = bundle["nonce"]
        nonces.add(remove_nonce)
        to_remove = Network.get_node(ez[0]["id"])
    assert len(nonces) == 1, f"all remove-signer bundles should have the same nonce, got {nonces}"
    remove_with_datanode_bundle(to_remove, eth_address, eth_private_key, bundle["signatures"], bundle["nonce"])

    utils.pause_until_new_epoch()

    nonces = set()
    for p in proposers:
        eth_private_key, eth_address = networkMod.eth_generate_keypair()
        networkMod.issues_signatures_submission(
            context, new_node["id"], "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_ADDED", eth_address, p
        )
        resp = networkMod.get_erc20_multisig_signer_added_bundles(
            new_node["id"], eth_address, demoted_epoch, confirm_sig_length=True
        )
        bundle = resp["bundles"]["edges"][0]["node"]
        add_nonce = bundle["nonce"]
        nonces.add(add_nonce)
    assert len(nonces) == 1, f"all add-signer bundles should have the same nonce, got {nonces}"
    add_with_datanode_bundle(
        new_node["network_node"], eth_address, eth_private_key, bundle["signatures"], bundle["nonce"]
    )

    logging.info("waiting for the network to see the changes to the signers on the contact...")
    utils.wait_for_signer_event(to_remove.get_ethereum_address(), "TYPE_REMOVED", remove_nonce)
    utils.wait_for_signer_event(new_node["network_node"].get_ethereum_address(), "TYPE_ADDED", bundle["nonce"])

    logging.info("checking we can no longer get any new signatures now resolved...")
    assert_no_signatures_available(context, node_ids, "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_ADDED", proposers)
    utils.pause_until_new_epoch()
    assert_no_signatures_available(context, node_ids, "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_REMOVED", proposers)


@pytest.mark.validators
@pytest.mark.network_infra
def test_issue_signatures_complex_change(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-068
    Part3
    Test that when multiple nodes are promoted/demoted over multiple epochs without issuing signatures inbetween
    that we we come to ask for signatures we can only get ones for the end results of all the movements
    The nodesets change as follows:
    [0,1,2,3,4]
    [0,1,2,3,4] [5]
    [0,1,2,3,5] [4] # 4 demoted, 5 promoted
    [0,1,2,4,5] [3] # 3 demoted, 4 promoted

    So the overall view is that 5 needs adding to the contract, and 3 needs removing. We should *not* be able to
    get signatures for the intermediate step where 4 was demoted because 4 no longer needs removing from the
    contract
    """
    node_generator = new_node_generator
    proposers = [s[1] for s in context["signature_issuers"]]

    # now announce a new node an make a promotion/demotion happen
    new_node = node_generator()
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    networkMod.self_delegate(context, new_node["id"], 10000, already_scaled=False)
    utils.pause_until_new_epoch()

    tm, ez, _ = utils.wait_for_node_types(5, 1, 0)
    assert new_node["id"] in [n["id"] for n in tm], f"expected {new_node['id']} to be promoted, it was not"
    first_demoted_node = ez[0]
    first_demoted_epoch = get_set_change_epoch(first_demoted_node["id"])
    logging.info(f"node {new_node['id']} is promoted and node {first_demoted_node['id']}, epoch: {first_demoted_epoch}")

    networkMod.self_delegate(context, first_demoted_node["id"], 5, already_scaled=False)
    utils.pause_until_new_epoch()
    tm, ez, _ = utils.wait_for_node_types(5, 1, 0)
    assert new_node["id"] in [n["id"] for n in tm], f"expected {new_node['id']} to still be tendermint, it was not"
    assert first_demoted_node["id"] in [
        n["id"] for n in tm
    ], f"expected {first_demoted_node['id']} to have been promoted, it was not"
    second_demoted_node = ez[0]
    second_demoted_epoch = get_set_change_epoch(second_demoted_node["id"])
    logging.info(f"node {second_demoted_node['id']} has been demoted and {first_demoted_node['id']} is promoted again")

    logging.info(f"checking that we can't get demotion signatures for nodes other than {second_demoted_node['id']}...")
    node_ids = [n["id"] for n in networkMod.get_node_details()] + [secrets.token_hex(32)]
    to_check = node_ids.copy()
    to_check.remove(second_demoted_node["id"])
    assert_no_signatures_available(context, to_check, "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_REMOVED", proposers)
    utils.pause_until_new_epoch()

    logging.info(f"checking that we can't get promotion signatures for nodes other than {new_node['id']}...")
    to_check = node_ids.copy()
    to_check.remove(new_node["id"])
    assert_no_signatures_available(context, to_check, "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_ADDED", proposers)
    utils.pause_until_new_epoch()

    logging.info(f"checking that we can get and submit the signatures for the resultant movements...")
    eth_private_key, eth_address = networkMod.eth_generate_keypair()
    networkMod.issues_signatures_submission(
        context, ez[0]["id"], "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_REMOVED", eth_address, proposers[0]
    )
    resp = networkMod.get_erc20_multisig_signer_removed_bundles(ez[0]["id"], eth_address, second_demoted_epoch)
    bundle = resp["bundles"]["edges"][0]["node"]
    to_remove = Network.get_node(ez[0]["id"])
    remove_with_datanode_bundle(to_remove, eth_address, eth_private_key, bundle["signatures"], bundle["nonce"])

    networkMod.issues_signatures_submission(
        context, new_node["id"], "NODE_SIGNATURE_KIND_ERC20_MULTISIG_SIGNER_ADDED", eth_address, proposers[1]
    )
    resp = networkMod.get_erc20_multisig_signer_added_bundles(new_node["id"], eth_address, first_demoted_epoch)
    bundle = resp["bundles"]["edges"][0]["node"]
    add_with_datanode_bundle(
        new_node["network_node"], eth_address, eth_private_key, bundle["signatures"], bundle["nonce"]
    )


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

    demoted_epoch_seq = get_set_change_epoch(node_to_demote["id"])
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

    # all existing tendermint validators should be to get add/remove signatures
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
        # Retrieve and store the epoch in which the transaction to remove the signers were submitted
        # by the new node - this is because the spam limit for issueSignatures command is one per epoch
        # We need to ensure we don't break this limit when we submit the add signer for this node later in the test
        if node_details["pubKey"] == new_node["pubKey"]:
            remove_sig_epoch = networkMod.getEpochData().epoch.seq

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

    # Retrieve and check if the epoch has rolled over
    # The reason for this because the spam limit for issueSignatures command is one per epoch and is hardcoded in vega
    # The below user has submitted a remove signer earlier in the test, so need to ensure we don't exceed the spam limit
    curr_epoch = networkMod.getEpochData().epoch.seq
    if remove_sig_epoch == curr_epoch:
        utils.pause_until_new_epoch()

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


def assert_no_signatures_available(context, node_ids, kind, proposers):
    """
    Assert that for the given signature kind, no signatures are availble for the list of node ids
    """
    # just check we have enough proposers, we need at least one per node since you can only ask for a signature
    # once per epoch
    assert len(proposers) >= len(node_ids), f"need {len(node_ids)} proposers, have {len(proposers)}"

    for i, n in enumerate(node_ids):
        _, eth_address = networkMod.eth_generate_keypair()
        logging.info(f"trying to issue signature for {n}, kind: {kind}, proposer: {proposers[i]}")
        # Sometimes it's possible that all the nodes are not in sync and wallet may select a node that's slightly behind
        # As a result the transaction submission will fail , so retry 3 times before failing the test
        for j in range(3):
            resp = networkMod.issues_signatures_submission(
                context,
                n,
                kind,
                eth_address,
                proposers[i],
                confirm=False,
            )
            if "transactionHash" in resp:
                break
            else:
                time.sleep(1)
        assert "transactionHash" in resp
        txerr_event = utils.find_failed_transaction_by_hash(resp["transactionHash"], timeout=3)
        assert (
            "there are no pending signatures for the given nodeID" in txerr_event
        ), f"expected issue signatures to fail, it did not"

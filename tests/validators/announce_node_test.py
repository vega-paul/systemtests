"""
Test set for announcing nodes
"""
import pytest
import math
import json

from modules.govMod import governMod
from modules.networkMod import networkMod

from modules.vegacapsule.network import Network, Token, MultiSigControlContract
from modules.vegacapsule.vega_commands import announce_node
from modules.utils import utils
from .validator_utils import get_epoch, assert_node_status
from settings import *


@pytest.mark.full
@pytest.mark.validators
def test_non_validator_announces():
    """
    0069-VCBS-044
    Sending an announce node command from a non validator node should fail
    """

    # find a non-validator node
    nodes = Network.list_nodes(mode="full")
    if len(nodes) == 0:
        pytest.skip("skipping test, requires at least one non-validator node")

    epoch_seq = networkMod.getEpochData().epoch.seq
    ret, _, stderr = announce_node(nodes[0], int(epoch_seq + 100))
    assert ret != 0, f"expected annouce node to fail"

    # I'm not the biggest fan of comparing string output like this, but there is no other
    # way to be sure that *this* was the error and not some other unrelated issue
    assert "node is not a validator" in stderr, f"unexpected stderr {stderr}"


@pytest.mark.network_infra
@pytest.mark.validators
def test_validator_promotion_demotion(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-001
    Sending an announce node command from a validator node allows it to become part of the set

    0069-VCBS-034
    Verify that a node node, once added successfully to the topology, is shown on data-node API with the status pending

    0069-VCBS-045
    Send a valid announce node from a validator node should result in a validator update event with the details of the validator and a validator ranking event.

    0069-VCBS-035
    Promote a node to become an ersatz validator

    0069-VCBS-036
    Demote a Tendermint validator due to lack of slots

    0069-VCBS-037
    Demote an ersatz validator due to lack of slots

    0069-VCBS-010
    Verify that for all ersatz validators their multisig score is 1

    0069-VCBS-014
    Verify that the validator score is always equal to the stakeScore x perfScore x multisigScore when the validator is a Tendermint validator

    0069-VCBS-015
    Verify that the validator score is always equal to the stakeScore x perfScore when the validator is an ersatz validator
    """

    node_generator = new_node_generator

    governMod.param_change(context, "reward.staking.delegation.minimumValidatorStake", "0")

    new_node = node_generator()

    logging.info("0069-VCBS-045 announcing a new node gets a validator update event")
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    utils.wait_for_node_types(5, 0, 1)

    logging.info("0069-VCBS-034 assert that the new node appears in the data-node API")
    utils.wait_for_node_types(5, 0, 1)
    assert_node_status(new_node["pubKey"], "VALIDATOR_NODE_STATUS_PENDING", "VALIDATOR_NODE_STATUS_PENDING")

    # self delegate to get the positive performance score and wait for some heartbeats to be sent
    networkMod.self_delegate(context, new_node["id"], 1)
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(5, 1, 0)

    logging.info("0069-VCBS-036 demote a TM node due to lack of slots")
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="4")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="4")
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(4, 2, 0)

    logging.info("0069-VCBS-010 0069-VCBS-015 0069-VCBS-014  Verify scores as as expected")
    epoch_data = get_epoch(seq=int(get_epoch()["seq"]) - 1)
    for validator in epoch_data["validators"]:
        stake_score = validator["rewardScore"]["rawValidatorScore"]
        perf_score = validator["rewardScore"]["performanceScore"]
        multisig_score = validator["rewardScore"]["multisigScore"]
        validator_score = validator["rewardScore"]["validatorScore"]
        expected_score = float(stake_score) * float(perf_score) * float(multisig_score)
        assert math.isclose(
            float(validator_score), expected_score
        ), f"expected a {expected_score} stake but got {validator_score} node_id: {validator['id']}"

        if validator["rewardScore"]["validatorStatus"] == "VALIDATOR_NODE_STATUS_ERSATZ":
            assert (
                multisig_score == "1"
            ), f"expected multisig score of 1 for ersatz validator, got { validator['rewardScore']['multisigScore']}"

    logging.info("0069-VCBS-037 demote a ersatz node due to lack of slots")
    governMod.param_change(
        context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0.3"
    )
    utils.pause_until_new_epoch()
    _, ersatz, pending = utils.wait_for_node_types(4, 1, 1)

    ersatz_ranking_score = float(ersatz[0]["rankingScore"]["rankingScore"])
    pending_ranking_score = float(pending[0]["rankingScore"]["rankingScore"])
    # check that the ersatz score is >= to pending
    if not math.isclose(ersatz_ranking_score, pending_ranking_score):
        assert ersatz[0]["rankingScore"]["rankingScore"] > pending[0]["rankingScore"]["rankingScore"]


@pytest.mark.validators
@pytest.mark.network_infra
def test_validator_announce_and_kicked(require_five_nodes, new_node_generator):
    """
    0069-VCBS-028
    Verify that if a node has a 0 rankingScore for 1e6 blocks gets removed from the networkMod and will have to be re-announced.
    """

    node_generator = new_node_generator

    # add new node and announce it
    new_node = node_generator()
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    utils.wait_for_node_types(5, 0, 1)

    # now wait for it to be kicked out
    utils.wait_for_node_removal(new_node["id"])


@pytest.mark.duplicate_validators
@pytest.mark.network_infra
def test_validator_announce_duplicate_nodes(context, require_five_nodes, new_node_generator):
    """
    Node announces using same keys as existing node via announce node command
    Should be rejected (0069-VCBS-060)
    """

    node_generator = new_node_generator

    # add new node and announce it
    new_node = node_generator()

    # first announce when we've not got enough stake and check we fail due to spam
    governMod.param_change(
        context=context,
        keyChange="reward.staking.delegation.minimumValidatorStake",
        valChange=str(Token().erc20_token_formatter(1)),
    )
    from_epoch = int(networkMod.getEpochData().epoch.seq) + 2
    code, _, stderr = announce_node(new_node["network_node"], from_epoch)
    assert code != 0, f"expected CLI call `vega announce_node` to fail"
    assert stderr.startswith("party has insufficient associated governance tokens in their staking account")

    # now announce properly
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    utils.wait_for_node_types(5, 0, 1)

    # can only announce once per epoch, so make sure we enter a new one
    utils.pause_until_new_epoch()

    # Then once again announce the same node
    from_epoch = int(networkMod.getEpochData().epoch.seq) + 2
    code, output, _ = announce_node(new_node["network_node"], from_epoch)
    assert code == 0, f"expected CLI call `vega announce_node` to work, got code {code}"
    txHash = json.loads(output)["txHash"]

    # Error event should be generated
    tx_error_event = utils.find_tx_error_event_by_hash(txHash=txHash)
    assert tx_error_event != "", f"expected a txerror event but found nothing"
    assert (
        "Register new Node - a vega node is already registered with the blockchain node" in tx_error_event
    ), f"Expected error event not found, instead found {tx_error_event}"


@pytest.fixture()
def reset_threshold():
    """This is a contract parameter and needs to be reset to prevent false failures"""
    priv_key, submitter = networkMod.eth_generate_keypair()
    contract = MultiSigControlContract(priv_key, submitter)
    threshold = contract.get_current_threshold()
    yield
    networkMod.set_multisig_threshold(threshold)


@pytest.mark.network_infra
@pytest.mark.validators
def test_validator_iterative_demotion(context, require_five_nodes, new_node_generator, reset_threshold):
    """
    0069-VCBS-062
    Demote a number of consensus forming (Tendermint) validators due to lack of slots:
    Run with network.validators.ersatz.multipleOfTendermintValidators = 1
    Setup a network with 6 consensus forming (Tendermint) validators
    Ensure that the multisig is updated to those 6 validators.
    Ensure that the threshold on the multisig is set to 666.

    Change the network parameter network.validators.tendermint.number to 3 Tendermint validators.

    Verify that exactly one consensus forming validator with the lowest score is demoted to an ersatz validator at the
    beginning of the next epoch and we are running with 5 consensus (Tendermint) validators.
    Ensure that the multisig is updated to those 5 validators.

    Verify that exactly one consensus forming validator with the lowest score is demoted to an ersatz validator at the
    beginning of the following epoch and we are running with 4 consensus (Tendermint) validators.
    Ensure that the multisig is updated to those 4 validators.

    Finally verify that exactly one consensus forming validator with the lowest score is demoted to an ersatz validator
    at the beginning of the following epoch and we are running with 3 consensus (Tendermint) validators.
    """
    # Run with network.validators.ersatz.multipleOfTendermintValidators = 1
    governMod.param_change(context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="1")
    # Setup a network with 6 consensus forming (Tendermint) validators
    assert networkMod.get_network_param(key="network.validators.tendermint.number").network_parameter.value == "5"
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="6")
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="6")
    # we use the default require_five_nodes fixture and add a 6th node
    node_generator = new_node_generator
    new_node = node_generator()
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    networkMod.self_delegate(context, new_node["id"], 1)
    # Ensure that the multisig is updated to those 6 validators.
    node_to_add = Network.get_node(new_node["id"])
    networkMod.add_node_to_multisig_contract(node_to_add)
    # Ensure that the threshold on the multisig is set to 666.
    networkMod.set_multisig_threshold(666)
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(6, 0, 0)
    # Change the network parameters for tendermint and signers number to 3
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    # check that one node is moved to ersatz in each epoch
    utils.pause_until_new_epoch()
    _, ersatz, _ = utils.wait_for_node_types(5, 1, 0)

    # remove the ersatz node from sig bundle
    node_to_remove = Network.get_node(ersatz[0]["id"])
    networkMod.remove_node_from_multisig_contract(node_to_remove)
    utils.pause_until_new_epoch()
    _, ersatz2, _ = utils.wait_for_node_types(4, 2, 0)

    # exclude the already demoted ersatz from the list
    for i, node in enumerate(ersatz2):
        if node["id"] == ersatz[0]["id"]:
            ersatz2.pop(i)
    # remove the second ersatz from the bundle
    node_to_remove = Network.get_node(ersatz2[0]["id"])
    networkMod.remove_node_from_multisig_contract(node_to_remove)

    utils.pause_until_new_epoch()
    utils.wait_for_node_types(3, 3, 0)


@pytest.mark.network_infra
@pytest.mark.validators
def test_attempt_demoting_validators(context, require_five_nodes, new_node_generator, reset_threshold):
    """
    0069-VCBS-063
    Try to demote a number of consensus forming (Tendermint) validators due to lack of slots:
    Run with network.validators.ersatz.multipleOfTendermintValidators = 1
    Setup a network with 6 consensus forming (Tendermint) validators
    Ensure that the multisig is updated to those 6 validators.
    Ensure that the threshold on the multisig is set to 900.
    Change the network parameter network.validators.tendermint.number to 3 Tendermint validators.
    Verify that no consensus forming validator is removed at the start of the next epoch and we are running with 6
    consensus (Tendermint) validators.
    """
    # Run with network.validators.ersatz.multipleOfTendermintValidators = 1
    governMod.param_change(context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="1")
    # Setup a network with 6 consensus forming (Tendermint) validators
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="6")
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="6")
    # we use the default require_five_nodes fixture and add a 6th node
    node_generator = new_node_generator
    new_node = node_generator()
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    networkMod.self_delegate(context, new_node["id"], 1)
    # Ensure that the multisig is updated to those 6 validators.
    node_to_add = Network.get_node(new_node["id"])
    networkMod.add_node_to_multisig_contract(node_to_add)
    # Ensure that the threshold on the multisig is set to 900.
    networkMod.set_multisig_threshold(900)
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(6, 0, 0)
    # Change the network parameters for tendermint and signers number to 3
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    # check that no validator node is removed in the new epoch
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(6, 0, 0)


@pytest.mark.network_infra
@pytest.mark.validators
def test_validator_demotion_attempt_from_3_to_2_with_threshold_666(
    context, new_node_generator, require_five_nodes, reset_threshold
):
    """
    0069-VCBS-064
    Demote a number of consensus forming (Tendermint) validators due to lack of slots:
    Setup a network with 3 consensus forming (Tendermint) validators
    Ensure that the multisig is updated to those 3 validators.
    Ensure that the threshold on the multisig is set to 666.
    Change the network parameter network.validators.tendermint.number to 2 Tendermint validators.
    Verify that no consensus forming validator is removed at the start of the next epoch and we are running with 3
    consensus (Tendermint) validators.
    """
    # Setup a network with 3 consensus forming (Tendermint) validators
    governMod.param_change(
        context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0"
    )
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    # utils.pause_until_new_epoch()

    tendermint_nodes, ez_nodes, pending_nodes = utils.wait_for_node_types(4, 0, 1)
    # for n in ez_nodes:
    #     networkMod.remove_node_from_multisig_contract(Network.get_node(n["id"]))
    for n in pending_nodes:
        networkMod.remove_node_from_multisig_contract(Network.get_node(n["id"]))
    for n in tendermint_nodes:
        networkMod.add_node_to_multisig_contract(Network.get_node(n["id"]))

    utils.pause_until_new_epoch()

    tendermint_nodes, _, pending_nodes = utils.wait_for_node_types(3, 0, 2)

    # for n in ez_nodes:
    #     networkMod.remove_node_from_multisig_contract(Network.get_node(n["id"]))
    # for n in pending_nodes:
    #     networkMod.remove_node_from_multisig_contract(Network.get_node(n["id"]))
    # for n in tendermint_nodes:
    #     networkMod.add_node_to_multisig_contract(Network.get_node(n["id"]))

    # for node in pending_nodes:
    #     capsule_node = Network.get_node(node["id"])
    #     networkMod.remove_node_from_multisig_contract(capsule_node)

    # utils.pause_until_new_epoch()
    val, ez, _ = utils.wait_for_node_types(3, 0, 2)

    # Ensure that the threshold on the multisig is set to 666
    networkMod.set_multisig_threshold(666)
    # utils.pause_until_new_epoch()
    utils.wait_for_node_types(3, 0, 2)
    # Change the network parameters for tendermint and signers number to 2
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="2")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="2")
    # check that no validator node is removed in the new epoch
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(3, 0, 2)


def test_validator_not_demoted_if_remaining_on_multisig_bundle(context, require_five_nodes, new_node_generator):
    """
    0069-VCBS-065
    Demote a number of consensus forming (Tendermint) validators due to lack of slots:
    Run with network.validators.ersatz.multipleOfTendermintValidators = 1
    Setup a network with 6 consensus forming (Tendermint) validators
    Ensure that the multisig is updated to those 6 validators.
    Ensure that the threshold on the multisig is set to 666.

    Change the network parameter network.validators.tendermint.number to 3 Tendermint validators.

    Verify that exactly one consensus forming validator with the lowest score is demoted to an ersatz validator at the
    beginning of the next epoch and we are running with 5 consensus (Tendermint) validators.
    Ensure that the multisig is updated to those 5 validators.

    Verify that exactly one consensus forming validator with the lowest score is demoted to an ersatz validator at the
    beginning of the following epoch and we are running with 4 consensus (Tendermint) validators.
    Ensure that the multisig is not updated to those 4 validators, but we have the 5 validators from previous step.

    Verify that no consensus forming validator is removed at the start of the next epoch and we are running with 4
    consensus (Tendermint) validators.

    """
    # Run with network.validators.ersatz.multipleOfTendermintValidators = 1
    governMod.param_change(context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="1")
    # Setup a network with 6 consensus forming (Tendermint) validators
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="6")
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="6")
    # we use the default require_five_nodes fixture and add a 6th node
    node_generator = new_node_generator
    new_node = node_generator()
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    networkMod.self_delegate(context, new_node["id"], 1)
    # Ensure that the multisig is updated to those 6 validators.
    node_to_add = Network.get_node(new_node["id"])
    networkMod.add_node_to_multisig_contract(node_to_add)
    # Ensure that the threshold on the multisig is set to 666.
    networkMod.set_multisig_threshold(666)
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(6, 0, 0)
    # Change the network parameters for tendermint and signers number to 3
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="3")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="3")
    # check that one node is moved to ersatz in each epoch
    utils.pause_until_new_epoch()
    _, ersatz, _ = utils.wait_for_node_types(5, 1, 0)

    # remove the ersatz node from sig bundle
    node_to_remove = Network.get_node(ersatz[0]["id"])
    networkMod.remove_node_from_multisig_contract(node_to_remove)
    utils.pause_until_new_epoch()
    _, ersatz2, _ = utils.wait_for_node_types(4, 2, 0)
    # without removing the node from sig bundle, verify we stay with the same validators number in the next epoch
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(4, 2, 0)

import conftest
from google.protobuf.json_format import MessageToJson, MessageToDict
import grpc
import json
import logging
import pathlib
import subprocess
import time
from web3.exceptions import ContractLogicError

import pytest

import settings
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.transferMod import transferMod
from modules.govMod import governMod
from modules.lnlMod import lnlMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.vegacapsule import network
from modules.walletMod import walletsMod
from vega.commands.v1 import validator_commands_pb2 as validator_cmd

# Mark all tests in this module as being networkMod tests.
from settings import network_params, CHECKPOINT_SAVE_DIR
from settings import VEGA_POOL_ADDR

pytestmark = pytest.mark.protocol_upgrade
FUTURE_VERSION_TAG = None
DEFAULT_VISOR_RUN_CONFIG = pathlib.Path(pathlib.Path(__file__).parent, "visor_run.tmpl")


@pytest.fixture(scope="session", autouse=True)
def protocol_upgrade_session_set_up():
    """Session setup for protocol upgrade tests."""
    # Expect to be built and available at settings.default_home_path.parent, named "vega-v99.99.0+dev*"
    # Later, we may make a more intelligent decision about which builds should be available, i.e: based on env vars.
    global FUTURE_VERSION_TAG
    FUTURE_VERSION_TAG = "v99.99.0+dev"
    goenv = str(subprocess.check_output(["go", "env", "GOARCH"]).decode("utf8").strip())
    assert pathlib.Path(settings.NETWORK_HOME_PATH.parent, "vega-v99.99.0+dev-" + goenv).exists(), \
        f"Need {FUTURE_VERSION_TAG} available to run these tests."


@pytest.fixture(autouse=True)
def protocol_upgrade_set_up_tear_down(request):
    """Resets the network after every test"""
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    if start_version == FUTURE_VERSION_TAG:
        logging.info(f"Initial network in wrong state. Resetting.")
        network.Network.reset_network()
        version = nodes[0].statistics().app_version
        assert version == start_version
    yield
    try:
        version = nodes[0].statistics().app_version
        assert version == start_version
    except Exception as e:
        logging.info(f"Resetting network, for future tests, network has changed version, or is otherwise unusable.")
        network.Network.reset_network()


@pytest.mark.skip("https://github.com/vegaprotocol/vega/issues/6164 & https://github.com/vegaprotocol/devops-infra/issues/1521")
@pytest.mark.network_infra
@pytest.mark.network_infra_smoke
def test_protocol_upgrade_from_current_version_with_visor():
    """
    Upgrade *from* the current version of vega, to a hypothetical new version.
    """
    # Check we're on "current" version. TODO: How do I test?
    tag = FUTURE_VERSION_TAG
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 20


    # TODO: Either build new version or find it. https://github.com/vegaprotocol/devops-infra/issues/1521

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG,
                                     release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)


# @pytest.mark.skip("https://github.com/vegaprotocol/vega/issues/6164 & https://github.com/vegaprotocol/devops-infra/issues/1521")
@pytest.mark.network_infra
def test_protocol_upgrade_in_same_epoch(context):
    """
    (0075-PLUP-013) Propose an upgrade block which should result in a new network in the same epoch
    """
    # Need a longer epoch length for this test
    utils.reset_epoch(context, "2m")  # Longer epoch easier to work with for rewards.
    start_epoch = networkMod.getEpochData().epoch.seq

    # Check we're on "current" version. TODO: How do I test?
    tag = FUTURE_VERSION_TAG
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 20


    # TODO: Either build new version or find it. https://github.com/vegaprotocol/devops-infra/issues/1521

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG,
                                     release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    # TODO: Enable this check one data node issue is fixed: https://github.com/vegaprotocol/vega/issues/6164
    # utils.wait_for_block_height(upgrade_block_height + 1)
    # assert start_epoch == networkMod.getEpochData().epoch.seq


@pytest.mark.full
def test_protocol_upgrade_rejection_invalid_tags():
    """
    (0075-PLUP-001) Validator proposes a protocol upgrade to an invalid tag (https://semver.org/) - should result in an error
    """
    future_upgrade_block = networkMod.get_api_statistics().statistics.block_height + 20
    node = network.Network.list_nodes(mode="validator")[0]
    # import pdb; pdb.set_trace()
    with pytest.raises(Exception, match="invalid protocol version for upgrade received"):
        networkMod.submit_upgrade_proposal(node, future_upgrade_block, "-1.0")
    with pytest.raises(Exception, match="invalid protocol version for upgrade received"):
        networkMod.submit_upgrade_proposal(node, future_upgrade_block, "JUSTWORDSVERSION")
    # Confirm network still alive after block.
    utils.wait_for_block_height(future_upgrade_block+1)


@pytest.mark.full
def test_protocol_upgrade_rejection_invalid_heights():
    """
    (0075-PLUP-002) Validator 2 proposes a protocol upgrade on a block height preceding the current block - should result in an error
    (0075-PLUP-006) Proposes a negative upgrade block
    (0075-PLUP-007) Proposes a 0 upgrade block
    """
    tag = FUTURE_VERSION_TAG
    past_upgrade_block_height = networkMod.get_api_statistics().statistics.block_height
    node = network.Network.list_nodes(mode="validator")[0]
    with pytest.raises(Exception, match="upgrade block earlier than current block height"):
        networkMod.submit_upgrade_proposal(node, past_upgrade_block_height, tag)
    with pytest.raises(Exception, match="Value out of range: -1"):
        networkMod.submit_upgrade_proposal(node, -1, tag)
    with pytest.raises(Exception, match="upgrade block out of range"):
        networkMod.submit_upgrade_proposal(node, 0, tag)

    current_block = networkMod.get_api_statistics().statistics.block_height
    # Confirm blocks still being created
    utils.wait_for_block_height(current_block + 4)


@pytest.mark.skip("Can't submit string in in field in protos.")
@pytest.mark.full
def test_reject_string_block_height():
    """
    (0075-PLUP-008) Proposes (string/other upgrade block)
    """
    tag = FUTURE_VERSION_TAG
    node = network.Network.list_nodes(mode="validator")[0]
    # with pytest.raises(Exception, match="Value out of range: SOME TEXT"):
    networkMod.submit_upgrade_proposal(node, "SOME TEXT", tag)@pytest.mark.skip("Can't submit string in in field in protos.")


@pytest.mark.full
def test_reject_no_block_height():
    """
    (0075-PLUP-009) Proposes without supplying a block height
    """
    tag = FUTURE_VERSION_TAG
    node = network.Network.list_nodes(mode="validator")[0]
    submission = validator_cmd.ProtocolUpgradeProposal(vega_release_tag=tag)
    req = {
        'protocolUpgradeProposal': MessageToDict(submission, including_default_value_fields=True)
    }
    logging.info("ProtocolUpgradeProposal %s" % req)
    ruser = utils.inverse_trader_lookup(settings.get_context(), pubkey=node.get_vega_pub_key())
    resp = walletsMod.wallet_sign_submit_txn_v2(settings.get_context(), ruser, req)
    assert "error" in resp
    assert "upgrade block out of range" in resp


@pytest.mark.full
@pytest.mark.skip("https://github.com/vegaprotocol/vega/issues/6228")
def test_protocol_downgrade_rejected():
    """
    (0075-PLUP-003) Propose and enact a version downgrade
    """
    tag = FUTURE_VERSION_TAG
    future_upgrade_block = networkMod.get_api_statistics().statistics.block_height + 20
    node = network.Network.list_nodes(mode="validator")[0]
    with pytest.raises(Exception, match="Some error about downgrade"):
        networkMod.submit_upgrade_proposal(node, future_upgrade_block, tag)


# @pytest.mark.skip("https://github.com/vegaprotocol/vega/issues/6164 & https://github.com/vegaprotocol/devops-infra/issues/1521")
@pytest.mark.network_infra
def test_proposal_counted_at_block_height():
    """
    (0075-PLUP-015) Counting proposal votes to check if required majority has been reached occurs when any proposed
    target block has been reached
    (0075-PLUP-017) Events are emitted for all proposals which fail to reach required majority when target block is reached
    """
    # Check we're on "current" version. TODO: How do I test?
    tag = FUTURE_VERSION_TAG

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag
    assert len(nodes) == 5, "Expecting 5 nodes for this test"

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG,
                                     release_tag=tag)

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    # Initially set up all nodes to propose the upgrade.
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    # Now change the block heights for each node, so that the upgrade should not happen.
    # Propose all at least one block above upgrade, so that we get new events, and can see the old one cancelled.
    profile = [{
        "pubkey": nodes[i].get_vega_pub_key(),
        "block_height": upgrade_block_height + i + 1,
        "version": tag,
    } for i in range(len(nodes))]
    results = networkMod.submit_upgrade_proposal_for_nodes(profile=profile)
    # Check that we make it to the new block.
    utils.wait_for_block_height(upgrade_block_height + 10)
    for node in nodes:
        assert node.statistics().app_version == start_version

    # Check each of the nodes was removed from the original proposal
    for i in range(len(nodes)):
        # The tx associated with the new proposal is the one that removes it, but there will be two upgrade proposals
        # matching that tx, since it removes from the old and creates the new
        check_node_not_in_upgrade_proposal(nodes[i], tx_hash=results[i]["txHash"],
                                           block_height=upgrade_block_height, tag=tag)

    # Check each of the new proposals was rejected
    for i in range(len(nodes)):
        check_proposal_rejected(upgrade_block_height + i + 1, tag,
                                approvers=[nodes[i].get_vega_pub_key()])


def check_node_not_in_upgrade_proposal(node, tx_hash, block_height, tag):
    """
    Checks that the provided node is not in the proposal with the given hash.
    """
    events = utils.scan_events("BUS_EVENT_TYPE_PROTOCOL_UPGRADE_PROPOSAL",
                               tx_hash=tx_hash,
                               search_list=f'upgradeBlockHeight":"{block_height}","vegaReleaseTag":"{tag}"')
    assert len(events) == 1
    event = json.loads(events[0])
    # TODO: Update based on https://github.com/vegaprotocol/vega/issues/6307 (May expect "Rejected" for the last node)
    assert event["protocolUpgradeEvent"]["status"] == "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING"
    if "approvers" in event["protocolUpgradeEvent"]:
        assert node.get_vega_pub_key() not in event["protocolUpgradeEvent"]["approvers"]


def check_proposal_rejected(block_height, tag, approvers=None):
    """
    Checks that there was an event rejecting the given proposal.

    approvers:       (optional), if provided, will assert that these approver pubkeys are in the rejected event.
    """
    #
    events = utils.scan_events("BUS_EVENT_TYPE_PROTOCOL_UPGRADE_PROPOSAL",
                               search_list=[f'upgradeBlockHeight":"{block_height}","vegaReleaseTag":"{tag}"',
                                            "PROTOCOL_UPGRADE_PROPOSAL_STATUS_REJECTED"])
    assert len(events) == 1
    event = json.loads(events[0])
    assert event["protocolUpgradeEvent"]["status"] == "PROTOCOL_UPGRADE_PROPOSAL_STATUS_REJECTED"
    if approvers is not None:
        for approver in approvers:
            assert approver in event["protocolUpgradeEvent"]["approvers"]


@pytest.mark.skip("https://github.com/vegaprotocol/vega/issues/6164 & https://github.com/vegaprotocol/devops-infra/issues/1521")
@pytest.mark.network_infra
@pytest.mark.network_infra_smoke
def test_all_validators_upgrade_when_not_all_vote():
    """
    (0075-PLUP-018) When majority reached during the process of upgrading, those validators which didnt propose will
    stop producing blocks
    """
    tag = FUTURE_VERSION_TAG
    upgrade_wait_blocks = 20
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + upgrade_wait_blocks

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG,
                                     release_tag=tag)

    # Send propose transaction for 4 out of 5 nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    networkMod.submit_upgrade_proposal_for_nodes(nodes[:4], upgrade_block_height, tag)
    with pytest.raises((grpc.RpcError, grpc.FutureTimeoutError)):
        now = time.time()
        while time.time() < now + upgrade_wait_blocks:
            nodes[4].statistics()
            time.sleep(0.1)
        # TODO: Make test not use visor later, in which case, it should stop at this point. For now, visor should at
        # least auto shut down this node, since it should flag the upgrade as being ready.
        raise AssertionError("Node did not appear top producing blocks.")

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)


# @pytest.mark.skip("https://github.com/vegaprotocol/devops-infra/issues/1521")
@pytest.mark.network_infra
def test_different_versions_same_block_height_no_upgrade():
    """
    (0075-PLUP-019) Proposals for multiple versions at same block height will be rejected if majority has not been
    reached, network continues with the current running version
    """
    tag = FUTURE_VERSION_TAG
    other_tag = "v98.99.0+dev"

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag
    assert len(nodes) == 5, "Expecting 5 nodes for this test"

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG,
                                     release_tag=tag)

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 20
    # Set up a profile where 3 nodes vote for normal tag, and 2 vote for other tag.
    profile = [{
        "pubkey": node.get_vega_pub_key(),
        "block_height": upgrade_block_height,
        "version": tag,
    } for node in nodes]
    profile[3]["version"] = other_tag
    profile[4]["version"] = other_tag
    results = networkMod.submit_upgrade_proposal_for_nodes(profile=profile)
    # Check that we make it to the new block.
    utils.wait_for_block_height(upgrade_block_height + 10)
    for node in nodes:
        assert node.statistics().app_version == start_version

    # Check each of the new proposals was rejected. 3 For the first 3, 2 for the second.
    check_proposal_rejected(upgrade_block_height, tag, approvers=[node.get_vega_pub_key() for node in nodes[:3]])
    # Check each of the new proposals was rejected
    check_proposal_rejected(upgrade_block_height, other_tag, approvers=[node.get_vega_pub_key() for node in nodes[3:]])


@pytest.mark.network_infra
def test_net_param_controls_votes_required(context):
    """
    (0075-PLUP-036) Changing `validators.vote.required` network parameter to a value above two thirds is respected.
    """
    governMod.param_change(context, keyChange="validators.vote.required", valChange="1")
    tag = FUTURE_VERSION_TAG

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag
    assert len(nodes) == 5, "Expecting 5 nodes for this test"

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG,
                                     release_tag=tag)

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 20
    # Set up a profile where 4 nodes vote for the upgrade. This upgrade should be rejected because we require 100%
    # agreement
    profile = [{
        "pubkey": node.get_vega_pub_key(),
        "block_height": upgrade_block_height,
        "version": tag,
    } for node in nodes[:4]]

    networkMod.submit_upgrade_proposal_for_nodes(profile=profile)
    # Check that we make it to the new block.
    utils.wait_for_block_height(upgrade_block_height + 10)
    for node in nodes:
        assert node.statistics().app_version == start_version

    # Check each of the new proposals was rejected. 3 For the first 3, 2 for the second.
    check_proposal_rejected(upgrade_block_height, tag, approvers=[node.get_vega_pub_key() for node in nodes[:4]])

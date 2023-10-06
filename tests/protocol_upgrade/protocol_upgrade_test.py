import re

from google.protobuf.json_format import MessageToDict
import grpc
import json
import logging
import pathlib
import subprocess
import time

import pytest

import settings
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.transferMod import transferMod
from modules.govMod import governMod
from modules.govMod.governMod import Market
from modules.lnlMod import lnlMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.rewardMod import rewardMod
from modules.utils import utils, tendermint
from modules.vegacapsule import network
from modules.vegacapsule.network import VCConfig
from modules.walletMod import walletsMod
from modules.oraclesMod import oracleMod
from vega.commands.v1 import validator_commands_pb2 as validator_cmd

# Mark all tests in this module as being networkMod tests.
from settings import network_params

pytestmark = pytest.mark.protocol_upgrade
FUTURE_VERSION_BASE_TAG = "vega-v99.99.0+dev"
VEGA_FUTURE_VERSION_BINARY_PATH = pathlib.Path(settings.NETWORK_HOME_PATH.parent, FUTURE_VERSION_BASE_TAG)
FUTURE_VERSION_TAG = None
DEFAULT_VISOR_RUN_CONFIG = pathlib.Path(pathlib.Path(__file__).parent, "visor_run.tmpl")


@pytest.fixture(scope="session", autouse=True)
def protocol_upgrade_session_set_up():
    """Session setup for protocol upgrade tests."""
    set_future_version_tag()


def set_future_version_tag():
    global FUTURE_VERSION_TAG
    # Expect to be built and available at settings.default_home_path.parent, named "vega-v99.99.0+dev*"
    # Later, we may make a more intelligent decision about which builds should be available, i.e: based on env vars.
    FUTURE_VERSION_TAG = FUTURE_VERSION_BASE_TAG
    assert pathlib.Path(
        VEGA_FUTURE_VERSION_BINARY_PATH
    ).exists(), f"Need {FUTURE_VERSION_TAG} available to run these tests."
    # However, the version might report a slightly different version number, due to compilation settings
    # i.e: Appends a hash and/or .modified if different to checked-in code.
    command = [str(VEGA_FUTURE_VERSION_BINARY_PATH), "version"]
    logging.info(f"Running command to get future version version string: " + " ".join(command))
    output = subprocess.run(command, capture_output=True, universal_newlines=True, encoding="UTF-8")
    out = output.stdout.strip()
    logging.info(out)
    logging.info(output.stderr)
    assert output.stdout != "", f"Error adding node. Stderr is: \n{output.stderr}"
    # Expecting format like:
    # Vega CLI v99.99.0+dev.49edc3a4.modified (49edc3a42d925130759b7e93d0111ef67aa2a1e3-modified)
    assert out.startswith("Vega CLI ")
    assert out.endswith("-modified)")
    assert "v99.99.0+dev" in out
    assert out.count(" ") == 3
    version_string = out.split(" ")[2]
    FUTURE_VERSION_TAG = version_string


@pytest.fixture(autouse=True)
def protocol_upgrade_set_up_tear_down(request):
    """Resets the network after every test"""
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    if start_version == FUTURE_VERSION_TAG:
        logging.info(f"Initial network in wrong state. Resetting.")
        network.Network.reset_network(reason=f"Resetting network as part of setup for {request.node.name}")
        version = nodes[0].statistics().app_version
        assert version != FUTURE_VERSION_TAG, f"Not running expected version at start of test! Running: {version}"
    yield
    try:
        nodes = network.Network.list_nodes(mode="validator")
        version = nodes[0].statistics().app_version
        assert version == start_version
    except Exception as e:
        logging.info(
            f"Resetting network, for future tests, network has changed version, or is otherwise unusable. Error was: {e}"
        )
        network.Network.reset_network(reason=f"Resetting network as part of teardown for {request.node.name}")
        networkMod.all_nodes_self_delegate(settings.context)


@pytest.fixture()
def asset(context):
    new_asset = astsMod.create_asset(context)
    return new_asset


@pytest.fixture()
def available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture()
def proposer(
    context,
    available_stakeholders,
    asset,
):
    prop = available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(asset)]
    networkMod.top_up_asset_balance(stakeholders=[prop], asset=a)
    return prop


@pytest.mark.network_infra
def test_protocol_upgrade_from_current_version_with_visor():
    """
    (0075-PLUP-011) Visor automatically upgrades validators to proposed version if required majority has been reached
    (0075-PLUP-028) An datanode API should be available to provide information on the upcoming confirmed proposal
    including total proposals/block details/versions
    """
    tag = FUTURE_VERSION_TAG

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )


@pytest.mark.network_infra
@pytest.mark.parametrize("offset", [0, 1])
def test_protocol_upgrade_wrt_snapshots(offset):
    """
    Protocol upgrade happens `offset` blocks after a normal snapshot is taken
    """
    tag = FUTURE_VERSION_TAG

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    upgrade_block_height, near_snapshot_height = get_upgrade_block_wrt_snapshot(offset)
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)

    # check datanode saw a snapshot at the upgrade height
    check_snapshot_at_block_height(upgrade_block_height)
    check_snapshot_at_block_height(near_snapshot_height)


@pytest.mark.network_infra
def test_protocol_upgrade_in_same_epoch(context):
    """
    (0075-PLUP-013) Propose an upgrade block which should result in a new network in the same epoch
    """
    # Need a longer epoch length for this test
    utils.reset_epoch(context, "2m")  # Longer epoch easier to work with for rewards.
    start_epoch = networkMod.getEpochData().epoch.seq

    tag = FUTURE_VERSION_TAG

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 20
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    # TODO: Enable this check one data node issue is fixed: https://github.com/vegaprotocol/vega/issues/6164
    utils.wait_for_block_height(upgrade_block_height + 1)
    assert start_epoch == networkMod.getEpochData().epoch.seq


@pytest.mark.full
def test_protocol_upgrade_rejection_invalid_tags():
    """
    (0075-PLUP-001) Validator proposes a protocol upgrade to an invalid tag (https://semver.org/) - should result in an error
    """
    node = network.Network.list_nodes(mode="validator")[0]
    future_upgrade_block = networkMod.get_api_statistics().statistics.block_height + 20
    with pytest.raises(Exception, match="invalid protocol version for upgrade received"):
        networkMod.submit_upgrade_proposal(node.get_vega_pub_key(), future_upgrade_block, "-1.0")
    with pytest.raises(Exception, match="invalid protocol version for upgrade received"):
        networkMod.submit_upgrade_proposal(node.get_vega_pub_key(), future_upgrade_block, "JUSTWORDSVERSION")
    # Confirm network still alive after block.
    utils.wait_for_block_height(future_upgrade_block + 1)


@pytest.mark.full
def test_protocol_upgrade_rejection_invalid_heights():
    """
    (0075-PLUP-002) Validator 2 proposes a protocol upgrade on a block height preceding the current block - should result in an error
    (0075-PLUP-006) Proposes a negative upgrade block
    (0075-PLUP-007) Proposes a 0 upgrade block
    """
    tag = FUTURE_VERSION_TAG
    node = network.Network.list_nodes(mode="validator")[0]
    past_upgrade_block_height = networkMod.get_api_statistics().statistics.block_height
    with pytest.raises(Exception, match="upgrade block earlier than current block height"):
        networkMod.submit_upgrade_proposal(node.get_vega_pub_key(), past_upgrade_block_height, tag)
    with pytest.raises(Exception, match="Value out of range: -1"):
        networkMod.submit_upgrade_proposal(node.get_vega_pub_key(), -1, tag)
    with pytest.raises(Exception, match="upgrade block out of range"):
        networkMod.submit_upgrade_proposal(node.get_vega_pub_key(), 0, tag)

    current_block = networkMod.get_api_statistics().statistics.block_height
    # Confirm blocks still being created
    utils.wait_for_block_height(current_block + 4)


# @pytest.mark.skip("Can't submit string in in field in protos.")
@pytest.mark.full
def test_reject_string_block_height():
    """
    (0075-PLUP-008) Proposes (string/other upgrade block)
    """
    version = FUTURE_VERSION_TAG
    node = network.Network.list_nodes(mode="validator")[0]
    block_height = "SOME TEXT"
    pubkey = node.get_vega_pub_key()

    with pytest.raises(
        Exception,
        match=re.escape(
            "Cannot set vega.commands.v1.ProtocolUpgradeProposal.upgrade_block_height to 'SOME TEXT': 'SOME TEXT' has type <class 'str'>, but expected one of: (<class 'int'>,) for field ProtocolUpgradeProposal.upgrade_block_height"
        ),
    ):
        logging.info(f"Submitting transaction for: {pubkey} to upgrade at block {block_height} to version {version}")
        submission = validator_cmd.ProtocolUpgradeProposal(upgrade_block_height=block_height, vega_release_tag=version)
        req = {"protocolUpgradeProposal": MessageToDict(submission, including_default_value_fields=True)}
        logging.info("ProtocolUpgradeProposal %s" % req)
        ruser = utils.inverse_trader_lookup(settings.get_context(), pubkey=pubkey)
        resp = walletsMod.wallet_sign_submit_txn_v2(settings.get_context(), ruser, req)


@pytest.mark.full
def test_reject_no_block_height():
    """
    (0075-PLUP-009) Proposes without supplying a block height
    """
    tag = FUTURE_VERSION_TAG
    node = network.Network.list_nodes(mode="validator")[0]
    submission = validator_cmd.ProtocolUpgradeProposal(vega_release_tag=tag)
    req = {"protocolUpgradeProposal": MessageToDict(submission, including_default_value_fields=True)}
    logging.info("ProtocolUpgradeProposal %s" % req)
    ruser = utils.inverse_trader_lookup(settings.get_context(), pubkey=node.get_vega_pub_key())
    resp = walletsMod.wallet_sign_submit_txn_v2(settings.get_context(), ruser, req)
    assert "error" in resp
    assert "upgrade block out of range" in resp


@pytest.mark.full
def test_protocol_downgrade_rejected():
    """
    (0075-PLUP-003) Propose and enact a version downgrade
    """
    tag = "v0.1.0"
    node = network.Network.list_nodes(mode="validator")[0]
    future_upgrade_block = networkMod.get_api_statistics().statistics.block_height + 20
    with pytest.raises(Exception, match="upgrade version is too old"):
        networkMod.submit_upgrade_proposal(node.get_vega_pub_key(), future_upgrade_block, tag)


@pytest.mark.network_infra
def test_proposal_counted_at_block_height(require_five_nodes):
    """
    (0075-PLUP-015) Counting proposal votes to check if required majority has been reached occurs when any proposed
    target block has been reached
    (0075-PLUP-017) Events are emitted for all proposals which fail to reach required majority when target block is
    reached
    """
    tag = FUTURE_VERSION_TAG

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    # Initially set up all nodes to propose the upgrade.
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    # Now change the block heights for each node, so that the upgrade should not happen.
    # Propose all at least one block above upgrade, so that we get new events, and can see the old one cancelled.
    profile = [
        {
            "pubkey": nodes[i].get_vega_pub_key(),
            "block_height": upgrade_block_height + i + 1,
            "version": tag,
        }
        for i in range(len(nodes))
    ]
    results = networkMod.submit_upgrade_proposal_for_nodes(profile=profile)
    # Check that we make it to the new block.
    utils.wait_for_block_height(upgrade_block_height + 10)
    for node in nodes:
        assert node.statistics().app_version == start_version

    # Check each of the nodes was removed from the original proposal
    for i in range(len(nodes)):
        # The tx associated with the new proposal is the one that removes it, but there will be two upgrade proposals
        # matching that tx, since it removes from the old and creates the new
        check_node_not_in_upgrade_proposal(
            nodes[i], tx_hash=results[i]["txHash"], block_height=upgrade_block_height, tag=tag, status=None
        )

    # Check each of the new proposals was rejected
    for i in range(len(nodes)):
        check_proposal_rejected(upgrade_block_height + i + 1, tag, approvers=[nodes[i].get_vega_pub_key()])


def check_node_not_in_upgrade_proposal(
    node, tx_hash, block_height, tag, status="PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING"
):
    """
    Checks that the provided node is not in the proposal with the given hash.
    """
    events = utils.scan_events(
        "BUS_EVENT_TYPE_PROTOCOL_UPGRADE_PROPOSAL",
        tx_hash=tx_hash,
        search_list=f'upgradeBlockHeight":"{block_height}","vegaReleaseTag":"{tag}"',
    )
    assert len(events) == 1
    event = json.loads(events[0])
    # TODO: Update based on https://github.com/vegaprotocol/vega/issues/6307 (May expect "Rejected" for the last node)
    if status:
        assert event["protocolUpgradeEvent"]["status"] == status
    if "approvers" in event["protocolUpgradeEvent"]:
        assert node.get_vega_pub_key() not in event["protocolUpgradeEvent"]["approvers"]


def check_proposal_rejected(block_height, tag, approvers=None):
    """
    Checks that there was an event rejecting the given proposal.

    approvers:       (optional), if provided, will assert that these approver pubkeys are in the rejected event.
    """
    # since we reset the network between tests, there is a chance that the upgrade block height will be the same as a previous tests
    # same as a previous tests and so we need to be sure we do not pick up events from old upgrade.
    # To distinguish we quickly grab the block-hash of the upgrade block from tendermint and use that in the scanning because this
    # should be the block-hash for when the rejection happened.

    details = tendermint.block_details(block_height)
    logging.info(f"found block details for height {block_height}: {details}")
    block_hash = details["block_id"]["hash"]

    events = utils.scan_events(
        "BUS_EVENT_TYPE_PROTOCOL_UPGRADE_PROPOSAL",
        search_list=[
            f'upgradeBlockHeight":"{block_height}","vegaReleaseTag":"{tag}"',
            f'"block":"{block_hash}"',
            "PROTOCOL_UPGRADE_PROPOSAL_STATUS_REJECTED",
        ],
    )
    assert len(events) == 1
    event = json.loads(events[0])
    assert event["protocolUpgradeEvent"]["status"] == "PROTOCOL_UPGRADE_PROPOSAL_STATUS_REJECTED"
    if approvers is not None:
        for approver in approvers:
            assert approver in event["protocolUpgradeEvent"]["approvers"]

    check_proposal_in_datanode(block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_REJECTED", approvers=approvers)


def check_proposal_in_datanode(block_height, tag, status, approvers=None):
    logging.info(f"looking for proposal at height {block_height}, tag: {tag}, status: {status}, approvers: {approvers}")
    upgrade_proposals = networkMod.get_api_protocol_upgrade()
    for p in upgrade_proposals:
        logging.info(f"considering: {p}")
        if int(p["upgradeBlockHeight"]) == block_height and p["vegaReleaseTag"] == tag:
            assert p["status"] == status, f"expected proposal to have status {status}, got {p['status']}"
            if approvers is not None:
                for approver in approvers:
                    assert approver in p["approvers"], f"expected {approver} as an approver but it was not, {approvers}"
            return

    assert False, f"unable to find expected proposal in datanode"


# @pytest.mark.skip("https://github.com/vegaprotocol/vega/issues/6164 & https://github.com/vegaprotocol/devops-infra/issues/1521")
@pytest.mark.network_infra
def test_all_validators_upgrade_when_not_all_vote():
    """
    (0075-PLUP-018) When majority reached during the process of upgrading, those validators which didnt propose will
    stop producing blocks
    (0075-PLUP-029)
    - A new release is made available, and is successfully deployed
    - Setup a network with 5 validators running version x
    - Have 4 validator submit request to upgrade to release >x at block height H
    - At the end of block height H a snapshot is taken and vega is stopped by the vegavisor
    - All nodes are starting from the snapshot of block 1000 and the network resumes with version >x
    """
    tag = FUTURE_VERSION_TAG
    upgrade_wait_blocks = 20

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for 4 out of 5 nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + upgrade_wait_blocks
    networkMod.submit_upgrade_proposal_for_nodes(nodes[:4], upgrade_block_height, tag)
    with pytest.raises((grpc.RpcError, grpc.FutureTimeoutError)):
        now = time.time()
        # Allow some time for the node to reach the upgrade block and shut down. Should be > 1 block/sec on average.
        while time.time() < now + upgrade_wait_blocks + 10:
            nodes[4].statistics()
            time.sleep(0.1)
        # TODO: Make test not use visor later, in which case, it should stop at this point. For now, visor should at
        # least auto shut down this node, since it should flag the upgrade as being ready.
        raise AssertionError("Node did not appear to stop producing blocks.")

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)

    # Check this node is responsive.
    assert network.Network.node_up(nodes[4], target_block_height=upgrade_block_height + 1)


# @pytest.mark.skip("https://github.com/vegaprotocol/devops-infra/issues/1521")
@pytest.mark.network_infra
def test_different_versions_same_block_height_no_upgrade(require_five_nodes):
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

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 20
    # Set up a profile where 3 nodes vote for normal tag, and 2 vote for other tag.
    profile = [
        {
            "pubkey": node.get_vega_pub_key(),
            "block_height": upgrade_block_height,
            "version": tag,
        }
        for node in nodes
    ]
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
def test_net_param_controls_votes_required(context, require_five_nodes):
    """
    (0075-PLUP-036) Changing `validators.vote.required` network parameter to a value above two thirds is respected.
    """
    governMod.param_change(context, keyChange="validators.vote.required", valChange="1")
    tag = FUTURE_VERSION_TAG

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 60
    # Set up a profile where 4 nodes vote for the upgrade. This upgrade should be rejected because we require 100%
    # agreement
    profile = [
        {
            "pubkey": node.get_vega_pub_key(),
            "block_height": upgrade_block_height,
            "version": tag,
        }
        for node in nodes[:4]
    ]
    networkMod.submit_upgrade_proposal_for_nodes(profile=profile)
    # Check that we make it to the new block.
    utils.wait_for_block_height(upgrade_block_height + 10)
    for node in nodes:
        assert node.statistics().app_version == start_version

    # Check the proposal was rejected for the 4 approvers.
    check_proposal_rejected(upgrade_block_height, tag, approvers=[node.get_vega_pub_key() for node in nodes[:4]])


@pytest.mark.network_infra
# Use "proposer" fixture here to ensure that there is already a stakeholder available for network parameter proposal
# when the test starts, otherwise, if the library code has to prepare the proposer at the point we ask for the param
# change too many blocks will pass before the param change is enacted, and the upgrade will succeed, which this test
# does not want.
def test_net_param_votes_required_checked_at_upgrade_block(context, proposer):
    """
    (0075-PLUP-037) The value of `validators.vote.required` is checked at upgrade block, i.e: vote on a proposal with
    all validators, then change the `validators.vote.required` net param before upgrade block, to a higher value, which
    would cause the upgrade to be rejected. Upgrade fails.
    """
    assert networkMod.return_network_param(key="validators.vote.required") == "0.67"
    tag = FUTURE_VERSION_TAG

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag
    assert len(nodes) == 5, "Expecting 5 nodes for this test"

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Need to allow sufficient time to propose the upgrade, and enact a network param proposal
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 80
    # Set up a profile where 4 nodes vote for the upgrade. This upgrade should be rejected because we require 100%
    # agreement
    profile = [
        {
            "pubkey": node.get_vega_pub_key(),
            "block_height": upgrade_block_height,
            "version": tag,
        }
        for node in nodes[:4]
    ]
    networkMod.submit_upgrade_proposal_for_nodes(profile=profile)

    # Enact the new net param
    governMod.param_change(context, keyChange="validators.vote.required", valChange="1")

    # Check that we make it to the new block.
    utils.wait_for_block_height(upgrade_block_height + 10)
    for node in nodes:
        assert node.statistics().app_version == start_version

    # Check the proposal was rejected for the 4 approvers.
    check_proposal_rejected(upgrade_block_height, tag, approvers=[node.get_vega_pub_key() for node in nodes[:4]])


@pytest.mark.network_infra
def test_only_last_vote_counted(context, require_five_nodes):
    """
    (0075-PLUP-021) If multiple proposals are submitted from a validator before the block heights are reached then only
    the last proposal is considered
    """
    # Initially vote
    tag = FUTURE_VERSION_TAG

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 60
    # Initially set up all nodes to propose the upgrade.
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    # Now change the block heights for two of the nodes. Check that no upgrade happens.
    profile = [
        {
            "pubkey": node.get_vega_pub_key(),
            "block_height": upgrade_block_height + 1,
            "version": tag,
        }
        for node in nodes[:2]
    ]

    results = networkMod.submit_upgrade_proposal_for_nodes(profile=profile)
    # Check that we make it to the new block.
    utils.wait_for_block_height(upgrade_block_height + 3)
    for node in nodes:
        assert node.statistics().app_version == start_version

    # Check each of the nodes was removed from the original proposal
    for i in range(len(nodes[:2])):
        # The tx associated with the new proposal is the one that removes it, but there will be two upgrade proposals
        # matching that tx, since it removes from the old and creates the new
        check_node_not_in_upgrade_proposal(
            nodes[i], tx_hash=results[i]["txHash"], block_height=upgrade_block_height, tag=tag, status=None
        )

    # Check each of the proposals was rejected
    check_proposal_rejected(upgrade_block_height, tag, approvers=[n.get_vega_pub_key() for n in nodes[2:]])
    check_proposal_rejected(upgrade_block_height + 1, tag, approvers=[n.get_vega_pub_key() for n in nodes[:2]])

    # Now do it the other way around and check the upgrade succeeds, send it two votes for a block
    # we expect to be rejected
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    profile = [
        {
            "pubkey": node.get_vega_pub_key(),
            "block_height": upgrade_block_height + 1,
            "version": tag,
        }
        for node in nodes[:2]
    ]
    networkMod.submit_upgrade_proposal_for_nodes(profile=profile)
    # now send in votes for a different block that will override the first
    results = networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    # check first proposal rejected
    check_proposal_in_datanode(upgrade_block_height + 1, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_REJECTED", approvers=[])
    for i in range(2):
        # The tx associated with the new proposal is the one that removes it, but there will be two upgrade proposals
        # matching that tx, since it removes from the old and creates the new
        check_node_not_in_upgrade_proposal(
            nodes[i], tx_hash=results[i]["txHash"], block_height=upgrade_block_height + 1, tag=tag, status=None
        )

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)


@pytest.mark.network_infra
def test_proposal_for_current_version_cancels_proposals():
    """
    (0075-PLUP-034) A proposal made to upgrade to the currently running version will retract previous proposals.
    i.e: System is running version V. Make a proposal for block height H and version V + 1 and vote with all validators.
    Before block height H, submit a new proposal for version V and any future block height, with all validators. Upgrade
    proposals are retracted, and upgrade does not take place.
    """
    tag = FUTURE_VERSION_TAG

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    # Initially set up all nodes to propose the upgrade.
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    # Now "cancel" for two nodes. Check that the upgrade does not take place, and that they are removed from the
    # list of proposers on the existing proposal.
    profile = [
        {
            "pubkey": node.get_vega_pub_key(),
            "block_height": upgrade_block_height,
            "version": start_version,
            "confirm_proposal": False,  # Proposal does not have its own event. Will just cause to leave the old one.
        }
        for node in nodes[:2]
    ]
    results = networkMod.submit_upgrade_proposal_for_nodes(profile=profile)
    for i in range(2):
        # The tx associated with the new proposal is the one that removes it, but should also be the one that removes
        # this approver from the old proposal
        tx_hash = results[i]["txHash"]
        check_node_not_in_upgrade_proposal(
            nodes[i], tx_hash=tx_hash, block_height=upgrade_block_height, tag=tag, status=None
        )
        evts = networkMod.find_protocol_upgrade_events(
            tx_hash, upgrade_block_height, start_version, timeout=time.time() + 1
        )
        assert len(evts) == 0
    # Confirm version hasn't changed.
    assert start_version == nodes[0].statistics().app_version


@pytest.mark.network_infra
def test_rejected_proposal_does_not_override_valid_proposal():
    """
    (0075-PLUP-035) Rejected proposals do not overwrite previous valid upgrade proposals.
    """
    tag = FUTURE_VERSION_TAG

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    past_upgrade_block_height = networkMod.get_api_statistics().statistics.block_height
    upgrade_block_height = past_upgrade_block_height + 40
    # Initially set up 4 nodes to propose the upgrade. 4 nodes because 1 node would tank the upgrade if it submitted
    # another valid (different) proposal
    networkMod.submit_upgrade_proposal_for_nodes(nodes[:4], upgrade_block_height, tag)

    # Now submit the invalid block
    with pytest.raises(Exception, match="upgrade block earlier than current block height"):
        networkMod.submit_upgrade_proposal(nodes[0].get_vega_pub_key(), past_upgrade_block_height, tag)
    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)


@pytest.mark.network_infra
def test_protocol_upgrade_from_ersatz_or_non_validator_rejected(context, new_node_generator, trader):
    """
    0075-PLUP-004 Non-validator attempts to propose upgrade
    0075-PLUP-005 Ersatz validator attempts to propose upgrade
    """
    tag = FUTURE_VERSION_TAG

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag

    # spin up and announce a new nodes and make it ersatz
    new_node_details = new_node_generator()
    ersatz_node = new_node_details["network_node"]
    new_node_details["id"] = utils.announce_node_to_pending(
        ersatz_node, ersatz_node.get_vega_pub_key(), ersatz_node.get_index()
    )
    networkMod.self_delegate(context, new_node_details["id"], 1)

    # wait until we have the configuration we expect
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(5, 1, 0)

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    past_upgrade_block_height = networkMod.get_api_statistics().statistics.block_height
    upgrade_block_height = past_upgrade_block_height + 40
    # Initially set up 3 nodes to propose the upgrade. 3 nodes because 1 more valid vote would cause the upgrade to
    # succeed.
    networkMod.submit_upgrade_proposal_for_nodes(nodes[:3], upgrade_block_height, tag)
    # Now attempt with the ersatz machine.
    with pytest.raises(Exception, match="only tendermint validator can propose a protocol upgrade"):
        networkMod.submit_upgrade_proposal_for_nodes([ersatz_node], upgrade_block_height, tag)
    # Now try a non-validator
    non_valid = network.Network.list_nodes(mode="full")[0]
    # First, confirm that vegacapsule does not include wallet info for non-validators, which proves we can use any
    # pub key for this test. If this changes in the future, we'll want to use this instead.
    with pytest.raises(KeyError, match="NodeWalletInfo"):
        networkMod.submit_upgrade_proposal_for_nodes([non_valid], upgrade_block_height, tag)
    with pytest.raises(Exception, match="node signature not sent by validator"):
        networkMod.submit_upgrade_proposal(utils.trader_lookup(trader), upgrade_block_height, tag)
    utils.wait_for_block_height(upgrade_block_height + 1)
    check_proposal_rejected(upgrade_block_height, tag)


@pytest.mark.network_infra
def test_protocol_upgrade_only_consensus_nodes_required(context, new_node_generator):
    """
    0075-PLUP-016 Only proposals from validators participating in consensus are counted when any proposed target block has been reached.

    Note: we check in other tests that ersatz nodes can't vote for an upgrade, this test checks that an ersatz isn't *required* to
    vote for an upgrade. Because that would be silly, if they need to vote, but can't.
    """
    tag = FUTURE_VERSION_TAG

    # set network parameter so all *eligible nodes* must vote for it to happen
    governMod.param_change(context, keyChange="validators.vote.required", valChange="1")

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag

    # spin up and announce a new nodes and make it ersatz
    new_node_details = new_node_generator()
    new_node = new_node_details["network_node"]
    new_node_details["id"] = utils.announce_node_to_pending(new_node, new_node.get_vega_pub_key(), new_node.get_index())
    networkMod.self_delegate(context, new_node_details["id"], 1)
    utils.pause_until_new_epoch()
    utils.wait_for_node_types(5, 1, 0)

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # work out an upgrade height
    past_upgrade_block_height = networkMod.get_api_statistics().statistics.block_height
    upgrade_block_height = past_upgrade_block_height + 40

    # all consensus validators have voted, check that the upgrade has happened
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)
    utils.wait_for_block_height(upgrade_block_height + 1)


@pytest.mark.network_infra
def test_protocol_upgrade_new_nodes_can_vote(context, new_node_generator):
    """
    0075-PLUP-023 Post a validator becoming a consensus-participating validator they should be
    immediately allowed to propose an upgrade and be included in the overall total count
    """
    tag = FUTURE_VERSION_TAG

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag

    # create a slot for a 6th validator
    governMod.param_change(context, keyChange="network.validators.tendermint.number", valChange="6")

    # spin up and announce a new nodes
    new_node_details = new_node_generator()
    new_node = new_node_details["network_node"]
    new_node_details["id"] = utils.announce_node_to_pending(new_node, new_node.get_vega_pub_key(), new_node.get_index())

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # self delegate so that it'll get promoted to tendermint
    networkMod.self_delegate(context, new_node_details["id"], 1)
    utils.wait_for_node_types(6, 0, 0)

    # send upgrade proposal from 4 of the original validators and the new tendermint validator since
    # n_nodes * validators.vote.required = 6 * 0.67 = 4.02 so we need 5 votes for a proposal to pass
    # and if the new nodes vote wasn't working properly the upgrade wouldn't happen
    logging.info(f"voting for upgrade with new node: {new_node.get_node_id()}")
    voting_nodes = nodes[:4] + [new_node]
    past_upgrade_block_height = networkMod.get_api_statistics().statistics.block_height
    upgrade_block_height = past_upgrade_block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(voting_nodes, upgrade_block_height, tag)

    # check the upgrade happened as expected and the new node was an approver
    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)
    utils.wait_for_block_height(upgrade_block_height + 1)
    check_proposal_in_datanode(
        upgrade_block_height,
        tag,
        "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED",
        [n.get_vega_pub_key() for n in voting_nodes],
    )


@pytest.mark.network_infra
def test_protocol_upgrade_promotions_demotions(context, new_node_generator):
    """
    0075-PLUP-024 Ensure that required majority is not met when enough validators join between validator proposals and target block
    0075-PLUP-020 Propose with a validator which is moved to Ersatz by the time the upgrade is enacted.
    """
    tag = FUTURE_VERSION_TAG

    # we have likely come from a fresh network restart so set stake holders so that we don't spend time on it
    # at the point where time matters
    networkMod.stakeholders(context)

    # 4/5 nodes voting gives a majority of 0.8, 4/6 gives a majority of 0.66666 so we pick a requirement
    # thats in the middle
    governMod.param_change(context, keyChange="validators.vote.required", valChange="0.725")

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag

    new_nodes = []
    for _ in range(0, 2):
        n = new_node_generator()["network_node"]
        utils.announce_node_to_pending(n, n.get_vega_pub_key(), n.get_index())
        networkMod.self_delegate(context, n.get_node_id(), 1)
        new_nodes.append(n)

    utils.wait_for_node_types(5, 2, 0)

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # set an upgrade block and propose the vote by only 4/5 consensus validators
    logging.info("proposing an upgrade with 4/5 of the current nodes...")
    past_upgrade_block_height = networkMod.get_api_statistics().statistics.block_height
    upgrade_block_height = past_upgrade_block_height + 80
    networkMod.submit_upgrade_proposal_for_nodes(nodes[:4], upgrade_block_height, tag)

    # change network parameter to allow new node to be promoted
    logging.info(f"promoting a 6th consensus node that will not vote for the upgrade...")
    governMod.param_change(context, keyChange="network.validators.tendermint.number", valChange="6")
    utils.wait_for_node_types(6, 1, 0)
    assert (
        networkMod.get_api_statistics().statistics.block_height < upgrade_block_height
    ), f"upgrade occurred before we could get ready"

    # check that the upgrade does not happen because the 6th consensus node pushed us under threshold
    logging.info("0075-PLUP-024 checking that promotion did not occur...")
    utils.wait_for_block_height(upgrade_block_height + 10)
    check_proposal_rejected(upgrade_block_height, tag, approvers=[node.get_vega_pub_key() for node in nodes[:4]])

    # propose another upgrade with the 6th node now also voting
    logging.info("proposing a new upgrade including the new node...")
    past_upgrade_block_height = networkMod.get_api_statistics().statistics.block_height
    upgrade_block_height = past_upgrade_block_height + 80
    voting_nodes = nodes[:4] + [new_nodes[0]]
    networkMod.submit_upgrade_proposal_for_nodes(voting_nodes, upgrade_block_height, tag)

    # undelegating from the 6th node so it is demoted and replaced
    logging.info("forcing the new node to be demoted and replaced with another new node...")
    staked = networkMod.get_node_details(node=new_nodes[0].get_node_id())["stakedByOperator"]
    networkMod.self_undelegate(context, new_nodes[0].get_node_id(), staked, already_scaled=True)
    assert (
        networkMod.get_api_statistics().statistics.block_height < upgrade_block_height
    ), f"upgrade occurred before we could get ready"
    utils.pause_until_new_epoch()
    tm, ez, _ = utils.wait_for_node_types(6, 1, 0)
    assert new_nodes[1].get_node_id() in {n["id"] for n in tm}
    assert new_nodes[0].get_node_id() in {n["id"] for n in ez}

    # check that the upgrade does not happen because we're a vote down after the demotion
    logging.info("0075-PLUP-020 checking that promotion did not occur...")
    utils.wait_for_block_height(upgrade_block_height + 10)
    check_proposal_rejected(upgrade_block_height, tag, approvers=[node.get_vega_pub_key() for node in voting_nodes])


@pytest.mark.network_infra
def test_proposals_stored_in_snapshot(context, new_node_generator):
    """
    0075-PLUP-025 Node starting from snapshot which has a proposal at a given block, ensure during replay
    when the block height is reached a new version is loaded and also post load an upgrade takes place at target block.
    """
    tag = FUTURE_VERSION_TAG

    # Make sure we're on the right version for the test
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag

    # this node will be stopped and restored from a snapshot between the upgrade votes being accepted
    # and the upgrade proposal block
    new_node = new_node_generator()["network_node"]
    new_node.wait_until_ready()

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    snapshot_interval = int(networkMod.return_network_param("snapshot.interval.length"))
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + max(2 * snapshot_interval, 40)
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    # wait for next snapshot then stop the node
    snapshot_block = utils.wait_for_new_snapshot()
    new_node.stop()
    assert (
        snapshot_block < upgrade_block_height
    ), f"test was too slow, next snapshot: {snapshot_block}, protocol upgrade: {upgrade_block_height} < {snapshot_block}"
    assert (
        int(networkMod.get_api_statistics().statistics.block_height) < upgrade_block_height
    ), f"test was too slow, node stopped after protocol upgrade"

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag, nodes_to_check=nodes)
    new_node.start(snapshot="local", height=snapshot_block)

    # wait until its caught up then check its version is the new one
    new_node.wait_until_ready()
    stats = new_node.statistics()
    assert (
        stats.app_version == tag
    ), f"node started from pre-upgrade snapshot did not upgrade, app_version: {stats.app_version}, release tag: {tag}"


@pytest.mark.network_infra
def test_proposals_not_stored_in_checkpoint(context):
    """
    (0075-PLUP-026) Validator proposals should not be stored in the checkpoints and restored into the network
    (0075-PLUP-027) Upgrade will not occur after a post checkpoint restore until new proposals are made and block height
    reached
    """
    tag = FUTURE_VERSION_TAG

    # First thing we need to do, is reboot this network. We want to schedule a protocol upgrade, restart from
    # checkpoint, and then make sure that a) we can't see the upgrade listed anywhere, and b) no upgrade takes place
    # at the block height it was supposed to take place. However, since checkpoints reset to block 0, really we want
    # a clean network with block height near zero when the test starts to avoid waiting forever...
    network.Network.reset_network()
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version

    # Let's go for a short checkpoint creation time, so that we can definitely restart again before the upgrade block
    if not governMod.network_param_equals("network.checkpoint.timeElapsedBetweenCheckpoints", "10s"):
        governMod.param_change(context, "network.checkpoint.timeElapsedBetweenCheckpoints", "10s")

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    # Initially set up all nodes to propose the upgrade.
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    networkMod.check_protocol_upgrade_proposal_in_data_node(
        block_height=upgrade_block_height, approvers=nodes, tag=tag, status="PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING"
    )

    network.Network.restart_network_from_checkpoint()

    # Ask VC to prep the directories for upgrade, so that the upgrade could be successful if the vote passed.
    # Note that we have to do this after the checkpoint restart otherwise visor will start the network with
    # wipe-on-startup=false for the postgres databases, and we'll keep chain data from the old chain around
    # like the chainid
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    logging.info(f"Waiting to reach original planned upgrade block height post checkpoint restore")
    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)
    for node in nodes:
        assert node.statistics().app_version == start_version
    assert len(networkMod.list_protocol_upgrade_proposals()) == 0, (
        f"Found upgrade proposals in data node after " f"checkpoint restore."
    )

    # Now check that an upgrade can actually take place still
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 20
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)


@pytest.mark.network_infra
def test_end_of_epoch_processes_after_protocol_upgrade(context):
    """
    0075-PLUP-014 Ensure end of epoch processes still run after restore e.g reward calculation and distributions
    """
    tag = FUTURE_VERSION_TAG

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    transfer_amount = 1 * 10**18
    transfer_cost = 1001 * 10**15  # 0.001 fee on top of trade.

    # Set up a user which can fund the transfer.
    traders = marketsTrading.traders(context, count=2, trader_type="lnl_rewards", asset_to_deposit=None)
    trader0_pubkey = context["pubkeys"][traders[0]]
    trader1_pubkey = context["pubkeys"][traders[1]]
    # And some users which have stake delegated, so that they can earn rewards.
    delegators = networkMod.delegate_stake_for_default_proposers()

    # Set up an account which does a recurring transfer to the global reward account
    balance = networkMod.deposit_vega_in_pubkey(trader0_pubkey, tokens=1000, wait_for_balance=True)

    # set up a trade with funds to deposit into the global rewards account as a one-off transfer
    rewardMod.setup_rewards_trader()

    # Longer epoch easier to work with for rewards. Chose 60 seconds so that one epoch is likely to pass before
    # upgrade, and one afterwards.
    utils.reset_epoch(context, "60s")
    start_epoch = networkMod.getEpochData().epoch.seq

    # set up events that will happen at the end of an epoch, which will be post protocol-upgrade

    # 1) Rewards distribution:
    # a one-off-transfer into the rewards account, which will then get distributed at the end of an epoch
    rewardMod.fund_global_reward_account(context=context, token_amount=100)

    # 2) Recurring transfer
    # setup a recurring transfer between two traders that will be executed at the end of the epoch
    accountsMod.check_account_balances([traders[0], traders[1]], start_balances=[balance, "0"], asset=vega_asset_id)
    t = transferMod.Transfers(
        transfer_submitter=traders[0],
        transfer_to_account=trader1_pubkey,
        transfer_to_account_type="General",
        transfer_asset=vega_asset_id,
        transfer_amount=str(transfer_amount),
    )
    transfer = t.transfer_recurring(transfer_start_epoch=start_epoch)

    # 3) A change the network topology
    # change network parameters such that 5 TM -> 4 TM, 1 EZ at the next epoch
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="4")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="4")
    utils.wait_for_node_types(5, 0, 0)  # just check no change happens immeditately

    # Choose a block height which stands a strong chance of being in the current epoch. We can check it later
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 30
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    epoch_before = networkMod.getEpochData().epoch.seq
    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)
    epoch_after = networkMod.getEpochData().epoch.seq
    logging.info(f"Epoch before was {epoch_before}")
    logging.info(f"Now it's {epoch_after}")
    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)

    epoch_num = get_last_epoch_before_upgrade(upgrade_block=upgrade_block_height)
    assert epoch_num == start_epoch - 1, f"Test took too long to arrange the upgrade. Epoch already passed."

    utils.wait_for_epoch(start_epoch + 1)

    # 1) check rewards got paid
    logging.info(f"delegators {delegators}")
    delegator_pubkeys = [context["pubkeys"][d] for d in delegators]
    logging.info(f"delegators pubkeys {delegator_pubkeys}")
    reward_parties = [n["pubKey"] for n in networkMod.get_node_details()] + delegator_pubkeys
    for pubkey in reward_parties:
        assert rewardMod.assert_reward_received(party_id=pubkey, epoch_seq=start_epoch) > 0

    # 2) check the recurring transfer happened by checking a balance reduction in the from-account
    accountsMod.check_account_balances(
        [traders[0], traders[1]],
        start_balances=[balance, "0"],
        diff=[-transfer_cost, transfer_amount],
        asset=vega_asset_id,
        wait=60,
    )

    # 3) check that the node topology changed as expected
    utils.wait_for_node_types(4, 1, 0)  # just check no change happens immediately


def get_last_epoch_before_upgrade(upgrade_block):
    # We need to work out which epoch last ended before the upgrade, which we can't necessarily know beforehand, since
    # blocks are not determinate length.
    # Then we know how many sets of rewards we're checking for to make sure the next payout happens.
    epoch_events = utils.scan_events(
        "BUS_EVENT_TYPE_EPOCH_UPDATE", tmout=time.time() + 0.1
    )  # By default this function will wait for 10 seconds)
    assert len(epoch_events) > 0
    last_epoch_before_upgrade = 0
    last_epoch_block = 0

    # for some reason the eventscanner is picking up all epochs for the entire test run
    # we we'll iterate through these epochs backwards to make sure we get the most recent ones
    logging.info(f"looking for the last epoch that ended before block: {upgrade_block}")
    for epoch in reversed(epoch_events):
        e_json = json.loads(epoch)
        epoch_block = int(e_json["id"].split("-")[0])
        epoch_num = int(e_json["epochEvent"]["seq"])
        logging.info(f"considering: {e_json}")

        # ignore start epoch events because we are looking for the last one that *ended* before the upgrade
        if e_json["epochEvent"]["action"] == "EPOCH_ACTION_START":
            continue

        if epoch_block <= upgrade_block:
            last_epoch_block = epoch_block
            last_epoch_before_upgrade = epoch_num
            break

    assert last_epoch_before_upgrade > 0
    assert last_epoch_block > 0
    return last_epoch_before_upgrade


def get_upgrade_block_wrt_snapshot(offset):
    """
    Work out when the next snapshot will be taken and return a block height that is
    next_snapshot += offset, to be used as a protocol upgrade block
    """

    # a block some time in the future
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40

    # get information about snapshot frequency and the last one
    snapshot_interval = int(networkMod.return_network_param("snapshot.interval.length"))
    last_snapshot = max([int(s["blockHeight"]) for s in networkMod.get_api_core_snapshots()])
    logging.info(f"snapshot_interval: {snapshot_interval}, last snapshot: {last_snapshot}")

    next_snapshot = last_snapshot + snapshot_interval
    if next_snapshot < upgrade_block_height:
        logging.info(f"next snapshot is too soon, adding another interval")
        next_snapshot += snapshot_interval

    upgrade_block_height = next_snapshot + offset
    logging.info(f"protocol upgrade block will be {upgrade_block_height}")
    return upgrade_block_height, next_snapshot


def check_snapshot_at_block_height(height):
    """
    Check after a protocol upgrade that both the core node and the datanode took snapshots at
    the procotol upgrade height
    """

    # core's turn
    snapshots = networkMod.get_api_core_snapshots()
    assert height in [
        int(s["blockHeight"]) for s in snapshots
    ], f"expected core snapshot at height {height}, but only took snapshots at {snapshots}"

    # datanode's turn
    full_node = network.Network.list_nodes(mode="full")[0]
    history_segments = network.vega_commands.datanode_decentralised_history_list_history_segments(
        node_home=full_node.get_datanode_home()
    )

    assert (
        "to " + str(height) + "," in history_segments
    ), f"expected datanode snapshot at height {height}, but only took snapshots at {history_segments}"


@pytest.fixture()
def order_profile_dict(market, traders):
    return [
        {
            "market": market,
            "side": "Buy",
            "price": "900",
            "trader": traders[0],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market,
            "side": "Buy",
            "price": "950",
            "trader": traders[1],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market,
            "side": "Sell",
            "price": "950",
            "trader": traders[2],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market,
            "side": "Sell",
            "price": "1000",
            "trader": traders[3],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
    ]


@pytest.mark.network_infra
def test_markets_exist_after_protocol_upgrade(context, proposer, market, traders, trader, order_profile_dict):
    """
    0075-PLUP-038 An open market with active orders which is available prior to upgrade, is still available, active, and can be traded on, post-upgrade.
    0075-PLUP-042 Trader balances available prior to upgrade is still available post upgrade.
    """
    tag = FUTURE_VERSION_TAG

    # PLUP-038 - Markets and orders
    # Submit some orders before and after upgrade to prove 1: Existing orders persist, 2: Can place new orders.
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")

    # Change epoch length first, so that new rewards won't interfere with account balances
    utils.reset_epoch(context, epoch_len="120s")
    epoch_before = networkMod.get_api_epoch_data()["seq"]
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    accounts_before = accountsMod.get_api_accounts()["accounts"]

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )
    market_after = marketsTrading.get_market(marketId=market)
    assert market_after
    assert market_after["state"] == "STATE_ACTIVE"
    assert market_after["tradingMode"] == "TRADING_MODE_CONTINUOUS"
    active_orders = 0
    for order in orders:
        status = ordersMod.Get_Order_ByRef(order[0])["status"]
        assert status in ["STATUS_FILLED", "STATUS_ACTIVE"]
        if status == "STATUS_ACTIVE":
            active_orders += 1
    assert active_orders == 2, "Orders on market no longer active."

    mismatches = []
    accounts_after = accountsMod.get_api_accounts()["accounts"]
    for account_before in accounts_before:
        party = account_before["owner"]
        type = account_before["type"]
        market = account_before["marketId"]
        asset = account_before["asset"]
        account_after = [
            a
            for a in accounts_after
            if a["owner"] == party and a["type"] == type and a["marketId"] == market and a["asset"] == asset
        ]
        assert len(account_after) == 1, f"Could not find {account_before} in {accounts_after}"
        account_after = account_after[0]
        if lnlMod.json_compare(account_before, account_after):
            mismatches.append(account_before)
            logging.info(f"f{account_before} did not match {account_after}")
    epoch_after = networkMod.get_api_epoch_data()["seq"]
    logging.info(f"Epoch before/after = {epoch_before}, {epoch_after}")
    assert not mismatches, f"{mismatches} were not as expected."

    # Now attempt some more orders.
    new_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)


@pytest.mark.network_infra
def test_active_and_pending_delegations_persist(context):
    """
    0075-PLUP-039 Stake available prior to upgrade is still available post upgrade.
    0075-PLUP-040 Active and pending delegations made prior to upgrade are still active post upgrade.
    """
    tag = FUTURE_VERSION_TAG

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")

    # Set up two proposers to have some delegation now.
    stakeholder_profile = ("valid_proposer", 3, int(governMod.token_threshold()))
    proposers = [r[0] for r in networkMod.stakeholders(context, stakeholder_type=stakeholder_profile)]
    networkMod.ensure_available_stake_and_undelegated(proposers)
    min_stake_for_proposals = int(context[network_params]["spam.protection.delegation.min.tokens"])
    delegation_profile = [(0, 0, min_stake_for_proposals), (1, 1, min_stake_for_proposals)]
    networkMod.pool_delegations(context, delegation_profile, proposers)

    # Retrieve all delegations so that we can compare later, to satisfy PLUP-40.
    deles_before_pending = networkMod.get_api_delegations()["delegations"]

    # Run with a slightly longer epoch to ensure there is time to start the upgrade before the delegation becomes
    # active
    utils.reset_epoch(context, "60s")

    # delegate for the third one, so that we have a pending delegation change.
    epoch = networkMod.get_api_epoch_data()["seq"]
    deles_before_pending = networkMod.get_api_delegations()["delegations"]
    networkMod.submit_delegation_trx(
        context,
        trader=proposers[2],
        node_id=nodes[0].get_node_id(),
        amount=min_stake_for_proposals,
        confirm_delegation=False,
    )
    networkMod.wait_for_delegation(
        context,
        pubkey=utils.trader_lookup(proposers[2]),
        node_id=nodes[0].get_node_id(),
        amount=min_stake_for_proposals,
        epoch_seq=str(int(epoch) + 1),
    )

    # Retrieve all delegations so that we can compare later, to satisfy PLUP-40.
    deles_before = networkMod.get_api_delegations()["delegations"]
    assert len(deles_before) == len(deles_before_pending) + 1

    # PLUP-039 - Stake linkings
    linkings_before = networkMod.get_all_stake_linkings_from_core()[0]["partiesStake"]

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)
    epoch_num = get_last_epoch_before_upgrade(upgrade_block=upgrade_block_height)
    assert epoch_num == int(epoch) - 1, f"Test took too long to arrange the upgrade. Epoch already passed."
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )
    # Explicitly request for the next epoch in case more time passed, to make sure it applied correctly on the
    # expected epoch
    deles_after = networkMod.get_api_delegations(epoch_seq=str(int(epoch) + 1))["delegations"]
    assert not lnlMod.json_compare(deles_before, deles_after), "Missing delegations after upgrade."

    # Check stake linkings
    # PLUP-039 - Stake linkings
    linkings_after = networkMod.get_all_stake_linkings_from_core()[0]["partiesStake"]
    assert len(linkings_before) == len(
        linkings_after
    ), f"Stake linking mismatch: {linkings_before} not equal to {linkings_after}"
    for p_link_before in linkings_before:
        party = p_link_before["party"]
        p_link_after = [l for l in linkings_after if l["party"] == party][0]
        assert not lnlMod.json_compare(p_link_before, p_link_after)


@pytest.mark.network_infra
def test_pending_and_active_assets_available_after_upgrade(context, traders, proposer):
    """
    0075-PLUP-043 Pending and active assets available prior to upgrade is still available post upgrade.
    """
    tag = FUTURE_VERSION_TAG

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")

    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)

    # First asset is fully declared.
    erc20_asset_1 = governMod.ERC20Asset(
        name="Test Asset",
        sym="TEST",
        contract_address=None,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=18,
    )
    # Create the token in ganache
    erc20_asset_1.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset_1.propose(proposer)
    erc20_asset_1.list_asset()

    # Second asset is currently unlisted.
    # First asset is fully declared.
    erc20_asset_2 = governMod.ERC20Asset(
        name="Test Asset",
        sym="TEST",
        contract_address=None,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=18,
    )
    # Create the token in ganache
    erc20_asset_2.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset_2.propose(proposer)

    assets_before = astsMod.get_api_assets()["assets"]

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )
    assets_after = astsMod.get_api_assets()["assets"]
    assert not lnlMod.json_compare(assets_before, assets_after)

    # Check we can still list this asset afterwards.
    erc20_asset_2.list_asset()


@pytest.mark.network_infra
def test_proposals_can_span_upgrade(context, proposer, traders, order_profile_dict):
    """
    0075-PLUP-044 Network parameter, market and asset proposals can span a protocol upgrade.
    """
    tag = FUTURE_VERSION_TAG

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")

    # Start network proposal
    # Pick a param. Ensure it is not already set to the value we wish to change it to.
    assert not governMod.network_param_equals("market.fee.factors.infrastructureFee", "0.75")
    np_prop = governMod.NetworkParam(
        context,
        keyChange="market.fee.factors.infrastructureFee",
        valChange="0.75",
        closeTimeOffset=90,
        enactTimeOffset=91,
    )
    np_prop.propose(proposer, state="Open")
    # Have to vote ourselves, to make sure it will succeed later.
    np_prop.vote()
    # Same for a market
    m_prop = governMod.Market(context, proposer, closeTimeOffset=90, enactTimeOffset=91)
    m_prop.propose(proposer, state="Open")
    m_prop.vote()
    # And asset. Use a proper ERC20 asset, to make sure we can list later.
    erc20_asset = astsMod.create_unlisted_asset()
    erc20_asset.propose(proposer, state="Open", closeTimeOffSec=90, enactTimeOffSec=91)
    a_prop = erc20_asset.current_proposal
    a_prop.vote()

    # Now upgrade.
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )

    # Check the proposals were enacted.
    governMod.wait_for_proposal_state(np_prop.id, state="STATE_ENACTED", wait=90)
    governMod.wait_for_proposal_state(m_prop.id, state="STATE_ENACTED", wait=90)
    assert marketsTrading.get_market(m_prop.id)
    governMod.wait_for_proposal_state(a_prop.id, state="STATE_ENACTED", wait=90)
    assert astsMod.get_asset_by_id(a_prop.id)

    # Confirm net param value.
    governMod.check_network_param("market.fee.factors.infrastructureFee", "0.75")

    # Trade on the market to prove it's all fine - open state no LP yet
    LiquidityProvider(market_id=m_prop.id).submit_sla()

    ordersMod.reset_market(context, m_prop.id)
    new_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # Check we use the new asset. i.e: Deposit asset, create a market, and trade.
    erc20_asset.list_asset()
    trader_deposit = 100000
    trader1_pubkey = context["pubkeys"][traders[0]]
    trader2_pubkey = context["pubkeys"][traders[1]]
    proposer_deposit = 10000000
    proposer_pubkey = context["pubkeys"][proposer]
    deposit_profile = [
        {"pubKey": trader1_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": trader_deposit},
        {"pubKey": trader2_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": trader_deposit},
        {"pubKey": proposer_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": proposer_deposit},
    ]
    astsMod.deposit_assets_by_profile(deposit_profile)
    market = governMod.Market(context, proposer=proposer, assetId=erc20_asset.vega_asset_id, sla_provider=proposer)
    market.propose(proposer, state="Enacted")
    # Put in enough orders to cause the market to leave opening auction and produce one trade.
    balances = accountsMod.get_balances(traders[0:2], asset=erc20_asset.vega_asset_id, market=market.id)
    order_profile_dict = [
        {"market": market.id, "size": 1, "price": 1000, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 1, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 1000, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 10000, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    # Wait for one of the orders to fill so that the balances have stabilised for the withdraw call.
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_FILLED")


def get_non_visor_n_node_network(n):
    vc_config = VCConfig(settings.DEFAULT_HCL_FILE)
    vc_config.set_node_type_count(node_type="validators", count=n)
    path = vc_config.save()
    network.Network.reset_network(config=path, reason="Starting three node network for test.")


@pytest.mark.network_infra
def test_validator_restarts_with_wrong_version(context):
    """
    0075-PLUP-030 Upgrade takes place at block N. Restart with a number of validators whose voting power is <= two
    thirds. Restart one more validator whose voting power would take the total voting power >= two thirds, with an
    incorrect version. Consensus is not achieved. Now restart that validator with the correct version. Consensus is
    achieved.
    0075-PLUP-045 Arrange a network where n nodes are required for consensus, and at least n+1 nodes in the network.
    Schedule a protocol upgrade where n-1 nodes automatically start on the new version after upgrade, i.e: No consensus
    after upgrade. Start the (n+1)th node and consensus is achieved. For the nth node, clear vega and tm, and restart
    the node using state-sync snapshots at the upgrade block height. All nodes produce blocks.
    """
    # Make sure we're running the correct network, with current version
    get_non_visor_n_node_network(4)

    # Submit upgrade proposal
    tag = FUTURE_VERSION_TAG

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    data_node = network.Network.list_nodes(mode="full")[0]
    all_nodes = nodes + [data_node]
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    utils.wait_for_block_height(
        upgrade_block_height,
    )

    # Confirm no blocks are still being generated, i.e: That processing stops.
    # Super rare case where sleep isn't so bad, since we genuinely want to allow *time* to prove no further processing
    # is happening.
    time.sleep(5)
    for node in all_nodes:
        assert node.statistics().block_height == upgrade_block_height

    # Now manually stop to do the upgrade
    for node in all_nodes:
        node.stop()

    # Start two of them (plus the data node) on the correct binary
    for node in nodes[:2]:
        node.start(vega_binary_path=VEGA_FUTURE_VERSION_BINARY_PATH, snapshot="local", height=upgrade_block_height)

    # Confirm that no increasing block height. First check they've finished loading snapshot
    for node in nodes[:2]:
        # We'll immediately start work on the next block, so check we reach that point
        network.Network.wait_for_node_up(node, target_block_height=upgrade_block_height)

    # Then give them a couple seconds, during which time they *could* be producing blocks if things are broken
    time.sleep(5)

    for node in nodes[:2]:
        assert node.statistics().block_height == upgrade_block_height + 1, "Nodes should not be producing new blocks"

    # Start the data node. Manually tell it not to wipe history (i.e: Do a PUp case).
    set_data_node_upgrade_config(data_node, upgrade_block_height)
    data_node.start(vega_binary_path=VEGA_FUTURE_VERSION_BINARY_PATH, snapshot="local", height=upgrade_block_height)

    # Start node 3 with the wrong (old) version.
    nodes[2].start(snapshot="local", height=upgrade_block_height)
    # Then give them a couple seconds, during which time they *could* be producing blocks if things are broken, but
    # expect them all to be stuck trying to produce the first block post upgrade.
    time.sleep(5)
    for node in nodes[:3]:
        assert node.statistics().block_height == upgrade_block_height + 1, "Nodes should not be producing new blocks"

    # Now that failed, let's get the network working. Start node 4, with the correct version, upgrade should succeed
    # and consensus achieved.
    nodes[3].start(vega_binary_path=VEGA_FUTURE_VERSION_BINARY_PATH, snapshot="local", height=upgrade_block_height)

    # Assert the upgrade now succeeds.
    networkMod.wait_for_upgrade(
        upgrade_block_height=upgrade_block_height, release_tag=tag, nodes_to_check=nodes[:2] + [nodes[-1]]
    )

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 5)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )

    # Stop node 3 and try again with the correct binary. Clean now-corrupt dirs and use state-sync snapshot to recover.
    nodes[2].stop()
    nodes[2].clean()
    nodes[2].start(vega_binary_path=VEGA_FUTURE_VERSION_BINARY_PATH, snapshot="statesync", height=upgrade_block_height)

    nodes[2].wait_until_ready()  # Check it reaches the target block height


def set_data_node_upgrade_config(data_node, upgrade_block_height):
    """Sets data node upgrade config so that it will load from a snapshot at the given upgrade_block_height, using
    existing history."""
    vega_config = data_node.read_vega_config()
    vega_config["Snapshot"]["StartHeight"] = upgrade_block_height
    data_node.write_vega_config(vega_config)
    # tell data-node to keep postgresdata
    vega_config = data_node.read_datanode_config()
    vega_config["SQLStore"]["WipeOnStartup"] = False
    # Tell data node not to wipe other history
    vega_config["NetworkHistory"]["WipeOnStartup"] = False
    data_node.write_datanode_config(vega_config)


@pytest.mark.network_infra
def test_protocol_upgrade_nodes_wait_for_consensus(context):
    """
    0075-PLUP-031 5 validator network. Upgrade takes places at block N. Start 3 validators immediately. Allow several
    seconds to pass. - no blocks producing as 3 validators do not have enough weight - need 70% weight to produce
    blocks. Start two remaining validators. (All validators continue to work).
    """
    # Make sure we're running the correct network, with current version
    get_non_visor_n_node_network(5)

    # Submit upgrade proposal
    tag = FUTURE_VERSION_TAG

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    data_node = network.Network.list_nodes(mode="full")[0]
    all_nodes = nodes + [data_node]
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    utils.wait_for_block_height(
        upgrade_block_height,
    )

    check_non_visor_network_waiting_for_upgrade(all_nodes, upgrade_block_height)

    # Now manually stop to do the upgrade
    for node in all_nodes:
        node.stop()

    # Start three of them (plus the data node) on the correct binary
    for node in nodes[:3]:
        node.start(vega_binary_path=VEGA_FUTURE_VERSION_BINARY_PATH, snapshot="local", height=upgrade_block_height)

    # Confirm that no increasing block height. First check they've finished loading snapshot
    for node in nodes[:3]:
        # We'll immediately start work on the next block, so check we reach that point
        network.Network.wait_for_node_up(node, target_block_height=upgrade_block_height)

    # Then give them a couple seconds, during which time they *could* be producing blocks if things are broken
    time.sleep(5)
    for node in nodes[:3]:
        assert node.statistics().block_height == upgrade_block_height + 1, "Nodes should not be producing new blocks"

    # Start the data node. Manually tell it not to wipe history (i.e: Do a PUp case).
    set_data_node_upgrade_config(data_node, upgrade_block_height)
    data_node.start(vega_binary_path=VEGA_FUTURE_VERSION_BINARY_PATH, snapshot="local", height=upgrade_block_height)

    # Start remaining nodes.
    for node in nodes[3:]:
        node.start(vega_binary_path=VEGA_FUTURE_VERSION_BINARY_PATH, snapshot="local", height=upgrade_block_height)

    # Assert the upgrade now succeeds.
    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 5)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )


def check_non_visor_network_waiting_for_upgrade(all_nodes, upgrade_block_height, wait=5):
    # Confirm no blocks are still being generated, i.e: That processing stops.
    # Super rare case where sleep isn't so bad, since we genuinely want to allow *time* to prove no further processing
    # is happening.
    time.sleep(wait)
    for node in all_nodes:
        assert node.statistics().block_height == upgrade_block_height


@pytest.mark.future
@pytest.mark.network_infra
def test_eth_oracle_terminate_during_protocol_upgrade(context):
    """
    Have a network running with a couple of futures markets with a mix of internal, external, open and ethereum oracles.
    Perform a protocol upgrade. Once the network is up , the state of the various data sources should be the same as
    before the protocol upgrade (0082-ETHD-043)

    Have a network running with a couple of perpetual markets with a mix of internal, external, open and ethereum oracles.
    Perform a protocol upgrade. Once the network is up , the state of the various data sources should be the same as
    before the protocol upgrade (0082-ETHD-044)

    Create a futures market with an ethereum oracle for termination such that it polls at a specific time.
    Perform a protocol upgrade such that the termination triggers in the middle of the protocol upgrade.
    Once the network is up , the termination should be triggered and the market should be terminated. (0082-ETHD-045)

    Create a futures market with an ethereum oracle for settlement such that it polls at a specific time.
    Perform a protocol upgrade such that the settlement price matching the filters is triggered in the middle of the protocol upgrade.
    Once the network is up , the settlement should be triggered and the market should be terminated. (0082-ETHD-047)

    Create a perpetual market with an ethereum oracle for settlement such that it polls at a specific time.
    Perform a protocol upgrade such that the settlement price matching the filters is triggered in the middle of the protocol upgrade.
    Once the network is up , the settlement should be triggered and the market should be terminated. (0082-ETHD-048)

    Ensure that markets with ethereum termination and settlement data sources continue to successfully terminate
    and settle markets after the protocol upgrade. (0082-ETHD-049)
    """
    # Need no visor for this network, so that we can stop the network for as long as needed during upgrade.
    get_non_visor_n_node_network(5)

    # Have to manually create the fixtures we need for this test, since they'll have been wiped by restarting the
    # network
    asset = astsMod.create_asset(context)
    proposer = networkMod.stakeholders(context)[0][0]
    traders = marketsTrading.traders(context, count=5)

    # Create a futures market to use an internal trigger for termination and an external oracle for settlement
    # Let this market survive a protocol upgrade and at the end of the test make sure that the market
    # terminates and settles as configured
    term_time_stamp = str(int(time.time()) + 400)
    settle_price = 30
    futures_market_ds = oracleMod.DataSource()
    futures_market_ds.internal_term_spec(filter_value=term_time_stamp, filter_condition="GtThan")
    datasource_pubkey = context["pubkeys"][traders[0]]
    futures_market_ds.external_settle_spec(
        public_key=datasource_pubkey, filter_value=settle_price, key_name="futures.oracle.settlement"
    )

    futures_market = governMod.Market(
        context,
        proposer=proposer,
        data_sources=futures_market_ds,
    )
    futures_market.propose(proposer)
    ordersMod.reset_market(context, futures_market.id)

    termination_ds, settlement_ds = networkMod.get_data_sources(futures_market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # Create a perpetual market such that at least one settlement happens during the protocol upgrade
    data_sources = oracleMod.DataSource.default_perpetual()
    perp_market = governMod.Market(context=context, product="Perpetual", proposer=proposer, data_sources=data_sources)
    perp_market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, perp_market.id)

    settlement_interval = marketsTrading.get_perpetual_settlement_interval(perp_market.id)
    assert 0 < settlement_interval < 10

    nodes = network.Network.list_nodes(mode="validator")
    data_node = network.Network.list_nodes(mode="full")[0]
    all_nodes = nodes + [data_node]

    tag = FUTURE_VERSION_TAG

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")

    time_delta = 200
    trading_stamp = str(int(time.time()) + time_delta)

    # Create a test market to terminate and settle before the protocol upgrade in order
    # for the core to see ethereum events
    eth_oracle_0 = oracleMod.DataSource()
    eth_oracle_0.ethereum_term_spec(key_name="eth0-term-spec", eth_call_trigger_every=5)
    eth_oracle_0.ethereum_settle_spec(
        key_name="eth0-settl-spec",
        filter_value="5",
    )

    _market0 = governMod.Market(settings.context, proposer, data_sources=eth_oracle_0)
    _market0.propose(proposer)
    ordersMod.reset_market(settings.context, _market0.id, keep_orders=True)

    eth_oracle_0.eth_send_termination_value(True)
    marketsTrading.wait_for_market_terminated(_market0.id)
    eth_oracle_0.eth_send_settlement_data(price=150)

    marketsTrading.wait_for_market_settled(_market0.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market0.id, including_settlement=True)

    # Create three more markets that terminate and settle with ETH oracles
    # Market1 expected to terminate in the middle of the protocol upgrade - the termination event fires just once
    eth_oracle_1 = oracleMod.DataSource()
    eth_oracle_1.ethereum_term_spec(
        key_name="eth1-term-spec",
        eth_block_trigger_time_increment=time_delta,
        eth_call_trigger_every=0,
    )
    eth_oracle_1.ethereum_settle_spec(
        key_name="eth1-settl-spec",
        filter_value="5",
        eth_call_trigger_every=1,
    )

    # Market2 expected to settle in the middle of protocol upgrade - the settlement event is set to fire just once
    eth_oracle_2 = oracleMod.DataSource()
    eth_oracle_2.ethereum_term_spec(
        key_name="eth2-term-spec",
        eth_call_trigger_every=1,
        eth_initial_contract_price=10,
    )
    eth_oracle_2.ethereum_settle_spec(
        key_name="eth2-settl-spec",
        filter_value="5",
        eth_block_trigger_time_increment=time_delta + 1,
        eth_call_trigger_every=0,
    )

    _market1 = governMod.Market(settings.context, proposer, data_sources=eth_oracle_1)
    _market1.propose(proposer)
    ordersMod.reset_market(settings.context, _market1.id)

    termination_ds, settlement_ds = networkMod.get_data_sources(_market1.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"
    logging.info(f"Market1 Termination spec ID = {termination_ds['id']}")
    logging.info(f"Market1 Settlement spec ID = {settlement_ds['id']}")

    _market2 = governMod.Market(settings.context, proposer, data_sources=eth_oracle_2)
    _market2.propose(proposer)
    ordersMod.reset_market(settings.context, _market2.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(_market2.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"
    logging.info(f"Market2 Termination spec ID = {termination_ds['id']}")
    logging.info(f"Market2 Settlement spec ID = {settlement_ds['id']}")

    # Market3 expected to terminate and settle normally after the protocol upgrade
    eth_oracle_3 = oracleMod.DataSource()
    eth_oracle_3.ethereum_term_spec(eth_block_trigger_time_increment=time_delta + 15)
    eth_oracle_3.ethereum_settle_spec(
        filter_value="5",
        eth_block_trigger_time_increment=time_delta + 20,
        eth_initial_contract_price=10,
    )

    _market3 = governMod.Market(settings.context, proposer, data_sources=eth_oracle_3)
    _market3.propose(proposer)
    ordersMod.reset_market(settings.context, _market3.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(_market3.id)
    logging.info(f"Market3 Termination spec ID = {termination_ds['id']}")
    logging.info(f"Market3 Settlement spec ID = {settlement_ds['id']}")

    # Set the correct / expected values in the smart contract
    eth_oracle_1.eth_send_termination_value(True)
    eth_oracle_2.eth_send_termination_value(True)
    marketsTrading.wait_for_market_terminated(_market2.id)

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    utils.wait_for_block_height(upgrade_block_height)

    check_non_visor_network_waiting_for_upgrade(all_nodes, upgrade_block_height, wait=2)
    assert time.time() < int(trading_stamp), "Took too long arranging test. Consider using longer oracle timeout"

    # Now just before the upgrade , retrieve and store the number of funding periods for the perpetual market
    perp_funding_periods = marketsTrading.list_market_funding_periods(perp_market.id)
    logging.info(f"Perp funding periods before upgrade {perp_funding_periods}")
    funding_period_count_before_upgrade = len(perp_funding_periods["fundingPeriods"]["edges"])

    # Now manually stop to do the upgrade
    for node in all_nodes:
        node.stop()

    while time.time() < int(trading_stamp) + 5:
        logging.info(f"Waiting for trading termination / settlement firing time to pass during protocol upgrade")
        time.sleep(1)

    # Restart all the nodes
    for node in nodes:
        node.start(vega_binary_path=VEGA_FUTURE_VERSION_BINARY_PATH, snapshot="local", height=upgrade_block_height)

    # Start the data node. Manually tell it not to wipe history (i.e: Do a PUp case).
    set_data_node_upgrade_config(data_node, upgrade_block_height)
    data_node.start(vega_binary_path=VEGA_FUTURE_VERSION_BINARY_PATH, snapshot="local", height=upgrade_block_height)

    # Assert the upgrade now succeeds.
    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 5)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )

    # The futures market created at the start of the test to survive the protocol upgrade should still be active
    marketsTrading.wait_for_market_state(market_id=futures_market.id, expected_state="STATE_ACTIVE", wait_timeout=True)
    termination_ds, settlement_ds = networkMod.get_data_sources(futures_market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # Now just after the upgrade , retrieve and assert the number of funding periods for the perpetual market
    perp_funding_periods = marketsTrading.list_market_funding_periods(perp_market.id)
    funding_period_count_after_upgrade = len(perp_funding_periods["fundingPeriods"]["edges"])
    assert funding_period_count_after_upgrade > funding_period_count_before_upgrade

    # Market1 should terminate successfully after the protocol upgrade
    marketsTrading.wait_for_market_terminated(_market1.id, timeout=30)

    # Market1 should have already received its termination event - now try and settle
    eth_oracle_1.eth_send_settlement_data(125)
    marketsTrading.wait_for_market_settled(_market1.id, timeout=20)

    termination_ds, settlement_ds = networkMod.get_data_sources(_market1.id)
    assert termination_ds["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds["status"] == "STATUS_DEACTIVATED"

    # Market3 terminates and settles normally after the upgrade
    eth_oracle_3.eth_send_termination_value(True)
    marketsTrading.wait_for_market_terminated(_market3.id, timeout=30)

    eth_oracle_3.eth_send_settlement_data(2500)
    marketsTrading.wait_for_market_settled(_market3.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(_market3.id)
    assert termination_ds["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds["status"] == "STATUS_DEACTIVATED"

    # Market2 already terminated before the protocol upgrade - so should be settled now after the upgrade
    marketsTrading.wait_for_market_settled(_market2.id, timeout=30)

    # The futures market created at the start of the test to survive the protocol upgrade should now be terminated
    marketsTrading.wait_for_market_terminated(futures_market.id, timeout=60)
    termination_ds, settlement_ds = networkMod.get_data_sources(futures_market.id)
    assert termination_ds["status"] == "STATUS_DEACTIVATED"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    futures_market_ds.send_settlement_data(price=150)
    marketsTrading.wait_for_market_settled(futures_market.id)

    # Now once again after the upgrade , retrieve and assert the number of funding periods for the perpetual market
    # to ensure that the periodic settlement carries on
    perp_funding_periods = marketsTrading.list_market_funding_periods(perp_market.id)
    assert len(perp_funding_periods["fundingPeriods"]["edges"]) > funding_period_count_after_upgrade

    # Now close the perp market
    marketsTrading.terminate_perpetual_market(market_id=perp_market.id, proposer=proposer)


@pytest.mark.future
@pytest.mark.network_infra
def test_oracle_terminate_during_protocol_upgrade(context):
    """
    0075-PLUP-041 A market due to expire during an upgrade will terminate and/or settle post-upgrade.
    """
    # Need no visor for this network, so that we can stop the network for as long as needed during upgrade.
    get_non_visor_n_node_network(5)

    # Have to manually create the fixtures we need for this test, since they'll have been wiped by restarting the
    # network
    asset = astsMod.create_asset(context)
    proposer = networkMod.stakeholders(context)[0][0]
    traders = marketsTrading.traders(context, count=5)

    # Create internal oracle with timestamp for termination
    # This needs to be far enough away to allow time to place orders, get a new checkpoint, and stop the network

    nodes = network.Network.list_nodes(mode="validator")
    data_node = network.Network.list_nodes(mode="full")[0]
    all_nodes = nodes + [data_node]

    tag = FUTURE_VERSION_TAG

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")

    # Create internal oracle with timestamp for termination
    time_delta = 120
    trading_stamp = str(int(time.time()) + time_delta)

    data_sources = oracleMod.DataSource()
    data_sources.external_settle_spec(
        public_key=utils.trader_lookup(proposer),
        key_name="oracle.test.settlement",
        filter_value="130",
        filter_condition="GtThanEqual",
    )
    data_sources.internal_term_spec(filter_value=trading_stamp, filter_condition="GtThanEqual")

    market = governMod.Market(context, proposer=proposer, data_sources=data_sources)
    market.propose(proposer)

    # Take market into continuous trading so that we can open a position for some traders.
    ordersMod.reset_market(context, market.id, keep_orders=True)

    initial_balances = accountsMod.get_balances(traders[:4], asset=asset)

    # open a position on market
    order_profile_dict = [
        {
            # Trader 1 will have a fully filled order.
            "market": market.id,
            "size": 2,
            "price": 920,
            "side": "Buy",
            "trader": traders[0],
            "tforce": "GTC",
        },
        {
            # Trader 2 will have a partially filled order
            "market": market.id,
            "size": 3,
            "price": 920,
            "side": "Sell",
            "trader": traders[1],
            "tforce": "GTC",
        },
        # Traders 3 & 4 will have orders on the book.
        {
            "market": market.id,
            "size": 4,
            "price": 1300,
            "side": "Sell",
            "trader": traders[2],
            "tforce": "GTC",
        },
        {
            "market": market.id,
            "size": 2,
            "price": 1100,
            "side": "Sell",
            "trader": traders[3],
            "tforce": "GTC",
        },
    ]
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # Record various balances.
    pre_upgrade_general_balances = accountsMod.get_balances(traders[:4], asset=asset)

    pre_upgrade_market_balances = accountsMod.get_balances(traders[:4], type="Margin", market=market.id)
    prop_accounts_before = accountsMod.get_api_accounts(context["pubkeys"][proposer])["accounts"]
    pre_restart_treasury_balance = rewardMod.get_api_asset_reward_pool(asset)
    logging.info(f"{pre_restart_treasury_balance=}")

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    utils.wait_for_block_height(upgrade_block_height)

    check_non_visor_network_waiting_for_upgrade(all_nodes, upgrade_block_height, wait=2)
    assert time.time() < int(trading_stamp), "Took too long arranging test. Consider using longer oracle timeout"

    # Now manually stop to do the upgrade
    for node in all_nodes:
        node.stop()

    while time.time() < int(trading_stamp) + 5:
        logging.info(f"Waiting for trading termination time to pass during protocol upgrade")
        time.sleep(1)

    # Restart all the nodes
    for node in nodes:
        node.start(vega_binary_path=VEGA_FUTURE_VERSION_BINARY_PATH, snapshot="local", height=upgrade_block_height)

    # Start the data node. Manually tell it not to wipe history (i.e: Do a PUp case).
    set_data_node_upgrade_config(data_node, upgrade_block_height)
    data_node.start(vega_binary_path=VEGA_FUTURE_VERSION_BINARY_PATH, snapshot="local", height=upgrade_block_height)

    # Assert the upgrade now succeeds.
    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 5)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )

    accountsMod.check_account_balances(traders[:4], pre_upgrade_general_balances, wait=10, asset=asset)
    accountsMod.check_account_balances(traders[:4], pre_upgrade_market_balances, wait=10, asset=asset, type="Margin")

    post_restart_treasury_balance = rewardMod.get_api_asset_reward_pool(asset)
    logging.info(f"{post_restart_treasury_balance=}")

    assert post_restart_treasury_balance == pre_restart_treasury_balance

    prop_accounts_after = accountsMod.get_api_accounts(context["pubkeys"][proposer])["accounts"]

    assert not lnlMod.json_compare(prop_accounts_before, prop_accounts_after)

    # Now check that the market is "terminated".
    marketsTrading.wait_for_market_state(market.id, expected_state="STATE_TRADING_TERMINATED")

    # Prove we can't submit liquidity
    lp = LiquidityProvider(market_id=market.id, asset_id=asset, sla_provider=proposer, commit_amount=1)
    lp.new_provision(error_msg="commitment submission not allowed")

    # Prove we cannot trade on the market.
    for o in order_profile_dict:
        o["confirm_status"] = "Rejected"
        o["reason"] = "ORDER_ERROR_MARKET_CLOSED"

    ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # Now settle the market and check that works as expected.
    market.data_sources.send_settlement_data(str(1000))
    marketsTrading.wait_for_market_settled(market.id)

    # Account for settling. Remaining orders are effectively nulled. Positions make profit/loss
    # Diff in prize x size of order (less fees).
    final_expected_balances = initial_balances
    profit_loss = astsMod.scale_to_asset_decimal_places(asset=asset, amount=(1000 - 920)) * 2
    buyer_fees = marketsTrading.get_trade_for_orders([orders[0]])[0]["buyerFee"]
    total_buyer_fees = sum([int(fee) for fee in buyer_fees.values()])
    seller_fees = marketsTrading.get_trade_for_orders([orders[0]])[0]["sellerFee"]
    total_seller_fees = sum([int(fee) for fee in seller_fees.values()])
    final_expected_balances[0] = (
        final_expected_balances[0] + profit_loss - total_buyer_fees + int(seller_fees["makerFee"])
    )
    final_expected_balances[1] = (
        final_expected_balances[1] - profit_loss - total_seller_fees + int(buyer_fees["makerFee"])
    )
    # Check all is as expected
    accountsMod.check_account_balances(traders[:4], final_expected_balances, wait=5, asset=asset)


@pytest.mark.gov_transfers
@pytest.mark.network_infra
def test_governance_transfers_during_protocol_upgrade(context, proposer):
    """
    Transfer proposals in either a pre or post enactment state are restored after a protocol upgrade (0028-GOVE-102).

    Recurring transfers proposed before an upgrade which start before, during or after an upgrade should complete on the
     proposed end epoch (0028-GOVE-130)

    One off delivery transfers proposed before an upgrade which are due to start during or after an upgrade should
    complete either when the network is available again or at the proposed delivery date/time (0028-GOVE-131)
    """
    tag = FUTURE_VERSION_TAG

    # build selection of transfers, active and dormant to test survivability across upgrade
    destination_accounts = rewardMod.setup_treasury_data(count=4)

    _transfer_one_off_delivered = governMod.GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        source_type="Reward",
        destination_type="General",
        destination=destination_accounts[0][0],
        asset_id=settings.context["gov_transfer_asset_0"],
    )
    _transfer_one_off_delivered.propose(proposer)

    _transfer_enacted_dormant = governMod.GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        source_type="Reward",
        destination_type="General",
        destination=destination_accounts[0][1],
        asset_id=settings.context["gov_transfer_asset_1"],
        transfer_deliver_on=time.time() + 40,  # expected to complete sometime after full restart
    )
    _transfer_enacted_dormant.propose(proposer)

    _transfer_recurr_dormant = governMod.GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        source_type="Reward",
        destination_type="General",
        destination=destination_accounts[0][2],
        asset_id=settings.context["gov_transfer_asset_2"],
        start_offset=8,
        end_offset=8,  # expected to complete immediately on full restart
    )
    _transfer_recurr_dormant.propose(proposer)

    _transfer_recurr_active = governMod.GovernanceTransfer(
        transfer_type="All_Or_Nothing",
        amount=0.5,
        source_type="Reward",
        destination_type="General",
        destination=destination_accounts[0][3],
        asset_id=settings.context["gov_transfer_asset_3"],
        start_offset=2,
        end_offset=12,  # expected to resume after full restart and complete
    )
    _transfer_recurr_active.propose(proposer)

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )

    # check for existence of transfer proposals
    assert len(governMod.GetProposalByID(_transfer_one_off_delivered.id)) == 1
    assert len(governMod.GetProposalByID(_transfer_enacted_dormant.id)) == 1
    assert len(governMod.GetProposalByID(_transfer_recurr_dormant.id)) == 1
    assert len(governMod.GetProposalByID(_transfer_recurr_active.id)) == 1

    transfer_ids = [
        _transfer_recurr_active.id,
        _transfer_recurr_dormant.id,
        _transfer_enacted_dormant.id,
        _transfer_one_off_delivered.id,
    ]
    transferMod.wait_for_tranfers_done(transfer_ids)

    # check expected balances reconcile
    post_source_balance = _transfer_one_off_delivered.get_source_account_balance()
    post_destination_balance = _transfer_one_off_delivered.get_destination_account_balance()
    assert (
        post_source_balance
        == _transfer_one_off_delivered.pre_source_balance - _transfer_one_off_delivered.calc_transfer_amount
    )
    assert (
        post_destination_balance
        == _transfer_one_off_delivered.pre_destination_balance + _transfer_one_off_delivered.calc_transfer_amount
    )

    post_source_balance = _transfer_recurr_active.get_source_account_balance()
    post_destination_balance = _transfer_recurr_active.get_destination_account_balance()
    total_transferred = (
        (_transfer_recurr_active.end_offset - _transfer_recurr_active.start_offset) + 1
    ) * _transfer_recurr_active.calc_transfer_amount
    assert post_source_balance == _transfer_recurr_active.pre_source_balance - total_transferred
    assert post_destination_balance == _transfer_recurr_active.pre_destination_balance + total_transferred

    post_source_balance = _transfer_enacted_dormant.get_source_account_balance()
    post_destination_balance = _transfer_enacted_dormant.get_destination_account_balance()
    assert (
        post_source_balance
        == _transfer_enacted_dormant.pre_source_balance - _transfer_enacted_dormant.calc_transfer_amount
    )
    assert (
        post_destination_balance
        == _transfer_enacted_dormant.pre_destination_balance + _transfer_enacted_dormant.calc_transfer_amount
    )

    post_source_balance = _transfer_recurr_dormant.get_source_account_balance()
    post_destination_balance = _transfer_recurr_dormant.get_destination_account_balance()
    total_transferred = (
        (_transfer_recurr_dormant.end_offset - _transfer_recurr_dormant.start_offset) + 1
    ) * _transfer_recurr_dormant.calc_transfer_amount
    assert post_source_balance == _transfer_recurr_dormant.pre_source_balance - total_transferred
    assert post_destination_balance == _transfer_recurr_dormant.pre_destination_balance + total_transferred


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.network_infra
@pytest.mark.future
def test_successor_markets_protocol_upgrade(context, proposer, new_node_generator):
    """
    0081-SUCM-025 - A market which has expired before a protocol upgrade is still eligible to be used as a successor market after the upgrade, if it is inside the successor time window
    """
    tag = FUTURE_VERSION_TAG

    # Need a long expiry window to make sure a settled market stays in the snapshot.
    governMod.param_change(context, keyChange="market.liquidity.successorLaunchWindowLength", valChange="180s")

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Create a parent, do some trading. Confirm ELS is non-zero.
    parent = Market(context, proposer=proposer)
    parent.propose(proposer)
    ordersMod.reset_market(context, parent.id)
    parent_equity_like_share = marketsTrading.wait_for_equity_like_share_greater(parent.id, 0)

    parent.data_sources.send_termination_value("True")
    parent.data_sources.send_settlement_data(500)
    marketsTrading.wait_for_market_settled(parent.id)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )

    # Propose a new market using that as parent. Check the new node is still running.
    child = Market(
        context,
        proposer=proposer,
        parent_market_id=parent.id,
        insurance_pool_fraction=0.5,
    )
    child.propose(proposer)
    ordersMod.reset_market(context, child.id)
    assert marketsTrading.get_market(child.id)["parentMarketId"] == parent.id
    assert marketsTrading.get_market(parent.id)["successorMarketId"] == child.id


@pytest.mark.liquidity_provider
@pytest.mark.network_infra
def test_liquidity_providers_accounts_during_protocol_upgrade(context, traders, market):
    """
    After a protocol upgrade each market's aggregate LP fee accounts and their balances are retained (0044-LIME-033)
    """

    lp1_trader = settings.context[settings.sla_party][0]
    trader1 = traders[1]
    trader2 = traders[2]
    logging.info(f"{lp1_trader=} {trader1=} {trader2=}")

    asset = marketsTrading.get_product(market)["settlementAsset"]

    logging.info(f"market is: {market=}")

    # Need a longer epoch length to ensure the
    # ACCOUNT_TYPE_LP_LIQUIDITY_FEES is not distributed after the PUP
    # we need to check this account's balance is maintained after PUP
    context = settings.get_context()
    utils.reset_epoch(context, "2m")
    start_epoch = networkMod.getEpochData().epoch.seq
    logging.info(f"start_epoch {start_epoch=}")

    # create trades to generate fee
    cross_orders_dict = [
        {"market": market, "size": 1, "price": 951, "side": "Sell", "trader": trader1, "tforce": "GTC"},
        {"market": market, "size": 1, "price": 951, "side": "Buy", "trader": trader2, "tforce": "GTC"},
    ]
    cross_orders_submitted = ordersMod.submit_limit_orders_to_pool(cross_orders_dict)
    for order in cross_orders_submitted:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_FILLED")

    # get account balances before PUP
    pre_pup_lp1_fees_paid_acct_balances = accountsMod.wait_for_balances_greater(
        [lp1_trader], [0], type="Aggregate_LPFees", asset=asset, market=market
    )
    assert pre_pup_lp1_fees_paid_acct_balances[0] > 0

    # Ask VC to prep the directories for upgrade
    tag = FUTURE_VERSION_TAG
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )

    # get account balances after PUP
    post_pup_lp1_fees_paid_acct_balances = accountsMod.get_balances(
        [lp1_trader], "Aggregate_LPFees", asset=asset, market=market
    )
    current_epoch = networkMod.getEpochData().epoch.seq
    assert start_epoch == current_epoch

    # same balance post upgrade
    assert pre_pup_lp1_fees_paid_acct_balances[0] == post_pup_lp1_fees_paid_acct_balances[0]


@pytest.mark.network_infra
@pytest.mark.perpetual
def test_perp_markets_during_protocol_upgrade(context, proposer, traders, trader):
    """
    0053-PERP-021 - A perpetual market which is active and has open orders, continues to function after protocol upgrade, and preserves all market settings and statistics.
    """
    tag = FUTURE_VERSION_TAG
    # Set all rewards to vest immediately so that balances will be stable across the upgrade.
    governMod.param_change(context, keyChange="rewards.vesting.baseRate", valChange="1")
    # Set up a perpetual market
    # Set interest rate to 0 so that we can arrange stable account balances over upgrade to compare. Other values are
    # arbitrary non-zero
    perp_config = governMod.PerpConfig(
        margin_funding_factor="0.1", interest_rate="0", clamp_lower_bound="-0.8", clamp_upper_bound="0.7"
    )
    data_sources = oracleMod.DataSource.default_perpetual()
    market = governMod.Market(
        context=context, product="Perpetual", proposer=proposer, market_config=perp_config, data_sources=data_sources
    )
    market.propose(proposer, state="Enacted")

    # Get proposer's balance. After the orders below, it will have some delayed LP fee payments. We'll have to
    # wait for those to be paid before balances will be stable for the upgrade.
    lp_balance = accountsMod.get_balances([market.sla_provider])
    logging.info(lp_balance)

    # Submit some orders before and after upgrade to prove 1: Existing orders persist, 2: Can place new orders.
    order_profile_dict = [
        {
            "market": market.id,
            "side": "Buy",
            "price": "900",
            "trader": traders[0],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Buy",
            "price": "950",
            "trader": traders[1],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Sell",
            "price": "950",
            "trader": traders[2],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Sell",
            "price": "1000",
            "trader": traders[3],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
    ]
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    # Stabilise the funding rate so that we can check all balances stay the same after upgrade.
    market.data_sources.eth_send_settlement_data(price=950)

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")

    # Wait for trade, since otherwise margin balances haven't been taken.
    marketsTrading.wait_for_trade(market.id, orders[1][1], orders[2][1])
    accounts_before = accountsMod.get_api_accounts()["accounts"]

    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.
    utils.wait_for_block_height(upgrade_block_height + 1)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )
    market_after = marketsTrading.get_market(marketId=market.id)
    assert market_after
    assert market_after["state"] == "STATE_ACTIVE"
    assert market_after["tradingMode"] == "TRADING_MODE_CONTINUOUS"
    active_orders = 0
    for order in orders:
        status = ordersMod.Get_Order_ByRef(order[0])["status"]
        assert status in ["STATUS_FILLED", "STATUS_ACTIVE"]
        if status == "STATUS_ACTIVE":
            active_orders += 1
    assert active_orders == 2, "Orders on market no longer active."

    mismatches = []
    accounts_after = accountsMod.get_api_accounts()["accounts"]
    for account_before in accounts_before:
        party = account_before["owner"]
        type = account_before["type"]
        market = account_before["marketId"]
        asset = account_before["asset"]
        account_after = [
            a
            for a in accounts_after
            if a["owner"] == party and a["type"] == type and a["marketId"] == market and a["asset"] == asset
        ]
        assert len(account_after) == 1, f"Could not find {account_before} in {accounts_after}"
        account_after = account_after[0]
        if lnlMod.json_compare(account_before, account_after):
            mismatches.append(account_before)
            logging.info(f"f{account_before} did not match {account_after}")

    assert not mismatches, f"{mismatches} were not as expected."

    # Now attempt some more orders.
    new_orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    ordersMod.wait_for_order_status(order_ref=new_orders[1][0], status="STATUS_FILLED")


@pytest.mark.network_infra
@pytest.mark.market_states
@pytest.mark.parametrize(
    "final_state",
    [
        ("Resume", "STATE_ACTIVE", "TRADING_MODE_CONTINUOUS"),
        ("Terminate", "STATE_CLOSED", "TRADING_MODE_NO_TRADING"),
    ],
)
def test_market_governance_protocol_upgrade(context, proposer, final_state):
    """
    0028-GOVE-150
    Markets which have been suspended via a governance proposal can be resumed after a protocol upgrade restarts the network.

    0028-GOVE-151
    Markets which have been suspended via a governance proposal can be terminated after a protocol upgrade restarts the network.
    """
    tag = FUTURE_VERSION_TAG

    market = governMod.Market(context=context, proposer=proposer)
    market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, market.id)

    # now suspend it via governance
    proposal = governMod.UpdateMarketStateProposal(market.id, update_type="Suspend", submit_price=False)
    proposal.propose(proposer, state="Enacted")
    marketsTrading.wait_for_market_state(market.id, "STATE_SUSPENDED_VIA_GOVERNANCE")
    marketsTrading.market_check(market.id, "TRADING_MODE_SUSPENDED_VIA_GOVERNANCE")

    # do a protocol upgrade
    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG, release_tag=tag)
    nodes = network.Network.list_nodes(mode="validator")
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_PENDING", [n.get_vega_pub_key() for n in nodes]
    )

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    utils.wait_for_block_height(upgrade_block_height + 1)
    check_proposal_in_datanode(
        upgrade_block_height, tag, "PROTOCOL_UPGRADE_PROPOSAL_STATUS_APPROVED", [n.get_vega_pub_key() for n in nodes]
    )

    # check its still suspended
    marketsTrading.wait_for_market_state(market.id, "STATE_SUSPENDED_VIA_GOVERNANCE")
    marketsTrading.market_check(market.id, "TRADING_MODE_SUSPENDED_VIA_GOVERNANCE")

    # kick it into its final state
    logging.info(f"proposing final states: {final_state}")
    proposal_state_update = governMod.UpdateMarketStateProposal(market.id, update_type=final_state[0])
    proposal_state_update.propose(proposer)

    marketsTrading.wait_for_market_state(market.id, expected_state=final_state[1])
    marketsTrading.market_check(market.id, final_state[2])

import conftest
from google.protobuf.json_format import MessageToJson, MessageToDict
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
    yield
    # TODO: Maybe we don't need to do this after all of them?
    if request.node.get_closest_marker("network_infra") is not None:
        logging.info("Resetting network after protocol upgrade test")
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
    """
    # Check we're on "current" version. TODO: How do I test?
    tag = FUTURE_VERSION_TAG
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40


    # TODO: Either build new version or find it. https://github.com/vegaprotocol/devops-infra/issues/1521

    # Ask VC to prep the directories for upgrade
    network.Network.protocol_upgrade(run_config_path=DEFAULT_VISOR_RUN_CONFIG,
                                     release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    nodes = network.Network.list_nodes(mode="validator")
    start_version = nodes[0].statistics().app_version
    assert start_version != tag
    assert len(nodes) == 5, "Expecting 5 nodes for this test"
    # Initially set up all nodes to propose the upgrade.
    networkMod.submit_upgrade_proposal_for_nodes(nodes, upgrade_block_height, tag)
    # Now change the block heights for each node, so that the upgrade should not happen.
    profile = [{
        "pubkey": nodes[i].get_vega_pub_key(),
        "block_height": upgrade_block_height + 20 + i,
        "version": tag,
    } for i in range(len(nodes))]
    networkMod.submit_upgrade_proposal_for_nodes(profile=profile)
    # Check that we make it to the new block.
    utils.wait_for_block_height(upgrade_block_height + 10)
    for node in nodes:
        assert node.statistics().app_version == start_version
    import pdb; pdb.set_trace()
    logging.info(networkMod.get_api_statistics())

import conftest
from google.protobuf.json_format import MessageToJson, MessageToDict
import logging
import pathlib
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


@pytest.fixture(autouse=True)
def protocol_upgrade_set_up_tear_down(request):
    """Resets the network after every test"""
    yield
    # TODO: Maybe we don't need to do this after all of them?
    if request.node.get_closest_marker("network_infra") is not None:
        logging.info("Resetting network after protocol upgrade test")
        network.Network.reset_network()


# @pytest.mark.skip("https://github.com/vegaprotocol/vega/issues/6164")
@pytest.mark.network_infra
@pytest.mark.network_infra_smoke
def test_protocol_upgrade_from_current_version_with_visor():
    """
    Upgrade *from* the current version of vega, to a hypothetical new version.
    """
    # Check we're on "current" version. TODO: How do I test?
    tag = "v0.55.2+dev"
    upgrade_block_height = networkMod.get_api_statistics().statistics.block_height + 40
    # import pdb; pdb.set_trace()

    # Build the new version of vega... (Or at least, confirm it's there...)
    # TODO: Either build it, or find it. Raise a bug to get command line flag for different vega build version.

    # Prep the directory of all of the binaries
    # Make vegacapsule call.
    network.Network.protocol_upgrade(run_config_path=pathlib.Path(pathlib.Path(__file__).parent, "visor_run.tmpl"),
                                     release_tag=tag)

    # Send propose transaction for all nodes for upgrade
    for node in network.Network.list_nodes(mode="validator"):
        networkMod.submit_upgrade_proposal(node, upgrade_block_height, tag)

    networkMod.wait_for_upgrade(upgrade_block_height=upgrade_block_height, release_tag=tag)

    # Confirm blocks being generated, and new version active.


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
    tag = "v0.55.2+dev"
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
    tag = "v0.55.2+dev"
    node = network.Network.list_nodes(mode="validator")[0]
    # with pytest.raises(Exception, match="Value out of range: SOME TEXT"):
    networkMod.submit_upgrade_proposal(node, "SOME TEXT", tag)@pytest.mark.skip("Can't submit string in in field in protos.")


@pytest.mark.full
def test_reject_no_block_height():
    """
    (0075-PLUP-009) Proposes without supplying a block height
    """
    tag = "v0.55.2+dev"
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
    tag = "v0.49.2+dev"
    future_upgrade_block = networkMod.get_api_statistics().statistics.block_height + 20
    node = network.Network.list_nodes(mode="validator")[0]
    with pytest.raises(Exception, match="Some error about downgrade"):
        networkMod.submit_upgrade_proposal(node, future_upgrade_block, tag)

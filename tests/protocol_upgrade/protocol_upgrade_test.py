import conftest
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

# Mark all tests in this module as being networkMod tests.
from settings import network_params, CHECKPOINT_SAVE_DIR
from settings import VEGA_POOL_ADDR

pytestmark = pytest.mark.network_infra

@pytest.fixture(autouse=True)
def protocol_upgrade_set_up_tear_down():
    """Resets the network after every test"""

    logging.info("Resetting network after protocol upgrade test")
    network.Network.reset_network()
    yield


@pytest.mark.network_infra_smoke
def test_protocol_upgrade_from_current_version_with_visor():
    """
    Upgrade *from* the current version of vega, to a hypothetical new vesion.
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

    import pdb; pdb.set_trace()


    # Check we received event confirming upgrade.

    # Wait for block height to be reached. Sleep a few seconds, confirm still on block height. CHeck data node still accesible.

    # Send command to restart nodes with new version.

    # Confirm blocks being generated, and new version active.



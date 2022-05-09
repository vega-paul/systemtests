'''
Test set for announcing nodes
'''


import logging
import pytest

from modules.apiMod import apiMod

from modules.vegacapsule.network import Network
from modules.vegacapsule.vega_commands import annouce_node
from managers.layer import Prep_data
from settings import *

prep_data = Prep_data()

@pytest.mark.full
@pytest.mark.validators
def test_non_validator_announces():
    """
    0069-VCBS-044
    Sending an announce node command from a non validator node should fail
    """

    if not USE_VEGACAPSULE:
        pytest.skip("skipping test, requires vegacapsule")

    # find a non-validator node
    nodes = Network.list_nodes(mode="full")
    if len(nodes) == 0:
        pytest.skip("skipping test, requires at least one non-validator node")

    epoch_seq = apiMod.getEpochData().epoch.seq
    ret, _, stderr = annouce_node(nodes[0], int(epoch_seq+100))
    assert ret != 0, f"expected annouce node to fail"

    # I'm not the biggest fan of comparing string output like this, but there is no other 
    # way to be sure that *this* was the error and not some other unrelated issue
    assert "node is not a validator" in stderr, f"unexpected stderr {stderr}"

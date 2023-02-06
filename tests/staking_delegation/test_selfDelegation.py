import pytest
from modules.networkMod import networkMod
from decorators import timefunc
from modules.vegacapsule import network
from modules.walletMod import walletsMod

import modules.walletMod
import settings
import logging


@timefunc
@pytest.mark.delegation
@pytest.mark.full
def test_a_selfDelegation(context):
    """
    validator node self delegates from staking bridge to to own node
    """
    results = networkMod.all_nodes_self_delegate(context)
    for result in results:
        updated_stakedByOperator = result[0]
        start_stake = result[1]
        tokens = result[2]
        assert updated_stakedByOperator == start_stake + tokens, f"StakeByOperator not matching expected"
    pass


@pytest.mark.delegation
@pytest.mark.full
def test_b_node_undelegate(context):
    """
    validator node self un-delegates back to staking bridge
    """
    tokens = 1
    node_details = networkMod.get_node_details()
    updated_stakedByOperator, start_stake, str_tokens, remaining_node_stake = networkMod.self_undelegate(
        context, node_details[0]["id"], tokens
    )
    assert int(start_stake) - int(str_tokens) == int(remaining_node_stake)

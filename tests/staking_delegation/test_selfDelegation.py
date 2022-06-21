import pytest
import logging
from modules.apiMod import apiMod
from modules.smartContractsMod import contractMod
from decorators import timefunc


@timefunc
@pytest.mark.delegation
@pytest.mark.full
@pytest.mark.skip(reason='https://github.com/vegaprotocol/data-node/issues/697')
def test_a_selfDelegation(context):
    """
    validator node self delegates from staking bridge to to own node
    """
    results = contractMod.all_nodes_self_delegate(context)
    for result in results:
        updated_stakedByOperator = result[0]
        start_stake = result[1]
        tokens = result[2]
        assert updated_stakedByOperator == start_stake + tokens, f"StakeByOperator not matching expected"
    pass


@pytest.mark.delegation
@pytest.mark.full
@pytest.mark.skip(reason='https://github.com/vegaprotocol/data-node/issues/697')
def test_b_node_undelegate(context):
    """
    validator node self un-delegates back to staking bridge
    """
    node_idx = 1
    tokens = 1
    updated_stakedByOperator, start_stake, str_tokens, remaining_node_stake = contractMod.self_undelegate(context, node_idx, tokens)
    assert int(start_stake) - int(str_tokens) == int(remaining_node_stake)


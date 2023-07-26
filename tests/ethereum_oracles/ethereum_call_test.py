import pytest

import settings
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import (
    wait_for_market_terminated,
    wait_for_market_settled,
)
from modules.networkMod import networkMod
from modules.oraclesMod import oracleMod
from modules.orderMod import ordersMod


@pytest.mark.full
@pytest.mark.ethereum_oracles
def test_ethereum_oracle_settlement(proposer, asset):
    """
    Tests settling a market against an ethereum oracle call
    """

    context = settings.context

    oracle = oracleMod.EthereumOracle(
        term_wallet_id=proposer,
        settle_filter_value="5",
        term_filter_condition="Integer",
        term_block_trigger_time_increment=15,  # delay termination until contract block+term_block_trigger_increment
        settle_block_trigger_time_increment=20,
    )

    _market1 = governMod.Market(context=context, proposer=proposer, oracle=oracle)
    _market1.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, _market1.id)
    termination_ds, settlement_ds = networkMod.get_data_sources(_market1.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # terminate trading and recheck oracle status
    wait_for_market_terminated(_market1.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id)
    # settle and check status again

    oracle.send_settlement_data(price=30)

    wait_for_market_settled(_market1.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market1.id, including_settlement=True)

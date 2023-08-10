import logging

import pytest

from modules.acctsMod.accountsMod import check_account_balances, wait_for_balances_greater
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.acctsMod.accountsMod import get_balances
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled
from modules.utils import utils
from modules.oraclesMod import oracleMod

context = None  # Let's not pass context around everywhere.


@pytest.fixture(scope="function")
def settlement_traders(context):
    return marketsTrading.traders(
        context,
        count=2,
        deposit=True,
        trader_type="traders",
        asset_to_deposit="settlement_asset",
        new_trader_set=True,
    )


@pytest.fixture(scope="module")
def asset(context):
    new_asset = astsMod.create_asset(context, asset_name="settlement_asset", decimals=6)
    return new_asset


@pytest.mark.full
@pytest.mark.settlement
def test_settlement_with_simple_oracle(context, proposer, asset, settlement_traders):
    """
    0002-STTL-001
    Open orders are settled when active market receives termination signal/price from oracle.
    Also covers:
    0016-PFUT-009 - A market that has already settled and is in trading terminated status never processes any more
    lifecycle events, even if the data source sends more valid data
    """
    traders = settlement_traders[:2]  # Only need two traders for this test
    starting_balances = get_balances(traders, asset=asset)
    starting_margins = get_balances(traders, asset=asset, type="Margin")
    logging.info(f"{starting_margins=}")
    # Create a new oracle. Source is the proposer of the market. Add some random chars to the key names to avoid
    # interference with other oracles in other tests in this/other modules.
    randomstring = utils.stringRand(5)

    data_sources = oracleMod.DataSource()
    data_sources.external_settle_spec(public_key=utils.trader_lookup(proposer),
                                      filter_value="0",
                                      filter_condition="GtThanEqual",
                                      key_name="oracle.test.settlement" + randomstring,
                                      settlement_number_decimal_places=5
                                      )
    data_sources.external_term_spec(public_key=utils.trader_lookup(proposer),
                                    filter_value=True,
                                    key_name="oracle.test.termination" + randomstring)



    # 2/3 create a market
    _market = governMod.Market(
        context,
        proposer,
        assetId=context["settlement_asset"],
        data_sources=data_sources,
    )
    _market.propose(proposer, state="Enacted")
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(
        context, _market.id, keep_orders=True, asset_to_use="settlement_asset"
    )  # We have no orders to keep, but saves a few seconds.
    order1 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=5,
        price=1000,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=5,
        price=1000,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        confirm_order=True,
    )
    WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="Margin", asset=asset, market=_market.id)

    # Send oracle message to cause the market to enter Trading Terminated
    data_sources.send_message({data_sources.term_key_name: "True"})
    marketsTrading.wait_for_market_terminated(_market.id)

    # Now send a message to cause the market to settle. (Market requires information about a fair settlement price)
    data_sources.send_settlement_data(500)
    marketsTrading.wait_for_market_settled(_market.id)
    # Original trade at 5 * 1000. Market settles outstanding positions.
    # Trader 1: Loses 500 * 5. = -2500. However, receives "makerFee" as passive party, so overall: -2480.
    # Trader 2: Gains 500 * 5, = 2500, but paid fees ({"makerFee":"20","infrastructureFee":"5","liquidityFee":"1500"}) as
    # aggressor in opening trader. 2500 - 1525 = 975 profit.
    # check_account_balances(traders, starting_balances, [-2480, +975], wait=5, asset=asset)
    check_account_balances(traders, starting_balances, [-2480000000, +975000000], wait=30, asset=asset)
    # Check no margin balance remaining
    assert not any(get_balances(traders, type="Margin", market=_market.id, asset=asset))
    # Check we get an error if we attempt to trade again.
    assert not (
        ordersMod.limit_order_submit(
            context,
            market=_market.id,
            size=5,
            price=1000,
            side="Sell",
            trader=traders[1],
            tforce="GTC",
            tx_err="OrderError: Invalid Market ID",
        )
    )
    check_account_balances(traders, starting_balances, [-2480000000, +975000000], asset=asset, wait=30)

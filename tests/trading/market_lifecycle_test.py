import pytest

from managers import layer
from modules.acctsMod.accountsMod import CheckAccBalances
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.acctsMod.accountsMod import get_balances, wait_for_balances_greater
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled, wait_for_market_state
from modules.orderMod import ordersMod
from modules.assetsMod import astsMod
from modules.orderMod.ordersMod import WaitOrderFilled
from modules.utils import utils

prep_data = layer.Prep_data()

context = None  # Let's not pass context around everywhere.


@pytest.fixture(scope='function')
def traders(context):
    return prep_data.traders(context, count=2, deposit=True, trader_type='traders', asset_to_deposit='settlement_asset',
                             new_trader_set=True)


@pytest.fixture(scope='module')
def asset(context):
    new_asset = prep_data.create_asset(context, asset_name='settlement_asset', decimals=6)
    return new_asset


@pytest.mark.full
@pytest.mark.settlement
def test_settlement_with_simple_oracle(
        context,
        proposer,
        asset,
        traders
):
    """
    0002-STTL-001
    Open orders are settled when active market receives termination signal/price from oracle.
    Also covers:
    0016-PFUT-009 - A market that has already settled and is in trading terminated status never processes any more
    lifecycle events, even if the data source sends more valid data
    """
    traders = traders[:3]  # Only need two traders for this test
    starting_balances = get_balances(traders, asset=asset)
    # Create a new oracle. Source is the proposer of the market. Add some random chars to the key names to avoid
    # interference with other oracles in other tests in this/other modules.
    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThanEqual",
                              settlement_value="0",  # We should pay attention to all settlement values from this oracle
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True",
                              )
    _market = governMod.Market(context,proposer=proposer,assetId=context['settlement_asset'], oracle=oracle)
    marketId, end_state = _market.propose(proposer, state="Enacted")
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, marketId, keep_orders=True, asset_to_use='settlement_asset')  # We have no orders to keep, but saves a few seconds.
    order1 = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=5,
        price=1000,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=5,
        price=1000,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        confirm_order=True,
    )
    WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    wait_for_balances_greater([traders[0], traders[1]], [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=asset, market=marketId)
    # Check that the general account has been debited. Magic numbers are unfortunate, but this is how much the risk
    # algo wants in margin in a default market for this trade
    order3 = ordersMod.limit_order_submit(
            context,
            market=marketId,
            size=12,
            price=1_000_000,
            side="Buy",
            trader=traders[2],
            tforce="GTC",
        )
    wait_for_market_state(marketId, 'TRADING_MODE_MONITORING_AUCTION')


def test_cycle(context):
    monitored = prep_data.market(context, prefix='MonitoredID', price_monitoring=True)

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=monitored,
                                               price=980,
                                               side="Buy",
                                               trader=context["traders"][0],
                                               tforce="GTC",
                                               confirm_order=True
                                               )
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=monitored,
                                               price=980,
                                               side="Sell",
                                               trader=context["traders"][2],
                                               tforce="GTC",
                                               confirm_order=True
                                               )
    marketsTrading.market_check(marketId=monitored,
                                reqd_state='TRADING_MODE_MONITORING_AUCTION')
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


@pytest.fixture(scope='module')
def asset(context):
    new_asset = prep_data.create_asset(context, asset_name='lifecycle_asset', decimals=6)
    return new_asset


@pytest.mark.full
@pytest.mark.market_lifecycle
@pytest.mark.parametrize('price, tradeprice', [
    # 10_000,
    # 100_000,
    (555_555, 1000),
    # (555_555, 1234),
])
def test_market_lifecycle(
        context,
        proposer,
        asset,
        price,tradeprice
):
    """
    Market lifecycle
    """
    traders = prep_data.traders(context, count=3, new_trader_set=True,
                                deposit=True, asset_to_deposit='lifecycle_asset')  # Only need three traders for this test
    starting_balances = get_balances(traders, asset=asset)
    # Create a new oracle
    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5), # avoid interference with other oracles
                              settlement_condition="GtThanEqual",
                              settlement_value="0",  # We should pay attention to all settlement values from this oracle
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True",
                              )
    _market = governMod.Market(context, proposer=proposer, assetId=context['lifecycle_asset'], oracle=oracle)
    marketId, end_state = _market.propose(proposer, state="Enacted")
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, marketId, keep_orders=True,
                           asset_to_use='lifecycle_asset')  # We have no orders to keep, but saves a few seconds.
    order1 = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=5,
        price=tradeprice,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=5,
        price=tradeprice,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        confirm_order=True,
    )
    WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    wait_for_balances_greater([traders[0], traders[1]], [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=asset,
                              market=marketId)

    # This order must send the market to auction state
    for i in range(3):
        order_3 = ordersMod.limit_order_submit(
            context,
            market=marketId,
            size=1000,
            price=price,
            side="Buy",
            trader=traders[2],
            tforce="GTC",
        )
    wait_for_market_state(marketId, 'STATE_SUSPENDED')

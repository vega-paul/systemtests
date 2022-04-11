import pytest

from managers import layer
from modules.acctsMod.accountsMod import CheckAccBalances
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.acctsMod.accountsMod import get_balances, wait_for_balances_greater
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled
from modules.orderMod import ordersMod
from modules.assetsMod import astsMod
from modules.orderMod.ordersMod import WaitOrderFilled
from modules.utils import utils

prep_data = layer.Prep_data()

context = None  # Let's not pass context around everywhere.

@pytest.fixture(scope='module')
def available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return prep_data.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope='module')
def proposer(context,
             available_stakeholders,
             asset,
             ):
    prop = available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(asset)]
    prep_data.top_up_stakeholders_if_needed(stakeholders=[prop], asset=a)
    return prop


@pytest.fixture(scope='module')
def voter(available_stakeholders):
    return available_stakeholders[1][0]


@pytest.fixture(scope='function')
def traders(context):
    return prep_data.traders(context, count=2, deposit=True, trader_type='traders', asset_to_deposit='settlement_asset', new_trader_set=True)


@pytest.fixture(scope='module')
def asset(context):
    new_asset = prep_data.create_asset(context, asset_name='settlement_asset', decimals=5)
    return new_asset


@pytest.mark.full
@pytest.mark.smoke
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
    """
    traders = traders[:2]  # Only need two traders for this test
    starting_balances = get_balances(traders, asset=asset, full_precision=True)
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
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=asset, market=marketId)
    # Check that the general account has been debited. Magic numbers are unfortunate, but this is how much the risk
    # algo wants in margin in a default market for this trade


    CheckAccBalances(traders, starting_balances, [-28819220, -305679721], asset=asset, full_precision=True),
    # Send oracle message to cause the market to enter Trading Terminated
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(marketId)

    # Now send a message to cause the market to settle. (Market requires information about a fair settlement price)
    oracle.send_settlement_price(500)
    wait_for_market_settled(marketId)
    # Original trade at 5 * 1000. Market settles outstanding positions.

    # Trader 1: Loses 500 * 5. = -2500. However, receives "makerFee" as passive party, so overall: -2480.
    # Trader 2: Gains 500 * 5, = 2500, but paid fees ({"makerFee":"20","infrastructureFee":"5","liquidityFee":"1500"}) as
    # aggressor in opening trader. 2500 - 1525 = 975 profit.
    # CheckAccBalances(traders, starting_balances, [-2480, +975], wait=5, asset=asset)
    CheckAccBalances(traders, starting_balances, [-248000000, +97500000], wait=5, asset=asset, full_precision=True)
    # Check no margin balance remaining
    assert not any(get_balances(traders, type="ACCOUNT_TYPE_MARGIN", market=marketId, asset=asset))
    # Check we get an error if we attempt to trade again.
    with pytest.raises(AssertionError, match=r".*Unable to.*"):
        order3ref, order3id = ordersMod.limit_order_submit(
            context,
            market=marketId,
            size=5,
            price=1000,
            side="Sell",
            trader=traders[1],
            tforce="GTC",
            confirm_order=True,
            max_retries=0,
        )
    CheckAccBalances(traders, starting_balances, [-248000000, +97500000], asset=asset, full_precision=True)

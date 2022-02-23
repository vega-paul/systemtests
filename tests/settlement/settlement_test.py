import pytest

from managers import layer
from modules.acctsMod.accountsMod import CheckAccBalances
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.acctsMod.accountsMod import get_balances
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled
from modules.utils import utils

prep_data = layer.Prep_data()

context = None  # Let's not pass context around everywhere.


@pytest.fixture(scope='module')
def available_stakeholders(context):
    stakeholder_type = ("valid_proposer", 2, context["spam_protection_proposal_min_tokens"])
    return prep_data.stakeholders(context, stakeholder_type,
                                  force_new=False)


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
def liq_prov(proposer):
    return marketsTrading.GetLiqProfile(provider=proposer)


@pytest.fixture(scope='module')
def voter(available_stakeholders):
    return available_stakeholders[1][0]


@pytest.fixture(scope='function')
def traders(context):
    return prep_data.traders(context, count=5, deposit=True, trader_type='traders')

@pytest.fixture(scope='module')
def asset(context):
    return prep_data.create_asset(context)

@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.settlement
def test_settlement_with_simple_oracle(
        context,
        proposer,
        liq_prov,
        voter,
        traders,
        asset,
):
    """
    0002-STTL-001
    Open orders are settled when active market receives termination signal/price from oracle.
    """
    traders = traders[:2]  # Only need two traders for this test
    starting_balances = get_balances(traders, asset=asset)
    # Create a new oracle. Source is the proposer of the market. Add some random chars to the key names to avoid
    # interference with other oracles in other tests in this/other modules.
    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThanEqual",
                              settlement_value="0",  # We should pay attention to all settlement values from this oracle
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True",)
    market = governMod.NewMarket(context,
                                 proposer=proposer,
                                 voter=voter,
                                 assetId=asset,
                                 liqProv=liq_prov,
                                 state="Enacted",
                                 oracle=oracle,
                                 )
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, market, keep_orders=True)  # We have no orders to keep, but saves a few seconds.
    order1 = ordersMod.Limit_Order_Submit(
        context,
        market=market,
        size=5,
        price=1000,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.Limit_Order_Submit(
        context,
        market=market,
        size=5,
        price=1000,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        confirm_order=True,
    )
    WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    assert all(get_balances(traders, type="ACCOUNT_TYPE_MARGIN", asset=asset, market=market))
    # Check that the general account has been debited. Magic numbers are unfortunate, but this is how much the risk
    # algo wants in margin in a default market for this trade
    CheckAccBalances(traders, starting_balances, [-288, -3057], asset=asset)
    # Send oracle message to cause the market to enter Trading Terminated
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(market)
    # Now send a message to cause the market to settle. (Market requires information about a fair settlement price)
    oracle.send_message({oracle.settlement_key_name: "500"})
    wait_for_market_settled(market)
    # Original trade at 5 * 1000. Market settles outstanding positions.
    # Trader 1: Loses 500 * 5. = -2500. However, receives "makerFee" as passive party, so overall: -2480.
    # Trader 2: Gains 500 * 5, but paid fees ({"makerFee":"20","infrastructureFee":"5","liquidityFee":"1500"}) as
    # aggressor in opening trader. 2500 - 1525 = 975 profit.
    CheckAccBalances(traders, starting_balances, [-2480, +975], wait=5, asset=asset)
    # Check no margin balance remaining
    assert not any(get_balances(traders, type="ACCOUNT_TYPE_MARGIN", market=market, asset=asset))
    # Check we get an error if we attempt to trade again.
    with pytest.raises(AssertionError, match=r".*Unable to confirm order.*"):
        order3ref, order3id = ordersMod.Limit_Order_Submit(
            context,
            market=market,
            size=5,
            price=1000,
            side="Sell",
            trader=traders[1],
            tforce="GTC",
            confirm_order=True,
            max_retries=0,
        )
    CheckAccBalances(traders, starting_balances, [-2480, +975], asset=asset)

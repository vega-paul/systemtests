import logging
import pytest
import time

from managers import layer
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils

prep_data = layer.Prep_data()

context = None  # Let's not pass context around everywhere.


@pytest.fixture(scope='module')
def available_stakeholders(context):
    stakeholder_type = ("valid_proposer", 2, context["spam_protection_proposal_min_tokens"])
    return prep_data.stakeholders(context, stakeholder_type,
                                  force_new=False)
@pytest.fixture(scope='module')
def proposer(available_stakeholders):
    return available_stakeholders[0][0]

@pytest.fixture(scope='module')
def liq_prov(proposer):
    return marketsTrading.GetLiqProfile(provider=proposer)

@pytest.fixture(scope='module')
def voter(available_stakeholders):
    return available_stakeholders[1][0]

@pytest.fixture(scope='function')
def traders(context):
    return prep_data.traders(context, count=5, deposit=True, trader_type='traders')


@pytest.mark.full
@pytest.mark.smoke
def test_settlement_with_simple_oracle(
        context,
        proposer,
        liq_prov,
        voter,
        traders,
):
    """
    Open orders are settled when active market receives termination signal/price from oracle.
    """
    traders = traders[:2]  # Only need two traders for this test
    starting_balances = get_balances(traders)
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
                                 assetId=context["AssetID_Enacted"],
                                 liqProv=liq_prov,
                                 state="Enacted",
                                 oracle=oracle,
                                 )
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.EndAuctionPriceAndLiquidity(context, market)
    ordersMod.EndAuctionBidAsk(context, market)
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
    wait_for_order_filled(order2ref)
    # Magic numbers are unfortunate, but this is how much the risk algo wants in margin in a default market for this
    # trade
    check_balances(starting_balances, get_balances(traders), [-5716, -594932])
    # Send oracle message to cause the market to enter Trading Terminated
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(market)
    # Now send a message to cause the market to settle. (Market requires information about a fair settlement price)
    oracle.send_message({oracle.settlement_key_name: "1000"})
    wait_for_market_settled(market)
    check_balances(starting_balances, starting_balances)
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
        )
    check_balances(starting_balances, starting_balances)


def get_balances(traders):
    balances = []
    for trader in traders:
        accounts = apiMod.get_api_accounts(partyId=layer.Prep_data.context['walletsPubKeys'][trader])["accounts"]
        balance = int(accounts[0]["balance"])
        logging.info(f"Retrieved balance for trader: {trader} : {balance}")
        balances.append(balance)
    return balances

def check_balances(start_balances, new_balances, diff=None):
    """Checks that the second balances have been modified by the list of diffs."""
    assert len(start_balances) == len(new_balances)
    if diff is None:
        diff = [0]*len(start_balances)
    for i in range(len(start_balances)):
        logging.info(f"Expecting {start_balances[i]} + {diff[i]} to equal {new_balances[i]}")
        assert start_balances[i] + diff[i] == new_balances[i]

def wait_for_order_filled(order_ref, timeout=10):
    order_status = False
    start = time.time()
    order = ordersMod.Get_Order_ByRef(order_ref)
    if "status" in order:
        order_status = order["status"]
    logging.info(order)
    while time.time() < start + timeout and order_status != "STATUS_FILLED":
        time.sleep(0.2)
        order = ordersMod.Get_Order_ByRef(order_ref)
        if "status" in order:
            order_status = order["status"]
        logging.info(f"Waiting for order to be filled... {order}")
    assert order_status == "STATUS_FILLED"

def wait_for_market_state(market_id, expected_state, timeout=10):
    start = time.time()
    logging.info(market_id)
    market = marketsTrading.GetMarket(market_id)
    logging.info(market)
    if "state" in market:
        state = market["state"]
    while time.time() < start + timeout and state != expected_state:
        time.sleep(0.2)
        market = marketsTrading.GetMarket(market_id)
        if "state" in market:
            state = market["state"]
        logging.info(f"State is currently: {state}")
    assert state == expected_state

def wait_for_market_terminated(market_id):
    wait_for_market_state(market_id, "STATE_TRADING_TERMINATED")

def wait_for_market_settled(market_id):
    wait_for_market_state(market_id, "STATE_SETTLED")

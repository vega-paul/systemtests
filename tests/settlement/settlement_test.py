import logging
import pytest
import time

from managers import layer
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.smartContractsMod import stakingMod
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

@pytest.fixture(scope='module')
def asset(context):
    return prep_data.create_asset(context)

@pytest.mark.full
@pytest.mark.smoke
def test_settlement_with_simple_oracle(
        context,
        proposer,
        liq_prov,
        voter,
        traders,
        asset,
):
    """
    Open orders are settled when active market receives termination signal/price from oracle.
    Test to satisfy Acceptance Criteria 0028-GOVE-019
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
    ordersMod.CancelOrdersResetMarket(context, market, cancel_orders=False)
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
    # Check *some* margin has been taken
    assert all(get_balances(traders, account_type="ACCOUNT_TYPE_MARGIN", market=market))
    # Check that the general account has been debited. Magic numbers are unfortunate, but this is how much the risk
    # algo wants in margin in a default market for this trade
    check_balances(traders, starting_balances, [-296, -3057], asset=asset)
    # Send oracle message to cause the market to enter Trading Terminated
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(market)
    # Now send a message to cause the market to settle. (Market requires information about a fair settlement price)
    oracle.send_message({oracle.settlement_key_name: "500"})
    wait_for_market_settled(market)
    # Original trade at 5 * 1000. Market settles outstanding positions.
    # Trader 1: Loses 500 * 5. = -2500. TODO: Work out why they lose an extra 20. Could be a bug?
    # Trader 2: Gains 500 * 5, but paid fees ({"makerFee":"20","infrastructureFee":"5","liquidityFee":"1500"}) as
    # aggressor in opening trader. 2500 - 1525 = 975 profit.
    check_balances(traders, starting_balances, [-2480, +975], wait=5, asset=asset)
    # Check no margin balance remaining
    assert not any(get_balances(traders, account_type="ACCOUNT_TYPE_MARGIN", market=market))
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
    check_balances(traders, starting_balances, [-2480, +975], asset=asset)


def get_balances(traders,
                 account_type="ACCOUNT_TYPE_GENERAL",
                 asset=None,
                 market=None,
                 ):
    balances = []
    for trader in traders:
        accounts = apiMod.get_api_accounts(partyId=layer.Prep_data.context['walletsPubKeys'][trader])["accounts"]
        logging.info(accounts)
        logging.info(asset)
        accounts = [account for account in accounts if account["type"] == account_type]
        if asset:
            accounts = [account for account in accounts if account["asset"] == asset]
        if market:
            accounts = [account for account in accounts if account["market"] == market]

        assert len(accounts) == 1
        balance = int(accounts[0]["balance"])
        logging.info(f"Retrieved balance for trader: {trader} : {balance}")
        balances.append(balance)
    return balances


def check_balances(traders, start_balances, diff=None, wait=0, asset=None):
    """Checks that the second balances have been modified by the list of diffs."""
    new_balances = get_balances(traders, asset=asset)
    if diff is None:
        diff = [0]*len(start_balances)
    assert len(start_balances) == len(new_balances) == len(diff)
    expected_balances = [b + d for b, d in zip(start_balances, diff)]
    logging.info(f"Expecting {expected_balances} to equal {new_balances}")
    now = time.time()
    while time.time() < now + wait and expected_balances != new_balances:
        time.sleep(0.2)
        logging.info(f"Waiting for {expected_balances} to equal {new_balances}")
        new_balances = get_balances(traders, asset=asset)
    assert expected_balances == new_balances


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
    state = None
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

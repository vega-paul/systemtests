import logging
import time

import pytest

from managers import layer
from modules.acctsMod.accountsMod import CheckAccBalances
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.acctsMod.accountsMod import get_balances, wait_for_balances_greater
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled
from modules.orderMod import ordersMod
from modules.utils import utils

from modules.orderMod.ordersMod import WaitOrderFilled
prep_data = layer.Prep_data()


# todo: move this function to some module
def calculate_trade_outcomes_for_parties(buy_price=None, sell_price=None, settlement_price=None, size=1):
    """
    Calculate and return the profit and loss for parties of a trade
    Return:
        buy_outcome (int): positive(for profit) or negative(for loss) value
        sell_outcome (int): positive(for profit) or negative(for loss) value
    """
    buy_outcome = sell_outcome = 0
    if buy_price < settlement_price:
        buy_outcome = (settlement_price - buy_price) * size
    else:
        buy_outcome = (buy_price - settlement_price) * size
    if sell_price < settlement_price:
        sell_outcome = (sell_price - settlement_price) * size
    else:
        sell_outcome = (settlement_price - sell_price) * size
    return buy_outcome, sell_outcome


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


@pytest.fixture(scope='function')
def settlement_traders(context):
    yield prep_data.traders(context, count=2, deposit=True, trader_type='traders', new_trader_set=True, deposit_amount=2000)


@pytest.fixture(scope='module')
def asset(context):
    new_asset = prep_data.create_asset(context)
    return new_asset


@pytest.mark.full
@pytest.mark.settlement
def test_full_balance_restored_if_no_position_exists(
    context,
    proposer,
    settlement_traders,
    asset
):
    """
    0002-STTL-011
    When active market receives termination signal/price from oracle, if no trade has happened, the full amount is
    returned to general account balance
    """
    # create a regular trading session, as follows:
    # 1/3 create an oracle
    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    # 2/3 create a market
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle)
    marketId, end_state = _market.propose(proposer, state="Enacted")
    # 3/3 Take the market into continuous trading
    ordersMod.reset_market(context, marketId, keep_orders=True)

    # create two traders on the market
    traders = settlement_traders[:2]
    # place two non-matching orders that will NOT generate a trade
    order_profile_dict = [
        {"market": marketId, 'size': 1, 'price': 1000, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": marketId, 'size': 1, 'price': 1300, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'}
    ]
    buy_side, sell_side = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=asset, market=marketId)

    # after orders are placed, margin accounts are created and balances are recorded
    buy_margin_pre_trade, sell_margin_pre_trade = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_MARGIN", market=marketId)
    buy_general_pre_trade, sell_general_pre_trade = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_GENERAL")

    # Send oracle message to cause the market to enter Trading Terminated
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(marketId)
    # make sure there are no changes to balances since no trade has happened
    buy_margin_post_trade, sell_margin_post_trade = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_MARGIN", market=marketId)
    buy_general_post_trade, sell_general_post_trade = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_GENERAL")
    assert buy_margin_pre_trade == buy_margin_post_trade
    assert sell_margin_pre_trade == sell_margin_post_trade
    assert buy_general_pre_trade == buy_general_post_trade
    assert sell_general_pre_trade == sell_general_post_trade

    # Now send a message to cause the market to settle. (Market requires information about a fair settlement price)
    oracle.send_message({oracle.settlement_key_name: "1100"})
    wait_for_market_settled(marketId)
    wait_for_balances_greater(traders, [buy_general_post_trade, sell_general_post_trade], type="ACCOUNT_TYPE_GENERAL", asset=asset)

    general_acc_bal_settled_buy, general_acc_bal_settled_sell = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_GENERAL")
    margin_acc_bal_settled_buy, margin_acc_bal_settled_sell = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_MARGIN", market=marketId)

    # check that general account balances are restored
    assert general_acc_bal_settled_buy == buy_general_pre_trade + buy_margin_pre_trade
    assert general_acc_bal_settled_sell == sell_general_pre_trade + sell_margin_pre_trade
    assert margin_acc_bal_settled_buy == margin_acc_bal_settled_sell == 0



@pytest.mark.settlement
@pytest.mark.parametrize('desired_market_state', ['regular',
                                                  'suspended',
                                                  'early_settlement'
                                                  ])
def test_balance_adjustment_by_market_status(
    context,
    proposer,
    settlement_traders,
    asset,
    desired_market_state
):
    """
    0002-STTL-002
    When desired market state receives termination signal/price from oracle, cash settled future accounts balance is
    adjusted as per requirement
    """
    # create two traders on the market
    traders = settlement_traders[:2]
    # margin = 0, retrieve initial general account balances
    buy_general_pre_trade, sell_general_pre_trade = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_GENERAL")

    # create a regular trading session, as follows:
    # 1/3 create an oracle
    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    # 2/3 create a market
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle)
    marketId, end_state = _market.propose(proposer, state="Enacted")
    # 3/3 Take the market into continuous trading
    ordersMod.reset_market(context, marketId, keep_orders=True)

    # set expected values for fees, according to test defaults
    maker_fee = 4
    liq_fee = 300
    infra_fee = 1
    taker_fee = infra_fee + maker_fee + liq_fee

    # place matching orders that will generate a trade
    ask = 1000
    bid = 1000
    settlement_price = 1100

    order_profile_dict = [
        {"market": marketId, 'size': 1, 'price': bid, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": marketId, 'size': 1, 'price': ask, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'}
    ]
    buy_side, sell_side = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    sell_order, ord_id_s = sell_side
    WaitOrderFilled(sell_order)

    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=asset, market=marketId)

    # 0002-STTL-010: attempt to settle market early by call the oracle. this oracle should be ignored
    if desired_market_state == "early_settlement":
        oracle.send_settlement_price('1100')
        time.sleep(5)

    # record margin account balances for post trade comparison
    buy_margin_pre_trade, sell_margin_pre_trade = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_MARGIN", market=marketId)

    # 0002-STTL-004: suspend the market
    if desired_market_state == "suspended":
        ordersMod.reset_market(context, marketId, keep_orders=True, state_reqd="TRADING_MODE_MONITORING_AUCTION")

    # Send oracle message to cause the market to enter Trading Terminated
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(marketId)
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=asset, market=marketId)

    # record the post trade general and margin accounts balances
    buy_margin_post_trade, sell_margin_post_trade = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_MARGIN", market=marketId)
    buy_general_post_trade, sell_general_post_trade = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_GENERAL")
    # check that margin balances haven't changed'
    assert buy_margin_pre_trade == buy_margin_post_trade
    assert sell_margin_pre_trade == sell_margin_post_trade
    # check that general account balances have been adjusted as per fees applied
    assert buy_general_post_trade == buy_general_pre_trade - buy_margin_pre_trade + maker_fee
    assert sell_general_post_trade == sell_general_pre_trade - sell_margin_pre_trade - taker_fee

    # Settle the market. Market requires information about a fair settlement price
    oracle.send_settlement_price(str(settlement_price))
    wait_for_market_settled(marketId)

    # calculate profit and loss and check final account balances.
    # 0002-STTL-003, 0002-STTL-005: Check no additional fees have been applied at settlement stage
    buy_outcome, sell_outcome = calculate_trade_outcomes_for_parties(bid, ask, settlement_price)
    buy_balance_delta = buy_outcome + maker_fee
    sell_balance_delta = sell_outcome - taker_fee

    CheckAccBalances(traders=traders,
                     start_balances=[buy_general_pre_trade, sell_general_pre_trade],
                     diff=[buy_balance_delta, sell_balance_delta],
                     wait=5,
                     asset=asset)


@pytest.mark.problematic
def test_settlement_before_termination(
    context,
    proposer,
    settlement_traders,
    asset
):
    """
    0002-STTL-002
    When desired market state receives termination signal/price from oracle, cash settled future accounts balance is
    adjusted as per requirement
    """
    # create two traders on the market
    traders = settlement_traders[:2]

    buy_general_pre_trade, sell_general_pre_trade = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_GENERAL")

    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle)
    marketId, end_state = _market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, marketId, keep_orders=True)

    # send the first settlement price, valid, but to be ignored later
    oracle.send_settlement_price('80')

    # place matching orders that will generate a trade
    order1 = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=1,
        price=1000,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=1,
        price=1000,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=asset, market=marketId)
    # record margin account balances for post trade comparison
    buy_margin_trade1, sell_margin_trade1 = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_MARGIN", market=marketId)
    buy_gen_trade1, sell_gen_trade1 = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_GENERAL", market=marketId)

    #####################
    logging.info(f"\n buy margin trade 1: {buy_margin_trade1}"
                 f"\n sell margin trade 1:{sell_margin_trade1}"
                 f"\n buy gen trade 1: {buy_gen_trade1}"
                 f"\n sell gen trade 1:{sell_gen_trade1}"
                 )

    # send the final settlement price which will be used
    oracle.send_settlement_price('1100')

    # place other matching orders to prove that we can
    order3 = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=1,
        price=1100,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order4ref, order4id = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=1,
        price=1100,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order4ref)

    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=asset, market=marketId)
    # record margin account balances for post trade comparison
    buy_margin_trade2, sell_margin_trade2 = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_MARGIN", market=marketId)
    buy_gen_trade2, sell_gen_trade2 = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_GENERAL")
    #####################
    logging.info(f"\n buy margin trade 2: {buy_margin_trade2}"
                 f"\n sell margin trade 2:{sell_margin_trade2}"
                 f"\n buy gen trade 2: {buy_gen_trade2}"
                 f"\n sell gen trade 2:{sell_gen_trade2}"
                 )

    # terminate market
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(marketId)
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=asset, market=marketId)

    # automatic settlement should occur
    wait_for_market_settled(marketId)
    # set expected values for fees, according to test defaults. these values are valid for 1@1000 orders
    maker_fee = 4
    liq_fee = 300
    infra_fee = 1
    taker_fee = infra_fee + maker_fee + liq_fee

    buy_settled, sell_settled = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_GENERAL")
    logging.info(f"\n buy balance: {buy_settled} "
                 f"\nsell balance {sell_settled}")


@pytest.mark.problematic
def test_settlement_before_termination_no_trades(
    context,
    proposer,
    settlement_traders,
    asset
):
    """
    0002-STTL-002
    When desired market state receives termination signal/price from oracle, cash settled future accounts balance is
    adjusted as per requirement
    """
    # create two traders on the market
    traders = settlement_traders[:2]

    buy_general_pre_trade, sell_general_pre_trade = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_GENERAL")

    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle)
    marketId, end_state = _market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, marketId, keep_orders=True)

    # send the first settlement price, valid, but to be ignored later
    oracle.send_settlement_price('80')

    # send the final settlement price which will be used
    oracle.send_settlement_price('1100')

    # terminate market
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(marketId)
    wait_for_market_settled(marketId)
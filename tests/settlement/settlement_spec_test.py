import time

import pytest

from modules.acctsMod import accountsMod
from modules.acctsMod.accountsMod import check_account_balances
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.acctsMod.accountsMod import get_balances, wait_for_balances_greater
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled, GetPartyPosition
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.orderMod.ordersMod import WaitOrderFilled
from settings import busEventTypeDict


# todo: move this function to some module
def calculate_trade_outcomes_for_parties(buy_price=None, sell_price=None, settlement_data=None, size=1):
    """
    Calculate and return the profit and loss for parties of a trade
    Return:
        buy_outcome (int): positive(for profit) or negative(for loss) value
        sell_outcome (int): positive(for profit) or negative(for loss) value
    """
    buy_outcome = sell_outcome = 0
    if buy_price < settlement_data:
        buy_outcome = (settlement_data - buy_price) * size
    else:
        buy_outcome = (buy_price - settlement_data) * size
    if sell_price < settlement_data:
        sell_outcome = (sell_price - settlement_data) * size
    else:
        sell_outcome = (settlement_data - sell_price) * size
    return buy_outcome, sell_outcome


@pytest.fixture(scope='module')
def available_stakeholders(context):
    return networkMod.stakeholders(context, force_new=False)


@pytest.fixture(scope='module')
def proposer(context,
             available_stakeholders,
             asset,
             ):
    prop = available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(asset)]
    networkMod.top_up_stakeholders_if_needed(stakeholders=[prop], asset=a)
    return prop


@pytest.fixture(scope='function')
def settlement_traders(context):
    yield marketsTrading.traders(context, count=2, deposit=True, new_trader_set=True, deposit_amount=2000)


@pytest.mark.full
@pytest.mark.settlement
def test_full_balance_restored_if_no_position_exists(
        context,
        proposer,
        settlement_traders,
        asset
):
    """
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
    _market.propose(proposer, state="Enacted")
    # 3/3 Take the market into continuous trading
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # create two traders on the market
    traders = settlement_traders[:2]
    # place two non-matching orders that will NOT generate a trade
    order_profile_dict = [
        {"market": _market.id, 'size': 1, 'price': 1000, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": _market.id, 'size': 1, 'price': 1300, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'}
    ]
    buy_side, sell_side =utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="Margin", asset=asset, market=_market.id)

    # after orders are placed, margin accounts are created and balances are recorded
    buy_margin_pre_trade, sell_margin_pre_trade = get_balances(traders, asset=asset, type="Margin",
                                                               market=_market.id)
    buy_general_pre_trade, sell_general_pre_trade = get_balances(traders, asset=asset, type="General")

    # Send oracle message to cause the market to enter Trading Terminated
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)
    # make sure there are no changes to balances since no trade has happened
    buy_margin_post_trade, sell_margin_post_trade = get_balances(traders, asset=asset, type="Margin",
                                                                 market=_market.id)
    buy_general_post_trade, sell_general_post_trade = get_balances(traders, asset=asset, type="General")
    assert buy_margin_pre_trade == buy_margin_post_trade
    assert sell_margin_pre_trade == sell_margin_post_trade
    assert buy_general_pre_trade == buy_general_post_trade
    assert sell_general_pre_trade == sell_general_post_trade

    # Now send a message to cause the market to settle. (Market requires information about a fair settlement price)
    oracle.send_message({oracle.settlement_key_name: "1100"})
    wait_for_market_settled(_market.id)
    wait_for_balances_greater(traders, [buy_general_post_trade, sell_general_post_trade], type="General",
                              asset=asset)

    general_acc_bal_settled_buy, general_acc_bal_settled_sell = get_balances(traders, asset=asset,
                                                                             type="General")
    margin_acc_bal_settled_buy, margin_acc_bal_settled_sell = get_balances(traders, asset=asset,
                                                                           type="Margin", market=_market.id)

    # check that general account balances are restored
    assert general_acc_bal_settled_buy == buy_general_pre_trade + buy_margin_pre_trade
    assert general_acc_bal_settled_sell == sell_general_pre_trade + sell_margin_pre_trade
    assert margin_acc_bal_settled_buy == margin_acc_bal_settled_sell == 0


@pytest.mark.full
@pytest.mark.settlement
@pytest.mark.parametrize('desired_market_state', ['regular',
                                                  'suspended'])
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
    0002-STTL-003: This mechanism does not incur fees to traders that have open positions that are settled at expiry.
    0002-STTL-005: This mechanism does not incur fees to traders that have open positions that are settled at expiry.
    Also covers:
    0016-PFUT-007 Settlement at expiry works correctly
    """
    # create two traders on the market
    traders = settlement_traders[:2]
    # margin = 0, retrieve initial general account balances
    buy_initial_balance, sell_initial_balance = get_balances(traders, asset=asset, type="General")

    # create a regular trading session, as follows:
    # 1/3 create an oracle
    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              settlement_number_decimal_places=5,
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    # 2/3 create a market
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle)
    _market.propose(proposer, state="Enacted")
    # 3/3 Take the market into continuous trading
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # set expected values for fees, according to test defaults
    maker_fee = 4
    liq_fee = 300
    infra_fee = 1
    taker_fee = infra_fee + maker_fee + liq_fee

    # place matching orders that will generate a trade
    ask = 1000
    bid = 1000
    settlement_data = 1100

    order1 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=bid,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=ask,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        confirm_order=True,
    )

    WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="Margin", asset=asset, market=_market.id)

    # record margin account balances for post trade termination comparison
    buy_margin_pre_trade_termination, sell_margin_pre_trade_termination = get_balances(traders, asset=asset,
                                                                                       type="Margin",
                                                                                       market=_market.id)

    # 0002-STTL-004: suspend the market
    if desired_market_state == "suspended":
        ordersMod.reset_market(context, _market.id, keep_orders=True, state_reqd="TRADING_MODE_MONITORING_AUCTION")

    # Send oracle message to cause the market to enter Trading Terminated
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)
    wait_for_balances_greater(traders, [0, 0], type="Margin", asset=asset, market=_market.id)

    if desired_market_state == "regular":

        # margins will change after termination for active market so we need to wait until theny change
        accountsMod.wait_for_balance_not(buy_margin_pre_trade_termination, traders[0], 'Margin', asset=asset)
        accountsMod.wait_for_balance_not(sell_margin_pre_trade_termination, traders[1], 'Margin', asset=asset)

        # record the post trade general and margin accounts balances
        buy_margin_post_trade_termination, sell_margin_post_trade_termination = get_balances(traders, asset=asset,
                                                                                             type="Margin",
                                                                                             market=_market.id)

        # check that margin balances have changed as we MTM just pre termination so this will adjust margin as now time based
        assert buy_margin_pre_trade_termination < buy_margin_post_trade_termination
        assert sell_margin_pre_trade_termination < sell_margin_post_trade_termination
    else:
        buy_margin_post_trade_termination, sell_margin_post_trade_termination = get_balances(traders, asset=asset,
                                                                                             type="Margin",
                                                                                             market=_market.id)
        # check that margin balances have changed as we MTM just pre termination so this will adjust margin as now time based
        assert buy_margin_pre_trade_termination == buy_margin_post_trade_termination
        assert sell_margin_pre_trade_termination == sell_margin_post_trade_termination

        buy_general_post_trade, sell_general_post_trade = get_balances(traders, asset=asset, type="General")
    # Settle the market. Market requires information about a fair settlement price
    oracle.send_settlement_data(str(settlement_data), precision=oracle.settlement_number_decimal_places)
    wait_for_market_settled(_market.id)

    # calculate trade outcomes, scale values and convert to int
    buy_side_win = maker_fee + settlement_data - bid
    sell_side_loss = taker_fee + settlement_data - ask
    scaled_win = astsMod.scale_to_asset_decimal_places(asset=asset, amount=buy_side_win)
    scaled_loss = astsMod.scale_to_asset_decimal_places(asset=asset, amount=sell_side_loss)
    check_account_balances(traders, [buy_initial_balance, sell_initial_balance], diff=[scaled_win, -scaled_loss], wait=30, asset=asset)


@pytest.mark.full
@pytest.mark.settlement
def test_settlement_before_termination(
        context,
        proposer,
        settlement_traders,
        asset
):
    """
    # 0002-STTL-010
    When multiple settlement messages are sent before trading termination, only the last one is considered
    """
    # create two traders on the market
    traders = settlement_traders[:2]

    buy_initial_balance, sell_initial_balance = get_balances(traders, asset=asset, type="General")

    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle)
    _market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # send the first settlement price, valid, but to be ignored later
    oracle.send_settlement_data('80')

    # place matching orders that will generate a trade
    ask = bid = 1000
    order1 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=bid,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=ask,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order2ref)

    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="Margin", asset=asset, market=_market.id)

    # send the final settlement price which will be used
    settle_price = 1100
    oracle.send_settlement_data(str(settle_price))

    marketsTrading.wait_for_party_positions(context, traders[0], openVolume=100000)
    marketsTrading.wait_for_party_positions(context, traders[1], openVolume=-100000)

    # place other matching orders to prove that we can
    order3 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=bid,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order4ref, order4id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=ask,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order4ref)
    wait_for_balances_greater(traders, [0, 0], type="Margin", asset=asset, market=_market.id)

    marketsTrading.wait_for_party_positions(context, traders[0], openVolume=200000)
    marketsTrading.wait_for_party_positions(context, traders[1], openVolume=-200000)

    # terminate market
    oracle.send_message({oracle.termination_key_name: "True"})
    # automatic settlement should occur
    wait_for_market_settled(_market.id)

    # make sure trading termination still happened
    trading_updated_reference = utils.scan_events(busEventTypeDict.get("MarketUpdated")["Name"],
                                                  marketId=_market.id,
                                                  tmout=time.time() + 5,
                                                  search_list=["STATE_TRADING_TERMINATED"]
                                                  )
    assert len(trading_updated_reference) == 1, f"event answer:{trading_updated_reference}"

    # set expected values for fees, according to test defaults. these values are valid for 1@1000 orders
    maker_fee = 4
    liq_fee = 300
    infra_fee = 1
    taker_fee = infra_fee + maker_fee + liq_fee

    # calculate trade outcomes, scale values and convert to int
    buy_side_win = 2 * (maker_fee + settle_price - bid)
    sell_side_loss = 2 * (taker_fee + settle_price - ask)
    scaled_win = astsMod.scale_to_asset_decimal_places(asset=asset, amount=buy_side_win)
    scaled_loss = astsMod.scale_to_asset_decimal_places(asset=asset, amount=sell_side_loss)

    # get latest balance
    buy_final_balance, sell_final_balance = get_balances(traders, asset=asset, type="General")

    assert buy_final_balance == buy_initial_balance + scaled_win
    assert sell_final_balance == sell_initial_balance - scaled_loss

    marketsTrading.wait_for_party_positions(context, traders[0], openVolume=0)
    marketsTrading.wait_for_party_positions(context, traders[1], openVolume=0)


@pytest.mark.full
@pytest.mark.settlement
@pytest.mark.parametrize('source,settlement_data', [
    ('margin_only', 1050),
    ('margin_and_general', 1500),
    ('loss_socialisation', 3000)
])
def test_collateral_taken_from(
        context,
        proposer,
        settlement_traders,
        asset,
        source,
        settlement_data
):
    """
    0002-STTL-006
    Market is settled, collateral due is attempted from the trader's margin account first
    0002-STTL-007
    Market is settled, margin is insufficient, collateral due is attempted from the trader's general account
    0002-STTL-008
    Market is settled, collateral due is insufficient in margin and trader accounts, attempted from the insurance pool
    0002-STTL-009
    Market is settled, if collateral due is insufficient in margin and trader accounts,
    then it is attempted from the insurance pool
        """
    # create two traders on the market
    traders = settlement_traders[:2]
    # margin = 0, retrieve initial general account balances
    buy_initial_balance, sell_initial_balance = get_balances(traders, asset=asset, type="General")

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
    _market.propose(proposer, state="Enacted")
    # 3/3 Take the market into continuous trading
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # set expected values for fees, according to test defaults
    maker_fee = 4
    liq_fee = 300
    infra_fee = 1
    taker_fee = infra_fee + maker_fee + liq_fee

    # place matching orders that will generate a trade
    ask = 1000
    bid = 1000

    order1 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=bid,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=ask,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        confirm_order=True,
    )

    WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="Margin", asset=asset, market=_market.id)

    # Send oracle message to cause the market to enter Trading Terminated
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(_market.id)
    wait_for_balances_greater(traders, [0, 0], type="Margin", asset=asset, market=_market.id)

    # record the post trade general and margin accounts balances
    buy_margin_post_trade_termination, sell_margin_post_trade_termination = get_balances(traders, asset=asset,
                                                                                         type="Margin",
                                                                                         market=_market.id)
    buy_general_post_trade, sell_general_post_trade = get_balances(traders, asset=asset, type="General")

    # Settle the market
    oracle.send_settlement_data(str(settlement_data))
    wait_for_market_settled(_market.id)

    profit = astsMod.scale_to_asset_decimal_places(asset, amount=settlement_data - bid)
    loss = astsMod.scale_to_asset_decimal_places(asset, amount=settlement_data- ask)
    maker_fee = astsMod.scale_to_asset_decimal_places(asset=asset, amount=maker_fee)
    taker_fee = astsMod.scale_to_asset_decimal_places(asset=asset, amount=taker_fee)

    # record the post settlement general accounts balances
    expected_buyer_account_balance = buy_initial_balance + profit + maker_fee
    # 0002-STTL-006
    if source == 'margin_only':

        check_account_balances(traders, [buy_initial_balance, sell_initial_balance], [profit+maker_fee, -loss-taker_fee],
                         wait=30, asset=asset)
        buy_general_post_settle, sell_general_post_settle = get_balances(traders, asset=asset,
                                                                         type="General")
        # margin is sufficient to cover collateral due
        assert sell_margin_post_trade_termination > loss
        # winning side gets profit and maker fee
        assert buy_general_post_settle == expected_buyer_account_balance
        # losing side gets remainder of margin account added
        margin_left = sell_margin_post_trade_termination - loss
        assert sell_general_post_settle == sell_general_post_trade + margin_left
    # 0002-STTL-007 todo:get margin account for this one
    if source == 'margin_and_general':
        check_account_balances(traders, [buy_initial_balance, sell_initial_balance], [profit + maker_fee, -loss - taker_fee],
                         wait=30, asset=asset)
        buy_general_post_settle, sell_general_post_settle = get_balances(traders, asset=asset,
                                                                         type="General")
        # check that margin is insufficient to handle collateral due
        assert sell_margin_post_trade_termination < loss
        # winning side gets profit and maker fee
        assert buy_general_post_settle == expected_buyer_account_balance
        # losing side is left with remainder of general account
        assert sell_general_post_settle == sell_general_post_trade + sell_margin_post_trade_termination - loss
    # 0002-STTL-008
    if source == 'margin_general_and_insurance_pool':
        check_account_balances(traders, [buy_initial_balance, sell_initial_balance], [profit + maker_fee, -sell_initial_balance],
                         wait=30, asset=asset)
        buy_general_post_settle, sell_general_post_settle = get_balances(traders, asset=asset,
                                                                         type="General")
        # winning side gets profit and maker fee, but no loss socialisation occurs
        assert buy_general_post_settle == expected_buyer_account_balance
        # losing side general account is empty
        assert sell_general_post_settle == 0
    # 0002-STTL-009
    if source == 'loss_socialisation':
        # make sure the losing party account is drained
        check_account_balances([traders[1]],
                         start_balances=[sell_initial_balance],
                         diff=[-sell_initial_balance],
                         wait=30,
                         asset=asset)
        buy_general_post_settle, sell_general_post_settle = get_balances(traders, asset=asset,
                                                                         type="General")
        # winning side gets profit and maker fee, but pays loss socialisation fee
        assert buy_general_post_settle < expected_buyer_account_balance

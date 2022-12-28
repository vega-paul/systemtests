import time

import pytest

from modules.govMod import governMod
from modules.assetsMod import astsMod
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.acctsMod import accountsMod
import logging
from modules.utils import utils
from settings import busEventTypeDict


@pytest.mark.full
@pytest.mark.position_resolution
def test_position_resolution(
        context,
        market,
):
    """
        Test to satisfy the below acceptance criteria for position resolution
        0012-POSR-001 - All orders of distressed traders are closed
        0012-POSR-002 - Open positions of distressed traders are closed
        0012-POSR-003 - One market order submitted for net liability of distressed trader
        0012-POSR-004 - Mark price never updated during the position resolution process
        0012-POSR-005 - Non distressed traders who traded with distressed traders are settled correctly
    """
    # A new market and a trader with very less balance is created as part of test set up
    marketsTrading.traders(context, count=1, deposit=True, deposit_amount=1300, new_trader_set=True,
                           trader_type='distressed')
    # Save the party ID for the party with less deposit to assert later
    # This will be the party who will be distressed
    party_to_be_distressed = context["distressed"][0]

    # Get the party balances before starting the test and assert
    party_gen_acc_bal, party_margin_acc_bal = get_party_balance(context, trader=party_to_be_distressed)
    # Assert that the acc balance of party is equal to the initial deposit
    assert party_gen_acc_bal == astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1300)
    # Assert that the party's margin account balance is 0
    assert party_margin_acc_bal == 0

    # Populate the order for the trader to be distressed - this will be order that will be filled
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=2,
                                                   price=105,
                                                   side="Sell",
                                                   trader=party_to_be_distressed,
                                                   tforce="GTC"
                                                   )
    # Populate another order for the trader to be distressed - this order will NOT be filled
    # But will be cancelled when the trader is distressed
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=1,
                                                   price=5000,
                                                   side="Sell",
                                                   trader=party_to_be_distressed,
                                                   tforce="GTC"
                                                   )

    party_orders = get_orders_for_party(pubKey=context["pubkeys"][party_to_be_distressed], expectedNoOfOrders=2)
    status_list = [order['status'] for order in party_orders["orders"]]
    # Assert the total number of filled and active orders for the trader to be distressed
    assert status_list.count(
        "STATUS_ACTIVE") == 1, f"Expected 1 active order for party, but found: {status_list.count('STATUS_ACTIVE')}"
    assert status_list.count(
        "STATUS_FILLED") == 1, f"Expected 1 filled order for party, but found: {status_list.count('STATUS_FILLED')}"
    # Get list of positions for party
    party_position = marketsTrading.GetPartyPosition(context, party_to_be_distressed, posFld="openVolume")

    # The open position for the party is 2 units SELL at 105 as per our order earlier Note: (-2) indicates SELL position
    assert party_position == str(marketsTrading.apply_position_precision(market=market, size=-2))

    # Get the party balances after starting the test and assert
    party_gen_acc_bal, party_margin_acc_bal = get_party_balance(context, trader=party_to_be_distressed)
    # Assert that the acc balance of party is zero
    assert party_gen_acc_bal == 0
    # Assert that the party's margin account balance is greater than 0
    assert party_margin_acc_bal > 0

    # Create more traders
    marketsTrading.traders(context, 2, deposit=True, new_trader_set=True)

    # Place orders for the above traders to move the price up and distress the trader with small deposit
    # The below orders will fill and move the price UP
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=200,
                                                   price=4000,
                                                   side="Sell",
                                                   trader=context["traders"][0],
                                                   tforce="GTC"
                                                   )

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=200,
                                                   price=4000,
                                                   side="Buy",
                                                   trader=context["traders"][1],
                                                   tforce="GTC"
                                                   )

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=200,
                                                   price=4001,
                                                   side="Buy",
                                                   trader=context["traders"][1],
                                                   tforce="GTC"
                                                   )

    # Get the market mark price and store to assert later
    mark_price = get_mark_price(marketId=market, expectedPrice="4000")

    # The above orders should have executed and the party would be distressed by now
    # Check for Settle Distressed Event for the Party
    check_settle_distressed_event(context, pubKey=context["pubkeys"][party_to_be_distressed])

    # Get party orders after the trader is distressed
    party_orders = get_orders_for_party(pubKey=context["pubkeys"][party_to_be_distressed], expectedNoOfOrders=2)

    status_list = [order['status'] for order in party_orders["orders"]]
    assert status_list.count("STATUS_ACTIVE") == 0
    # TODO: Confirm the below and update if required - Action Muthu
    assert status_list.count("STATUS_STOPPED") == 1

    # Get list of positions for party after being distressed
    party_position = marketsTrading.GetPartyPosition(context, party_to_be_distressed, posFld="openVolume")

    # Position for party is 0 as the trader has been distressed and his position liquidated
    assert party_position == str(0)

    # Get the distressed trader's account balance - should be all zero as the balance should have been confiscated
    party_gen_acc_bal, party_margin_acc_bal = get_party_balance(context, trader=party_to_be_distressed)
    assert party_gen_acc_bal == 0
    assert party_margin_acc_bal == 0
    # Assert only one market order of type Network is created for the market
    network_orders = get_orders_for_party(pubKey="network", expectedNoOfOrders=1)
    scaled_size = str(marketsTrading.apply_position_precision(market=market, size=2))
    check_market_order_for_network(orders=network_orders, side="SIDE_BUY", size=scaled_size, marketID=market)

    # Get All trades for market and check if there is 1 Network Bad and 1 Network Good trade
    market_trades = marketsTrading.GetTradesForMarket(market)
    check_trades_for_network(trades=market_trades)

    # Check that the markPrice is never updated during the processing of distressed trader
    curr_mark_price = get_mark_price(marketId=market)
    assert mark_price == curr_mark_price, f"Mark price updated from {mark_price} to {curr_mark_price}"

    # register balances for normal traders for further comparison
    party_gen_acc_bal1, party_margin_acc_bal1 = get_party_balance(context, trader=context["traders"][0])
    party_gen_acc_bal2, party_margin_acc_bal2 = get_party_balance(context, trader=context["traders"][1])
    logging.info(f'SELL SIDE BEFORE: {party_gen_acc_bal1, party_margin_acc_bal1}')
    logging.info(f'BUY SIDE BEFORE: {party_gen_acc_bal2, party_margin_acc_bal2}')

    # Create one more trade to change mark price trigger changes to account balances for remaining traders
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=1,
                                                   price=8000,
                                                   side="Sell",
                                                   trader=context["traders"][0],
                                                   tforce="GTC"
                                                   )

    ord_ref2, ord_id2 = ordersMod.limit_order_submit(context,
                                                     market=market,
                                                     size=1,
                                                     price=8000,
                                                     side="Buy",
                                                     trader=context["traders"][1],
                                                     tforce="GTC"
                                                     )
    ordersMod.WaitOrderFilled(ord_ref2)

    # general and margin balances are changed after last trade
    party_gen_acc_bal4, party_margin_acc_bal4 = get_party_balance(context, trader=context["traders"][1])
    party_gen_acc_bal3, party_margin_acc_bal3 = get_party_balance(context, trader=context["traders"][0])

    assert party_gen_acc_bal2 != party_gen_acc_bal4
    assert party_margin_acc_bal2 != party_margin_acc_bal4

    assert party_gen_acc_bal1 != party_gen_acc_bal3
    assert party_margin_acc_bal1 != party_margin_acc_bal3


@pytest.mark.full
@pytest.mark.position_resolution
def test_staking_account_not_used_for_position_resolution(context, proposer):
    """
    0012-POSR-006
    When a distressed party has a staking account with the same currency as the settlement currency of the market where
    it's distressed the staking account is NOT used in margin search and liquidation.
    """

    new_market = governMod.Market(context, proposer)
    new_market.propose(proposer)
    market = new_market.id
    ordersMod.reset_market(context, market, keep_orders=True)

    # create a trader with low balance, to be distressed
    trader = networkMod.stakeholders(context=context,
                                     stakeholder_type="trader_with_stake",
                                     force_new=True,
                                     deposit=True,
                                     deposit_amount=1300,
                                     top_up_stake=False)

    party_to_be_distressed = trader[0][0]
    trader_pubkey = trader[0][1]
    # add some stake to it
    networkMod.set_stake_holder(context=context,
                                no_tokens=1000,
                                eth_account=context["trader_with_stake"][0][2],
                                pub_wallet=trader_pubkey,
                                already_scaled=False)

    stake = networkMod.get_parties_stake(partyId=trader[0][1])
    initial_stake_balance = int(stake["currentStakeAvailable"])

    # Get the initial party balances
    party_gen_acc_bal, party_margin_acc_bal = get_party_balance(context, trader=party_to_be_distressed)
    # Assert that the acc balance of party is equal to the initial deposit and margin is zero
    assert party_gen_acc_bal == astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1300)
    assert party_margin_acc_bal == 0

    # Place an order for the trader to be distressed - this order will be filled
    ord_ref1, ord_id1 = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=2,
                                                   price=105,
                                                   side="Sell",
                                                   trader=party_to_be_distressed,
                                                   tforce="GTC"
                                                   )
    # Place another order - this order will NOT be filled but will be cancelled when the trader is distressed
    ord_ref2, ord_id2 = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=1,
                                                   price=5000,
                                                   side="Sell",
                                                   trader=party_to_be_distressed,
                                                   tforce="GTC"
                                                   )

    party_orders = get_orders_for_party(pubKey=trader_pubkey, expectedNoOfOrders=2)
    status_list = [order['status'] for order in party_orders["orders"]]
    # Assert the total number of filled and active orders for the trader to be distressed
    assert status_list.count("STATUS_ACTIVE") == 1
    assert status_list.count("STATUS_FILLED") == 1

    # Get the party balances after starting the test and assert that:
    party_gen_acc_bal, party_margin_acc_bal = get_party_balance(context, trader=party_to_be_distressed)
    # the general acc balance of party is zero
    assert party_gen_acc_bal == 0
    # the party's margin account balance is greater than 0
    assert party_margin_acc_bal > 0

    # Create more traders
    marketsTrading.traders(context, 2, deposit=True, new_trader_set=True)

    # Place matching orders for the above traders to move the price up and distress initial trader with small deposit
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=200,
                                                   price=4000,
                                                   side="Sell",
                                                   trader=context["traders"][0],
                                                   tforce="GTC"
                                                   )

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=200,
                                                   price=4000,
                                                   side="Buy",
                                                   trader=context["traders"][1],
                                                   tforce="GTC"
                                                   )

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=200,
                                                   price=4001,
                                                   side="Buy",
                                                   trader=context["traders"][1],
                                                   tforce="GTC"
                                                   )

    # The above orders should have executed and the party would be distressed by now
    # Check for Settle Distressed Event for the Party
    check_settle_distressed_event(context, pubKey=context["pubkeys"][party_to_be_distressed], market=market)
    # make sure the remaining order of this party has been stopped
    ordersMod.wait_for_order_status(ord_ref2, 'STATUS_STOPPED')
    remaining_position = marketsTrading.GetPartyPosition(context, party_to_be_distressed)
    assert int(remaining_position['openVolume']) == 0
    # doublecheck the stake balance value and make sure it is intact
    stake = networkMod.get_parties_stake(partyId=trader[0][1])
    final_stake_balance = int(stake["currentStakeAvailable"])

    assert initial_stake_balance == final_stake_balance


@pytest.mark.full
@pytest.mark.position_resolution
def test_party_is_closed_out_if_distressed_at_auction_exit(context, proposer):
    """
    0012-POSR-007
    When a party is distressed at the point of leaving an auction it should get closed out immediately.
    """
    # A trader with very low balance is created as part of test set up
    party_to_be_distressed = marketsTrading.traders(context, count=1, deposit=True, deposit_amount=1300, new_trader_set=True, trader_type='distressed')[0]
    tr1, tr2 = marketsTrading.traders(context, count=2, new_trader_set=True)

    # Get the initial party balances
    party_gen_acc_bal, party_margin_acc_bal = get_party_balance(context, trader=party_to_be_distressed)
    # Assert that the acc balance of party is equal to the initial deposit and margin is zero
    assert party_gen_acc_bal == astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1300)
    assert party_margin_acc_bal == 0

    new_market = governMod.Market(context, proposer)
    new_market.propose(proposer)
    market = new_market.id
    ordersMod.reset_market(context, market)

    # Place an order for the trader to be distressed - this order will be filled
    ord_ref1, ord_id1 = ordersMod.limit_order_submit(context,
                                                     market=market,
                                                     size=2,
                                                     price=105,
                                                     side="Sell",
                                                     trader=party_to_be_distressed,
                                                     tforce="GTC"
                                                     )
    ordersMod.reset_market(context, market, state_reqd='TRADING_MODE_MONITORING_AUCTION', keep_orders=True)

    # Place another order - this order will NOT be filled but will be cancelled when the trader is distressed
    ord_ref2, ord_id2 = ordersMod.limit_order_submit(context,
                                                     market=market,
                                                     size=1,
                                                     price=5000,
                                                     side="Sell",
                                                     trader=party_to_be_distressed,
                                                     tforce="GTC"
                                                     )

    # Place matching orders with other parties which fill when market is continuous and distress the above trader
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=200,
                                                   price=4000,
                                                   side="Sell",
                                                   trader=tr1,
                                                   tforce="GTC"
                                                   )

    ord_ref2, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=200,
                                                   price=4000,
                                                   side="Buy",
                                                   trader=tr2,
                                                   tforce="GTC"
                                                   )
    # Leave auction
    ordersMod.reset_market(context, market, keep_orders=True)
    ordersMod.WaitOrderFilled(ord_ref2)

    # Get the final balances for distressed party
    party_gen_acc_bal, party_margin_acc_bal = get_party_balance(context, trader=party_to_be_distressed)
    assert party_gen_acc_bal == 0
    assert party_margin_acc_bal == 0
    # Check for Distressed Event for the Party
    check_settle_distressed_event(context, pubKey=context["pubkeys"][party_to_be_distressed], market=market)


def check_trades_for_network(trades=None):
    count_network_good_trade = 0
    count_network_bad_trade = 0

    for trade in trades:
        if trade["type"] == "TYPE_NETWORK_CLOSE_OUT_GOOD":
            count_network_good_trade += 1
            # Assert key data from the network bad trade
            # The seller of this trade should be network
            assert trade["buyer"] == "network"
        elif trade["type"] == "TYPE_NETWORK_CLOSE_OUT_BAD":
            count_network_bad_trade += 1
            # Assert key data from the network bad trade
            # The seller of this trade should be network
            assert trade["seller"] == "network"
    # There should be 1 network good and 1 network bad trade
    assert count_network_good_trade == 1
    assert count_network_bad_trade == 1


def get_party_balance(context, trader=None):
    party_gen_acc_bal = 0
    party_margin_acc_bal = 0

    party_gen_acc_bal = accountsMod.GetPartyAccountBal(context=context, trader=trader,
                                                       accType="General", asset=context["AssetID"])
    logging.info(f"Party General Account balance is {party_gen_acc_bal}")
    party_margin_acc_bal = accountsMod.GetPartyAccountBal(context=context, trader=trader,
                                                          accType="Margin", asset=context["AssetID"])
    logging.info(f"Party Margin Account balance is {party_margin_acc_bal}")
    return party_gen_acc_bal, party_margin_acc_bal


def check_market_order_for_network(orders=None, side=None, size=None, marketID=None):
    # First loop through and find the correct network orders
    count_network_order = 0
    for i in range(0, len(orders["orders"])):
        if (
                orders["orders"][i]["marketId"] == marketID
        ):
            if (
                    orders["orders"][i]["side"] == side
            ):
                if (
                        orders["orders"][i]["size"] == size
                ):
                    if (
                            orders["orders"][i]["type"] == "TYPE_NETWORK"
                    ):
                        if (
                                orders["orders"][i]["price"] == "0"
                        ):
                            assert orders["orders"][i]["reference"].startswith("LS-")
                            count_network_order += 1
    # Assert Only one market order is created for closing out distressed trades
    assert count_network_order == 1


def get_orders_for_party(pubKey=None, expectedNoOfOrders=None):
    # Get the orders for the party
    now = time.time()
    party_orders = '?'
    while time.time() <= now + 10:
        party_orders = ordersMod.GetOrdersByParty(pubKey)
        if expectedNoOfOrders is not None and (party_orders["orders"]) != expectedNoOfOrders:
            time.sleep(0.2)
            continue
        else:
            break
    logging.info(f"List of Orders for Party is {party_orders}")
    return party_orders


def get_mark_price(marketId=None, expectedPrice=None):
    # Get the markPrice for the market
    now = time.time()
    mark_price = '?'
    while time.time() <= now + 10:
        mark_price = marketsTrading.get_market_data(marketId=marketId, marketData="markPrice")
        if expectedPrice is not None and mark_price != expectedPrice:
            time.sleep(0.2)
            continue
        else:
            break
    logging.info(f"Mark price for Market ID {marketId}" is {mark_price})
    return mark_price


def check_settle_distressed_event(context, pubKey=None, market=None):
    market_id = context["MarketID"] if market is None else market
    evtBusTypeList = [busEventTypeDict.get("Distressed")["Name"]]

    events = utils.scan_events(evts=evtBusTypeList,
                               tmout=time.time() + 10,
                               marketId=market_id,
                               pubkey=pubKey
                               )
    assert len(events) == 1, f"Expected 1 BUS_EVENT_TYPE_SETTLE_DISTRESSED event, got {len(events)}"
    logging.info(f"Captured BUS_EVENT_TYPE_SETTLE_DISTRESSED event: {events}")

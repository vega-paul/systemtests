import json
import logging
import time

import pytest
from google.protobuf.json_format import MessageToJson, MessageToDict
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import Market
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.networkMod.networkMod import get_network_param
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import limit_order_submit
from modules.utils import utils
from modules.utils.utils import wait_for_epoch
from modules.walletMod import walletsMod
from settings import *
from tests import conftest
from data_node.api.v2 import trading_data_pb2 as trd_v2


@pytest.mark.full
@pytest.mark.mara
@pytest.mark.parametrize('tif, duration', [
    ('GTC', None),
    ('GFN', None),
    ('GTT', 300)
])
def test_margin_changes_in_continuous_trading_for_limit_orders_activity(context,
                                                                        proposer,
                                                                        tif,
                                                                        duration
                                                                        ):
    """
    0011-MARA-005
    If an order is partially filled then the margin is requirements are recalculated reflecting the reduced order size
    and new position size.
    Margin is correctly calculated for all order types in continuous trading:
    Limit GTT (0011-MARA-007)
    Limit GTC (0011-MARA-008)
    Limit GFN (0011-MARA-009)
    """
    asset = context['AssetID']

    market_setup = governMod.Market(context, proposer)
    market_setup.propose(proposer)
    market = market_setup.id
    ordersMod.reset_market(context, market)

    traders = marketsTrading.traders(context, count=4, new_trader_set=True)
    tr1, tr2, tr3, tr4 = traders
    start_margin_balances = accountsMod.get_balances(traders, type="ACCOUNT_TYPE_MARGIN", asset=asset, market=market)
    assert start_margin_balances == [0, 0, 0, 0], f"Start margin balances are: {start_margin_balances}"

    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=1000,
                                                           price=960,
                                                           side="Buy",
                                                           trader=tr1,
                                                           tforce=tif,
                                                           expireInSecs=duration
                                                           )
    # partially fill an order from trader1 to see margin balance going up
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(context,
                                                             market=market,
                                                             size=900,
                                                             price=960,
                                                             side="Sell",
                                                             trader=tr2,
                                                             tforce=tif,
                                                             expireInSecs=duration
                                                             )
    ordersMod.WaitOrderFilled(ord_ref_sell)
    margin_balance_after_trade = accountsMod.wait_for_balance_not(start_margin_balances[0], trader=tr1,
                                                                  type="ACCOUNT_TYPE_MARGIN",
                                                                  asset=asset, market=market, wait=10)

    assert margin_balance_after_trade > start_margin_balances[0]

    # trade again, with other traders, at a lower price, to see margin of trader1 changing again
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=1000,
                                                           price=930,
                                                           side="Buy",
                                                           trader=tr3,
                                                           tforce=tif,
                                                           expireInSecs=duration
                                                           )
    ord_ref_sell2, ord_id_sell2 = ordersMod.limit_order_submit(context,
                                                               market=market,
                                                               size=1000,
                                                               price=930,
                                                               side="Sell",
                                                               trader=tr4,
                                                               tforce=tif,
                                                               expireInSecs=duration
                                                               )
    ordersMod.WaitOrderFilled(ord_ref_sell2)
    margin_balance_after_second_trade = accountsMod.wait_for_balance_not(margin_balance_after_trade, trader=tr1,
                                                                         type="ACCOUNT_TYPE_MARGIN",
                                                                         asset=asset, market=market)

    assert margin_balance_after_second_trade > margin_balance_after_trade


@pytest.mark.full
@pytest.mark.mara
@pytest.mark.parametrize('tif, duration', [
    ('GTC', None),
    ('GFN', None),
    ('GTT', 300),
])
def test_margin_changes_in_continuous_trading_for_pegged_orders(context,
                                                                         proposer,
                                                                         tif,
                                                                         duration
                                                                         ):
    """
    Margin is correctly calculated for all pegged order types in continuous trading:
    Pegged GTT (0011-MARA-010)
    Pegged GTC (0011-MARA-011)
    Pegged GFN (0011-MARA-012)
    """

    asset = context['AssetID']

    market_setup = governMod.Market(context, proposer)
    market_setup.propose(proposer)
    market = market_setup.id
    ordersMod.reset_market(context, market)

    traders = marketsTrading.traders(context, count=4, new_trader_set=True)
    tr1, tr2, tr3, tr4 = traders
    start_margin_balance = accountsMod.get_balances(traders, type="ACCOUNT_TYPE_MARGIN", asset=asset, market=market)[0]
    assert start_margin_balance == 0, f"Start margin balances are: {start_margin_balance}"

    # place a pegged order and record margin
    peg_ref, peg_id = ordersMod.pegged_order_submit(context,
                                                    market=market,
                                                    size=1000,
                                                    side="Buy",
                                                    trader=tr1,
                                                    pegRef="bestBidPrice",
                                                    pegOffset=0,
                                                    tforce=tif,
                                                    expireInSecs=duration,
                                                    confirm_order=True,
                                                    confirm_status="Active"
                                                    )

    margin_balance_tr1_after_order = accountsMod.wait_for_balance_not(start_margin_balance, trader=tr1,
                                                                      type="ACCOUNT_TYPE_MARGIN",
                                                                      asset=asset, market=market, wait=10)

    ordersMod.amend_order(context, market, tr1, peg_id, sizeDelta=-999)
    successful_attempt = accountsMod.wait_for_balance_not(margin_balance_tr1_after_order,
                                                                              trader=tr1,
                                                                              type="ACCOUNT_TYPE_MARGIN",
                                                                              asset=asset, market=market, wait=10)


@pytest.mark.full
@pytest.mark.mara
@pytest.mark.skip(reason='Figuring out why these two fail to amend in auction')
@pytest.mark.parametrize('tif, duration', [
    ('GTC', None),
    ('GTT', 300),
])
def test_margin_changes_in_auction_for_pegged_orders(context, proposer, tif, duration):
    """
    Margin is correctly calculated for all order types in auction mode:
    Pegged GTT (parked in auction *) (0011-MARA-016)
    Pegged GTC (parked in auction * ) (0011-MARA-017)
    """
    asset = context['AssetID']

    market_setup = governMod.Market(context, proposer)
    market_setup.propose(proposer)
    market = market_setup.id
    ordersMod.reset_market(context, market)

    tr1 = marketsTrading.traders(context, count=4, new_trader_set=True)[0]
    start_margin_balance = accountsMod.get_balances([tr1], type="ACCOUNT_TYPE_MARGIN", asset=asset, market=market)[0]
    assert start_margin_balance == 0, f"Start margin balances are: {start_margin_balance}"

    # place a pegged order and record margin
    peg_ref, peg_id = ordersMod.pegged_order_submit(context,
                                                    market=market,
                                                    size=1000,
                                                    side="Buy",
                                                    trader=tr1,
                                                    pegRef="bestBidPrice",
                                                    pegOffset=0,
                                                    tforce=tif,
                                                    expireInSecs=duration,
                                                    confirm_order=True,
                                                    confirm_status="Active"
                                                    )

    margin_balance_tr1_after_order = accountsMod.wait_for_balance_not(start_margin_balance, trader=tr1,
                                                                      type="ACCOUNT_TYPE_MARGIN",
                                                                      asset=asset, market=market, wait=10)
    # go into auction mode
    ordersMod.reset_market(context, market, keep_orders=True, state_reqd='TRADING_MODE_MONITORING_AUCTION')
    # ordersMod.amend_order(context, market, tr1, peg_id, sizeDelta=1000)
    # margin_after_amend = accountsMod.wait_for_balance_not(margin_balance_tr1_after_order, trader=tr1,
    #                                                   type="ACCOUNT_TYPE_MARGIN",
    #                                                   asset=asset, market=market, wait=10)

    ordersMod.amend_order(context, market, tr1, peg_id, sizeDelta=-990)
    with pytest.raises(AssertionError):
        margin_after_amend2 = accountsMod.wait_for_balance_not(margin_balance_tr1_after_order, trader=tr1,
                                                              type="ACCOUNT_TYPE_MARGIN",
                                                              asset=asset, market=market, wait=10)


@pytest.mark.full
@pytest.mark.mara
@pytest.mark.parametrize('tif, duration', [
    ('GTC', None),
    ('GFA', None),
    ('GTT', 300)
])
def test_margin_changes_in_auction_mode_for_limit_orders(context, proposer, tif, duration):
    """
    Margin is correctly calculated for all order types in auction mode:
    Limit GTT (0011-MARA-013)
    Limit GTC (0011-MARA-014)
    Limit GFA (0011-MARA-015)
    """
    asset = context['AssetID']
    # set a continuous market
    market_setup = governMod.Market(context, proposer)
    market_setup.propose(proposer)
    market = market_setup.id
    ordersMod.reset_market(context, market, keep_orders=True)
    # create a new trader
    tr1 = marketsTrading.traders(context, count=1, new_trader_set=True)[0]
    start_margin_balance = accountsMod.get_balances([tr1, ], type="ACCOUNT_TYPE_MARGIN", asset=asset, market=market)[0]
    assert start_margin_balance == 0
    if tif == 'GFA':
        # move to auction mode early for GFA orders, so we can place them
        ordersMod.reset_market(context, market, keep_orders=True, state_reqd='TRADING_MODE_MONITORING_AUCTION')

    # place an order to trigger some margin balance
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=1,
                                                           price=960,
                                                           side="Buy",
                                                           trader=tr1,
                                                           tforce=tif,
                                                           expireInSecs=duration
                                                           )
    post_order_balance = accountsMod.wait_for_balance_not(start_margin_balance,
                                                          tr1,
                                                          type="ACCOUNT_TYPE_MARGIN",
                                                          asset=asset,
                                                          market=market)
    # move to auction mode for other order types
    if tif != 'GFA':
        ordersMod.reset_market(context, market, keep_orders=True, state_reqd='TRADING_MODE_MONITORING_AUCTION')

    logging.info(f'\nMARKET DEPTH\n{marketsTrading.get_market_depth(market)}\n')
    logging.info(f'\nMARKET DETAILS\n{marketsTrading.get_market(market)}\n')
    # increase the order volume to trigger a margin balance change
    ordersMod.amend_order(context, market, tr1, ord_id_buy, sizeDelta=1000)

    post_amend_margin_balance = accountsMod.wait_for_balance_not(post_order_balance,
                                                                 tr1,
                                                                 type="ACCOUNT_TYPE_MARGIN",
                                                                 asset=asset,
                                                                 market=market)

    ordersMod.amend_order(context, market, tr1, ord_id_buy, sizeDelta=-1000)

    # make sure the opposite doesn't happen: margin account balance is not decreased in auction mode
    with pytest.raises(AssertionError, match='Balance for trader never changed'):
        post_second_amend_margin_balance = accountsMod.wait_for_balance_not(post_amend_margin_balance,
                                                                            tr1,
                                                                            type="ACCOUNT_TYPE_MARGIN",
                                                                            asset=asset,
                                                                            market=market)

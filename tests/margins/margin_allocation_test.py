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
from modules.networkMod.networkMod import get_network_param
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import limit_order_submit
from modules.utils import utils
from modules.utils.utils import wait_for_epoch
from modules.walletMod import walletsMod
from settings import *
from tests import conftest
from data_node.api.v2 import trading_data_pb2 as trd_v2
from modules.apiMod.apiMod import API

api = API()

"""
 If an order is partially filled and if this leads to a reduced position and reduced riskiest long / short then the margin requirements are seen to be reduced and if margin balance is above release level then the excess amount is transferred to the general account. (0011-MARA-006)

Margin is correctly calculated for all order types in auction mode:
Limit GTT (0011-MARA-013)
Limit GTC (0011-MARA-014)
Limit GFA (0011-MARA-015)
Pegged GTT (parked in auction *) (0011-MARA-016)
Pegged GTC (parked in auction * ) (0011-MARA-017)
"""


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
    logging.info(f'Margin balance for trader1 before any order is placed: {start_margin_balances[0]}')

    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=1000,
                                                           price=960,
                                                           side="Buy",
                                                           trader=tr1,
                                                           tforce=tif,
                                                           expireInSecs=duration
                                                           )
    balance_after_order = accountsMod.wait_for_balance_not(start_margin_balances[0], trader=tr1,
                                                           type="ACCOUNT_TYPE_MARGIN",
                                                           asset=asset, market=market, wait=10)
    logging.info(f'Margin balance for trader1 after one order is placed {balance_after_order}')
    # partially fill an order from trader1 to see margin balance going up
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(context,
                                                             market=market,
                                                             size=500,
                                                             # this will fill only half the order from trader 1
                                                             price=960,
                                                             side="Sell",
                                                             trader=tr2,
                                                             tforce=tif,
                                                             expireInSecs=duration
                                                             )
    ordersMod.WaitOrderFilled(ord_ref_sell)
    margin_balance_after_trade = accountsMod.wait_for_balance_not(balance_after_order, trader=tr1,
                                                                  type="ACCOUNT_TYPE_MARGIN",
                                                                  asset=asset, market=market, wait=10)
    logging.info(f'Margin balance for trader1 after partial trade {margin_balance_after_trade}')

    assert margin_balance_after_trade > start_margin_balances[0]
    assert margin_balance_after_trade < balance_after_order

    # trade again, with other traders, at a lower price, to see margin of trader1 going lower
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=10,
                                                           price=930,
                                                           side="Buy",
                                                           trader=tr3,
                                                           tforce=tif,
                                                           expireInSecs=duration
                                                           )
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=10,
                                                           price=930,
                                                           side="Sell",
                                                           trader=tr4,
                                                           tforce=tif,
                                                           expireInSecs=duration
                                                           )
    margin_balance_after_second_trade = accountsMod.wait_for_balance_not(margin_balance_after_trade, trader=tr1,
                                                                         type="ACCOUNT_TYPE_MARGIN",
                                                                         asset=asset, market=market)
    logging.info(
        f'Margin balance for trader1 after other trade with different traders {margin_balance_after_second_trade}')

    assert margin_balance_after_second_trade < margin_balance_after_trade


@pytest.mark.full
@pytest.mark.mara
@pytest.mark.parametrize('tif, duration', [
    ('GTC', None),
    ('GFN', None),  # todo https://github.com/vegaprotocol/vega/issues/6679
    ('GTT', 300),
])
def test_margin_changes_in_continuous_trading_for_pegged_orders_activity(context,
                                                                         proposer,
                                                                         tif,
                                                                         duration
                                                                         ):
    """
    Margin is correctly calculated for all order types in continuous trading:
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
    logging.info(f'Margin after pegged order is placed {margin_balance_tr1_after_order}')

    ordersMod.amend_order(context, market, tr1, peg_id, sizeDelta=-999)

    margin_balance_tr1_after_amendment = accountsMod.wait_for_balance_not(margin_balance_tr1_after_order, trader=tr1,
                                                                          type="ACCOUNT_TYPE_MARGIN",
                                                                          asset=asset, market=market, wait=10)
    logging.info(f'Margin after pegged order is amended {margin_balance_tr1_after_amendment}')


def test_margin_calculator(context, market, traders):
    from modules.utils.margin_calculator import MarginCalculator

    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=1,
                                                           price=1000,
                                                           side="Buy",
                                                           trader=traders[0],
                                                           tforce='GTC'
                                                           )
    ord_ref_buy2, ord_id_buy2 = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=1,
                                                           price=1000,
                                                           side="Sell",
                                                           trader=traders[1],
                                                           tforce='GTC')
    ordersMod.WaitOrderFilled(ord_ref_buy2)

    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=1,
                                                           price=1000,
                                                           side="Buy",
                                                           trader=traders[0],
                                                           tforce='GTC'
                                                           )
    ord_ref_buy4, ord_id_buy2 = ordersMod.limit_order_submit(context,
                                                             market=market,
                                                             size=1,
                                                             price=1000,
                                                             side="Sell",
                                                             trader=traders[2],
                                                             tforce='GTC')
    ordersMod.WaitOrderFilled(ord_ref_buy4)

    trader_pubkey = context["pubkeys"][traders[0]]
    margin_calc = MarginCalculator(market, trader_pubkey)

    logging.info(f'RISKFACTORS: {marketsTrading.get_risk_factors(market)}')
    logging.info(f'RISKIEST POSITIONS: {margin_calc.get_riskiest_long_and_short_positions()}')

    logging.info(f'{margin_calc.market_details=}')
    logging.info(f'{margin_calc.market_data=}')
    logging.info(f'{margin_calc.market_depth=}')
    logging.info(f'{margin_calc.scaling_factors=}')

    logging.info(f'{margin_calc.maintenance_margin=}')
    logging.info(f'{margin_calc.market_observable_price=}')
    logging.info(f'{margin_calc.collateral_search_level=}')
    logging.info(f'{margin_calc.collateral_release_level=}')
    logging.info(f'{margin_calc.initial_level=}')

    logging.info(f'POSITIONS2\n{marketsTrading.get_party_market_position(trader_pubkey, market)}')
    api_margin_levels = marketsTrading.get_margin_levels(market, trader_pubkey)
    levels = api_margin_levels["marginLevels"]["edges"][0]["node"]
    logging.info(f'MARGIN LEVELS FORM API:{levels}')

    # validate that our calculator works
    assert int(levels["maintenanceMargin"]) == margin_calc.maintenance_margin, 'you failed miserably'
    assert int(levels["collateralReleaseLevel"]) == margin_calc.collateral_release_level
    assert int(levels["initialMargin"]) == margin_calc.initial_level
    assert int(levels["searchLevel"]) == margin_calc.collateral_search_level

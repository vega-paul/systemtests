"""
0016-PFUT-001 - trading is terminated by datetime event - covered in test_internal_oracle_filters
0016-PFUT-002 - trading is terminated by external source - covered in test_oracle_settlement_filters
0016-PFUT-003 - csf trading is settled by external source - covered in test_oracle_settlement_filters
0016-PFUT-004 - Either data source can be changed via governance - covered in test_update_term_future_trigger
0016-PFUT-007 Settlement at expiry works correctly - covered in test_balance_adjustment_by_market_status
0016-PFUT-009 - A market that has already settled and is in trading terminated status never processes any more
 lifecycle events, even if the data source sends more valid data - covered in test_settlement_with_simple_oracle
"""


import logging
import time

import pytest

from modules.acctsMod.accountsMod import CheckAccBalances
from modules.govMod import governMod
from modules.acctsMod.accountsMod import get_balances, wait_for_balances_greater
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.assetsMod import astsMod
from modules.orderMod.ordersMod import WaitOrderFilled
from settings import busEventTypeDict



@pytest.fixture(scope='module')
def csf_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope='module')
def csf_proposer(context,
                 available_stakeholders,
                 csf_asset,
                 ):
    prop = available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(csf_asset)]
    networkMod.top_up_stakeholders_if_needed(stakeholders=[prop], asset=a)
    return prop


@pytest.fixture(scope='function')
def csf_traders(context):
    yield marketsTrading.traders(context, count=2, deposit=True, trader_type='traders', new_trader_set=True,
                            deposit_amount=2000)


@pytest.fixture(scope='module')
def csf_asset(context):
    new_asset = astsMod.create_asset(context)
    return new_asset


@pytest.fixture
def market_oracle(context, csf_proposer, csf_asset):
    """
    Create an oracle and a market in trading continuous state
    Return:
        oracle
        market_id
    """
    oracle = governMod.Oracle(context,
                              csf_proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )

    _market = governMod.Market(context, proposer=csf_proposer, assetId=csf_asset, oracle=oracle)
    _market.propose(csf_proposer, state="Enacted")
    ordersMod.reset_market(context, _market.id)
    return oracle, _market.id


@pytest.mark.skip("Cannot change the asset currently, as it is immutable. Test body preserved if later changes will allow for this")
@pytest.mark.csf
def test_asset_cannot_be_changed_by_gov(context, csf_available_stakeholders):
    """
    0051-PROD-003 - The settlement asset / settlement assets cannot be changed on a product via governance
    """
    # create asset
    asset1 = astsMod.create_asset(context)
    # create proposer
    proposer = csf_available_stakeholders[0][0]
    a = list(context.keys())[list(context.values()).index(asset1)]
    networkMod.top_up_stakeholders_if_needed(stakeholders=[proposer], asset=a)
    # create oracle
    oracle1 = governMod.Oracle(context,
                               proposer,
                               settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                               settlement_condition="GtThanEqual",
                               settlement_value="0",
                               termination_key_name="oracle.test.termination" + utils.stringRand(5),
                               termination_value="True"
                               )
    _market = governMod.Market(context, proposer=proposer, assetId=asset1, oracle=oracle1)
    _market.propose(proposer, state="Enacted")

    astsMod.create_asset(context, asset_name="newasset", create_new=True)

    _update = governMod.UpdateMarket(context, marketId=_market.id, proposer=proposer)
    _update.assetId = "somecrapkeyhere"
    logging.info(_update.assetId)

    # todo: revise this test when updating asset becomes testable
    marketId2, end_state2 = _update.propose(proposer)



@pytest.mark.full
@pytest.mark.csf
def test_mark_to_market_settlement(market_oracle, csf_traders, context, csf_asset):
    """0016-PFUT-006 - Mark to market settlement works correctly
    Also covers:
    0003-MTMK-0013 - Market to market settlement with position decimal places > 0 works correctly
    """
    oracle, market_id = market_oracle
    traders = csf_traders
    buy_general_pre_trade, sell_general_pre_trade = get_balances(traders, asset=csf_asset, type="ACCOUNT_TYPE_GENERAL")
    ask = bid = 1000
    maker_fee = 4
    liq_fee = 300
    infra_fee = 1
    taker_fee = liq_fee + infra_fee + maker_fee
    scaled_maker_fee = astsMod.scale_to_asset_decimal_places(asset=csf_asset, amount=maker_fee)
    scaled_taker_fee = astsMod.scale_to_asset_decimal_places(asset=csf_asset, amount=taker_fee)

    order1 = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=1,
        price=bid,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=1,
        price=ask,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order2ref)

    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=csf_asset, market=market_id)

    buy_margin_post_trade, sell_margin_post_trade = get_balances(csf_traders, asset=csf_asset,
                                                                 type="ACCOUNT_TYPE_MARGIN",
                                                                 market=market_id)
    buy_general_post_trade, sell_general_post_trade = get_balances(csf_traders, asset=csf_asset,
                                                                   type="ACCOUNT_TYPE_GENERAL")

    assert buy_general_post_trade == buy_general_pre_trade + scaled_maker_fee - buy_margin_post_trade
    assert sell_general_post_trade == sell_general_pre_trade - scaled_taker_fee - sell_margin_post_trade

    # second trade
    order1 = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=1,
        price=bid,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=1,
        price=ask,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order2ref)

    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=csf_asset, market=market_id)

    buy_margin_post_trade2, sell_margin_post_trade2 = get_balances(csf_traders, asset=csf_asset,
                                                                   type="ACCOUNT_TYPE_MARGIN",
                                                                   market=market_id)
    buy_general_post_trade2, sell_general_post_trade2 = get_balances(traders, asset=csf_asset,
                                                                     type="ACCOUNT_TYPE_GENERAL")

    assert buy_general_post_trade2 == buy_general_post_trade + scaled_maker_fee + buy_margin_post_trade - buy_margin_post_trade2
    assert sell_general_post_trade2 == sell_general_post_trade + sell_margin_post_trade - scaled_taker_fee - sell_margin_post_trade2


# todo: find out why this is failing
@pytest.mark.full
@pytest.mark.csf
@pytest.mark.parametrize('settlement_sent', [
    'before_termination',
    'after_termination'
])
def test_settlement_trigger_priority(context, csf_asset, market_oracle, csf_traders, settlement_sent):
    """
    0016-PFUT-008 - If multiple settlement messages received AFTER trading termination, FIRST VALUE settles the market
    0016-PFUT-010 - If multiple settlement messages received BEFORE trading termination, LAST VALUE settles the market
    0016-PFUT-011 - Once a market is settled, the mark price is equal to the settlement data and this is exposed on
    event bus and market data APIs
    """
    oracle, market_id = market_oracle
    traders = csf_traders
    buy_general_pre_trade, sell_general_pre_trade = get_balances(csf_traders, asset=csf_asset,
                                                                 type="ACCOUNT_TYPE_GENERAL")
    bid = ask = 1000

    order1 = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=1,
        price=bid,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=market_id,
        size=1,
        price=ask,
        side="Sell",
        trader=traders[1],
        tforce="GTC"
    )
    WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=csf_asset, market=market_id)

    maker_fee = 4
    liq_fee = 300
    infra_fee = 1
    taker_fee = liq_fee + infra_fee + maker_fee
    bad_settle_value = 800
    good_settle_value = 1234

    # 0016-PFUT-010
    if settlement_sent == "before_termination":
        # send two consecutive messages where the SECOND one is expected to match
        oracle.send_settlement_price(str(bad_settle_value))
        oracle.send_settlement_price(str(good_settle_value))

        oracle.send_message({oracle.termination_key_name: "True"})
        # no need to wait for termination, market will settle immediately
        wait_for_market_settled(market_id)

    # 0016-PFUT-008
    if settlement_sent == "after_termination":
        oracle.send_message({oracle.termination_key_name: "True"})
        wait_for_market_terminated(market_id)
        # send two consecutive messages where the FIRST one is expected to match
        oracle.send_settlement_price(str(good_settle_value))
        oracle.send_settlement_price(str(bad_settle_value))
        wait_for_market_settled(market_id)

    # 0016-PFUT-011
    scaled_settlement_price = astsMod.scale_to_asset_decimal_places(csf_asset, good_settle_value, 5)
    settlement_price_broadcast = utils.scan_events(busEventTypeDict.get("MarketData")["Name"],
                                                   marketId=market_id,
                                                   tmout=time.time() + 5,
                                                   search_list=[f"\"{scaled_settlement_price}\""])

    for event in settlement_price_broadcast:
        if f"\"markPrice\":\"{scaled_settlement_price}\"" in event:
            logging.info(f"\nEvent bus settlement price message found: {event}")
        else:
            assert False, f"\nEvent bus doesn't contain the settlement price. Event bus: {settlement_price_broadcast}"

    buyer_balance_delta = astsMod.scale_to_asset_decimal_places(asset=csf_asset,
                                                                amount=good_settle_value - ask + maker_fee)
    seller_balance_delta = astsMod.scale_to_asset_decimal_places(asset=csf_asset,
                                                                 amount=bid - good_settle_value - taker_fee)

    CheckAccBalances(traders=csf_traders,
                     start_balances=[buy_general_pre_trade, sell_general_pre_trade],
                     diff=[buyer_balance_delta, seller_balance_delta],
                     wait=10,
                     asset=csf_asset)


import logging
import math
import time

import pytest

from managers import layer
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.genMod import genesis
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils

prep_data = layer.Prep_data()
np = genesis.Genesis()

context = {}
layer.Prep_data.context = context


@pytest.fixture(scope='module', autouse=True)
def setup(context):
    prep_data.traders(context, trader_type='fees_trader_50000', deposit=True, deposit_amount=50000)
    prep_data.traders(context, trader_type='fees_trader_40000', deposit=True, update_balance=True, deposit_amount=40000)
    prep_data.traders(context, trader_type='fees_trader_30000', deposit=True, update_balance=True, deposit_amount=30000)
    prep_data.traders(context, trader_type='fees_trader_1', deposit=True, update_balance=True, deposit_amount=1)
    fee_factors = {'maker_fee': np.market_fee_factors_makerFee,
                   'infrastructure_fee': np.market_fee_factors_infrastructureFee,
                   'liquidity_fee': np.market_liquidity_maximumLiquidityFeeFactorLevel}
    context['fee_factors'] = fee_factors
    return


@pytest.fixture(scope='function', autouse=True)
def fees_test_setup(context):
    yield
    # Tests in this module switch between markets but use the same traders. Let's make sure we cancel these orders after
    # each test.

    ordersMod.cancel_traders_orders(context, traders=context['fees_trader_50000'] + context['fees_trader_40000'] + context['fees_trader_30000'] + context['fees_trader_1'])


@pytest.mark.full
@pytest.mark.fees
@pytest.mark.feebalances
def test_fee_collection(context,
                        market,
                        ):
    """
    Fees are collected during continuous trading mod as per spec.
    (0029-FEES-001) (0029-FEES-002) (0029-FEES-003) (0029-FEES-011)
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=1,
                                                   price=950,
                                                   side="Buy",
                                                   trader=context['fees_trader_50000'][0],
                                                   tforce="GTC",
                                                   confirm_order=True
                                                   )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    trader0_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context['fees_trader_50000'][0]])['orders']
    logging.info(f"{len(trader0_orders)} order by trader 0 ({context['fees_trader_50000'][0]}): {trader0_orders}")
    trader1_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context['fees_trader_40000'][0]])['orders']
    logging.info(f"{len(trader1_orders)} order by trader 1 ({context['fees_trader_40000'][0]}) orders: {trader1_orders}")

    t0_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='General',
                                           asset=context['AssetID'])
    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                           asset=context['AssetID'])
    t0_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t1_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t0_balance = t0_bg + t0_bm
    logging.info(f"Trader 1 balance General: {t1_bg}, Trader 1 balance Margin: {t1_bm}")

    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID'])
    logging.info(f"Infrastructure account balance before trade: {infra_balance}")

    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                            market=market,
                                            size=1,
                                            side="Sell",
                                            trader=context['fees_trader_40000'][0],
                                            tforce="FOK")

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    marketsTrading.CheckFeesForTrade(context, orderId=order_data['id'])

    
    trader0_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context['fees_trader_50000'][0]])
    logging.info(f"{len(trader0_orders)} order by trader 0 ({context['fees_trader_50000'][0]}): {trader0_orders}")
    trader1_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context['fees_trader_40000'][0]])
    logging.info(f"{len(trader1_orders)} order by trader 1 ({context['fees_trader_40000'][0]}) orders: {trader1_orders}")

    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    logging.info(f"List of trades for market {market}: \n{market_trades}")
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)


    assert test_trade, f"Could not find trade for order {order_data['id']}. Trade did not execute (?)"
    t0_bg_post_trade = accountsMod.wait_for_balance_not(t0_bg, context['fees_trader_50000'][0], asset=context['AssetID'])
    t0_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
                                                      asset=context['AssetID'])
    t1_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                                      asset=context['AssetID'])
    t1_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                                      asset=context['AssetID'])

    logging.info(f"t1_bg_post_trade: {t1_bg_post_trade}, t1_bm_post_trade {t1_bm_post_trade}")

    # Check infrastructure fee reaches the infrastructure account
    infra_balance_latest = accountsMod.GetInfraAccountBal(assetId=context['AssetID'])
    logging.info(f"Infrastructure account balance after trade: {infra_balance_latest}")

    test_trade['buyerFee'] = {k:aprec(v) for k,v in test_trade['buyerFee'].items()}
    test_trade['sellerFee'] = {k:aprec(v) for k,v in test_trade['sellerFee'].items()}

    logging.info(f"Fees on trade {test_trade['id']}: buyer = {test_trade['buyerFee']}; seller = {test_trade['sellerFee']}")

    # Check the passive/price maker does not pay fees
    for val in test_trade['buyerFee'].values():
        assert val == 0.0

    # Check maker fee reaches the passive/price maker
    assert t0_bg_post_trade + t0_bm_post_trade == t0_balance + float(test_trade['sellerFee']['makerFee']), "Price maker balance"

    seller_infrastructure_fee = test_trade['sellerFee']['infrastructureFee']
    assert infra_balance + seller_infrastructure_fee == infra_balance_latest, f"Infrastructure balance for asset {context['AssetID']} does not include the fee from trade {test_trade['id']}"
    # Another legacy test simply requires another test to have run, so run it at the end of this one.
    check_buy_sell_fees(context, market, test_trade)


def aprec(amount, asset=None, ovr=None):
    asset = prep_data.context['AssetID'] if asset is None else asset
    return astsMod.remove_asset_precision(asset=asset, precision_amount=amount, override_asset_precision=ovr)


def mprec(amount, market=None, ovr=None):
    market = prep_data.context['MarketID'] if market is None else market
    return marketsTrading.remove_market_precision(market=market, precision_amount=amount, override_market_precision=ovr)


def pprec(amount, market=None, ovr=None):
    market = prep_data.context['MarketID'] if market is None else market
    return marketsTrading.remove_position_precision(market=market, precision_amount=amount, override_position_precision=ovr)


@pytest.mark.skip("Looks like this test never worked as intended. Claims to try to trade in auction, but orders never succeed, since they don't uncross. Presumably the AC doesn't want uncrossing anyway, but rather scheduled auctions? Formerly, the test incorrectly passed because it accidentally grabbed data from a previous test.")
@pytest.mark.full
@pytest.mark.fees
@pytest.mark.feesauction
def test_fees_auction(context,
                      auction_market):
    """
    Fees are collected during auction mode as per spec.
    (0029-FEES-001) (0029-FEES-006)
    """
    t0_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='General',
                                           asset=context['AssetID'])
    t0_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                           asset=context['AssetID'])
    t1_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t0_balance = t0_bg + t0_bm
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=auction_market,
                                                   side="Buy",
                                                   price='980',
                                                   trader=context['fees_trader_50000'][0],
                                                   tforce='GFA',
                                                   confirm_order=True)

    assert ordersMod.find_and_verify_order_event(context,
                                        market=context["MarketID"],
                                        trader=context['fees_trader_50000'][0],
                                        side='Buy',
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce='GFA',
                                        ordtype="Limit"
                                        )

    t0_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='General',
                                           asset=context['AssetID'])
    t0_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                           asset=context['AssetID'])
    t1_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t0_balance = t0_bg + t0_bm
    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID'])
    logging.info(f"Infrastructure account balance before trade: {infra_balance}")

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=auction_market,
                                                   side="Sell",
                                                   price='980',
                                                   trader=context['fees_trader_40000'][0],
                                                   tforce='GFA',
                                                   confirm_order=True)

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    t0_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='General',
                                                      asset=context['AssetID'])
    t0_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
                                                      asset=context['AssetID'])
    t1_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                                      asset=context['AssetID'])
    t1_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                                      asset=context['AssetID'])
    # Wait for the balance for trader 1 to update. Then we know it's safe to proceed
    accountsMod.wait_for_balance_not(t1_bg, trader=context['fees_trader_40000'][0], type='General',
                                     asset=context['AssetID'])
    t0_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='General',
                                                      asset=context['AssetID'])
    t0_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
                                                      asset=context['AssetID'])
    t1_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                                      asset=context['AssetID'])
    t1_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                                      asset=context['AssetID'])

    market_trades = marketsTrading.GetTradesForMarket(marketId=auction_market)
    logging.info(f"List of trades for market {auction_market}: \n{market_trades}")
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)

    assert test_trade, f"Could not find trade for order {order_data['id']}. Trade did no execute (?)"
    buyer_fees = test_trade['buyerFee']
    seller_fees = test_trade['sellerFee']
    logging.info(f"Fees on trade {test_trade['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    # Check the passive/price maker does not pay fees
    for val in buyer_fees.values():
        assert val == '0'

    assert t0_bg_post_trade + t0_bm_post_trade == t0_balance, f"Balance for asset {context['AssetID']} mismatch"
    infra_balance_latest = accountsMod.GetInfraAccountBal(assetId=context['AssetID'])
    logging.info(f"Infrastructure account balance after auction: {infra_balance}")
    assert infra_balance == infra_balance_latest, \
        f"Infrastructure balance for asset {context['AssetID']} mismatch"



@pytest.mark.full
@pytest.mark.fees
@pytest.mark.feesauction_insufficient_balance
def test_fees_auction_insufficient_balance(context,
                                           auction_market):
    """
    Insufficient balance in auction mode. (0029-FEES-008)
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=auction_market,
                                                   side="Buy",
                                                   price='951',
                                                   trader=context['fees_trader_50000'][0],
                                                   tforce='GFA',
                                                   confirm_order=True)

    assert ordersMod.find_and_verify_order_event(context,
                                        market=context["MarketID"],
                                        trader=context['fees_trader_50000'][0],
                                        side='Buy',
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce='GFA',
                                        ordtype="Limit"
                                        )

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=auction_market,
                                                   side="Sell",
                                                   price='951',
                                                   trader=context["fees_trader_1"][0],
                                                   tforce='GFA',
                                                   confirm_order=True)

    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    market_trades = marketsTrading.GetTradesForMarket(marketId=auction_market)
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)

    assert not test_trade, f"Trade found for order {order_data['id']} when insufficient balance to execute"


@pytest.mark.full
@pytest.mark.fees
@pytest.mark.feespegged
def test_fees_pegged_order(context,
                           market):
    """
    Fees are debited from the general (+ margin if needed) account on any "aggressive / price taking" pegged order
    that executed during continuous trading (0029-FEES-004)
    """
    ord_ref, ord_id = ordersMod.pegged_order_submit(context,
                                                    market=market,
                                                    size=3,
                                                    side="Sell",
                                                    trader=context['fees_trader_40000'][0],
                                                    tforce="GTC",
                                                    pegRef="midPrice",
                                                    pegOffset=500,
                                                    )
    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=2,
                                                   price=1500,
                                                   side="Buy",
                                                   trader=context['fees_trader_30000'][0],
                                                   tforce="GTC",
                                                   )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',                       asset=context['AssetID'])
    t2_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_30000'][0], accType='General',
                                           asset=context['AssetID'])
    t1_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t2_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_30000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t1_balance = t1_bg + t1_bm
    t2_balance = t2_bg + t2_bm
    logging.info(f"Trader 1 balance General: {t1_bg}, Trader 1 balance Margin: {t1_bm}")

    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID'])
    logging.info(f"Infrastructure account balance before trade: {infra_balance}")

    ordersMod.limit_order_submit(context,
                                 market=market,
                                 size=2,
                                 price=1200,
                                 side="Sell",
                                 trader=context['fees_trader_40000'][0],
                                 tforce="GTC",
                                 )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    marketsTrading.CheckFeesForTrade(context, orderId=order_data['id'])

    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    test_trade = next((t for t in market_trades if t['buyOrder'] == order_data['id']), None)

    assert test_trade, f"Could not find trade for order {order_data['id']}. Trade did no execute (?)"

    t1_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                                      asset=context['AssetID'])
    t1_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                                      asset=context['AssetID'])
    t2_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_30000'][0], accType='General',
                                                      asset=context['AssetID'])
    t2_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_30000'][0], accType='Margin',
                                                      asset=context['AssetID'])
    logging.info(f"t2_bg_post_trade: {t2_bg_post_trade}, t2_bm_post_trade {t2_bm_post_trade}")

    buyer_fees = test_trade['buyerFee']
    seller_fees = test_trade['sellerFee']
    logging.info(f"Fees on trade {test_trade['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    for val in seller_fees.values():
        assert val == '0'

    for val in buyer_fees.values():
        assert val != '0'


@pytest.mark.full
@pytest.mark.fees
@pytest.mark.feesamend
def test_fees_amend_price(context,
                          market):
    """
    Fees are collected in one case of amends: you amend the price so far that it causes an immediate trade.
    (0029-FEES-005)
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=10,
                                                   price=200,
                                                   side="Buy",
                                                   trader=context['fees_trader_50000'][0],
                                                   tforce="GTC",
                                                   )
    ord_id = ordersMod.find_and_verify_order_event(context,
                                          market=context["MarketID"],
                                          trader=context['fees_trader_50000'][0],
                                          size=10,
                                          price=200,
                                          status="Active",
                                          ordRef=ord_ref,
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )
    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    ordersMod.amend_order(context,
                          market=context["MarketID"],
                          trader=context['fees_trader_50000'][0],
                          orderId=ord_id,
                          price=100
                          )
    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    t0_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='General',
                                           asset=context['AssetID'])
    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                           asset=context['AssetID'])
    t0_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t1_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t0_balance = t0_bg + t0_bm
    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID'])

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=10,
                                                   price=99,
                                                   side="Sell",
                                                   trader=context['fees_trader_40000'][0],
                                                   tforce="FOK",
                                                   )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    marketsTrading.CheckFeesForTrade(context, orderId=order_data['id'])

    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)

    assert test_trade, f"Could not find trade for order {order_data['id']}. Trade did no execute (?)"

    t0_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='General',
                                                      asset=context['AssetID'])
    t0_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
                                                      asset=context['AssetID'])
    t1_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                                      asset=context['AssetID'])
    t1_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                                      asset=context['AssetID'])
    logging.info(f"t1_bg_post_trade: {t1_bg_post_trade}, t1_bm_post_trade {t1_bm_post_trade}")

    buyer_fees = test_trade['buyerFee']
    seller_fees = test_trade['sellerFee']
    logging.info(f"Fees on trade {test_trade['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    for val in buyer_fees.values():
        assert val == '0'

    for val in seller_fees.values():
        assert val != '0'


@pytest.mark.full
@pytest.mark.fees
@pytest.mark.fees_insufficient_balance
def test_price_cont_trad_taker_insufficient_balance(context,
                                                    market):
    """
    During continuous trading, if a trade is matched and the aggressor / price taker has insufficient balance
    in their general (+ margin if needed) account, then the trade doesn't execute
    if maintenance level of trade is not met. (0029-FEES-007)
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=1,
                                                   price=750,
                                                   side="Buy",
                                                   trader=context['fees_trader_50000'][0],
                                                   tforce="GTC",
                                                   confirm_order=True
                                                   )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    logging.info(f"Order id for insufficient funds 1: {order_data['id']}")

    trader0_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context['fees_trader_50000'][0]])['orders']
    logging.info(f"{len(trader0_orders)} order by trader 0 ({context['fees_trader_50000'][0]}): {trader0_orders}")
    trader3_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context["fees_trader_1"][0]])['orders']
    logging.info(f"{len(trader3_orders)} order by trader 3 ({context['fees_trader_1'][0]}) orders: {trader3_orders}")

    t0_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='General',
                                           asset=context['AssetID'])
    t3_bg = accountsMod.GetPartyAccountBal(context, trader=context["fees_trader_1"][0], accType='General',
                                           asset=context['AssetID'])
    t0_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t3_bm = accountsMod.GetPartyAccountBal(context, trader=context["fees_trader_1"][0], accType='Margin',
                                           asset=context['AssetID'])
    t0_balance = t0_bg + t0_bm
    logging.info(f"Trader 3 balance General: {t3_bg}, Trader 3 balance Margin: {t3_bm}")

    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID'])
    logging.info(f"Infrastructure account balance before trade: {infra_balance}")

    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                            market=market,
                                            size=1,
                                            side="Sell",
                                            trader=context["fees_trader_1"][0],
                                            tforce="FOK")

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    logging.info(f"Order id for insufficient funds 2: {order_data['id']}")
    marketsTrading.CheckFeesForTrade(context, orderId=order_data['id'])

    trader0_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context['fees_trader_50000'][0]])
    logging.info(f"{len(trader0_orders)} order by trader 0 ({context['fees_trader_50000'][0]}): {trader0_orders}")
    trader3_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context["fees_trader_1"][0]])
    logging.info(f"{len(trader3_orders)} order by trader 3 ({context['fees_trader_1'][0]}) orders: {trader3_orders}")

    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)

    assert not test_trade, f"Trade found for order {order_data['id']} when insufficient balance to execute. Trade: \n{test_trade}"


@pytest.mark.parametrize(
    "order_param",
    ([0.008, 0.005, 0.4],),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.fees
@pytest.mark.feenetupdate
def test_change_network_params(context, order_param, market):
    """
    Changing parameters (via governance votes) does change the fees being collected appropriately
    even if the market is already running. (0029-FEES-009)
    """
    governMod.param_change(context,
                                 proposer=context["valid_proposer"][0][0],
                                 voter=context["valid_proposer"][1][0],
                                 keyChange="market.fee.factors.makerFee",
                                 valChange=str(order_param[0]),
                                 )
    governMod.CheckNetworkParam("market.fee.factors.makerFee", str(order_param[0]))

    governMod.param_change(context,
                                 proposer=context["valid_proposer"][0][0],
                                 voter=context["valid_proposer"][1][0],
                                 keyChange="market.fee.factors.infrastructureFee",
                                 valChange=str(order_param[1]),
                                 )
    governMod.CheckNetworkParam("market.fee.factors.infrastructureFee", str(order_param[1]))

    governMod.param_change(context,
                                 proposer=context["valid_proposer"][0][0],
                                 voter=context["valid_proposer"][1][0],
                                 keyChange="market.liquidity.maximumLiquidityFeeFactorLevel",
                                 valChange=str(order_param[2]),
                                 )
    governMod.CheckNetworkParam("market.liquidity.maximumLiquidityFeeFactorLevel", str(order_param[2]))
    utils.pause_until_new_epoch()

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=1,
                                                   price=1900,
                                                   side="Buy",
                                                   trader=context['fees_trader_50000'][0],
                                                   tforce="GTC",
                                                   confirm_order=True
                                                   )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    logging.info(f"Fees Network Update - 1. order id Sell: {order_data['id']}")

    trader0_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context['fees_trader_50000'][0]])['orders']
    logging.info(f"{len(trader0_orders)} order by trader 0 ({context['fees_trader_50000'][0]}): {trader0_orders}")
    trader1_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context['fees_trader_40000'][0]])['orders']
    logging.info(f"{len(trader1_orders)} order by trader 1 ({context['fees_trader_40000'][0]}) orders: {trader1_orders}")

    t0_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='General',
                                           asset=context['AssetID'])
    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                           asset=context['AssetID'])
    t0_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t1_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                           asset=context['AssetID'])
    t0_balance = t0_bg + t0_bm
    logging.info(f"Trader 1 balance General: {t1_bg}, Trader 1 balance Margin: {t1_bm}")

    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID'])
    logging.info(f"Infrastructure account balance before trade: {infra_balance}")

    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                            market=market,
                                            size=1,
                                            side="Sell",
                                            trader=context['fees_trader_40000'][0],
                                            tforce="FOK")

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    logging.info(f"Fees Network Update - 2. order id Buy: {order_data['id']}")
    marketsTrading.CheckFeesForTrade(context, orderId=order_data['id'])

    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    logging.info(f"Market Trades: \n{market_trades}")
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)

    assert test_trade, f"Could not find trade for order {order_data['id']}. Trade did no execute (?)"

    buyer_fees = test_trade['buyerFee']
    seller_fees = astsMod.remove_asset_precision(asset=context['AssetID'], precision_amount=test_trade['sellerFee'])
    logging.info(f"Fees on trade {test_trade['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    trade_value = int(test_trade['price']) * int(test_trade['size'])
    ffactors = marketsTrading.GetFeeFactorForMarket(market)

    mfee = math.ceil(trade_value * ffactors[0])
    assert seller_fees['makerFee'] == str(mfee), f"Maker fee - expected {mfee}, got {seller_fees['makerFee']}"

    ifee = math.ceil(trade_value * ffactors[2])
    assert seller_fees['infrastructureFee'] == str(
        ifee), f"Infrastructure fee - expected {ifee}, got {seller_fees['infrastructureFee']}"

    lfee = math.ceil(trade_value * ffactors[1])
    assert seller_fees['liquidityFee'] == str(
        lfee), f"Liquidity fee - expected {lfee}, got {seller_fees['liquidityFee']}"


def check_buy_sell_fees(context, market, test_trade):
    """
    A "buyer_fee" and "seller_fee" are exposed in APIs for every trade, split into the three components
    (after the trade definitely happened) (0029-FEES-010)
    """
    buyer_fees = test_trade['buyerFee']
    seller_fees = test_trade['sellerFee']
    logging.info(f"Fees on trade {test_trade['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    trade_value = mprec(int(test_trade['price'])) * pprec(int(test_trade['size']))

    # Check the passive/price maker does not pay fees
    all(value == 0 for value in buyer_fees.values())

    mfee = round(trade_value * float(context['fee_factors']['maker_fee']),2)
    ifee = round(trade_value * float(context['fee_factors']['infrastructure_fee']),2)
    lfee = round(trade_value * marketsTrading.GetFeeFactorForMarket(market)[1],2)

    assert str(seller_fees['makerFee']) == str(mfee), f"Maker fee - expected {mfee}, got {seller_fees['makerFee']}"
    assert str(aprec(seller_fees['infrastructureFee'])) == str(
        ifee), f"Infrastructure fee - expected {ifee}, got {seller_fees['infrastructureFee']}"
    assert str(aprec(seller_fees['liquidityFee'])) == str(
        lfee), f"Liquidity fee - expected {lfee}, got {seller_fees['liquidityFee']}"


@pytest.mark.full
@pytest.mark.fees
@pytest.mark.fee_factors
def test_fee_factors(context,
                     market):
    """
    The three component fee rates (fee_factor[infrastructure, fee_factor[maker], fee_factor[liquidity]
    are available via an API such as the market data API or market framework. (0029-FEES-012)
    """
    governMod.param_change(context,
                                 proposer=context["valid_proposer"][0][0],
                                 voter=context["valid_proposer"][1][0],
                                 keyChange="market.fee.factors.makerFee",
                                 valChange=context['fee_factors']['maker_fee'],
                                 )
    governMod.CheckNetworkParam("market.fee.factors.makerFee", context['fee_factors']['maker_fee'])

    governMod.param_change(context,
                                 proposer=context["valid_proposer"][0][0],
                                 voter=context["valid_proposer"][1][0],
                                 keyChange="market.fee.factors.infrastructureFee",
                                 valChange=context['fee_factors']['infrastructure_fee'],
                                 )
    governMod.CheckNetworkParam("market.fee.factors.infrastructureFee", context['fee_factors']['infrastructure_fee'])

    governMod.param_change(context,
                                 proposer=context["valid_proposer"][0][0],
                                 voter=context["valid_proposer"][1][0],
                                 keyChange="market.liquidity.maximumLiquidityFeeFactorLevel",
                                 valChange=context['fee_factors']['liquidity_fee'],
                                 )
    governMod.CheckNetworkParam("market.liquidity.maximumLiquidityFeeFactorLevel", context['fee_factors']['liquidity_fee'])
    utils.pause_until_new_epoch()

    ffactors = marketsTrading.GetFeeFactorForMarket(market)
    logging.info(f"Fee factors for market id {market}: {ffactors}")

    assert ffactors, f"Fee factors not found for market id {context['MarketID']}"

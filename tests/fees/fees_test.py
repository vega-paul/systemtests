import logging
import math

import pytest

from managers import layer
from modules.acctsMod import accountsMod
from modules.genMod import genesis
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils

prep_data = layer.Prep_data()
np = genesis.Genesis()


@pytest.fixture(scope='module', autouse=True)
def setup(context):
    prep_data.market(context, create_new=False)
    prep_data.traders(context, trader_type='fees_trader', deposit=True, deposit_amount=50000)
    prep_data.traders(context, trader_type='fees_trader', deposit=True, update_balance=True, deposit_amount=40000)
    prep_data.traders(context, trader_type='fees_trader', deposit=True, update_balance=True, deposit_amount=30000)
    prep_data.traders(context, trader_type='fees_trader', deposit=True, update_balance=True, deposit_amount=1)
    return


@pytest.mark.full
@pytest.mark.feescollection
@pytest.mark.dependency()
def test_fee_collection(context):
    """
    Fees are collected during continuous trading mod as per spec.
    (0029-FEES-001) (0029-FEES-002) (0029-FEES-003) (0029-FEES-011)
    """
    fee_factors = {'maker_fee': np.market_fee_factors_makerFee,
                   'infrastructure_fee': np.market_fee_factors_infrastructureFee,
                   'liquidity_fee': np.market_liquidity_maximumLiquidityFeeFactorLevel}
    context['fee_factors'] = fee_factors

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   size=1,
                                                   price=950,
                                                   side="Buy",
                                                   trader=context['fees_trader'][0],
                                                   tforce="GTC",
                                                   confirm_order=True
                                                   )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    trader0_orders = ordersMod.GetOrdersByParty(pubkey=context['fees_trader'][0])['orders']
    logging.info(f"{len(trader0_orders)} order by trader 0 ({context['fees_trader'][0]}): {trader0_orders}")
    trader1_orders = ordersMod.GetOrdersByParty(pubkey=context['fees_trader'][1])['orders']
    logging.info(f"{len(trader1_orders)} order by trader 1 ({context['fees_trader'][1]}) orders: {trader1_orders}")

    t0_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='General',
                                           asset=context['AssetID_Enacted'])
    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='General',
                                           asset=context['AssetID_Enacted'])
    t0_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='Margin',
                                           asset=context['AssetID_Enacted'])
    t1_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='Margin',
                                           asset=context['AssetID_Enacted'])
    t0_balance = t0_bg + t0_bm
    logging.info(f"Trader 1 balance General: {t1_bg}, Trader 1 balance Margin: {t1_bm}")

    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID_Enacted'])
    logging.info(f"Infrastructure account balance before trade: {infra_balance}")

    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=1,
                                            side="Sell",
                                            trader=context['fees_trader'][1],
                                            tforce="FOK")

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    marketsTrading.CheckFeesForTrade(context, orderId=order_data['id'])

    trader0_orders = ordersMod.GetOrdersByParty(pubkey=context['fees_trader'][0])
    logging.info(f"{len(trader0_orders)} order by trader 0 ({context['fees_trader'][0]}): {trader0_orders}")
    trader1_orders = ordersMod.GetOrdersByParty(pubkey=context['fees_trader'][1])
    logging.info(f"{len(trader1_orders)} order by trader 1 ({context['fees_trader'][1]}) orders: {trader1_orders}")

    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID_Enacted"])
    logging.info(f"List of trades for market {context['MarketID_Enacted']}: \n{market_trades}")
    context['test_trade'] = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)

    assert context['test_trade'], f"Could not find trade for order {order_data['id']}. Trade did no execute (?)"

    t0_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='General',
                                                      asset=context['AssetID_Enacted'])
    t0_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='Margin',
                                                      asset=context['AssetID_Enacted'])
    t1_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='General',
                                                      asset=context['AssetID_Enacted'])
    t1_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='Margin',
                                                      asset=context['AssetID_Enacted'])
    logging.info(f"t1_bg_post_trade: {t1_bg_post_trade}, t1_bm_post_trade {t1_bm_post_trade}")

    buyer_fees = context['test_trade']['buyerFee']
    seller_fees = context['test_trade']['sellerFee']
    logging.info(f"Fees on trade {context['test_trade']['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    # Check the passive/price maker does not pay fees
    for val in buyer_fees.values():
        assert val == '0'

    # Check maker fee reaches the passive/price maker
    assert t0_bg_post_trade + t0_bm_post_trade == t0_balance + int(seller_fees['makerFee']), "Price maker balance"

    # Check infrastructure fee reaches the infrastructure account
    infra_balance_latest = accountsMod.GetInfraAccountBal(assetId=context['AssetID_Enacted'])
    logging.info(f"Infrastructure account balance after trade: {infra_balance}")
    assert infra_balance + int(seller_fees['infrastructureFee']) == infra_balance_latest, \
        f"Infrastructure balance for asset {context['AssetID_Enacted']} does not include the fee from trade {context['test_trade']['id']}"


@pytest.mark.full
@pytest.mark.feesauction
def test_fees_auction(context):
    """
    Fees are collected during auction mode as per spec.
    (0029-FEES-001) (0029-FEES-006)
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"], state_reqd='TRADING_MODE_MONITORING_AUCTION')

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   side="Buy",
                                                   price='980',
                                                   trader=context['fees_trader'][0],
                                                   tforce='GFA',
                                                   confirm_order=True)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context['fees_trader'][0],
                                        side='Buy',
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce='GFA',
                                        ordtype="Limit"
                                        )

    t0_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='General',
                                           asset=context['AssetID_Enacted'])
    t0_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='Margin',
                                           asset=context['AssetID_Enacted'])
    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='General',
                                           asset=context['AssetID_Enacted'])
    t1_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='Margin',
                                           asset=context['AssetID_Enacted'])
    t0_balance = t0_bg + t0_bm
    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID_Enacted'])
    logging.info(f"Infrastructure account balance before trade: {infra_balance}")

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   side="Sell",
                                                   price='980',
                                                   trader=context['fees_trader'][1],
                                                   tforce='GFA',
                                                   confirm_order=True)

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    t0_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='General',
                                                      asset=context['AssetID_Enacted'])
    t0_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='Margin',
                                                      asset=context['AssetID_Enacted'])
    t1_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='General',
                                                      asset=context['AssetID_Enacted'])
    t1_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='Margin',
                                                      asset=context['AssetID_Enacted'])

    buyer_fees = context['test_trade']['buyerFee']
    seller_fees = context['test_trade']['sellerFee']
    logging.info(f"Fees on trade {context['test_trade']['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    # Check the passive/price maker does not pay fees
    for val in buyer_fees.values():
        assert val == '0'

    assert t0_bg_post_trade + t0_bm_post_trade == t0_balance, f"Balance for asset {context['AssetID_Enacted']} mismatch"
    infra_balance_latest = accountsMod.GetInfraAccountBal(assetId=context['AssetID_Enacted'])
    logging.info(f"Infrastructure account balance after auction: {infra_balance}")
    assert infra_balance == infra_balance_latest, \
        f"Infrastructure balance for asset {context['AssetID_Enacted']} mismatch"



@pytest.mark.full
@pytest.mark.feesauction_insufficient_balance
def test_fees_auction_insufficient_balance(context):
    """
    Insufficient balance in auction mode. (0029-FEES-008)
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"], state_reqd='TRADING_MODE_MONITORING_AUCTION')

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   side="Buy",
                                                   price='951',
                                                   trader=context['fees_trader'][0],
                                                   tforce='GFA',
                                                   confirm_order=True)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context['fees_trader'][0],
                                        side='Buy',
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce='GFA',
                                        ordtype="Limit"
                                        )

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   side="Sell",
                                                   price='951',
                                                   trader=context["fees_trader"][3],
                                                   tforce='GFA',
                                                   confirm_order=True)

    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID_Enacted"])
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)

    assert not test_trade, f"Trade found for order {order_data['id']} when insufficient balance to execute"


@pytest.mark.full
@pytest.mark.feespegged
def test_fees_pegged_order(context):
    """
    Fees are debited from the general (+ margin if needed) account on any "aggressive / price taking" pegged order
    that executed during continuous trading (0029-FEES-004)
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ord_ref, ord_id = ordersMod.Pegged_Order_Submit(context,
                                                    market=context["MarketID_Enacted"],
                                                    size=3,
                                                    side="Sell",
                                                    trader=context['fees_trader'][1],
                                                    tforce="GTC",
                                                    pegRef="midPrice",
                                                    pegOffset=500,
                                                    )
    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   size=2,
                                                   price=1500,
                                                   side="Buy",
                                                   trader=context['fees_trader'][2],
                                                   tforce="GTC",
                                                   )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='General',
                                           asset=context['AssetID_Enacted'])
    t2_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][2], accType='General',
                                           asset=context['AssetID_Enacted'])
    t1_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='Margin',
                                           asset=context['AssetID_Enacted'])
    t2_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][2], accType='Margin',
                                           asset=context['AssetID_Enacted'])
    t1_balance = t1_bg + t1_bm
    t2_balance = t2_bg + t2_bm
    logging.info(f"Trader 1 balance General: {t1_bg}, Trader 1 balance Margin: {t1_bm}")

    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID_Enacted'])
    logging.info(f"Infrastructure account balance before trade: {infra_balance}")

    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=2,
                                 price=1200,
                                 side="Sell",
                                 trader=context['fees_trader'][1],
                                 tforce="GTC",
                                 )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    marketsTrading.CheckFeesForTrade(context, orderId=order_data['id'])

    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID_Enacted"])
    test_trade = next((t for t in market_trades if t['buyOrder'] == order_data['id']), None)

    assert test_trade, f"Could not find trade for order {order_data['id']}. Trade did no execute (?)"

    t1_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='General',
                                                      asset=context['AssetID_Enacted'])
    t1_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='Margin',
                                                      asset=context['AssetID_Enacted'])
    t2_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][2], accType='General',
                                                      asset=context['AssetID_Enacted'])
    t2_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][2], accType='Margin',
                                                      asset=context['AssetID_Enacted'])
    logging.info(f"t2_bg_post_trade: {t2_bg_post_trade}, t2_bm_post_trade {t2_bm_post_trade}")

    buyer_fees = test_trade['buyerFee']
    seller_fees = test_trade['sellerFee']
    logging.info(f"Fees on trade {test_trade['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    for val in seller_fees.values():
        assert val == '0'

    for val in buyer_fees.values():
        assert val != '0'


@pytest.mark.full
@pytest.mark.feesamend
def test_fees_amend_price(context):
    """
    Fees are collected in one case of amends: you amend the price so far that it causes an immediate trade.
    (0029-FEES-005)
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   size=10,
                                                   price=200,
                                                   side="Buy",
                                                   trader=context['fees_trader'][0],
                                                   tforce="GTC",
                                                   )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context['fees_trader'][0],
                                          size=10,
                                          price=200,
                                          status="Active",
                                          ordRef=ord_ref,
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )
    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=context['fees_trader'][0],
                          orderId=ord_id,
                          price=100
                          )
    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    t0_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='General',
                                           asset=context['AssetID_Enacted'])
    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='General',
                                           asset=context['AssetID_Enacted'])
    t0_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='Margin',
                                           asset=context['AssetID_Enacted'])
    t1_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='Margin',
                                           asset=context['AssetID_Enacted'])
    t0_balance = t0_bg + t0_bm
    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID_Enacted'])

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   size=10,
                                                   price=99,
                                                   side="Sell",
                                                   trader=context['fees_trader'][1],
                                                   tforce="FOK",
                                                   )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    marketsTrading.CheckFeesForTrade(context, orderId=order_data['id'])

    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID_Enacted"])
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)

    assert test_trade, f"Could not find trade for order {order_data['id']}. Trade did no execute (?)"

    t0_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='General',
                                                      asset=context['AssetID_Enacted'])
    t0_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='Margin',
                                                      asset=context['AssetID_Enacted'])
    t1_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='General',
                                                      asset=context['AssetID_Enacted'])
    t1_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='Margin',
                                                      asset=context['AssetID_Enacted'])
    logging.info(f"t1_bg_post_trade: {t1_bg_post_trade}, t1_bm_post_trade {t1_bm_post_trade}")

    buyer_fees = test_trade['buyerFee']
    seller_fees = test_trade['sellerFee']
    logging.info(f"Fees on trade {test_trade['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    for val in buyer_fees.values():
        assert val == '0'

    for val in seller_fees.values():
        assert val != '0'


@pytest.mark.full
@pytest.mark.fees_insufficient_balance
def test_price_cont_trad_taker_insufficient_balance(context):
    """
    During continuous trading, if a trade is matched and the aggressor / price taker has insufficient balance
    in their general (+ margin if needed) account, then the trade doesn't execute
    if maintenance level of trade is not met. (0029-FEES-007)
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   size=1,
                                                   price=750,
                                                   side="Buy",
                                                   trader=context['fees_trader'][0],
                                                   tforce="GTC",
                                                   confirm_order=True
                                                   )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    logging.info(f"Order id for insufficient funds 1: {order_data['id']}")

    trader0_orders = ordersMod.GetOrdersByParty(pubkey=context['fees_trader'][0])['orders']
    logging.info(f"{len(trader0_orders)} order by trader 0 ({context['fees_trader'][0]}): {trader0_orders}")
    trader3_orders = ordersMod.GetOrdersByParty(pubkey=context["fees_trader"][3])['orders']
    logging.info(f"{len(trader3_orders)} order by trader 3 ({context['fees_trader'][3]}) orders: {trader3_orders}")

    t0_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='General',
                                           asset=context['AssetID_Enacted'])
    t3_bg = accountsMod.GetPartyAccountBal(context, trader=context["fees_trader"][3], accType='General',
                                           asset=context['AssetID_Enacted'])
    t0_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='Margin',
                                           asset=context['AssetID_Enacted'])
    t3_bm = accountsMod.GetPartyAccountBal(context, trader=context["fees_trader"][3], accType='Margin',
                                           asset=context['AssetID_Enacted'])
    t0_balance = t0_bg + t0_bm
    logging.info(f"Trader 3 balance General: {t3_bg}, Trader 3 balance Margin: {t3_bm}")

    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID_Enacted'])
    logging.info(f"Infrastructure account balance before trade: {infra_balance}")

    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=1,
                                            side="Sell",
                                            trader=context["fees_trader"][3],
                                            tforce="FOK")

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    logging.info(f"Order id for insufficient funds 2: {order_data['id']}")
    marketsTrading.CheckFeesForTrade(context, orderId=order_data['id'])

    trader0_orders = ordersMod.GetOrdersByParty(pubkey=context['fees_trader'][0])
    logging.info(f"{len(trader0_orders)} order by trader 0 ({context['fees_trader'][0]}): {trader0_orders}")
    trader3_orders = ordersMod.GetOrdersByParty(pubkey=context["fees_trader"][3])
    logging.info(f"{len(trader3_orders)} order by trader 3 ({context['fees_trader'][3]}) orders: {trader3_orders}")

    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID_Enacted"])
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)

    assert not test_trade, f"Trade found for order {order_data['id']} when insufficient balance to execute. Trade: \n{test_trade}"


@pytest.mark.parametrize(
    "order_param",
    ([0.008, 0.005, 0.4],),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.feenetupdate
def test_change_network_params(context, order_param):
    """
    Changing parameters (via governance votes) does change the fees being collected appropriately
    even if the market is already running. (0029-FEES-009)
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    governMod.UpdateNetworkParam(context,
                                 proposer=context["valid_proposer_voter"][0][0],
                                 voter=context["valid_proposer_voter"][1][0],
                                 keyChange="market.fee.factors.makerFee",
                                 valChange=str(order_param[0]),
                                 )
    governMod.CheckNetworkParam("market.fee.factors.makerFee", str(order_param[0]))

    governMod.UpdateNetworkParam(context,
                                 proposer=context["valid_proposer_voter"][0][0],
                                 voter=context["valid_proposer_voter"][1][0],
                                 keyChange="market.fee.factors.infrastructureFee",
                                 valChange=str(order_param[1]),
                                 )
    governMod.CheckNetworkParam("market.fee.factors.infrastructureFee", str(order_param[1]))

    governMod.UpdateNetworkParam(context,
                                 proposer=context["valid_proposer_voter"][0][0],
                                 voter=context["valid_proposer_voter"][1][0],
                                 keyChange="market.liquidity.maximumLiquidityFeeFactorLevel",
                                 valChange=str(order_param[2]),
                                 )
    governMod.CheckNetworkParam("market.liquidity.maximumLiquidityFeeFactorLevel", str(order_param[2]))
    utils.pause_until_new_epoch()

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   size=1,
                                                   price=1900,
                                                   side="Buy",
                                                   trader=context['fees_trader'][0],
                                                   tforce="GTC",
                                                   confirm_order=True
                                                   )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)

    logging.info(f"Fees Network Update - 1. order id Sell: {order_data['id']}")

    trader0_orders = ordersMod.GetOrdersByParty(pubkey=context['fees_trader'][0])['orders']
    logging.info(f"{len(trader0_orders)} order by trader 0 ({context['fees_trader'][0]}): {trader0_orders}")
    trader1_orders = ordersMod.GetOrdersByParty(pubkey=context['fees_trader'][1])['orders']
    logging.info(f"{len(trader1_orders)} order by trader 1 ({context['fees_trader'][1]}) orders: {trader1_orders}")

    t0_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='General',
                                           asset=context['AssetID_Enacted'])
    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='General',
                                           asset=context['AssetID_Enacted'])
    t0_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][0], accType='Margin',
                                           asset=context['AssetID_Enacted'])
    t1_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader'][1], accType='Margin',
                                           asset=context['AssetID_Enacted'])
    t0_balance = t0_bg + t0_bm
    logging.info(f"Trader 1 balance General: {t1_bg}, Trader 1 balance Margin: {t1_bm}")

    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID_Enacted'])
    logging.info(f"Infrastructure account balance before trade: {infra_balance}")

    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=1,
                                            side="Sell",
                                            trader=context['fees_trader'][1],
                                            tforce="FOK")

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    logging.info(f"Fees Network Update - 2. order id Buy: {order_data['id']}")
    marketsTrading.CheckFeesForTrade(context, orderId=order_data['id'])

    market_trades = marketsTrading.GetTradesForMarket(marketId=context["MarketID_Enacted"])
    logging.info(f"Market Trades: \n{market_trades}")
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)

    assert test_trade, f"Could not find trade for order {order_data['id']}. Trade did no execute (?)"

    buyer_fees = test_trade['buyerFee']
    seller_fees = test_trade['sellerFee']
    logging.info(f"Fees on trade {test_trade['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    trade_value = int(test_trade['price']) * int(test_trade['size'])
    ffactors = marketsTrading.GetFeeFactorForMarket(context["MarketID_Enacted"])

    mfee = math.ceil(trade_value * ffactors[0])
    assert seller_fees['makerFee'] == str(mfee), f"Maker fee - expected {mfee}, got {seller_fees['makerFee']}"

    ifee = math.ceil(trade_value * ffactors[2])
    assert seller_fees['infrastructureFee'] == str(
        ifee), f"Infrastructure fee - expected {ifee}, got {seller_fees['infrastructureFee']}"

    lfee = math.ceil(trade_value * ffactors[1])
    assert seller_fees['liquidityFee'] == str(
        lfee), f"Liquidity fee - expected {lfee}, got {seller_fees['liquidityFee']}"


@pytest.mark.full
@pytest.mark.feebalances
@pytest.mark.dependency(depends=['test_fee_collection'])
def test_buy_sell_fees(context):
    """
    A "buyer_fee" and "seller_fee" are exposed in APIs for every trade, split into the three components
    (after the trade definitely happened) (0029-FEES-010)
    """
    buyer_fees = context['test_trade']['buyerFee']
    seller_fees = context['test_trade']['sellerFee']
    logging.info(f"Fees on trade {context['test_trade']['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    trade_value = int(context['test_trade']['price']) * int(context['test_trade']['size'])

    # Check the passive/price maker does not pay fees
    for val in buyer_fees.values():
        assert val == '0'

    mfee = math.ceil(trade_value * float(context['fee_factors']['maker_fee']))
    assert seller_fees['makerFee'] == str(mfee), f"Maker fee - expected {mfee}, got {seller_fees['makerFee']}"

    ifee = math.ceil(trade_value * float(context['fee_factors']['infrastructure_fee']))
    assert seller_fees['infrastructureFee'] == str(
        ifee), f"Infrastructure fee - expected {ifee}, got {seller_fees['infrastructureFee']}"

    lfee = math.ceil(trade_value * marketsTrading.GetFeeFactorForMarket(context["MarketID_Enacted"])[1])
    assert seller_fees['liquidityFee'] == str(
        lfee), f"Liquidity fee - expected {lfee}, got {seller_fees['liquidityFee']}"


@pytest.mark.full
@pytest.mark.fee_factors
def test_fee_factors(context):
    """
    The three component fee rates (fee_factor[infrastructure, fee_factor[maker], fee_factor[liquidity]
    are available via an API such as the market data API or market framework. (0029-FEES-012)
    """
    governMod.UpdateNetworkParam(context,
                                 proposer=context["valid_proposer_voter"][0][0],
                                 voter=context["valid_proposer_voter"][1][0],
                                 keyChange="market.fee.factors.makerFee",
                                 valChange=context['fee_factors']['maker_fee'],
                                 )
    governMod.CheckNetworkParam("market.fee.factors.makerFee", context['fee_factors']['maker_fee'])

    governMod.UpdateNetworkParam(context,
                                 proposer=context["valid_proposer_voter"][0][0],
                                 voter=context["valid_proposer_voter"][1][0],
                                 keyChange="market.fee.factors.infrastructureFee",
                                 valChange=context['fee_factors']['infrastructure_fee'],
                                 )
    governMod.CheckNetworkParam("market.fee.factors.infrastructureFee", context['fee_factors']['infrastructure_fee'])

    governMod.UpdateNetworkParam(context,
                                 proposer=context["valid_proposer_voter"][0][0],
                                 voter=context["valid_proposer_voter"][1][0],
                                 keyChange="market.liquidity.maximumLiquidityFeeFactorLevel",
                                 valChange=context['fee_factors']['liquidity_fee'],
                                 )
    governMod.CheckNetworkParam("market.liquidity.maximumLiquidityFeeFactorLevel", context['fee_factors']['liquidity_fee'])
    utils.pause_until_new_epoch()

    ffactors = marketsTrading.GetFeeFactorForMarket(context["MarketID_Enacted"])
    logging.info(f"Fee factors for market id {context['MarketID_Enacted']}: {ffactors}")

    assert ffactors, f"Fee factors not found for market id {context['MarketID_Enacted']}"

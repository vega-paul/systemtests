import json
import logging
import time
import pytest
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils
from settings import network_params, busEventTypeDict


@pytest.fixture(scope='module', autouse=True)
def fees_setup(context):
    # Create a new Asset for the fees tests to use
    if 'AssetID' in context:
        logging.info(f"AssetID before reset in transfer tests is {context['AssetID']}")
        context.pop('AssetID')
    astsMod.create_asset(context=context, create_new=True)

    #reset fees
    if not governMod.network_param_equals('market.fee.factors.makerFee', '0.004'):
        governMod.param_change(context, 'market.fee.factors.makerFee', '0.004')
    if not governMod.network_param_equals('market.fee.factors.infrastructureFee', '0.001'):
        governMod.param_change(context, 'market.fee.factors.infrastructureFee', '0.001')
    if not governMod.network_param_equals('market.liquidity.maximumLiquidityFeeFactorLevel', '0.3'):
        governMod.param_change(context, 'market.liquidity.maximumLiquidityFeeFactorLevel', '0.3')

    fee_factors = {'maker_fee': float(context[network_params]['market.fee.factors.makerFee']),
                   'infrastructure_fee': float(context[network_params]['market.fee.factors.infrastructureFee']),
                   'liquidity_fee': float(context[network_params]['market.liquidity.maximumLiquidityFeeFactorLevel'])}
    context['fee_factors'] = fee_factors

    governMod.market(context, create_new=True)
    t0 = marketsTrading.traders(context, trader_type='fees_trader_50000', deposit=True, deposit_amount=50000)
    t1 = marketsTrading.traders(context, trader_type='fees_trader_40000', deposit=True, update_balance=True, deposit_amount=40000)
    t2 = marketsTrading.traders(context, trader_type='fees_trader_30000', deposit=True, update_balance=True, deposit_amount=30000)
    t3 = marketsTrading.traders(context, trader_type='fees_trader_1', deposit=True, update_balance=True, deposit_amount=1)
    # Have to set on class currently, since Prep_data isn't a shared instance. Instances shadow the class variable
    context["cancel_traders"] = [t0, t1, t2, t3]  # This makes sure we cancel these traders' orders between tests.

    # get precisions

    asset_precision = int(astsMod.get_asset_by_id(context['AssetID'])['details']['decimals'])
    market_precision = int(marketsTrading.get_market(marketId=context['MarketID'])['decimalPlaces'])
    position_precision = int(marketsTrading.get_market(marketId=context['MarketID'])['positionDecimalPlaces'])
    context['precisions'] = {'asset':asset_precision,
                             'market': market_precision,
                             'position': position_precision}
    # We need a longer epoch for the duration of these tests, since they rely on being able to check the fees in the
    # infra account are as expected. Tests will still need to make sure

    e_length = networkMod.return_network_param('validators.epoch.length')
    governMod.param_change(context, keyChange='validators.epoch.length', valChange="10s", reset_param=False)
    utils.wait_until_epoch_length_updated(10)
    yield
    # Unless prepdata cancel traders to save other tests.
    context["cancel_traders"] = None
    


@pytest.fixture(autouse=True)
def fees_test_setup(context):
    # Guarantee we start each test at the beginning of an epoch so that they can arrange test progress, to monitor
    # the infrastructure fee account reliably.
    utils.pause_until_new_epoch()
    # Unfortunately, there is no way to know which balance transfers may have been queued up, and they may take up to
    # a couple of seconds to filter through to data node. These tests really care about knowing what balances these
    # traders and the infra account have, so we have no choice but to wait a couple of seconds after the end of an
    # epoch, to be sure that both the infra pool and any trades from previous tests, have had all their balance
    # transfers complete according to data-node.
    # (Technically, other options are: 1: Be certain every test handles this themselves, which we can't assume. 2: Use
    # different traders for every test to be sure of their balances, but this option takes longer than the 2s sleep to
    # arrange a new trader, and even then does not solve the infra account problem.
    time.sleep(2)
    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID'], expected_bal=0)
    yield
    # Tests in this module switch between markets but use the same traders. Let's make sure we cancel these orders after
    # each test.
    governMod.check_network_param("market.fee.factors.makerFee", context['fee_factors']['maker_fee'])
    governMod.check_network_param("market.fee.factors.infrastructureFee", context['fee_factors']['infrastructure_fee'])
    governMod.check_network_param("market.liquidity.maximumLiquidityFeeFactorLevel", context['fee_factors']['liquidity_fee'])
    ordersMod.cancel_traders_orders(context, traders=context['fees_trader_50000'] + context['fees_trader_40000'] + context['fees_trader_30000'] + context['fees_trader_1'])

@pytest.fixture()
def market(context):
    return context['MarketID']

@pytest.mark.full
@pytest.mark.fees
@pytest.mark.feebalances
def test_fee_collection(context,
                        market,
                        ):
    """
    Fees are collected during continuous trading mod as per spec.
    (0029-FEES-001) (0029-FEES-002) (0029-FEES-003) (0029-FEES-011)
    0029-FEES-013 - Fees are scaled correctly to the decimal precision
    Fees earned from liquidity provision are not paid in to the bond account (0013-ACCT-019)
    Fees earned from liquidity provision are paid in to the general account (0013-ACCT-011)
    """

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=1,
                                                   price=950,
                                                   side="Buy",
                                                   trader=context['fees_trader_50000'][0],
                                                   tforce="GTC"
                                                   )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    assetId = context['AssetID']
    trader0_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context['fees_trader_50000'][0]])['orders']
    logging.info(f"{len(trader0_orders)} order by trader 0 ({context['fees_trader_50000'][0]}): {trader0_orders}")
    trader1_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context['fees_trader_40000'][0]])['orders']
    logging.info(f"{len(trader1_orders)} order by trader 1 ({context['fees_trader_40000'][0]}) orders: {trader1_orders}")

    t0_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='General',
                                           asset=assetId)
    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                           asset=assetId)
    t0_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
                                           asset=assetId)
    t1_bm = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                           asset=assetId)
    # Retrieve and store the Liq providers bond account balance before the trade
    liq_provider_bond_bal = accountsMod.GetPartyAccountBal(context, trader=context['valid_proposer'][0][0],
                                                           accType='Bond',
                                                           asset=assetId)
    t0_balance = t0_bg + t0_bm
    logging.info(f"Trader 1 balance General: {t1_bg}, Trader 1 balance Margin: {t1_bm}")

    infra_balance = accountsMod.GetInfraAccountBal(assetId=assetId)
    logging.info(f"Infrastructure account balance before trade: {infra_balance}")

    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                            market=market,
                                            size=1,
                                            side="Sell",
                                            trader=context['fees_trader_40000'][0],
                                            tforce="FOK")

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    marketsTrading.CheckFeesForTrade(context, order_id=order_data['id'])

    
    trader0_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context['fees_trader_50000'][0]])
    logging.info(f"{len(trader0_orders)} order by trader 0 ({context['fees_trader_50000'][0]}): {trader0_orders}")
    trader1_orders = ordersMod.GetOrdersByParty(pubkey=context['pubkeys'][context['fees_trader_40000'][0]])
    logging.info(f"{len(trader1_orders)} order by trader 1 ({context['fees_trader_40000'][0]}) orders: {trader1_orders}")

    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    logging.info(f"List of trades for market {market}: \n{market_trades}")
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)

    assert test_trade, f"Could not find trade for order {order_data['id']}. Trade did not execute (?)"

    t0_bg_post_trade = accountsMod.wait_for_balance_not(t0_bg, context['fees_trader_50000'][0], asset=assetId)
    t0_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
                                                      asset=assetId)
    t1_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                                      asset=assetId)
    t1_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='Margin',
                                                      asset=assetId)

    logging.info(f"t1_bg_post_trade: {t1_bg_post_trade}, t1_bm_post_trade {t1_bm_post_trade}")

    # Check infrastructure fee reaches the infrastructure account
    infra_balance_latest = accountsMod.GetInfraAccountBal(assetId=assetId)
    logging.info(f"Infrastructure account balance after trade: {infra_balance_latest}")



    logging.info(f"Fees on trade {test_trade['id']}: buyer = {test_trade['buyerFee']}; seller = {test_trade['sellerFee']}")

    # Check the passive/price maker does not pay fees
    for val in test_trade['buyerFee'].values():
        assert int(val) == 0

    # Check maker fee reaches the passive/price maker
    assert t0_bg_post_trade + t0_bm_post_trade == t0_balance + int(test_trade['sellerFee']['makerFee']), "Price maker balance"

    seller_infrastructure_fee = test_trade['sellerFee']['infrastructureFee']
    assert infra_balance_latest == infra_balance + int(seller_infrastructure_fee), f"Infrastructure balance for asset {assetId} does not include the fee from trade {test_trade['id']}"
    # Check and ensure that the liq fees earned by the liq provider are paid into the general account of the liq provider
    # Note - an account is defined by 4 things: market_id, party_id, asset_id, account_type
    # ! is special symbol for ‘no market’ and * is special symbol for ‘no party’
    # ACCOUNT_TYPE_GENERAL = 4; ACCOUNT_TYPE_FEES_LIQUIDITY = 6;

    liq_fees = test_trade['sellerFee']['liquidityFee']

    liq_fees_payout_event = utils.scan_events(busEventTypeDict.get("Txfer")["Name"],
                                        search_list=["TRANSFER_TYPE_LIQUIDITY_FEE_DISTRIBUTE",
                                                     market,
                                                     context['valid_proposer'][0][1],
                                                     assetId,
                                                     liq_fees])
    assert len(
        liq_fees_payout_event) == 1, f"Expected 1 event for the liquidity fees payout, instead found {liq_fees_payout_event}"

    assert json.loads(liq_fees_payout_event[0])['ledgerMovements']['ledgerMovements'][0]['entries'][0]['fromAccount']['assetId'] == assetId
    assert json.loads(liq_fees_payout_event[0])['ledgerMovements']['ledgerMovements'][0]['entries'][0]['fromAccount']['type'] == 'ACCOUNT_TYPE_FEES_LIQUIDITY'
    assert json.loads(liq_fees_payout_event[0])['ledgerMovements']['ledgerMovements'][0]['entries'][0]['toAccount']['assetId'] == assetId
    assert json.loads(liq_fees_payout_event[0])['ledgerMovements']['ledgerMovements'][0]['entries'][0]['toAccount']['type'] == 'ACCOUNT_TYPE_GENERAL'

    # Retrieve the Liq providers bond account balance after the trade
    liq_provider_bond_bal_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['valid_proposer'][0][0],
                                                           accType='Bond',
                                                           asset=assetId)
    # Check that the bond account balance remains unchanged
    assert liq_provider_bond_bal == liq_provider_bond_bal_post_trade, f"Liq provider bond account balance mismatch before trade {liq_provider_bond_bal} post trade {liq_provider_bond_bal_post_trade}"
    # Another legacy test simply requires another test to have run, so run it at the end of this one.
    marketsTrading.check_buy_sell_fees(context, market, test_trade)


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
    # Wait for the balance for trader 1 to update. Then we know it's safe to proceed
    accountsMod.wait_for_balance_not(t1_bg, trader=context['fees_trader_40000'][0], type='General',
                                     asset=context['AssetID'])
    t0_bg_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='General',
                                                      asset=context['AssetID'])
    t0_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_50000'][0], accType='Margin',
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
        assert int(val) == 0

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
                                                   confirm_order=True,
                                                   reason="ORDER_ERROR_MARGIN_CHECK_FAILED",
                                                   confirm_status="Rejected",
                                                   )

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

    t1_bg = accountsMod.GetPartyAccountBal(context, trader=context['fees_trader_40000'][0], accType='General',
                                           asset=context['AssetID'])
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
    marketsTrading.CheckFeesForTrade(context, order_id=order_data['id'])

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
        assert int(val) == 0

    for val in buyer_fees.values():
        assert int(val) != 0


@pytest.mark.full
@pytest.mark.fees
def test_fees_amend_price(context,
                          market,
                          new_traders):
    """
    Fees are collected in one case of amends: you amend the price so far that it causes an immediate trade.
    (0029-FEES-005)
    Uses a new trader set, since outstanding positions from
    """
    # Since this test demands new traders, and that happens after the auto-setup waits for the beginning of an epoch
    # We need to do this again within the tests. (The test can't afford to have an epoch pass during, since that
    # would empty the balance and upset the calculations.
    utils.pause_until_new_epoch()
    infra_balance = accountsMod.GetInfraAccountBal(assetId=context['AssetID'])
    logging.info(f"Infrastructure account balance before trade: {infra_balance}")
    t0_pre_bg = accountsMod.GetPartyAccountBal(context, trader=new_traders[0], accType='General',
                                               asset=context['AssetID'])
    t0_pre_bm = accountsMod.GetPartyAccountBal(context, trader=new_traders[0], accType='Margin',
                                               asset=context['AssetID'], marketId=market)
    t1_pre_bg = accountsMod.GetPartyAccountBal(context, trader=new_traders[1], accType='General',
                                               asset=context['AssetID'])
    t1_pre_bm = accountsMod.GetPartyAccountBal(context, trader=new_traders[1], accType='Margin',
                                               asset=context['AssetID'], marketId=market)
    t0_pre_balance = t0_pre_bg + t0_pre_bm
    t1_pre_balance = t1_pre_bg + t1_pre_bm
    logging.info(f"t0_pre_balance: {t0_pre_bg} + {t0_pre_bm}")
    logging.info(f"t1_pre_balance: {t1_pre_bg} + {t1_pre_bm}")

    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=10,
                                                   price=960,
                                                   side="Buy",
                                                   trader=new_traders[0],
                                                   tforce="GTC",
                                                   )
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(context,
                                                   market=market,
                                                   size=10,
                                                   price=965,
                                                   side="Sell",
                                                   trader=new_traders[1],
                                                   tforce="GTC",
                                                   confirm_datanode=True
                                                   )
    ordersMod.amend_order(context,
                          market=context["MarketID"],
                          trader=new_traders[1],
                          orderId=ord_id_sell,
                          price=960,
                          status="Filled",
                          )
    ordersMod.WaitOrderFilled(ord_ref_buy)
    order_data = ordersMod.Get_Order_ByRef(ord_ref_buy)
    marketsTrading.CheckFeesForTrade(context, order_id=order_data['id'])

    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    test_trade = next((t for t in market_trades if t['buyOrder'] == order_data['id']), None)
    assert test_trade, f"Could not find trade for order {order_data['id']}. Trade did no execute (?)"
    t1_bg_post_trade = accountsMod.wait_for_balance_not(t1_pre_bg, new_traders[1], asset=context['AssetID'])
    t0_bg_post_trade = accountsMod.wait_for_balance_not(t0_pre_bg, new_traders[0], asset=context['AssetID'])
    t0_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=new_traders[0], accType='Margin',
                                                      asset=context['AssetID'], marketId=market)
    t1_bm_post_trade = accountsMod.GetPartyAccountBal(context, trader=new_traders[1], accType='Margin',
                                                      asset=context['AssetID'], marketId=market)

    logging.info(f"t0_bg_post_trade: {t0_bg_post_trade}, t0_bm_post_trade {t0_bm_post_trade}")
    logging.info(f"t1_bg_post_trade: {t1_bg_post_trade}, t1_bm_post_trade {t1_bm_post_trade}")

    # Check infrastructure fee reaches the infrastructure account
    infra_balance_latest = accountsMod.GetInfraAccountBal(assetId=context['AssetID'], expected_bal=test_trade['sellerFee']['infrastructureFee'])
    logging.info(f"Infrastructure account balance after trade: {infra_balance_latest}")

    buyer_fees = test_trade['buyerFee']
    seller_fees = test_trade['sellerFee']

    logging.info(f"Fees on trade {test_trade['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    for val in buyer_fees.values():
        assert int(val) == 0

    assert round(t0_bg_post_trade + t0_bm_post_trade, 2) == t0_pre_balance + int(seller_fees['makerFee']), "Price maker balance"
    seller_infrastructure_fee = seller_fees['infrastructureFee']
    assert infra_balance_latest == infra_balance + int(seller_infrastructure_fee), f"Infrastructure balance for asset {context['AssetID']} does not include the fee from trade {test_trade['id']}"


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
    marketsTrading.CheckFeesForTrade(context, order_id=order_data['id'])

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

    fee_factors = {'maker_fee': float(context[network_params]['market.fee.factors.makerFee']),
                   'infrastructure_fee': float(context[network_params]['market.fee.factors.infrastructureFee']),
                   'liquidity_fee': float(context[network_params]['market.liquidity.maximumLiquidityFeeFactorLevel'])}

    proposer = context["valid_proposer"][0][0]
    voter = context["valid_proposer"][1][0]
    governMod.param_change(context,
                                 proposer=proposer,
                                 voter=voter,
                                 keyChange="market.fee.factors.makerFee",
                                 valChange=str(order_param[0]),
                                 )
    governMod.check_network_param("market.fee.factors.makerFee", str(order_param[0]))

    governMod.param_change(context,
                                 proposer=proposer,
                                 voter=voter,
                                 keyChange="market.fee.factors.infrastructureFee",
                                 valChange=str(order_param[1]),
                                 )
    governMod.check_network_param("market.fee.factors.infrastructureFee", str(order_param[1]))

    governMod.param_change(context,
                                 proposer=proposer,
                                 voter=voter,
                                 keyChange="market.liquidity.maximumLiquidityFeeFactorLevel",
                                 valChange=str(order_param[2]),
                                 )
    governMod.check_network_param("market.liquidity.maximumLiquidityFeeFactorLevel", str(order_param[2]))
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
    marketsTrading.CheckFeesForTrade(context, order_id=order_data['id'])

    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    logging.info(f"Market Trades: \n{market_trades}")
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)

    assert test_trade, f"Could not find trade for order {order_data['id']}. Trade did no execute (?)"

    buyer_fees = test_trade['buyerFee']
    seller_fees = test_trade['sellerFee']

    logging.info(f"Fees on trade {test_trade['id']}: buyer = {buyer_fees}; seller = {seller_fees}")

    trade_value = int(test_trade['price']) * int(test_trade['size'])
    ffactors = marketsTrading.GetFeeFactorForMarket(market)

    mfee = scale_up(context, int(trade_value * ffactors[0]))
    assert int(seller_fees['makerFee']) == mfee, f"Maker fee - expected {mfee}, got {seller_fees['makerFee']}"

    ifee = scale_up(context, int(trade_value * ffactors[2]))
    assert int(seller_fees['infrastructureFee']) == ifee, f"Infrastructure fee - expected {ifee}, got {seller_fees['infrastructureFee']}"

    lfee = scale_up(context, int(trade_value * ffactors[1]))
    assert int(seller_fees['liquidityFee']) == lfee, f"Liquidity fee - expected {lfee}, got {seller_fees['liquidityFee']}"

    # reset params
    governMod.param_change(context, "market.fee.factors.makerFee", fee_factors['maker_fee'], proposer, voter,  enactTimeOffset=16)
    governMod.param_change(context, "market.fee.factors.infrastructureFee", fee_factors['infrastructure_fee'], proposer, voter,  enactTimeOffset=16)
    governMod.param_change(context, "market.liquidity.maximumLiquidityFeeFactorLevel", fee_factors['liquidity_fee'], proposer, voter,  enactTimeOffset=16)





@pytest.mark.full
@pytest.mark.fees
@pytest.mark.fee_factors
def test_fee_factors(context,
                     market):
    """
    The three component fee rates (fee_factor[infrastructure, fee_factor[maker], fee_factor[liquidity]
    are available via an API such as the market data API or market framework. (0029-FEES-012)
    """

    ffactors = marketsTrading.GetFeeFactorForMarket(market)
    logging.info(f"Fee factors for market id {market}: {ffactors}")
    mfee = ffactors[0]
    lfee = ffactors[1]
    ifee = ffactors[2]
    assert mfee == context['fee_factors']['maker_fee']
    assert ifee == context['fee_factors']['infrastructure_fee']
    assert lfee == context['fee_factors']['liquidity_fee']


def scale_up(context, amount):
    """
    apply precision to already scaled amount to scaled up to asset decimal precision
    """
    diff_precision = context['precisions']['asset'] - (context['precisions']['market'] + context['precisions']['position'])
    return amount * (10 ** diff_precision)


def check_order_in_market_trades(context, order_id, market_id, maker_fee=None, liquidity_fee=None, infrastructure_fee=None):
    #order types: buyOrder, sellOrder


    timeout = 10
    now = time.time()
    while time.time() - now <= timeout:

        # get trades from market - some trades come with a delay
        market_trades = marketsTrading.GetTradesForMarket(marketId=market_id)

        for market_trade in market_trades:
            logging.info(f'Checking aggressor order type {market_trade.get("aggressor")} with id {order_id} with timeout {time.time() - now <= timeout} market trade {market_trade=}')
            if market_trade.get('aggressor') == 'SIDE_SELL' and market_trade.get('sellOrder') == order_id:
                logging.info(f'Found {market_trade.get("aggressor")} order: {market_trade.get("sellOrder")}')

                if maker_fee:
                    assert market_trade.get('sellerFee').get('makerFee') == maker_fee
                if liquidity_fee:
                    assert market_trade.get('sellerFee').get('liquidityFee') == liquidity_fee
                if infrastructure_fee:
                    assert market_trade.get('sellerFee').get('infrastructureFee') == infrastructure_fee

                logging.info(
                    f'Successful check on aggressor order type {market_trade.get("aggressor")} with id {order_id} with timeout {time.time() - now <= timeout} market trade {market_trade=}')
                return

            if market_trade.get('aggressor') == 'SIDE_BUY' and market_trade.get('buyOrder') ==order_id:
                logging.info(f'Found {market_trade.get("aggressor")} order: {market_trade.get("buyOrder")}')

                if maker_fee:
                    assert market_trade.get('buyerFee').get('makerFee') == maker_fee
                if liquidity_fee:
                    assert market_trade.get('buyerFee').get('liquidityFee') == liquidity_fee
                if infrastructure_fee:
                    assert market_trade.get('buyerFee').get('infrastructureFee') == infrastructure_fee

                logging.info(
                    f'Successful check on aggressor order type {market_trade.get("aggressor")} with id {order_id} with timeout {time.time() - now <= timeout} market trade {market_trade=}')
                return
        time.sleep(0.5)
    raise AssertionError(f"Test failed - Unsuccessful check of trades for {order_id=}")


@pytest.mark.full
@pytest.mark.fees
@pytest.mark.fee_factors
def test_fees_exposed_through_api(context, market, traders):
    """
    A "buyer_fee" and "seller_fee" are exposed in APIs for every trade, split into the three components
    (after the trade definitely happened)(0029-FEES-010)
    """

    buy_price = 950
    sell_price = 949

    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 price=buy_price,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )

    sell_order = ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 price=sell_price,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )

    check_order_in_market_trades(context=context,  order_id=sell_order[1], market_id=market,
                                 maker_fee='3800000000000000000', liquidity_fee='285000000000000000000', infrastructure_fee='950000000000000000' )

    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 price=sell_price,
                                 side="Sell",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )

    buy_order = ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 price=buy_price,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )

    check_order_in_market_trades(context=context, order_id=buy_order[1], market_id=market,
                                 maker_fee='3796000000000000000', liquidity_fee='284700000000000000000', infrastructure_fee='949000000000000000')


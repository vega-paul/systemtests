import time

import pytest
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from settings import *
from managers.layer import Prep_data

prep_data = Prep_data()
context = {}


@pytest.fixture(autouse=True, scope='module')
def positions_setup(context):
    prep_data.market(context, create_new=True)
    prep_data.context = context
    return


@pytest.fixture()
def marketId(context):
    return context["MarketID"]


@pytest.fixture()
def tr(context):
    trs = prep_data.traders(context, count=2, deposit=True, new_trader_set=True, trader_type='traders_pos')
    if Prep_data.cancel_traders is None:
        Prep_data.cancel_traders = []
    Prep_data.cancel_traders.extend(trs)  # This makes sure we cancel these traders' orders between tests.
    return trs


def trade(context, marketId, size=5, party=None, counter_party=None):
    logging.info(f"Party {party} buys with volume {size}")
    logging.info(f"Counter Party {counter_party} sells with volume {size}")
    scaled_price = add_mprec(market=marketId, price=970)
    order_profile_dict = [{"market": marketId, 'size':size, 'price':scaled_price, 'side':'Buy', 'trader':party, 'tforce':'GTC', 'already_scaled':True},
                          {"market": marketId, 'size':size, 'price':scaled_price, 'side':'Sell', 'trader':counter_party, 'tforce':'GTC', 'already_scaled':True}]
    orders = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    return orders

@pytest.mark.full
@pytest.mark.positions
def test_open_position_size(context, marketId, tr, market):
    """
    Update the open position size (check new open position size is as expected given the rules and the old open position size)
    Opening and closing positions for multiple traders, maintains position size for all open (non-zero) positions (0006-POSI-013)
    No active buy orders, a new buy order is added to the order book (0006-POSI-016)
    Active buy orders, a new buy order is added to the order book (0006-POSI-017)
    """
    open_vol = 10
    scaled_open_vol = add_pprec(market=marketId, size=open_vol)
    buy_party = tr[0]
    sell_party = tr[1]
    openVolume_buyer = int(marketsTrading.GetPartyPosition(context, buy_party, 'openVolume'))
    openVolume_seller = int(marketsTrading.GetPartyPosition(context, sell_party, 'openVolume'))
    # No open position, trades occur opening a long position (0006-POSI-010)
    # No open position, trades occur opening a short position (0006-POSI-011)
    trade(context, marketId, size=scaled_open_vol, party=buy_party, counter_party=sell_party)
    marketsTrading.CheckPositionsForParty(context, buy_party, openVolume=openVolume_buyer+scaled_open_vol)
    marketsTrading.CheckPositionsForParty(context, sell_party, openVolume=openVolume_seller-scaled_open_vol)

    openVolume_buyer = int(marketsTrading.GetPartyPosition(context, buy_party, 'openVolume'))
    openVolume_seller = int(marketsTrading.GetPartyPosition(context, sell_party, 'openVolume'))
    # Open long position, trades occur increasing long position (0006-POSI-001)
    # Open short position, trades occur increasing (greater abs(size)) short position(0006-POSI-003)
    trade(context, marketId, size=scaled_open_vol, party=buy_party, counter_party=sell_party)

    marketsTrading.CheckPositionsForParty(context, buy_party, openVolume=openVolume_buyer+scaled_open_vol)
    marketsTrading.CheckPositionsForParty(context, sell_party, openVolume=openVolume_seller-scaled_open_vol)
    
    order_size = open_vol - 7
    scaled_order_size = add_pprec(market=marketId, size=order_size)
    openVolume_buyer = int(marketsTrading.GetPartyPosition(context, buy_party, 'openVolume'))
    openVolume_seller = int(marketsTrading.GetPartyPosition(context, sell_party, 'openVolume'))
    # Open long position, trades occur decreasing long position (0006-POSI-002)
    # Open short position, trades occur decreasing (smaller abs(size)) short position (0006-POSI-004)
    trade(context, marketId, size=scaled_order_size, party=sell_party, counter_party=buy_party)
    marketsTrading.CheckPositionsForParty(context, buy_party, openVolume=openVolume_buyer-scaled_order_size)
    marketsTrading.CheckPositionsForParty(context, sell_party, openVolume=openVolume_seller+scaled_order_size)



@pytest.mark.full
@pytest.mark.positions
def test_short_long_update_position_size_to_zero(context, marketId, tr, market):
    """
    Active buy orders, a new buy order is added to the order book (0006-POSI-017)
    """
    buy_party_long = tr[0]
    sell_party_long = tr[1]
    openVolume_buyer = int(marketsTrading.GetPartyPosition(context, buy_party_long, 'openVolume'))
    openVolume_seller = int(marketsTrading.GetPartyPosition(context, sell_party_long, 'openVolume'))
    open_vol = 10
    scaled_open_vol = add_pprec(market=marketId, size=open_vol)
    trade(context, marketId, size=scaled_open_vol, party=buy_party_long, counter_party=sell_party_long)
    marketsTrading.CheckPositionsForParty(context, buy_party_long, openVolume=openVolume_buyer+scaled_open_vol)
    marketsTrading.CheckPositionsForParty(context, sell_party_long, openVolume=openVolume_seller-scaled_open_vol)
    # Open short position, trades occur taking position to zero (closing it)  (0006-POSI-005)
    # Open long position, trades occur taking position to zero (closing it)  (0006-POSI-007)
    orders = trade(context, marketId, size=scaled_open_vol, counter_party=buy_party_long, party=sell_party_long)
    marketsTrading.wait_for_trade(marketId, orders[0][1], orders[1][1])
    marketsTrading.CheckPositionsForParty(context, buy_party_long, openVolume=0)
    marketsTrading.CheckPositionsForParty(context, sell_party_long, openVolume=0)
    #  in a separate transaction, trades occur that open a new position (0006-POSI-012)
    open_vol = 11234
    scaled_open_vol = add_pprec(market=marketId, size=open_vol)
    orders = trade(context, marketId, size=scaled_open_vol, party=buy_party_long, counter_party=sell_party_long)
    marketsTrading.wait_for_trade(marketId, orders[0][1], orders[1][1])
    marketsTrading.CheckPositionsForParty(context, buy_party_long, openVolume=scaled_open_vol)
    marketsTrading.CheckPositionsForParty(context, sell_party_long, openVolume=-scaled_open_vol)


@pytest.mark.full
@pytest.mark.positions
def test_no_position_wash(context, marketId, tr, market):
    """
    Does not change position size for a wash trade (buyer = seller) (0006-POSI-014)
    """
    buy_party_long = tr[0]
    sell_party_long = tr[0]
    openVolume_buyer = int(marketsTrading.GetPartyPosition(context, buy_party_long, 'openVolume'))
    openVolume_seller = int(marketsTrading.GetPartyPosition(context, sell_party_long, 'openVolume'))
    open_vol = 10
    scaled_open_vol = add_pprec(market=marketId, size=open_vol)
    trade(context, marketId, size=scaled_open_vol, counter_party=sell_party_long, party=buy_party_long)
    marketsTrading.CheckPositionsForParty(context, sell_party_long, openVolume=openVolume_seller)
    marketsTrading.CheckPositionsForParty(context, buy_party_long, openVolume=openVolume_buyer)


@pytest.mark.full
@pytest.mark.positions_fail
def test_full_fill_after_amend_buy_order(
       context, marketId, tr, market

):
    """
    Active buy orders, an existing buy order's price is
    amended such that it trades in full. (0006-POSI-021)
    Active buy order, an order initiated by another trader
    causes the full amount of the existing buy order to trade. (0006-POSI-023)
    """
    buy_party = tr[1]
    sell_party = tr[0]
    sell_volume = 15
    scaled_sell_vol = add_pprec(market=marketId, size=sell_volume)
    sell_price = 970
    scaled_sell_price = add_mprec(market=marketId, price=sell_price)
    buy_price = 960
    scaled_buy_price = add_mprec(market=marketId, price=buy_price)
    buy_vol = 10
    scaled_buy_vol = add_pprec(market=marketId, size=buy_vol)

    order_profile_dict = [{"market": marketId, 'size':scaled_sell_vol, 'price':scaled_sell_price, 'side':'Sell', 'trader':sell_party, 'tforce':'GTC', 'already_scaled':True},
                          {"market": marketId, 'size':scaled_buy_vol, 'price':scaled_buy_price, 'side':'Buy', 'trader':buy_party, 'tforce':'GTC', 'already_scaled':True}]
    orders = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.amend_order(context, market=marketId, trader=buy_party,
                          orderId=orders[1][1],
                          price=scaled_sell_price,
                          confirm_amendment=True,
                          status='Filled',
                          already_scaled=True)
    marketsTrading.wait_for_trade(marketId, orders[0][1], orders[1][1])
    marketsTrading.CheckPositionsForParty(context, sell_party, openVolume=-scaled_buy_vol)
    marketsTrading.CheckPositionsForParty(context, buy_party, openVolume=scaled_buy_vol)


@pytest.mark.skip(reason='unable to get parially filled')
@pytest.mark.full
@pytest.mark.positions
def test_partial_fill_after_amend_buy_order(
       context, marketId, tr, market

):
    """
    Active buy orders, an existing buy order's price is amended
    such that it trades a partial amount. (0006-POSI-020)
    Active buy order, an order initiated by another trader causes
    a partial amount of the existing buy order to trade. (0006-POSI-022)
    Maintains separate position data for each market a trader is active in (0006-POSI-026)
    """
    buy_party = tr[1]
    sell_party = tr[0]
    sell_vol = 5.1
    sell_price = 1000
    scaled_sell_price = add_mprec(market=marketId, price=sell_price)
    buy_price = 999
    scaled_buy_price = add_mprec(market=marketId, price=buy_price)
    buy_vol = 10.1
    scaled_buy_vol = add_pprec(market=marketId, size=buy_vol)
    scaled_sell_vol = add_pprec(market=marketId, size=sell_vol)

    order_profile_dict = [{"market": marketId, 'size':scaled_sell_vol, 'price':scaled_sell_price, 'side':'Sell', 'trader':sell_party, 'tforce':'GTC', 'already_scaled':True},
                          {"market": marketId, 'size':scaled_buy_vol, 'price':scaled_buy_price, 'side':'Buy', 'trader':buy_party, 'tforce':'GTC', 'already_scaled':True}]
    orders = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.amend_order(context, market=marketId, trader=buy_party,
                          orderId=orders[1][1],
                          price=scaled_sell_price,
                          confirm_amendment=True,
                          status='PartiallyFilled',
                          already_scaled=True)
    marketsTrading.CheckPositionsForParty(context, sell_party, openVolume=-scaled_sell_vol)
    marketsTrading.CheckPositionsForParty(context, buy_party, openVolume=scaled_sell_vol)



@pytest.mark.full
@pytest.mark.positions_fail
def test_cancel_check_position(
       context, marketId, tr, market

):
    """
    Active buy orders, an existing order is cancelled (0006-POSI-024)
    """
    sell_party = tr[0]
    sell_vol = 5
    scaled_sell_vol = add_pprec(market=marketId, size=sell_vol)
    sell_price = 970
    scaled_sell_price = add_mprec(market=marketId, price=sell_price)

    order_profile_dict = [{"market": marketId, 'size':scaled_sell_vol, 'price':scaled_sell_price, 'side':'Sell', 'trader':sell_party, 'tforce':'GTC', 'already_scaled':True}]
    orders = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.cancel_order(context, trader=sell_party, orderId=orders[0][1], market=marketId)
    ordersMod.wait_for_order_status(orders[0][0], 'STATUS_CANCELLED', timeout=30)
    marketsTrading.CheckPositionsForParty(context, sell_party, openVolume=0)


@pytest.mark.full
@pytest.mark.positions
def test_expire_check_position(
       context, marketId, tr, market

):
    """
    Active buy orders, an existing order expires (0006-POSI-025)
    """
    sell_party = tr[0]
    sell_vol = 5
    scaled_sell_vol = add_pprec(market=marketId, size=sell_vol)
    sell_price = 970
    scaled_sell_price = add_mprec(market=marketId, price=sell_price)

    order_profile_dict = [{"market" : marketId, 'size' : scaled_sell_vol, 'price' : scaled_sell_price, 'side' : 'Sell',
                           'trader' : sell_party, 'tforce' : 'GTT', 'expireInSecs' : 5, 'confirm_datanode' : False, 'already_scaled':True}]
    orders = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.wait_for_order_status(orders[0][0], 'STATUS_EXPIRED')
    marketsTrading.CheckPositionsForParty(context, sell_party, openVolume=0)


def add_mprec(price, market=None, ovr=None):
    market = prep_data.context['MarketID'] if market is None else market
    return marketsTrading.apply_market_precision(market=market, price=price, market_precision=ovr)

def add_pprec(size, market=None):
    market = prep_data.context['MarketID'] if market is None else market
    return marketsTrading.apply_position_precision(market=market, size=size)
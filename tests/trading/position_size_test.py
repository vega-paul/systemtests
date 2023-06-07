import logging

import pytest

import settings
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.utils import utils


@pytest.fixture(scope="function")
def available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(autouse=True, scope="function")
def positions_setup(context, available_stakeholders):
    proposer = context["valid_proposer"][0][0]
    market = governMod.Market(context, proposer, dec=1, pos_dec=1)
    market.propose(proposer)
    ordersMod.reset_market(context, market=market.id)

    old = context.get("MarketID", None)
    context["MarketID"] = market.id
    yield
    # Reset default market
    if old is not None:
        context["MarketID"] = old
    else:
        context.pop("MarketID")


@pytest.fixture()
def marketId(context):
    return context["MarketID"]


@pytest.fixture()
def tr(context):
    trs = marketsTrading.traders(context, count=3, deposit=True, new_trader_set=True, trader_type="traders")
    return trs


def trade(context, marketId, size=5, party=None, counter_party=None, price=970):
    logging.info(f"Party {party} buys with volume {size}")
    logging.info(f"Counter Party {counter_party} sells with volume {size}")
    scaled_price = add_mprec(market=marketId, price=price)
    order_profile_dict = [
        {
            "market": marketId,
            "size": size,
            "price": scaled_price,
            "side": "Buy",
            "trader": party,
            "tforce": "GTC",
            "already_scaled": True,
        },
        {
            "market": marketId,
            "size": size,
            "price": scaled_price,
            "side": "Sell",
            "trader": counter_party,
            "tforce": "GTC",
            "already_scaled": True,
        },
    ]
    orders = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    return orders


@pytest.mark.full
@pytest.mark.positions
def test_open_position_size(context, marketId, tr, market):
    """
    Update the open position size (check new open position size is as expected given the rules and the old open position size)
    0007-POSN-001: Stores all traders’ net open volume by market in which they have an open position.
    0007-POSN-002: Updates the open volumes after a new trade
    0006-POSI-001: Open long position, trades occur increasing long position
    0006-POSI-002 Open long position, trades occur decreasing long position
    0006-POSI-003: Open short position, trades occur increasing (greater abs(size)) short position
    0006-POSI-004: Open short position, trades occur decreasing (smaller abs(size)) short position
    0006-POSI-010: No open position, trades occur opening a long position
    0006-POSI-011: No open position, trades occur opening a short position
    0006-POSI-013: Opening and closing positions for multiple traders, maintains position size for all open (non-zero) positions
    0006-POSI-016: No active buy orders, a new buy order is added to the order book
    0006-POSI-017: Active buy orders, a new buy order is added to the order book
    """
    open_vol = 10
    scaled_open_vol = add_pprec(market=marketId, size=open_vol)
    buy_party = tr[0]
    sell_party = tr[1]
    openVolume_buyer = int(marketsTrading.GetPartyPosition(context, buy_party, "openVolume"))
    openVolume_seller = int(marketsTrading.GetPartyPosition(context, sell_party, "openVolume"))
    # No open position, trades occur opening a long position
    # No open position, trades occur opening a short position
    trade(context, marketId, size=scaled_open_vol, party=buy_party, counter_party=sell_party)
    marketsTrading.wait_for_party_positions(context, buy_party, openVolume=openVolume_buyer + scaled_open_vol)
    marketsTrading.wait_for_party_positions(context, sell_party, openVolume=openVolume_seller - scaled_open_vol)

    openVolume_buyer = int(marketsTrading.GetPartyPosition(context, buy_party, "openVolume"))
    openVolume_seller = int(marketsTrading.GetPartyPosition(context, sell_party, "openVolume"))
    # Open long position, trades occur increasing long position
    # Open short position, trades occur increasing (greater abs(size)) short position
    trade(context, marketId, size=scaled_open_vol, party=buy_party, counter_party=sell_party)

    marketsTrading.wait_for_party_positions(context, buy_party, openVolume=openVolume_buyer + scaled_open_vol)
    marketsTrading.wait_for_party_positions(context, sell_party, openVolume=openVolume_seller - scaled_open_vol)

    order_size = open_vol - 7
    scaled_order_size = add_pprec(market=marketId, size=order_size)
    openVolume_buyer = int(marketsTrading.GetPartyPosition(context, buy_party, "openVolume"))
    openVolume_seller = int(marketsTrading.GetPartyPosition(context, sell_party, "openVolume"))
    # Open long position, trades occur decreasing long position
    # Open short position, trades occur decreasing (smaller abs(size)) short position
    trade(context, marketId, size=scaled_order_size, party=sell_party, counter_party=buy_party)
    marketsTrading.wait_for_party_positions(context, buy_party, openVolume=openVolume_buyer - scaled_order_size)
    marketsTrading.wait_for_party_positions(context, sell_party, openVolume=openVolume_seller + scaled_order_size)


@pytest.mark.full
@pytest.mark.positions
def test_short_long_update_position_size_to_zero(context, marketId, tr, market):
    """
    0006-POSI-017: Active buy orders, a new buy order is added to the order book
    0006-POSI-005: Open short position, trades occur taking position to zero (closing it)
    0006-POSI-007: Open long position, trades occur taking position to zero (closing it)
    0006-POSI-012: in a separate transaction, trades occur that open a new position
    """
    buy_party_long = tr[0]
    sell_party_long = tr[1]
    openVolume_buyer = int(marketsTrading.GetPartyPosition(context, buy_party_long, "openVolume"))
    openVolume_seller = int(marketsTrading.GetPartyPosition(context, sell_party_long, "openVolume"))
    open_vol = 10
    scaled_open_vol = add_pprec(market=marketId, size=open_vol)
    trade(context, marketId, size=scaled_open_vol, party=buy_party_long, counter_party=sell_party_long)
    marketsTrading.wait_for_party_positions(context, buy_party_long, openVolume=openVolume_buyer + scaled_open_vol)
    marketsTrading.wait_for_party_positions(context, sell_party_long, openVolume=openVolume_seller - scaled_open_vol)
    # Open short position, trades occur taking position to zero (closing it)
    # Open long position, trades occur taking position to zero (closing it)
    orders = trade(context, marketId, size=scaled_open_vol, counter_party=buy_party_long, party=sell_party_long)
    marketsTrading.wait_for_trade(marketId, orders[0][1], orders[1][1])
    marketsTrading.wait_for_party_positions(context, buy_party_long, openVolume=0)
    marketsTrading.wait_for_party_positions(context, sell_party_long, openVolume=0)
    #  in a separate transaction, trades occur that open a new position
    open_vol = 12
    scaled_open_vol = add_pprec(market=marketId, size=open_vol)
    orders = trade(context, marketId, size=scaled_open_vol, party=buy_party_long, counter_party=sell_party_long)
    marketsTrading.wait_for_trade(marketId, orders[0][1], orders[1][1])
    marketsTrading.wait_for_party_positions(context, buy_party_long, openVolume=scaled_open_vol)
    marketsTrading.wait_for_party_positions(context, sell_party_long, openVolume=-scaled_open_vol)


@pytest.mark.full
@pytest.mark.positions
def test_no_position_wash(context, marketId, tr, market):
    """
    0006-POSI-014: Does not change position size for a wash trade (buyer = seller)
    """
    buy_party_long = tr[0]
    sell_party_long = tr[0]
    openVolume_buyer = int(marketsTrading.GetPartyPosition(context, buy_party_long, "openVolume"))
    openVolume_seller = int(marketsTrading.GetPartyPosition(context, sell_party_long, "openVolume"))
    open_vol = 10
    scaled_open_vol = add_pprec(market=marketId, size=open_vol)
    trade(context, marketId, size=scaled_open_vol, counter_party=sell_party_long, party=buy_party_long)
    marketsTrading.wait_for_party_positions(context, sell_party_long, openVolume=openVolume_seller)
    marketsTrading.wait_for_party_positions(context, buy_party_long, openVolume=openVolume_buyer)


@pytest.mark.full
@pytest.mark.positions_fail
def test_full_fill_after_amend_buy_order(context, marketId, tr, market):
    """
    0006-POSI-021: Active buy orders, an existing buy order's price is
    amended such that it trades in full.
    0006-POSI-023: Active buy order, an order initiated by another trader
    causes the full amount of the existing buy order to trade.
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

    order_profile_dict = [
        {
            "market": marketId,
            "size": scaled_sell_vol,
            "price": scaled_sell_price,
            "side": "Sell",
            "trader": sell_party,
            "tforce": "GTC",
            "already_scaled": True,
        },
        {
            "market": marketId,
            "size": scaled_buy_vol,
            "price": scaled_buy_price,
            "side": "Buy",
            "trader": buy_party,
            "tforce": "GTC",
            "already_scaled": True,
        },
    ]
    orders = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.amend_order(
        context,
        market=marketId,
        trader=buy_party,
        orderId=orders[1][1],
        price=scaled_sell_price,
        confirm_amendment=True,
        status="Filled",
        already_scaled=True,
    )
    marketsTrading.wait_for_trade(marketId, orders[0][1], orders[1][1])
    marketsTrading.wait_for_party_positions(context, sell_party, openVolume=-scaled_buy_vol)
    marketsTrading.wait_for_party_positions(context, buy_party, openVolume=scaled_buy_vol)


@pytest.mark.full
@pytest.mark.positions
def test_partial_fill_after_amend_buy_order(context, marketId, tr, market):
    """
    0006-POSI-020: Active buy orders, an existing buy order's price is amended
    such that it trades a partial amount.
    0006-POSI-022: Active buy order, an order initiated by another trader causes
    a partial amount of the existing buy order to trade.
    0006-POSI-026: Maintains separate position data for each market a trader is active in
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

    order_profile_dict = [
        {
            "market": marketId,
            "size": scaled_sell_vol,
            "price": scaled_sell_price,
            "side": "Sell",
            "trader": sell_party,
            "tforce": "GTC",
            "already_scaled": True,
        },
        {
            "market": marketId,
            "size": scaled_buy_vol,
            "price": scaled_buy_price,
            "side": "Buy",
            "trader": buy_party,
            "tforce": "GTC",
            "already_scaled": True,
        },
    ]
    orders = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.amend_order(
        context,
        market=marketId,
        trader=buy_party,
        orderId=orders[1][1],
        price=scaled_sell_price,
        confirm_amendment=True,
        status="Active",
        already_scaled=True,
    )
    marketsTrading.wait_for_party_positions(context, sell_party, openVolume=-scaled_sell_vol)
    marketsTrading.wait_for_party_positions(context, buy_party, openVolume=scaled_sell_vol)


@pytest.mark.full
@pytest.mark.positions_fail
def test_cancel_check_position(context, marketId, tr, market):
    """
    Active buy orders, an existing order is cancelled (0006-POSI-024)
    """
    sell_party = tr[0]
    sell_vol = 5
    scaled_sell_vol = add_pprec(market=marketId, size=sell_vol)
    sell_price = 970
    scaled_sell_price = add_mprec(market=marketId, price=sell_price)

    order_profile_dict = [
        {
            "market": marketId,
            "size": scaled_sell_vol,
            "price": scaled_sell_price,
            "side": "Sell",
            "trader": sell_party,
            "tforce": "GTC",
            "already_scaled": True,
        }
    ]
    orders = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.cancel_order(context, trader=sell_party, orderId=orders[0][1], market=marketId)
    ordersMod.wait_for_order_status(orders[0][0], "STATUS_CANCELLED", timeout=30)
    marketsTrading.wait_for_party_positions(context, sell_party, openVolume=0)


@pytest.mark.full
@pytest.mark.positions
def test_expire_check_position(context, marketId, tr, market):
    """
    0006-POSI-025: Active buy orders, an existing order expires
    """
    sell_party = tr[0]
    sell_vol = 5
    scaled_sell_vol = add_pprec(market=marketId, size=sell_vol)
    sell_price = 970
    scaled_sell_price = add_mprec(market=marketId, price=sell_price)

    order_profile_dict = [
        {
            "market": marketId,
            "size": scaled_sell_vol,
            "price": scaled_sell_price,
            "side": "Sell",
            "trader": sell_party,
            "tforce": "GTT",
            "expireInSecs": 5,
            "confirm_datanode": False,
            "already_scaled": True,
        }
    ]
    orders = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.wait_for_order_status(orders[0][0], "STATUS_EXPIRED")
    marketsTrading.wait_for_party_positions(context, sell_party, openVolume=0)


# def test_vwap_method(context, marketId, tr, market):


def test_net_positions_for_traders(context, marketId, tr):
    """
    0007-POSN-003: Stores all traders’ volume weighted average entry prices for the net open volume for every market.
    0007-POSN-004: Uses VW methodology to adjust the volume weighted average entry prices for open position.
    0007-POSN-005: Stores all traders’ realised PnL for every market.
    0007-POSN-006: Uses VW methodology to adjust the realised PnL resulting from any trade that caused volume to have been closed out.
    0007-POSN-007: Stores all traders’ realised PnL for every trade that caused volume to have been closed out.
    0007-POSN-008: Stores all traders' total realised PnL
    """

    # get precisions

    asset_precision = int(astsMod.get_asset_by_id(context["AssetID"])["details"]["decimals"])
    market_precision = int(marketsTrading.get_market(marketId=marketId)["decimalPlaces"])
    position_precision = int(marketsTrading.get_market(marketId=marketId)["positionDecimalPlaces"])

    bp = marketsTrading.Position(marketId, market_precision, position_precision)
    bp.update(traded_volume=100, traded_price=976)
    bp.update(traded_volume=150, traded_price=977)

    sp = marketsTrading.Position(marketId, market_precision, position_precision)
    sp.update(traded_volume=-100, traded_price=976)
    sp.update(traded_volume=-150, traded_price=977)

    # Long gets more long
    b_ref1, b_ord1 = ordersMod.limit_order_submit(
        context, market=marketId, price=976, size=100, side="Buy", trader=tr[0], tforce="GTC", already_scaled=False
    )
    s_ref1, s_ord1 = ordersMod.limit_order_submit(
        context, market=marketId, price=976, size=100, side="Sell", trader=tr[1], tforce="GTC", already_scaled=False
    )
    b_ref2, b_ord2 = ordersMod.limit_order_submit(
        context, market=marketId, price=977, size=150, side="Buy", trader=tr[0], tforce="GTC", already_scaled=False
    )
    s_ref2, s_ord2 = ordersMod.limit_order_submit(
        context, market=marketId, price=977, size=150, side="Sell", trader=tr[1], tforce="GTC", already_scaled=False
    )
    marketsTrading.wait_for_trade(marketId, b_ord1, s_ord1)
    marketsTrading.wait_for_trade(marketId, b_ord2, s_ord2)
    assert marketsTrading.wait_for_party_position(
        context, tr[0], add_pprec(250), "openVolume"
    ), f"openVolume never updated for further checks"
    buyer_positions = marketsTrading.GetPartyPosition(context, tr[0])
    seller_positions = marketsTrading.GetPartyPosition(context, tr[1])
    assert int(buyer_positions["openVolume"]) == bp.open_volume
    assert int(seller_positions["openVolume"]) == sp.open_volume

    diff = asset_precision - market_precision
    assert int(buyer_positions["averageEntryPrice"]) == int(bp.average_entry_price * (10**diff))
    assert int(seller_positions["averageEntryPrice"]) == int(sp.average_entry_price * (10**diff))

    # we have unclosed positions to nothing realised yet
    assert buyer_positions["realisedPnl"] == "0"
    assert seller_positions["realisedPnl"] == "0"

    assert int(buyer_positions["unrealisedPnl"]) == bp.unrealised_pnl * (10 ** (diff - position_precision))
    assert int(seller_positions["unrealisedPnl"]) == sp.unrealised_pnl * (10 ** (diff - position_precision))

    # closeout the buyer with a trade
    bp.update(traded_volume=-100, traded_price=990)
    b_ref1, b_ord1 = ordersMod.limit_order_submit(
        context, market=marketId, price=990, size=100, side="Sell", trader=tr[0], tforce="GTC", already_scaled=False
    )
    s_ref1, s_ord1 = ordersMod.limit_order_submit(
        context, market=marketId, price=990, size=100, side="Buy", trader=tr[2], tforce="GTC", already_scaled=False
    )
    marketsTrading.wait_for_trade(marketId, b_ord1, s_ord1)
    assert marketsTrading.wait_for_party_position(
        context, tr[0], add_pprec(150), "openVolume"
    ), f"openVolume never updated for further checks"
    buyer_positions = marketsTrading.GetPartyPosition(context, tr[0])
    assert int(buyer_positions["realisedPnl"]) == int(bp.realised_pnl * (10 ** (diff - position_precision)))


def add_mprec(price, market=None, ovr=None):
    market = settings.context["MarketID"] if market is None else market
    return marketsTrading.apply_market_precision(market=market, price=price, market_precision=ovr)


def add_pprec(size, market=None):
    market = settings.context["MarketID"] if market is None else market
    return marketsTrading.apply_position_precision(market=market, size=size)

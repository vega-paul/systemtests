import logging
import pytest
import settings
from modules.assetsMod import astsMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.spotMod import spotMod
from modules.utils import utils


@pytest.fixture(autouse=True)
def spot_setup():
    asset_dict = [{"asset_name": "base_asset"}, {"asset_name": "quote_asset"}]
    asset_workers = utils.submit_to_pool(settings.get_context(), astsMod.create_asset, asset_dict, send_context=True)
    settings.context["base_asset"] = asset_workers[0]
    settings.context["quote_asset"] = asset_workers[1]


@pytest.mark.spot
@pytest.mark.full
@pytest.mark.parametrize("spot_order_vol_price", [(1, 100, 1, 200), (100, 150, 200, 250), (10, 1000000, 20, 2000000)])
def test_spot_market_data(context, proposer, spot_order_vol_price):
    """
    best bid price, best volume, best offer price, best offer volume, mid-price changes
    when orders are submitted with difference prices and at different intervals
    best bid is the highest bid price and best offer price is the lowest of offer prices from the submitted orders
    """

    spot_proposal = spotMod.SpotMarketProposal()
    spot_proposal.propose(proposer)

    spot_market = spotMod.SpotMarket.from_proposal(spot_proposal)
    spot_market.reset_market()

    # set buy and sel traders
    trader_sell, trader_buy = spot_market.auction_traders[1], spot_market.auction_traders[0]

    # set the prices from the pytest parametrize
    buy_size, buy_price = spot_order_vol_price[0], spot_order_vol_price[1]
    sell_size, sell_price = spot_order_vol_price[2], spot_order_vol_price[3]

    spot_order_profile = [
        {
            "market": spot_market.id,
            "size": sell_size,
            "price": sell_price,
            "side": "Sell",
            "trader": trader_sell,
            "tforce": "GTC",
        },
        {
            "market": spot_market.id,
            "size": buy_size,
            "price": buy_price,
            "side": "Buy",
            "trader": trader_buy,
            "tforce": "GTC",
        },
    ]

    # orders are not filled and stays in active state so that bid and ask prices are recalculated at every order submit
    md = submit_orders(order_profile=spot_order_profile, market_id=spot_market.id)

    logging.info(f"Market data is {md}")

    assert md["bestBidPrice"] == str(buy_price * 100000)
    assert md["bestOfferPrice"] == str(sell_price * 100000)
    assert md["midPrice"] == str(int(((buy_price + sell_price) / 2)) * 100000)
    assert md["bestBidVolume"] == str(buy_size * 100000)
    assert md["bestOfferVolume"] == str(sell_size * 100000)
    assert md["marketTradingMode"] == "TRADING_MODE_CONTINUOUS"

    # add more orders with increase in price for bid and ask by 10 and size by 1
    spot_order_profile[0]["size"] = sell_size + 1
    spot_order_profile[0]["price"] = sell_price + 10
    spot_order_profile[1]["size"] = buy_size + 1
    spot_order_profile[1]["price"] = buy_price + 10

    # orders are not filled and stays in active state so that bid and ask prices are recalculated at every order submit
    md = submit_orders(order_profile=spot_order_profile, market_id=spot_market.id)
    logging.info(f"market data is {md}")

    # best bid is the highest price and best ask is the lowest price
    assert md["bestBidPrice"] == str((buy_price + 10) * 100000)
    assert md["bestOfferPrice"] == str((sell_price) * 100000)
    assert md["midPrice"] == str(int((((buy_price + 10) + (sell_price)) / 2)) * 100000)
    assert md["bestBidVolume"] == str((buy_size + 1) * 100000)
    assert md["bestOfferVolume"] == str(sell_size * 100000)
    assert md["marketTradingMode"] == "TRADING_MODE_CONTINUOUS"

    # add more orders with decrease in price for bid and ask by 10 and size increased by 1
    spot_order_profile[0]["size"] = sell_size + 2
    spot_order_profile[0]["price"] = sell_price - 10
    spot_order_profile[1]["size"] = buy_size + 2
    spot_order_profile[1]["price"] = buy_price - 10

    # orders are not filled and stays in active state so that bid and ask prices are recalculated at every order submit
    md = submit_orders(order_profile=spot_order_profile, market_id=spot_market.id)
    logging.info(f"market data is {md}")

    # best bid is the highest price and best ask is the lowest price
    assert md["bestBidPrice"] == str((buy_price + 10) * 100000)
    assert md["bestOfferPrice"] == str((sell_price - 10) * 100000)
    assert md["midPrice"] == str(int((((buy_price + 10) + (sell_price - 10)) / 2)) * 100000)
    assert md["bestBidVolume"] == str((buy_size + 1) * 100000)
    assert md["bestOfferVolume"] == str((sell_size + 2) * 100000)
    assert md["marketTradingMode"] == "TRADING_MODE_CONTINUOUS"


def submit_orders(order_profile, market_id):
    """
    submit orders to pool
    """
    submit_orders = ordersMod.submit_limit_orders_to_pool(order_profile)

    for order in submit_orders:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_ACTIVE")

    return marketsTrading.get_market_data(marketId=market_id)

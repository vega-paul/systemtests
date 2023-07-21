import logging
import pytest
from modules.assetsMod import astsMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.spotMod import spotMod


scaling_factor = 100000


@pytest.fixture(scope="module")
def spot_assets(context):
    base_asset = (astsMod.create_asset(context=context, asset_name="base_asset"),)
    quote_asset = (astsMod.create_asset(context=context, asset_name="quote_asset"),)
    return [base_asset, quote_asset]


def check_market_data(market_data=None, **kwargs):
    for args in kwargs:
        logging.inf(f"assert {market_data[args]} equals {str(kwargs[args])}")
        assert market_data[args] == str(kwargs[args])


@pytest.mark.spot
@pytest.mark.full
@pytest.mark.parametrize("spot_order_vol_price", [(1, 100, 2, 200), (100, 150, 200, 250), (10, 1000, 20, 2000)])
def test_spot_market_data(context, spot_assets, proposer, spot_order_vol_price, spot_traders):
    """
    best bid price, best volume, best offer price, best offer volume, mid-price changes
    when orders are submitted with difference prices and at different intervals
    best bid is the highest bid price and best offer price is the lowest of offer prices from the submitted orders
    """

    spot_proposal = spotMod.SpotMarketProposal()
    spot_proposal.propose(proposer)

    spot_market = spotMod.SpotMarket.from_proposal(spot_proposal)
    spot_market.reset_market()

    # set the prices from the pytest parametrize
    buy_size, buy_price = spot_order_vol_price[0], spot_order_vol_price[1]
    sell_size, sell_price = spot_order_vol_price[2], spot_order_vol_price[3]

    trader_sell, trader_buy = spot_traders[0], spot_traders[1]

    spot_order_profile = [
        {
            "market": spot_market.id,
            "size": sell_size,
            "price": sell_price,
            "side": "Sell",
            "trader": trader_sell,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": spot_market.id,
            "size": buy_size,
            "price": buy_price,
            "side": "Buy",
            "trader": trader_buy,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]

    # orders are not filled and stays in active state so that bid and ask prices are recalculated at every order submit
    md = submit_orders(order_profile=spot_order_profile, market_id=spot_market.id)

    logging.info(f"Market data first check {md}")

    check_market_data(
        market_data=md,
        bestBidPrice=buy_price * scaling_factor,
        bestOfferPrice=sell_price * scaling_factor,
        midPrice=(int(((buy_price + sell_price) / 2)) * scaling_factor),
        bestBidVolume=buy_size * scaling_factor,
        bestOfferVolume=sell_size * scaling_factor,
    )

    # add more orders with increase in price for bid and ask by 10 and size by 1
    spot_order_profile[0]["size"] = sell_size + 1
    spot_order_profile[0]["price"] = sell_price + 10
    spot_order_profile[1]["size"] = buy_size + 1
    spot_order_profile[1]["price"] = buy_price + 10

    # orders are not filled and stays in active state so that bid and ask prices are recalculated at every order submit
    md = submit_orders(order_profile=spot_order_profile, market_id=spot_market.id)
    logging.info(f"Market data second check {md}")

    check_market_data(
        market_data=md,
        bestBidPrice=(buy_price + 10) * scaling_factor,
        bestOfferPrice=(sell_price) * scaling_factor,
        midPrice=int((((buy_price + 10) + (sell_price)) / 2)) * scaling_factor,
        bestBidVolume=(buy_size + 1) * scaling_factor,
        bestOfferVolume=sell_size * scaling_factor,
        marketTradingMode="TRADING_MODE_CONTINUOUS",
    )

    # add more orders with decrease in price for bid and ask by 10 and size increased by 1
    spot_order_profile[0]["size"] = sell_size + 2
    spot_order_profile[0]["price"] = sell_price - 10
    spot_order_profile[1]["size"] = buy_size + 2
    spot_order_profile[1]["price"] = buy_price - 10

    # orders are not filled and stays in active state so that bid and ask prices are recalculated at every order submit
    md = submit_orders(order_profile=spot_order_profile, market_id=spot_market.id)
    logging.info(f"market data third check {md}")

    check_market_data(
        market_data=md,
        bestBidPrice=(buy_price + 10) * scaling_factor,
        bestOfferPrice=(sell_price - 10) * scaling_factor,
        midPrice=int((((buy_price + 10) + (sell_price - 10)) / 2)) * scaling_factor,
        bestBidVolume=(buy_size + 1) * scaling_factor,
        bestOfferVolume=(sell_size + 2) * scaling_factor,
        marketTradingMode="TRADING_MODE_CONTINUOUS",
    )


def submit_orders(order_profile, market_id):
    """
    submit orders to pool
    """
    ordersMod.submit_limit_orders_to_pool(order_profile)
    return marketsTrading.get_market_data(marketId=market_id)

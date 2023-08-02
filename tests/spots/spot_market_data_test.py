import logging
import pytest
from modules.assetsMod import astsMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading


def check_market_data(market_id=None, **kwargs):
    """
    get market data and compre with the kwargs supplied
    """
    market_data = marketsTrading.get_market_data(marketId=market_id)
    for args in kwargs:
        logging.info(f"assert {market_data[args]} equals {str(kwargs[args])}")
        assert market_data[args] == str(kwargs[args])


@pytest.mark.spot
@pytest.mark.full
@pytest.mark.parametrize("spot_order_vol_price", [(1, 100, 2, 200), (100, 150, 200, 250), (10, 1000, 20, 2000)])
def test_spot_market_data(context, spot_assets, spot_market, spot_order_vol_price, spot_traders):
    """
    best bid price, best volume, best offer price, best offer volume, mid-price changes
    when orders are submitted with difference prices and at different intervals
    best bid is the highest bid price and best offer price is the lowest of offer prices from the submitted orders
    """

    market_precision = marketsTrading.get_market_precision(market=spot_market.id)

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
    ordersMod.submit_limit_orders_to_pool(order_profile_dict=spot_order_profile)

    check_market_data(
        market_id=spot_market.id,
        bestBidPrice=astsMod.scale_to_asset_decimal_places(amount=buy_price, override_asset_precision=market_precision),
        bestOfferPrice=astsMod.scale_to_asset_decimal_places(
            amount=sell_price, override_asset_precision=market_precision
        ),
        midPrice=astsMod.scale_to_asset_decimal_places(
            amount=int(((buy_price + sell_price) / 2)), override_asset_precision=market_precision
        ),
        bestBidVolume=astsMod.scale_to_asset_decimal_places(amount=buy_size, override_asset_precision=market_precision),
        bestOfferVolume=astsMod.scale_to_asset_decimal_places(
            amount=sell_size, override_asset_precision=market_precision
        ),
    )

    # add more orders with increase in price for bid and ask by 10 and size by 1
    spot_order_profile[0]["size"] = sell_size + 1
    spot_order_profile[0]["price"] = sell_price + 10
    spot_order_profile[1]["size"] = buy_size + 1
    spot_order_profile[1]["price"] = buy_price + 10

    # orders are not filled and stays in active state so that bid and ask prices are recalculated at every order submit
    ordersMod.submit_limit_orders_to_pool(order_profile_dict=spot_order_profile)

    check_market_data(
        market_id=spot_market.id,
        bestBidPrice=astsMod.scale_to_asset_decimal_places(
            amount=buy_price + 10, override_asset_precision=market_precision
        ),
        bestOfferPrice=astsMod.scale_to_asset_decimal_places(
            amount=sell_price, override_asset_precision=market_precision
        ),
        midPrice=astsMod.scale_to_asset_decimal_places(
            amount=int(((buy_price + 10 + sell_price) / 2)), override_asset_precision=market_precision
        ),
        bestBidVolume=astsMod.scale_to_asset_decimal_places(
            amount=buy_size + 1, override_asset_precision=market_precision
        ),
        bestOfferVolume=astsMod.scale_to_asset_decimal_places(
            amount=sell_size, override_asset_precision=market_precision
        ),
        marketTradingMode="TRADING_MODE_CONTINUOUS",
    )

    # add more orders with decrease in price for bid and ask by 10 and size increased by 1
    spot_order_profile[0]["size"] = sell_size + 2
    spot_order_profile[0]["price"] = sell_price - 10
    spot_order_profile[1]["size"] = buy_size + 2
    spot_order_profile[1]["price"] = buy_price - 10

    # orders are not filled and stays in active state so that bid and ask prices are recalculated at every order submit
    ordersMod.submit_limit_orders_to_pool(order_profile_dict=spot_order_profile)

    check_market_data(
        market_id=spot_market.id,
        bestBidPrice=astsMod.scale_to_asset_decimal_places(
            amount=buy_price + 10, override_asset_precision=market_precision
        ),
        bestOfferPrice=astsMod.scale_to_asset_decimal_places(
            amount=sell_price - 10, override_asset_precision=market_precision
        ),
        midPrice=astsMod.scale_to_asset_decimal_places(
            amount=int((((buy_price + 10) + (sell_price - 10)) / 2)), override_asset_precision=market_precision
        ),
        bestBidVolume=astsMod.scale_to_asset_decimal_places(
            amount=buy_size + 1, override_asset_precision=market_precision
        ),
        bestOfferVolume=astsMod.scale_to_asset_decimal_places(
            amount=sell_size + 2, override_asset_precision=market_precision
        ),
        marketTradingMode="TRADING_MODE_CONTINUOUS",
    )

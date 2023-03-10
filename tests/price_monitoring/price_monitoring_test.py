import logging
import time

import pytest
from decimal import Decimal
from modules.orderMod import ordersMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading


triggers1 = {"horizon": 1, "probability": "0.99", "auctionExtension": 10}
triggers1_amended = {"horizon": 1, "probability": "0.91", "auctionExtension": 10}
triggers1_converted = [
    {"horizon": "1", "probability": "0.99", "auctionExtension": "10"}
]
triggers2 = [
    {"horizon": 5, "probability": "0.92", "auctionExtension": 5},
    {"horizon": 7, "probability": "0.91", "auctionExtension": 7},
]
# API data contains strings for values, so we need to convert

triggers2_converted = [
    {"horizon": "5", "probability": "0.92", "auctionExtension": "5"},
    {"horizon": "7", "probability": "0.91", "auctionExtension": "7"},
]
two_triggers_extended = [
    {"horizon": 1, "probability": "0.99", "auctionExtension": 15},
    {"horizon": 5, "probability": "0.99", "auctionExtension": 15},
]
triggers_too_many = [
    {"horizon": 1, "probability": "0.91", "auctionExtension": 1},
    {"horizon": 2, "probability": "0.92", "auctionExtension": 2},
    {"horizon": 3, "probability": "0.93", "auctionExtension": 3},
    {"horizon": 8, "probability": "0.92", "auctionExtension": 8},
    {"horizon": 4, "probability": "0.95", "auctionExtension": 4},
    {"horizon": 6, "probability": "0.96", "auctionExtension": 6},
]
triggers3 = {"horizon": 1000, "probability": "0.999", "auctionExtension": 10}
triggers3_converted = [
    {"horizon": "1000", "probability": "0.999", "auctionExtension": "10"}
]
triggers4 = {"horizon": -1000, "probability": "0.999", "auctionExtension": 10}
triggers4_converted = [
    {"horizon": "-1000", "probability": "0.999", "auctionExtension": "10"}
]
triggers5 = {"horizon": 100, "probability": "0.95", "auctionExtension": 10}
triggers6 = {"horizon": 100, "probability": "0.99", "auctionExtension": -10}

triggers_long_extension = {
    "horizon": 1,
    "probability": "0.99",
    "auctionExtension": 1000000,
}
triggers_long_extension_altered = {
    "horizon": 1,
    "probability": "0.91",
    "auctionExtension": 1000000,
}
triggers_short_extension = {"horizon": 1, "probability": "0.99", "auctionExtension": 20}
triggers_very_short_extension = {
    "horizon": 1,
    "probability": "0.99",
    "auctionExtension": 1,
}
triggers_medium_extension = {
    "horizon": 1,
    "probability": "0.99",
    "auctionExtension": 20,
}


@pytest.mark.full
@pytest.mark.price_monitoring
def test_triggers_available_via_api_and_max_triggers_allowed_is_five(
    context, proposer, asset
):
    """
    0032-PRIM-001 - Market's price monitoring parameters and triggers (horizon, confidence level, auction extension triplet) can be queried via APIs.
    0032-PRIM-007 - A maximum of 5 price monitoring triggers can be added per market
    """
    proposer = proposer
    # propose market and verify it has no price mon triggers
    _market = governMod.Market(context, proposer=proposer, assetId=asset)
    _market.propose(proposer)
    marketsTrading.check_price_mon_bounds_state(_market.id, has_bounds=False)

    # update market and check new trigger is added
    updated_market = governMod.UpdateMarket(
        context, _market.id, proposer, price_mon_triggers=triggers1
    )
    updated_market.propose(proposer)
    market_triggers = marketsTrading.get_market(_market.id)["priceMonitoringSettings"][
        "parameters"
    ]["triggers"]
    assert market_triggers == triggers1_converted

    # update market and replace previous trigger with two new ones
    updated_market = governMod.UpdateMarket(
        context, _market.id, proposer, price_mon_triggers=triggers2
    )
    updated_market.propose(proposer)
    market_triggers = marketsTrading.get_market(_market.id)["priceMonitoringSettings"][
        "parameters"
    ]["triggers"]
    assert market_triggers == triggers2_converted

    # try to add more than 5 triggers and get the relevant error
    updated_market = governMod.UpdateMarket(
        context, _market.id, proposer, price_mon_triggers=triggers_too_many
    )
    with pytest.raises(AssertionError, match=r".*maximum 5 triggers allowed.*"):
        updated_market.propose(proposer)


one_trigger = {"horizon": 1, "probability": "0.99", "auctionExtension": 10}
two_triggers = [
    {"horizon": 1, "probability": "0.99", "auctionExtension": 10},
    {"horizon": 5, "probability": "0.99", "auctionExtension": 5},
]


@pytest.mark.full
@pytest.mark.price_monitoring
@pytest.mark.parametrize("triggers", [one_trigger, two_triggers])
@pytest.mark.parametrize("persistent_order, timeout", [("GTC", None), ("GTT", 120)])
def test_trigger_behavior_for_persistent_orders(
    context, proposer, asset, traders, persistent_order, timeout, triggers
):
    """
    0032-PRIM-002 (two triggers)
    0032-PRIM-006 (one trigger)
    Persistent order results in an auction (triggers breached), no orders placed during auction, auction terminates
    with a trade from the order that originally triggered the auction
    0032-PRIM-005
    The market continues in regular fashion once price protection auction period ends and price monitoring bounds get
    reset based on last traded price
    """
    traders = traders
    proposer = proposer

    _market = governMod.Market(
        context, proposer=proposer, assetId=asset, price_mon_triggers=triggers
    )
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # suspend the market by placing an order that will create a trade priced outside monitored boundaries
    order_ref, order_id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=5000,
        side="Buy",
        trader=traders[3],
        tforce=persistent_order,
        expireInSecs=timeout,
    )

    marketsTrading.wait_for_market_state(_market.id, "STATE_SUSPENDED")
    # make sure triggers have been hit, thus are removed from price mon settings
    marketsTrading.check_price_mon_bounds_state(_market.id, has_bounds=False)

    # make sure market gets back to active state
    marketsTrading.wait_for_market_state(_market.id, "STATE_ACTIVE", timeout=20)
    # and the order placed is filled
    ordersMod.WaitOrderFilled(order_ref)
    # make sure triggers are added back and adjusted to last trade indicative price
    marketsTrading.check_price_mon_bounds_state(_market.id, has_bounds=True)
    mdata = marketsTrading.get_market_data(_market.id)
    logging.info(f"MARKET DATA END\n{mdata}")
    assert int(mdata["priceMonitoringBounds"][0]["minValidPrice"]) > 300000000, mdata[
        "priceMonitoringBounds"
    ]


@pytest.mark.full
@pytest.mark.price_monitoring
@pytest.mark.parametrize("non_persistent_order", ["FOK", "IOC"])
def test_trigger_behavior_for_non_persistent_orders(
    context, asset, proposer, traders, non_persistent_order
):
    """
    0032-PRIM-003
    Non-persistent order do not result in an auction (one trigger breached), order gets cancelled (never makes it to the order book)
    """
    traders = traders
    proposer = proposer
    _market = governMod.Market(
        context, proposer=proposer, assetId=asset, price_mon_triggers=one_trigger
    )
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # suspend the market by placing an order pair priced outside monitored boundaries
    order_ref, order_id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=5000,
        side="Buy",
        trader=traders[3],
        tforce=non_persistent_order,
    )
    order_data = ordersMod.get_order_by_id(order_id)
    status = order_data["status"]
    reason = order_data["reason"]
    assert status == "STATUS_STOPPED"
    assert reason == "ORDER_ERROR_NON_PERSISTENT_ORDER_OUT_OF_PRICE_BOUNDS"


@pytest.mark.full
@pytest.mark.price_monitoring
def test_config_from_network_params(context, proposer, asset):
    """
    0032-PRIM-010
    Change of market.monitor.price.defaultParameters will change the default market parameters used in price monitoring
    when a new market is proposed and market parameters don't get explicitly specified.
    """
    proposer = proposer
    network_trigger = (
        '{"triggers": [{"horizon": 6, "probability": "0.96", "auction_extension": 66}]}'
    )
    converted_network_trigger = {
        "triggers": [{"horizon": "6", "probability": "0.96", "auctionExtension": "66"}]
    }
    governMod.param_change(
        context, "market.monitor.price.defaultParameters", network_trigger
    )
    _market = governMod.Market(context, proposer=proposer, assetId=asset)
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    pricemon_config = marketsTrading.get_market(_market.id)
    logging.info(f"\nPrice monitoring params:\n{pricemon_config}")
    assert (
        pricemon_config["priceMonitoringSettings"]["parameters"]
        == converted_network_trigger
    )


@pytest.mark.full
@pytest.mark.price_monitoring
@pytest.mark.parametrize(
    "lambda_val, tau, mu, r, sigma",
    [
        pytest.param(
            1e-5,
            0.1,
            0,
            0,
            0.5,
            id="risk_parameter_set",
        ),
    ],
)
def test_change_of_priceMonitoringParameters(
    context, proposer, asset, lambda_val, tau, mu, r, sigma
):
    """
    0032-PRIM-011 - When market is in its default trading mode, change of `priceMonitoringParameters` results in price monitoring bounds being reset immediately.
    0032-PRIM-015 - Specifying a non-positive horizon results in an error.
    0032-PRIM-016 - Specifying a probability outside the range [0.9,1) results in an error.
    0032-PRIM-017 - Specifying a non-positive auction extension results in an error.
    """
    proposer = proposer
    # propose market and verify it has no price mon triggers
    _market = governMod.Market(context, proposer=proposer, assetId=asset)
    _market.propose(proposer)
    marketsTrading.check_price_mon_bounds_state(_market.id, has_bounds=False)

    # update market and check new trigger is added
    updated_market = governMod.UpdateMarket(
        context, _market.id, proposer, price_mon_triggers=triggers1
    )
    updated_market.propose(proposer)
    market_triggers = marketsTrading.get_market(_market.id)["priceMonitoringSettings"][
        "parameters"
    ]["triggers"]
    assert market_triggers == triggers1_converted

    # update market and replace previous trigger with trigger3, 0032-PRIM-011
    updated_market = governMod.UpdateMarket(
        context, _market.id, proposer, price_mon_triggers=triggers3
    )
    updated_market.propose(proposer)
    market_triggers = marketsTrading.get_market(_market.id)["priceMonitoringSettings"][
        "parameters"
    ]["triggers"]
    assert market_triggers == triggers3_converted

    proposer = proposer
    update_market = governMod.UpdateMarket(
        context,
        marketId=_market.id,
        proposer=proposer,
        rmod_ravp=lambda_val,
        rmod_tau=tau,
        rmodp_mu=mu,
        rmodp_r=r,
        rmodp_sgm=0.9,
    )
    update_market.propose(proposer)
    assert market_triggers == triggers3_converted

    # update market with negative horizon, 0032-PRIM-015
    logging.info(f"Market to be updated is {_market.id}")
    updated_market = governMod.UpdateMarket(
        context, _market.id, proposer, price_mon_triggers=triggers4
    )
    updated_market.propose(proposer, wallet_exception_expected=True)
    assert "must be positive" in updated_market.wallet_response

    # update market with non-positive auction extension results in an error. 0032-PRIM-017
    logging.info(f"Market to be updated is {_market.id}")
    updated_market = governMod.UpdateMarket(
        context, _market.id, proposer, price_mon_triggers=triggers6
    )
    updated_market.propose(proposer, wallet_exception_expected=True)
    assert "must be positive" in updated_market.wallet_response

    # https://github.com/vegaprotocol/system-tests/issues/1715
    # update market with a probability outside the range [0.9,1) results in an error. 0032-PRIM-016
    # raise a bug, currently the range is implemented as 0 and 1
    # logging.info(f"Market to be updated is {_market.id}")
    # updated_market = governMod.UpdateMarket(context, _market.id, proposer, price_mon_triggers=triggers5)
    # updated_market.propose(proposer, wallet_exception_expected=True)
    # assert "should be between 0.9 and 1" in updated_market.wallet_response


@pytest.mark.full
@pytest.mark.price_monitoring
@pytest.mark.parametrize("persistent_order, timeout", [("GTC", None), ("GTT", 120)])
def test_auction_behavior_for_persistent_orders(
    context, proposer, traders, persistent_order, timeout, asset
):
    """
    0032-PRIM-004 - Persistent order results in an auction (2 out of 2 triggers breached), more orders placed during auction,
    auction concludes after the combined trigger time elapses.
    """
    traders = traders
    proposer = proposer
    _market = governMod.Market(
        context,
        proposer=proposer,
        assetId=asset,
        price_mon_triggers=two_triggers_extended,
    )
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)
    pricemon_config = marketsTrading.get_market_data(_market.id)
    logging.info(f"\n\nPRICE MONITORING\n:{pricemon_config}")

    # suspend the market by placing an order pair priced outside monitored boundaries
    order_ref, order_id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=5000,
        side="Buy",
        trader=traders[3],
        tforce=persistent_order,
        expireInSecs=timeout,
    )
    marketsTrading.wait_for_market_state(_market.id, "STATE_SUSPENDED")

    order_profile_dict = [
        {
            "market": _market.id,
            "size": 1,
            "price": 3101,
            "side": "Sell",
            "trader": traders[4],
            "tforce": "GTC",
        },
        {
            "market": _market.id,
            "size": 1,
            "price": 3105,
            "side": "Sell",
            "trader": traders[4],
            "tforce": "GTC",
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # make sure market gets back to active state after cumulative extension periods elapse
    marketsTrading.wait_for_market_state(_market.id, "STATE_ACTIVE", timeout=30)


triggers_breached_separately = [
    {"horizon": 5, "probability": "0.98", "auctionExtension": 60},
    {"horizon": 30, "probability": "0.99", "auctionExtension": 20},
]


@pytest.mark.full
@pytest.mark.price_monitoring
@pytest.mark.parametrize(
    "lambda_val, tau, mu, r, sigma",
    [
        pytest.param(
            1e-5,
            0.1,
            0,
            0,
            0.5,
            id="risk_parameter_set",
        ),
    ],
)
def test_auction_extends_if_trades_during_it_are_priced_outside_monitoring_bounds(
    context, proposer, traders, asset, lambda_val, tau, mu, r, sigma
):
    """
    0032-PRIM-008 - Persistent order results in an auction (1 out of 2 triggers breached), orders placed during auction
    result in trade with indicative price outside the price monitoring bounds, hence auction get extended,
    additional orders resulting in more trades placed, auction concludes.
    0032-PRIM-013 - When market is in price monitoring auction, change of `priceMonitoringParameters` doesn't affect the previously calculated auction end time,
    any remaining price monitoring bounds cannot extend the auction further. Upon uncrossing price monitoring bounds get reset using the updated parameter values.
    """
    traders = traders
    proposer = proposer
    _market = governMod.Market(
        context,
        proposer=proposer,
        assetId=asset,
        rmodp_sgm=2,
        price_mon_triggers=triggers_breached_separately,
    )
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    market_data = marketsTrading.get_market_data(_market.id)
    logging.info(f"\nMARKET DATA{market_data}")

    # go into price monitoring auction by placing a pair of orders which will trade at a price outside monitored boundaries
    order_profile_dict = [
        {
            "market": _market.id,
            "size": 1,
            "price": 978,
            "side": "Buy",
            "trader": traders[3],
            "tforce": "GTC",
        },
        {
            "market": _market.id,
            "size": 1,
            "price": 978,
            "side": "Sell",
            "trader": traders[4],
            "tforce": "GTC",
        },
    ]

    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    marketsTrading.wait_for_market_state(_market.id, "STATE_SUSPENDED")

    # place matching orders to generate a trade with an indicative price outside
    order_profile_dict = [
        {
            "market": _market.id,
            "size": 1,
            "price": 3000,
            "side": "Buy",
            "trader": traders[3],
            "tforce": "GTC",
        },
        {
            "market": _market.id,
            "size": 1,
            "price": 3000,
            "side": "Sell",
            "trader": traders[4],
            "tforce": "GTC",
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # update market and replace previous trigger with trigger3
    updated_market = governMod.UpdateMarket(
        context, _market.id, proposer, price_mon_triggers=triggers3
    )
    updated_market.propose(proposer)
    market_triggers = marketsTrading.get_market(_market.id)["priceMonitoringSettings"][
        "parameters"
    ]["triggers"]
    assert market_triggers == triggers3_converted

    # When market is in price monitoring auction, change of `priceMonitoringParameters` does not affect the previously calculated auction end time, 0032-PRIM-013
    marketsTrading.wait_for_market_state(_market.id, "STATE_SUSPENDED")
    market_update = governMod.UpdateMarket(
        context,
        marketId=_market.id,
        proposer=proposer,
        rmod_ravp=lambda_val,
        rmod_tau=tau,
        rmodp_mu=mu,
        rmodp_r=r,
        rmodp_sgm=sigma,
    )
    market_update.propose(proposer)
    marketsTrading.wait_for_market_state(_market.id, "STATE_SUSPENDED")

    # wait for cumulative extensions of both triggers
    marketsTrading.wait_for_market_state(_market.id, "STATE_ACTIVE", timeout=80)


@pytest.mark.skip(
    "dropping a trigger when market’s been in auction longer than its horizon is not"
    " implemented yet"
)
@pytest.mark.price_monitoring
def test_trigger_ignored_if_horizon_time_shorter_than_auction_time(
    context, proposer, traders, asset
):
    """
    PRIM-009
    If the cumulative extensions period of various chained auctions is more than the "time horizon" in a given triplet
    then there is no relevant reference price and this triplet is ignored.
    """
    traders = traders
    proposer = proposer
    _market = governMod.Market(
        context,
        proposer=proposer,
        assetId=asset,
        rmodp_sgm=2,
        price_mon_triggers=triggers_breached_separately,
    )
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    market_data = marketsTrading.get_market_data(_market.id)
    logging.info(f"\nMARKET DATA{market_data}")

    # go into price monitoring auction by placing a pair of orders which will trade at a price outside monitored boundaries
    order_profile_dict = [
        {
            "market": _market.id,
            "size": 1,
            "price": 977,
            "side": "Buy",
            "trader": traders[3],
            "tforce": "GTC",
        },
        {
            "market": _market.id,
            "size": 1,
            "price": 977,
            "side": "Sell",
            "trader": traders[4],
            "tforce": "GTC",
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    marketsTrading.wait_for_market_state(_market.id, "STATE_SUSPENDED")
    # todo: figure out how to chain the liq monitoring, given these trades will breach the second trigger which has to remain intact
    # # move to liquidity monitoring auction by eating all remaining orders on Buy side, while market is still suspended
    # ordersMod.limit_order_submit(
    #     context,
    #     market=_market.id,
    #     size=1,
    #     price=100,
    #     side="Sell",
    #     trader=traders[4],
    #     tforce='GTC')
    # ordersMod.limit_order_submit(
    #     context,
    #     market=_market.id,
    #     size=5,
    #     price=900,
    #     side="Sell",
    #     trader=traders[4],
    #     tforce='GTC')

    # now we wait for auction extension triggers + liquidity monitoring timeWindow(10)
    marketsTrading.wait_for_market_state(_market.id, "STATE_ACTIVE", timeout=90)

    # make sure only the second trigger is left in market data
    market_data = marketsTrading.get_market_data(_market.id)
    logging.info(f"\nMARKET DATA{market_data}")
    remaining_trigger = market_data["priceMonitoringBounds"][0]["trigger"]
    assert remaining_trigger == {
        "horizon": "30",
        "probability": "0.99",
        "auctionExtension": "20",
    }

    # second trigger must be ignored due to horizon value (30) shorter than above auctions duration (20+60+10)
    order_ref, order_id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=3000,
        side="Buy",
        trader=traders[3],
        tforce="GTC",
    )

    # market should remain in active state after above order is placed
    marketsTrading.wait_for_market_state(_market.id, "STATE_ACTIVE")


@pytest.mark.full
@pytest.mark.price_monitoring
def test_monitoring_bounds_immediately_reset(context, proposer, traders, asset):
    """
    0032-PRIM-012 - When market is in its default trading mode, change of a risk
    model or any of its parameters results in price monitoring bounds being reset immediately.
    """
    traders = traders
    proposer = proposer
    _market = governMod.Market(
        context,
        proposer=proposer,
        assetId=asset,
        price_mon_triggers=triggers1,
    )
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    price_bounds = marketsTrading.return_price_bounds(_market.id)

    updated_market = governMod.UpdateMarket(
        context, _market.id, proposer, price_mon_triggers=triggers1_amended
    )
    updated_market.propose(proposer)

    price_bounds_after = marketsTrading.return_price_bounds(_market.id)

    assert price_bounds != price_bounds_after


@pytest.mark.full
@pytest.mark.price_monitoring
def test_amended_bounds_in_auction_cant_shorten(context, proposer, traders, asset):
    """
    0032-PRIM-013 - When market is in price monitoring auction, change of priceMonitoringParameters doesn't
    affect the previously calculated auction end time, any remaining price monitoring bounds cannot
    extend the auction further. Upon uncrossing price monitoring bounds get reset using the updated parameter values.
    """
    traders = traders
    proposer = proposer
    _market = governMod.Market(
        context,
        proposer=proposer,
        assetId=asset,
        price_mon_triggers=triggers_long_extension,
    )
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # go into price monitoring auction by placing a pair of orders which will trade at a price outside monitored boundaries
    order_profile_dict = [
        {
            "market": _market.id,
            "size": 1,
            "price": 977,
            "side": "Buy",
            "trader": traders[3],
            "tforce": "GTC",
        },
        {
            "market": _market.id,
            "size": 1,
            "price": 977,
            "side": "Sell",
            "trader": traders[4],
            "tforce": "GTC",
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    marketsTrading.wait_for_market_state(_market.id, "STATE_SUSPENDED")

    updated_market = governMod.UpdateMarket(
        context, _market.id, proposer, price_mon_triggers=triggers_very_short_extension
    )
    updated_market.propose(proposer)

    marketsTrading.CheckMarketData(_market.id, state="MonitorAuction")
    with pytest.raises(AssertionError):
        marketsTrading.wait_for_market_state(_market.id, "STATE_ACTIVE", timeout=3)


@pytest.mark.full
@pytest.mark.price_monitoring
def test_amended_bounds_in_auction_cant_lengthen(context, proposer, traders, asset):
    """
    0032-PRIM-013 - When market is in price monitoring auction, change of priceMonitoringParameters doesn't
    affect the previously calculated auction end time, any remaining price monitoring bounds cannot
    extend the auction further. Upon uncrossing price monitoring bounds get reset using the updated parameter values.
    """
    traders = traders
    proposer = proposer
    _market = governMod.Market(
        context,
        proposer=proposer,
        assetId=asset,
        price_mon_triggers=triggers_short_extension,
    )
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    # go into price monitoring auction by placing a pair of orders which will trade at a price outside monitored boundaries
    order_profile_dict = [
        {
            "market": _market.id,
            "size": 1,
            "price": 977,
            "side": "Buy",
            "trader": traders[3],
            "tforce": "GTC",
        },
        {
            "market": _market.id,
            "size": 1,
            "price": 977,
            "side": "Sell",
            "trader": traders[4],
            "tforce": "GTC",
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    marketsTrading.wait_for_market_state(_market.id, "STATE_SUSPENDED")

    updated_market = governMod.UpdateMarket(
        context, _market.id, proposer, price_mon_triggers=triggers_long_extension
    )
    updated_market.propose(proposer)
    marketsTrading.CheckMarketData(_market.id, state="MonitorAuction")

    # now we wait for auction extension triggers + liquidity monitoring timeWindow(10)
    marketsTrading.wait_for_market_state(_market.id, "STATE_ACTIVE", timeout=20)


@pytest.mark.full
@pytest.mark.price_monitoring
def test_changed_bounds_in_auction_update_after(context, proposer, traders, asset):
    """
    0032-PRIM-013 - When market is in price monitoring auction, change of priceMonitoringParameters doesn't
    affect the previously calculated auction end time, any remaining price monitoring bounds cannot
    extend the auction further. Upon uncrossing price monitoring bounds get reset using the updated parameter values.
    """
    traders = traders
    proposer = proposer
    _market = governMod.Market(
        context,
        proposer=proposer,
        assetId=asset,
        price_mon_triggers=triggers_short_extension,
    )
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    assert marketsTrading.return_price_bounds(_market.id) == ("97532892", "97667147")
    # go into price monitoring auction by placing a pair of orders which will trade at a price outside monitored boundaries
    order_profile_dict = [
        {
            "market": _market.id,
            "size": 1,
            "price": 997,
            "side": "Buy",
            "trader": traders[3],
            "tforce": "GTC",
        },
        {
            "market": _market.id,
            "size": 1,
            "price": 997,
            "side": "Sell",
            "trader": traders[4],
            "tforce": "GTC",
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    marketsTrading.wait_for_market_state(_market.id, "STATE_SUSPENDED")

    updated_market = governMod.UpdateMarket(
        context,
        _market.id,
        proposer,
        price_mon_triggers=triggers_long_extension_altered,
    )
    updated_market.propose(proposer)

    marketsTrading.wait_for_market_state(_market.id, "STATE_ACTIVE", timeout=20)

    assert marketsTrading.return_price_bounds(_market.id) == ("89730001", "109670000")


@pytest.mark.full
@pytest.mark.price_monitoring
def test_amended_risk_model_in_auction_cant_change(context, proposer, traders, asset):
    """
    0032-PRIM-014 - When market is in price monitoring auction, change of a risk model
     or any of its parameters doesn't affect the previously calculated auction end time,
     any remaining price monitoring bounds cannot extend the auction further.
     Upon uncrossing price monitoring bounds get reset using the updated parameter values.
    """
    traders = traders
    proposer = proposer
    _market = governMod.Market(
        context,
        proposer=proposer,
        assetId=asset,
        price_mon_triggers=triggers_medium_extension,
    )
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    pre = marketsTrading.return_price_bounds(_market.id)

    # Trade at a price which is outside the bounds of current price monitoring but would be
    # inside bounds of our risk model after adjustment
    order_profile_dict = [
        {
            "market": _market.id,
            "size": 1,
            "price": 977,
            "side": "Buy",
            "trader": traders[3],
            "tforce": "GTC",
        },
        {
            "market": _market.id,
            "size": 1,
            "price": 977,
            "side": "Sell",
            "trader": traders[4],
            "tforce": "GTC",
        },
    ]

    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    marketsTrading.wait_for_market_state(_market.id, "STATE_SUSPENDED")
    updated_market = governMod.UpdateMarket(
        context,
        _market.id,
        proposer,
        rmodp_sgm=5,
        price_mon_triggers=triggers_medium_extension,
    )
    updated_market.propose(proposer)

    # And ensure that didn't make us leave auction
    marketsTrading.CheckMarketData(_market.id, state="MonitorAuction")

    marketsTrading.wait_for_market_state(_market.id, "STATE_ACTIVE", timeout=20)

    post = marketsTrading.return_price_bounds(_market.id)

    assert post == ("87930001", "107470000")

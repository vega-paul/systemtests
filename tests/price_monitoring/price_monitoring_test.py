import logging
import time

import pytest

from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.govMod import governMod
from modules.marketTrad import marketsTrading


@pytest.fixture(scope='module')
def pm_available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope='module')
def pm_proposer(context,
                pm_available_stakeholders,
                asset,
                ):
    prop = pm_available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(asset)]
    networkMod.top_up_stakeholders_if_needed(stakeholders=[prop], asset=a)
    return prop


triggers1 = {"horizon": 1, "probability": '0.99', "auctionExtension": 10}
triggers2 = [
    {"horizon": 5, "probability": '0.55', "auctionExtension": 5},
    {"horizon": 7, "probability": '0.77', "auctionExtension": 7}]
# API data contains strings for values, so we need to convert
triggers1_converted = [{"horizon": '1', "probability": '0.99', "auctionExtension": '10'}]
triggers2_converted = [
    {"horizon": '5', "probability": '0.55', "auctionExtension": '5'},
    {"horizon": '7', "probability": '0.77', "auctionExtension": '7'}]
triggers_too_many = [
    {"horizon": 1, "probability": '0.11', "auctionExtension": 1},
    {"horizon": 2, "probability": '0.22', "auctionExtension": 2},
    {"horizon": 3, "probability": '0.33', "auctionExtension": 3},
    {"horizon": 8, "probability": '0.8', "auctionExtension": 8},
    {"horizon": 4, "probability": '0.44', "auctionExtension": 4},
    {"horizon": 6, "probability": '0.66', "auctionExtension": 6}]


@pytest.mark.full
@pytest.mark.price_monitoring
def test_triggers_available_via_api_and_max_triggers_allowed_is_five(context, asset, pm_proposer):
    """
    0032-PRIM-001 - Market's price monitoring parameters and triggers (horizon, confidence level, auction extension triplet) can be queried via APIs.
    0032-PRIM-007 - A maximum of 5 price monitoring triggers can be added per market
    """
    proposer = pm_proposer
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition='GtThan',
                              settlement_value='0',
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    # propose market and verify it has no price mon triggers
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle)
    _market.propose(proposer)
    marketsTrading.check_price_mon_bounds_removed(_market.id)

    # update market and check new trigger is added
    updated_market = governMod.UpdateMarket(context, _market.id, pm_proposer, price_mon_triggers=triggers1)
    updated_market.propose(pm_proposer)
    market_triggers = marketsTrading.get_market(_market.id)["priceMonitoringSettings"]["parameters"]["triggers"]
    assert market_triggers == triggers1_converted

    # update market and replace previous trigger with two new ones
    updated_market = governMod.UpdateMarket(context, _market.id, pm_proposer, price_mon_triggers=triggers2)
    updated_market.propose(pm_proposer)
    market_triggers = marketsTrading.get_market(_market.id)["priceMonitoringSettings"]["parameters"]["triggers"]
    assert market_triggers == triggers2_converted

    # try to add more than 5 triggers and get the relevant error
    updated_market = governMod.UpdateMarket(context, _market.id, pm_proposer,
                                            price_mon_triggers=triggers_too_many)
    with pytest.raises(AssertionError, match=r".*maximum 5 triggers allowed.*"):
        updated_market.propose(pm_proposer)


one_trigger = {"horizon": 1, "probability": '0.99', "auctionExtension": 10}
two_triggers = [{"horizon": 1, "probability": '0.99', "auctionExtension": 10},
                {"horizon": 5, "probability": '0.29', "auctionExtension": 5}]


@pytest.mark.full
@pytest.mark.price_monitoring
@pytest.mark.parametrize('triggers', [one_trigger, two_triggers])
@pytest.mark.parametrize('persistent_order, timeout', [
    ('GTC', None),
    ('GTT', 120)
])
def test_trigger_behavior_for_persistent_orders(context, asset, pm_proposer, traders, persistent_order, timeout,
                                                triggers):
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
    proposer = pm_proposer
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition='GtThan',
                              settlement_value='0',
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle, price_mon_triggers=triggers)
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
        expireInSecs=timeout
    )

    marketsTrading.wait_for_market_state(_market.id, 'STATE_SUSPENDED')
    # make sure triggers have been hit, thus are removed from price mon settings
    marketsTrading.check_price_mon_bounds_removed(_market.id)

    # make sure market gets back to active state
    marketsTrading.wait_for_market_state(_market.id, 'STATE_ACTIVE', timeout=20)
    # and the order placed is filled
    ordersMod.WaitOrderFilled(order_ref)
    # make sure triggers are added back and adjusted to last trade indicative price
    mdata = marketsTrading.get_market_data(_market.id)
    logging.info(f'MARKET DATA END\n{mdata}')
    assert int(mdata["priceMonitoringBounds"][0]['minValidPrice']) > 300000000, mdata["priceMonitoringBounds"]


@pytest.mark.full
@pytest.mark.price_monitoring
@pytest.mark.parametrize('non_persistent_order', [
    ('FOK'),
    ('IOC')
])
def test_trigger_behavior_for_non_persistent_orders(context, asset, pm_proposer, traders, non_persistent_order):
    """
    0032-PRIM-003
    Non-persistent order do not result in an auction (one trigger breached), order gets cancelled (never makes it to the order book)
    """
    traders = traders
    proposer = pm_proposer
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition='GtThan',
                              settlement_value='0',
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle, price_mon_triggers=one_trigger)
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
        tforce=non_persistent_order
    )
    order_data = ordersMod.Get_Order_ById(order_id)
    status = order_data["status"]
    reason = order_data["reason"]
    assert status == 'STATUS_STOPPED'
    assert reason == 'ORDER_ERROR_NON_PERSISTENT_ORDER_OUT_OF_PRICE_BOUNDS'


@pytest.mark.skip('https://github.com/vegaprotocol/vega/issues/5591, '
                  'https://github.com/vegaprotocol/vega/issues/5592')
@pytest.mark.full
@pytest.mark.price_monitoring
def test_config_from_network_params(context, asset, pm_proposer, traders):
    """
    0032-PRIM-010
    Change of market.monitor.price.defaultParameters will change the default market parameters used in price monitoring
    when a new market is proposed and market parameters don't get explicitly specified.
    0032-PRIM-011
    Change of market.monitor.price.updateFrequency will immediately change how often (expressed in seconds)
    the price monitoring scaling factors should be updated by the risk model.
    """
    traders = traders
    proposer = pm_proposer
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition='GtThan',
                              settlement_value='0',
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    network_trigger = "{\"triggers\": [{\"horizon\": 6, \"probability\": \"0.66\", \"auctionExtension\": 66}]}"
    governMod.param_change(context, "market.monitor.price.defaultParameters", network_trigger)
    governMod.param_change(context, "market.monitor.price.updateFrequency", "6s")
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle)
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    pricemon_config = marketsTrading.get_market(_market.id)
    logging.info(f'\n\nPRICE MONITORING\n{pricemon_config}')
    assert pricemon_config['priceMonitoringSettings']['triggers'][0] == network_trigger
    assert pricemon_config['priceMonitoringSettings']['updateFrequency'] == '6'


two_triggers_extended = [{"horizon": 1, "probability": '0.99', "auctionExtension": 15},
                         {"horizon": 5, "probability": '0.29', "auctionExtension": 15}]


@pytest.mark.full
@pytest.mark.price_monitoring
@pytest.mark.parametrize('persistent_order, timeout', [
    ('GTC', None),
    ('GTT', 120)
])
def test_auction_behavior_for_persistent_orders(context, asset, pm_proposer, traders, persistent_order, timeout):
    """
    0032-PRIM-004 - Persistent order results in an auction (2 out of 2 triggers breached), more orders placed during auction,
    auction concludes after the combined trigger time elapses.
    """
    traders = traders
    proposer = pm_proposer
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition='GtThan',
                              settlement_value='0',
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle,
                               price_mon_triggers=two_triggers_extended)
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)
    pricemon_config = marketsTrading.get_market_data(_market.id)
    logging.info(f'\n\nPRICE MONITORING\n:{pricemon_config}')
    # suspend the market by placing an order pair priced outside monitored boundaries
    order_ref, order_id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=5000,
        side="Buy",
        trader=traders[3],
        tforce=persistent_order,
        expireInSecs=timeout
    )
    marketsTrading.wait_for_market_state(_market.id, 'STATE_SUSPENDED')

    order_ref, order_id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=3101,
        side="Sell",
        trader=traders[4],
        tforce=persistent_order,
        expireInSecs=timeout
    )
    order_ref, order_id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=3105,
        side="Sell",
        trader=traders[4],
        tforce=persistent_order,
        expireInSecs=timeout
    )
    # make sure market gets back to active state after cumulative extension periods elapse
    marketsTrading.wait_for_market_state(_market.id, 'STATE_ACTIVE', timeout=30)

triggers_breached_separately = [
    {"horizon": 5, "probability": '0.0001', "auctionExtension": 60},
    {"horizon": 30, "probability": '0.99', "auctionExtension": 20}
]


@pytest.mark.full
@pytest.mark.price_monitoring
def test_auction_extends_if_trades_during_it_are_priced_outside_monitoring_bounds(context, asset, pm_proposer, traders):
    """
    0032-PRIM-008 - Persistent order results in an auction (1 out of 2 triggers breached), orders placed during auction
    result in trade with indicative price outside the price monitoring bounds, hence auction get extended,
    additional orders resulting in more trades placed, auction concludes.
    """
    traders = traders
    proposer = pm_proposer
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition='GtThan',
                              settlement_value='0',
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle, rmodp_sgm=2,
                               price_mon_triggers=triggers_breached_separately)
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    market_data = marketsTrading.get_market_data(_market.id)
    logging.info(f'\nMARKET DATA{market_data}')

    # go into price monitoring auction by placing a pair of orders which will trade at a price outside monitored boundaries
    ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=977,
        side="Buy",
        trader=traders[3],
        tforce='GTC')
    order_ref, order_id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=977,
        side="Sell",
        trader=traders[4],
        tforce='GTC')
    marketsTrading.wait_for_market_state(_market.id, 'STATE_SUSPENDED')

    # place matching orders to generate a trade with an indicative price outside
    ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=3000,
        side="Buy",
        trader=traders[3],
        tforce='GTC')
    order_ref, order_id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=3000,
        side="Sell",
        trader=traders[4],
        tforce='GTC')

    # wait for cumulative extensions of both triggers
    marketsTrading.wait_for_market_state(_market.id, 'STATE_ACTIVE', timeout=80)


@pytest.mark.skip('dropping a trigger when market’s been in auction longer than its horizon is not implemented yet')
@pytest.mark.price_monitoring
def test_trigger_ignored_if_horizon_time_shorter_than_auction_time(context, asset, pm_proposer, traders):
    """
    PRIM-009
    If the cumulative extensions period of various chained auctions is more than the "time horizon" in a given triplet
    then there is no relevant reference price and this triplet is ignored.
    """
    traders = traders
    proposer = pm_proposer
    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition='GtThan',
                              settlement_value='0',
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    _market = governMod.Market(context, proposer=proposer, assetId=asset, oracle=oracle, rmodp_sgm=2,
                               price_mon_triggers=triggers_breached_separately)
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id, keep_orders=True)

    market_data = marketsTrading.get_market_data(_market.id)
    logging.info(f'\nMARKET DATA{market_data}')

    # go into price monitoring auction by placing a pair of orders which will trade at a price outside monitored boundaries
    ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=977,
        side="Buy",
        trader=traders[3],
        tforce='GTC')
    order_ref, order_id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=977,
        side="Sell",
        trader=traders[4],
        tforce='GTC')
    marketsTrading.wait_for_market_state(_market.id, 'STATE_SUSPENDED')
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
    marketsTrading.wait_for_market_state(_market.id, 'STATE_ACTIVE', timeout=90)

    # make sure only the second trigger is left in market data
    market_data = marketsTrading.get_market_data(_market.id)
    logging.info(f'\nMARKET DATA{market_data}')
    remaining_trigger = market_data['priceMonitoringBounds'][0]['trigger']
    assert remaining_trigger == {'horizon': '30', 'probability': '0.99', 'auctionExtension': '20'}

    # second trigger must be ignored due to horizon value (30) shorter than above auctions duration (20+60+10)
    order_ref, order_id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=1,
        price=3000,
        side="Buy",
        trader=traders[3],
        tforce='GTC')

    # market should remain in active state after above order is placed
    marketsTrading.wait_for_market_state(_market.id, 'STATE_ACTIVE')
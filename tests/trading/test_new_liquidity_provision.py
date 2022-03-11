import math
import time

import pytest

from managers import layer
from pprint import pprint
from modules import grpc_stub_trd_data
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import *
from tests import conftest
from modules.govMod import governMod

prep_data = layer.Prep_data()


@pytest.fixture(autouse=True, scope='function')
def setup(context):
    prep_data.traders(context, count=1, deposit=True, new_trader_set=True, trader_type='whales')
    prep_data.traders(context, count=5, deposit=True, new_trader_set=True)
    prep_data.market(context, create_new=True)
    return



def build_liquidity_dict(provider, commitment, fee, buy_shape, sell_shape):
    liqProvDict = dict()
    liqProvDict["provider"] = provider # ruser
    liqProvDict["commitment"] = commitment # 150000
    liqProvDict["fee"] = fee # "0.01"
    liqProvDict["bshape"] = buy_shape # [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = sell_shape # [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    return liqProvDict

# A liquidity provisioning order must specify orders for both sides of the book (0038-OLIQ-002)
@pytest.mark.full
@pytest.mark.deb
@pytest.mark.liquidity_prov
def test_NewLargeShapesProportions(
        context,
):
    """
    Provides Liquidity Provision with large shapes and proportions.
    LP Submission is accepted.
    """
    # Setup trader
    ruser = prep_data.traders(context, deposit=True, update_balance=True, trader_type='unique')[0]
    pub_key = context["pubkeys"][ruser]

    market = context["MarketID_Enacted"]
    traders = context["traders"]
    # Check market data
    market_data = marketsTrading.GetMarketData(market)

    # Get initial LP orders and check ruser does not have LP orders
    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    assert len(market_orders) == 8

    pre_generalBal = int(
        accountsMod.GetPartyAccountBal(context, ruser, "General", market)
        or 0
    )

    buy_shape = [
        [7, "bestBidPrice", 5],
        [7, "midPrice", 3],

    ]
    sell_shape = [
        [3, "bestOfferPrice", 5],
        [13, "midPrice", 7],
    ]
    
    result = ordersMod.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser,
        commitment=200000,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
    )

    time.sleep(3)
    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    market_data = marketsTrading.GetMarketData(market)

    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)

    final_balance = int(
        accountsMod.GetPartyAccountBal(context, ruser, "General", market)
        or 0
    )
    print("Final balance:")
    pprint(final_balance)

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    assert len(orders) == 4

    market_orders = marketsTrading.GetOrdersByMarket(market)['orders']
    assert len(market_orders) == 12

    # Fetch LP orders, check balance and LP orders being active


# All orders created by an LP commitment must be pegged orders (0038-OLIQ-003)
@pytest.mark.full
@pytest.mark.deb
@pytest.mark.liquidity_prov
def test_RepriceLPOrders(
        context,
):
    """
    Liquidity orders are repriced when reference price
    changes.
    """
    # Setup trader
    ruser = prep_data.traders(context, deposit=True, update_balance=True, trader_type='unique')[0]
    pub_key = context["pubkeys"][ruser]

    market = context["MarketID_Enacted"]
    traders = context["traders"]
    # Check market data
    market_data = marketsTrading.GetMarketData(market)

    # Get initial LP orders and check ruser does not have LP orders
    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]

    assert len(market_orders) == 8

    buy_shape, sell_shape = [[2, "bestBidPrice", 5], [2, "midPrice", 5]], [[13, "bestOfferPrice", 5],
                                                                           [13, "midPrice", 5]]
    result = ordersMod.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser,
        commitment=200000,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
    )
    assert result.get("txHash") != ''
    print("Result of providing liquidity")
    pprint(result)

    time.sleep(4)
    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    print("Market's orders after providing LP:")
    pprint(market_orders)
    assert len(market_orders) == 12

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    print("Trader's orders after providing LP:")
    pprint(result)
    assert len(orders) == 4

    # Now submit a limit order on each side
    ordersMod.Limit_Order_Submit(context,
                                 market=market,
                                 size=200,
                                 price=1400,
                                 side="Sell",
                                 trader=traders[0],
                                 tforce="GTC")

    ordersMod.Limit_Order_Submit(context,
                                 market=market,
                                 size=200,
                                 price=1300,
                                 side="Buy",
                                 trader=traders[1],
                                 tforce="GTC")
    time.sleep(4)

    # Fetch and display LP orders and LP response
    lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=market)

    lpdict = marketsTrading.GetLPResponseData(lp)

    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    print("Market's orders after modifying LP:")
    pprint(market_orders)

    assert len(lpdict.get("buys")) == 2
    assert len(lpdict.get("sells")) == 2
    time.sleep(2)

    # Fetch and verify orders
    order = ordersMod.Get_Order_ById(lpdict.get("sells")[0])
    print(order)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=market,
                           partyId=ruser,
                           price="1405",
                           tif="GTC",
                           status="Active",
                           side="Sell",
                           kind="Limit")
    time.sleep(2)

    order = ordersMod.Get_Order_ById(lpdict.get("sells")[1])
    print(order)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=market,
                           partyId=ruser,
                           price="1155",
                           tif="GTC",
                           status="Active",
                           side="Sell",
                           kind="Limit")

    order = ordersMod.Get_Order_ById(lpdict.get("buys")[0])
    print(order)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=market,
                           partyId=ruser,
                           price="895",
                           tif="GTC",
                           status="Active",
                           side="Buy",
                           kind="Limit")

    order = ordersMod.Get_Order_ById(lpdict.get("buys")[1])
    print(order)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=market,
                           partyId=ruser,
                           price="1145",
                           tif="GTC",
                           status="Active",
                           side="Buy",
                           kind="Limit")


# Filled orders are replaced immediately to confirm to the LP commitment shapes (0038-OLIQ-004)
@pytest.mark.full
@pytest.mark.deb
@pytest.mark.liquidity_prov
def test_TradeLPOrder(
        context,
):
    """
    LP orders are traded
    during Cont. trading with the Market orders.
    LP orders are refreshed.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("LiqProvision")["Val"],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]

    # Setup trader
    ruser = prep_data.traders(context, deposit=True, update_balance=True, trader_type='unique')[0]
    pub_key = context["pubkeys"][ruser]

    market = context["MarketID_Enacted"]
    traders = context["traders"]
    print("pubkeys are")
    print(context["pubkeys"], pub_key)

    print("traders are")
    pprint(context["traders"])
    # Check market data
    market_data = marketsTrading.GetMarketData(market)
    print("market data is")
    pprint(market_data)

    # Get initial LP orders and check ruser does not have LP orders
    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)
    assert len(lp.get("liquidityProvisions")[0].get('buys')) == 1
    assert len(lp.get("liquidityProvisions")[0].get('sells')) == 1
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    print("lp init are")
    pprint(lpdict_init)
    assert "" not in lpdict_init.get("sells")
    assert "" not in lpdict_init.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_init.get("status")

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    print("general orders init:")
    pprint(market_orders)
    assert len(market_orders) == 8

    print("user's orders before submitting liquidity is")
    pprint([order for order in market_orders if order.get('partyId') == pub_key])

    market_depth = marketsTrading.GetMarketDepth(market)
    print("Market depth before providing liq is")
    pprint(market_depth)


    expected_buys_pre_provision = [
         {'numberOfOrders': '1', 'price': '900', 'volume': '5'},
         {'numberOfOrders': '1', 'price': '899', 'volume': '1738'},
         {'numberOfOrders': '1', 'price': '100', 'volume': '1'}]

    expected_sells_pre_provision = [
        {'numberOfOrders': '1', 'price': '1200', 'volume': '5'},
        {'numberOfOrders': '1', 'price': '1201', 'volume': '1301'},
        {'numberOfOrders': '1', 'price': '100000', 'volume': '1'}]

    marketsTrading.CheckMarketDepth(
        marketId=market, buydepth=expected_buys_pre_provision, selldepth=expected_sells_pre_provision
    )

    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    print("Market trades before liquidity are")
    pprint(market_trades)

    buy_shape, sell_shape = [[2, "bestBidPrice", 2]], [[13, "bestOfferPrice", 2]]
    result = ordersMod.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser,
        commitment=37000,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
    )
    # assert result is correct
    assert result.get("txHash") != ''
    time.sleep(5)

    market_depth = marketsTrading.GetMarketDepth(market)
    print("Market depth after providing liq is")
    pprint(market_depth)

    expected_buys_post_provision = [
        {'numberOfOrders': '1', 'price': '900', 'volume': '5'},
        {'numberOfOrders': '1', 'price': '899', 'volume': '1738'},
        {'numberOfOrders': '1', 'price': '898', 'volume': '17'},
        {'numberOfOrders': '1', 'price': '100', 'volume': '1'}]

    expected_sells_post_provision = [
        {'numberOfOrders': '1', 'price': '1200', 'volume': '5'},
        {'numberOfOrders': '1', 'price': '1201', 'volume': '1301'},
        {'numberOfOrders': '1', 'price': '1202', 'volume': '13'},
        {'numberOfOrders': '1', 'price': '100000', 'volume': '1'}]

    marketsTrading.CheckMarketDepth(
        marketId=market, buydepth=expected_buys_post_provision, selldepth=expected_sells_post_provision
    )

    print("general orders post:")
    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]

    print("user's orders AFTER submitting liquidity is")
    pprint([order for order in market_orders if order.get('partyId') == pub_key])
    assert len(market_orders) == 10
    print("Market orders after providing liquidity")
    pprint(market_orders)

    market_data = marketsTrading.GetMarketData(market)
    print("market data post liq prov is")
    pprint(market_data)

    marketsTrading.CheckMarketData(marketId=market, state="Continuous")
    # Get post LP-provision orders and check it went through
    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)
    lpdict_post = marketsTrading.GetLPResponseData(lp)
    print("lpdict pst are")
    pprint(lpdict_post)
    print("liq orders is")
    pprint(lp)
    assert len(lp.get("liquidityProvisions")) == 2


    # Fetch LP response data and test for sell/buy orders
    lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=market)
    lpdict_post = marketsTrading.GetLPResponseData(lp)
    print("lpdict pst for user are")
    pprint(lpdict_post)
    assert "" not in lpdict_post.get("sells")
    assert "" not in lpdict_post.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_post.get("status")

    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    assert len(market_trades) == 1
    print("Market trades before trading are")
    pprint(market_trades)

    print("NOW TRADING")
    # Submit market order
    ord_ref, ord_id = ordersMod.Market_Order_Submit(context,
                                                    market=market, size=13, side="Sell", trader=traders[2], tforce="FOK"
                                                    )
    time.sleep(8)

    market_depth = marketsTrading.GetMarketDepth(market)
    print("Market depth after trading is")
    pprint(market_depth)

    market_data = marketsTrading.GetMarketData(market)
    print("market data post trade prov is")
    pprint(market_data)

    expected_buys_post_trade = [
         {'numberOfOrders': '1', 'price': '100', 'volume': '1'},
         {'numberOfOrders': '1', 'price': '99', 'volume': '15778'},
         {'numberOfOrders': '1', 'price': '98', 'volume': '152'}]

    expected_sells_post_trade = [
        {'numberOfOrders': '1', 'price': '1200', 'volume': '5'},
        {'numberOfOrders': '1', 'price': '1201', 'volume': '1301'},
        {'numberOfOrders': '1', 'price': '1202', 'volume': '13'},
        {'numberOfOrders': '1', 'price': '100000', 'volume': '1'}]

    marketsTrading.CheckMarketDepth(
        marketId=market, buydepth=expected_buys_post_trade, selldepth=expected_sells_post_trade
    )


    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    assert len(market_trades) == 3
    print("Market trades after trading are")
    pprint(market_trades)
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)
    assert test_trade['price'] == '899'
    assert test_trade['size'] == '5'

    lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=market)
    lpdict_post = marketsTrading.GetLPResponseData(lp)
    print("lpdict after trades for user are")
    pprint(lpdict_post)

    print("lps after trades for user are")
    pprint(lp)

    print("general orders traded:")
    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    print("user's orders after trading liquidity is")
    pprint([order for order in market_orders if order.get('partyId') == pub_key])
    assert len(market_orders) == 11
    pprint(market_orders)

    print("NOW SUBMITTING LIMIT ORDERS")
    # Submit limit order on each side
    ordersMod.Limit_Order_Submit(context,
                                 market=market,
                                 size=1,
                                 price=1060,
                                 side="Sell",
                                 trader=traders[1],
                                 tforce="GTC",
                                 )
    ordersMod.Limit_Order_Submit(context,
                                 market=market,
                                 size=1,
                                 price=1050,
                                 side="Buy",
                                 trader=traders[0],
                                 tforce="GTC",
                                 )

    time.sleep(4)

    print("general orders final:")
    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    assert len(market_orders) == 13
    pprint(market_orders)
    # Check account balance
    assert (
            accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"], marketId=market)
            == 37000
    )

    # Fetch liquidity proivision orders and test they exist and are active
    lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=market)
    assert len(lp.get("liquidityProvisions")[0].get('buys')) == 1
    assert len(lp.get("liquidityProvisions")[0].get('sells')) == 1

    lpdict = marketsTrading.GetLPResponseData(lp)
    print("lp last is")
    pprint(lpdict)

    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert len(lpdict.get("buys")) == 1
    assert len(lpdict.get("sells")) == 1
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")


# Order from liquidity provision and from normal order submission are correctly cumulated in order book's total size (0034-PROB-001);
@pytest.mark.full
@pytest.mark.faulty
@pytest.mark.liquidity_prov
def test_CheckLPOrdersEffectOnOrderbook(
        context,
):
    """
    Tests the marketdepth if there are both Buy
    and Sells orders in the book in a different
    prices.
    """
    market = context["MarketID_Enacted"]

    order_profile_dict = [
        {"market": market, 'size': 2, 'price': 1000, 'side': 'Buy', 'trader': context["traders"][0], 'tforce': 'GTC'},
        {"market": market, 'size': 3, 'price': 795, 'side': 'Buy', 'trader': context["traders"][0], 'tforce': 'GTC'},
        {"market": market, 'size': 4, 'price': 1300, 'side': 'Sell', 'trader': context["traders"][1], 'tforce': 'GTC'},
        {"market": market, 'size': 2, 'price': 1100, 'side': 'Sell', 'trader': context["traders"][1], 'tforce': 'GTC'}
    ]
    prep_data.pool_limit_orders(context, order_profile_dict)

    time.sleep(13)

    market_depth = marketsTrading.GetMarketDepth(market)
    print("Market depth after providing liq is")
    pprint(market_depth)

    buyDepth = [{'numberOfOrders': '1', 'price': '1000', 'volume': '2'},
         {'numberOfOrders': '1', 'price': '999', 'volume': '1564'},
         {'numberOfOrders': '1', 'price': '900', 'volume': '5'},
         {'numberOfOrders': '1', 'price': '795', 'volume': '3'},
         {'numberOfOrders': '1', 'price': '100', 'volume': '1'}]

    sellDepth = [{'numberOfOrders': '1', 'price': '1100', 'volume': '2'},
          {'numberOfOrders': '1', 'price': '1101', 'volume': '1419'},
          {'numberOfOrders': '1', 'price': '1200', 'volume': '5'},
          {'numberOfOrders': '1', 'price': '1300', 'volume': '4'},
          {'numberOfOrders': '1', 'price': '100000', 'volume': '1'}]

    marketsTrading.CheckMarketDepth(
        marketId=market, buydepth=buyDepth, selldepth=sellDepth
    )



# If amending a commitment size would reduce the market's supplied liquidity below the target stake, the amendment will be rejected (see 0035 Liquidity Monitoring) (0038-OLIQ-005)
@pytest.mark.full
@pytest.mark.faulty
@pytest.mark.liquidity_prov
def test_CeaseLPBellowTargetStake(
        context,
):
    """
    Party tries to stops providing LP, but the
    request is Rejected as it is below the target
    stake threshold.
    """
    # Setup trader
    market = context["MarketID_Enacted"]
    traders = context["traders"]

    # Get initial LP orders and check ruser does not have LP orders
    stakeholder_type = ("valid_proposer", 2, int(governMod.token_threshold(type='market')))
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)

    ordersMod.cancel_traders_orders(context, [available_stakeholders[0][0]])
    time.sleep(4)

    buy_shape = [[2, "bestBidPrice", 5], [2, "midPrice", 5]]
    sell_shape = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]

    result = ordersMod.AmendLiquidity(context, marketId=market, fee=0.02, trader=available_stakeholders[0][0],
                                      commitment=1500, buyshape=buy_shape, sellshape=sell_shape)
    assert result.get("txHash") != ''
    time.sleep(5)


    # Get initial LP orders and check ruser does not have LP orders
    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)


    result = ordersMod.AmendLiquidity(context, marketId=market, fee=0.02, trader=available_stakeholders[0][0],
                                      commitment=1348, buyshape=buy_shape, sellshape=sell_shape)
    assert result.get("txHash") != ''
    time.sleep(5)

    buyDepth = [{'numberOfOrders': '1', 'price': '1045', 'volume': '1'},
         {'numberOfOrders': '1', 'price': '900', 'volume': '5'},
         {'numberOfOrders': '1', 'price': '895', 'volume': '1'},
         {'numberOfOrders': '1', 'price': '100', 'volume': '1'}]

    sellDepth = [{'numberOfOrders': '1', 'price': '1055', 'volume': '1'},
          {'numberOfOrders': '1', 'price': '1200', 'volume': '5'},
          {'numberOfOrders': '1', 'price': '1205', 'volume': '1'},
          {'numberOfOrders': '1', 'price': '100000', 'volume': '1'}]

    market_depth = marketsTrading.GetMarketDepth(market)
    print("Market depth after providing liq is")
    pprint(market_depth)

    marketsTrading.CheckMarketDepth(
        marketId=market, buydepth=buyDepth, selldepth=sellDepth
    )



# TODO:
# LP pegged volume is pushed inside price monitoring bounds(0034-PROB-002);

# LP pegged volume is pushed by Price Monitoring lower bound(0034-PROB-003);

# LP Volume being pushed by limit of Probability of Trading (capped at 1e-8)(0034-PROB-004).

# Probability of trading decreases away from the mid-price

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


@pytest.fixture(autouse=True, scope='module')
def setup(context):
    prep_data.traders(context, count=1, deposit=True, new_trader_set=True, trader_type='whales')
    prep_data.traders(context, count=5, deposit=True, new_trader_set=True)
    prep_data.market(context, create_new=True)
    return

@pytest.fixture(scope='module')
def traders(context,
            setup):
    return prep_data.traders(context, count=5)


@pytest.fixture(scope='module')
def trader(traders):
    return traders[0]


@pytest.fixture(scope='function')
def market(context):
    return prep_data.market(context, reset=True)


def build_liquidity_dict(provider, commitment, fee, buy_shape, sell_shape):
    liqProvDict = dict()
    liqProvDict["provider"] = provider # ruser
    liqProvDict["commitment"] = commitment # 150000
    liqProvDict["fee"] = fee # "0.01"
    liqProvDict["bshape"] = buy_shape # [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["shape"] = sell_shape # [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    return liqProvDict

# Useful to check orderbook
# marketsTrading.CheckMarketData(market, bestBid=1002, mid=1003, bestOffer=1005, bestStaticBid=1000, midStatic=1004, bestStaticOffer=1009, wait=5)


# A liquidity provisioning order must specify orders for both sides of the book (0038-OLIQ-002)
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.liquidity_prov
def test_NewLargeShapesProportions(
        context,
        traders,
        market
):
    """
    Provides Liquidity Provision with large shapes and proportions.
    LP Submission is accepted.
    """
    # Setup trader
    ordersMod.reset_market(context, market=market)
    ruser = prep_data.traders(context, deposit=True, update_balance=True, trader_type='temp')[0]
    pub_key = context["pubkeys"][ruser]

    # Check market data
    market_data = marketsTrading.GetMarketData(market)
    print("Market data is initially:")
    pprint(market_data)

    # Get initial LP orders and check ruser does not have LP orders
    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)
    print("Market LP orders are initially:")
    pprint(lp)

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    assert len(market_orders) == 8

    pre_generalBal = int(
        accountsMod.GetPartyAccountBal(context, ruser, "General", market)
        or 0
    )
    print("Initial balance:")
    pprint(pre_generalBal)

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

    print("Result of providing liquidity")
    pprint(result)

    time.sleep(2)
    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    market_data = marketsTrading.GetMarketData(market)

    print("Market data is finally:")
    pprint(market_data)

    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)

    print("Market LP orders are finally:")
    pprint(lp)

    final_balance = int(
        accountsMod.GetPartyAccountBal(context, ruser, "General", market)
        or 0
    )
    print("Final balance:")
    pprint(final_balance)

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    assert len(orders) == 4

    market_orders = marketsTrading.GetOrdersByMarket(market)
    assert len(market_orders) == 5


# All orders created by an LP commitment must be pegged orders (0038-OLIQ-003)
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.liquidity_prov
def test_RepriceLPOrders(
        context,
        traders,
        market,
):
    """
    Liquidity orders are repriced when reference price
    changes.
    """
    # Setup trader
    ordersMod.reset_market(context, market=market)
    ruser = prep_data.traders(context, deposit=True, update_balance=True, trader_type='temp')[0]
    pub_key = context["pubkeys"][ruser]

    # Check market data
    market_data = marketsTrading.GetMarketData(market)
    print("Market data is initially:")
    pprint(market_data)

    # Get initial LP orders and check ruser does not have LP orders
    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)
    print("Market LP orders are initially:")
    pprint(lp)

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    assert len(market_orders) == 8

    buy_shape, sell_shape = [[2, "bestBidPrice", 5], [2, "midPrice", 5]], [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    result = ordersMod.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser,
        commitment=200000,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
    )
    print("Result of providing liquidity")
    pprint(result)

    time.sleep(2)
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
    time.sleep(2)
    
    # Fetch and display LP orders and LP response
    lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=market)
    print("")
    pprint(lp)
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
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.liquidity_prov
def test_TradeLPOrder(
        context,
        traders,
        market,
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
    ordersMod.reset_market(context, market=market)
    ruser = prep_data.traders(context, deposit=True, update_balance=True, trader_type='temp')[0]
    pub_key = context["pubkeys"][ruser]

    # Check market data
    market_data = marketsTrading.GetMarketData(market)
    print("Market data is initially:")
    pprint(market_data)

    # Get initial LP orders and check ruser does not have LP orders
    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)
    print("Market LP orders are initially:")
    pprint(lp)

    orders = ordersMod.GetOrdersByParty(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    market_orders = marketsTrading.GetOrdersByMarket(market)["orders"]
    assert len(market_orders) == 8
    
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
    print("Result of providing liquidity")
    pprint(result)
    time.sleep(2)
    
    marketsTrading.CheckMarketData(marketId=market, state="Continuous")
    lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=market)
    pprint(lp)
    
    # Fetch LP response data and test for sell/buy orders
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict_init.get("sells")
    assert "" not in lpdict_init.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_init.get("status")
    
    # Submit market order
    ord_ref, ord_id = ordersMod.Market_Order_Submit(context,
        market=market, size=2, side="Sell", trader=traders[2], tforce="FOK"
    )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    logging.info(f"Market Trades: \n{market_trades}")
    test_trade = next((t for t in market_trades if t['sellOrder'] == order_data['id']), None)
    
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

    # Check account balance 
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"], marketId=market)
        == 37000
    )
    
    # Fetch liquidity proivision orders and test they exist and are active
    lp = marketsTrading.GetLiqProvOrders(context, partyId=ruser, marketId=market)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert len(lpdict.get("buys")) == 1
    assert len(lpdict.get("sells")) == 1
    # ordersMod.CheckLPOrders(lpd=lpdict_init, status='Cancelled')
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")


# Order from liquidity provision and from normal order submission are correctly cumulated in order book's total size (0034-PROB-001);
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.liquidity_prov
def test_MarketDepthLevel2(
        context,
        traders,
        market):
    """
    Tests the marketdepth if there are both Buy
    and Sells orders in the book in a different
    prices.
    """
    #for i in range(len(traders)):
    #    ordersMod.Cancel_Order(context,market=market, trader=traders[i])
    ordersMod.reset_market(context, market=market)

    for i in range(1, 3):
        ordersMod.Limit_Order_Submit(context,
            market=market,
            size=2,
            price=5 * i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
    for i in range(1, 3):
        ordersMod.Limit_Order_Submit(context,
            market=market,
            size=2,
            price=11 * i,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
    time.sleep(4)
    buyDepth = [
        {"price": "10", "numberOfOrders": "1", "volume": "2"},
        {"price": "5", "numberOfOrders": "1", "volume": "2"},
    ]
    sellDepth = [
        {"price": "11", "numberOfOrders": "1", "volume": "2"},
        {"price": "22", "numberOfOrders": "1", "volume": "2"},
    ]
    marketsTrading.CheckMarketDepth(
        marketId=market, buydepth=buyDepth, selldepth=sellDepth
    )


# LP pegged volume is pushed inside price monitoring bounds(0034-PROB-002);

# LP pegged volume is pushed by Price Monitoring lower bound(0034-PROB-003);

# LP Volume being pushed by limit of Probability of Trading (capped at 1e-8)(0034-PROB-004).

# Probability of trading decreases away from the mid-price


# If amending a commitment size would reduce the market's supplied liquidity below the target stake, the amendment will be rejected (see 0035 Liquidity Monitoring) (0038-OLIQ-005)
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.liquidity_prov
def test_CeaseLPBellowTargetStake(
        context,
        traders,
        market,
):
    """
    Party tries to stops providing LP, but the
    request is Rejected as it is below the target
    stake threshold.
    """
    # Setup trader
    ordersMod.reset_market(context, market=market)
    pub_key = context["pubkeys"][traders[1]]

    time.sleep(2)

    # Get initial LP orders and check ruser does not have LP orders

    stakeholder_type = ("valid_proposer", 2, int(governMod.token_threshold(type='market')))
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                               force_new=False)
    print("Stakeholders are:", available_stakeholders)

    ordersMod.cancel_traders_orders(context, [available_stakeholders[0][0]])
    time.sleep(1)
    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)
    print("Market LP orders are initially:")
    pprint(lp)

    print("Traders are:", context["pubkeys"][traders[0]], context["pubkeys"][traders[1]], context["pubkeys"][traders[2]], context["pubkeys"][traders[3]], context["pubkeys"][traders[4]])
    pprint(traders)

    buy_shape = [[2, "bestBidPrice", 5], [2, "midPrice", 5]]
    sell_shape = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]

    result = ordersMod.AmendLiquidity(context, marketId=market, fee=0.02, trader=available_stakeholders[0][0], commitment=1500, buyshape=buy_shape, sellshape=sell_shape)
    time.sleep(1)
    print("Result of new LP")
    pprint(result)

    # allevts = marketsTrading.EBusGetAllEvents(auct_ebus)
    # print(allevts)
    
    # Check balance of general and margin accounts
    #accountsMod.WaitUpdatePartyAccountBal(context,
    #    party=ruser, accType="General", assetId=context["AssetID"], expbal=4954612
    #)
    #accountsMod.WaitUpdatePartyAccountBal(context,
    #    party=ruser, accType="Margin", assetId=context["AssetID"], expbal=19388
    #)


    # Get initial LP orders and check ruser does not have LP orders
    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)
    print("Market LP orders are now:")
    pprint(lp)

    result = ordersMod.AmendLiquidity(context, marketId=market, fee=0.02, trader=available_stakeholders[0][0],
                                     commitment=1348, buyshape=buy_shape, sellshape=sell_shape)
    time.sleep(1)
    print("Result of final LP")
    pprint(result)

    # Fetch LP orders, check balance and LP orders being active
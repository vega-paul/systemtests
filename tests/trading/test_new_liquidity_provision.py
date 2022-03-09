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
def test_NewLargeShapesProportions(
        context,
        traders,
        market
):
    """
    Provides Liquidity Provision with large shapes and proportions.
    LP Submission is accepted.
    """

    ordersMod.reset_market(context, market=market)
    ruser = prep_data.traders(context, deposit=True, update_balance=True, trader_type='temp')[0]
    market_data = marketsTrading.GetMarketData(market)
    pubKey = context["pubkeys"][ruser]

    print("Market data is initially:")
    pprint(market_data)

    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)
    lpdict = marketsTrading.GetLPResponseData(lp)

    print("Market LP orders are initially:")
    pprint(lp)

    orders = ordersMod.GetOrdersByParty(pubKey)["orders"]
    assert len(orders) == 0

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
    
    # result = ordersMod.ProvideLiquidity(
    #     context,
    #     marketId=context["AssetID"],
    #     trader=ruser,
    #     commitment=200000,
    #     fee="0.000001",
    #     buyshape=buy_shape,
    #     sellshape=sell_shape,
    # )
    #
    # print("Result of providing liquidity")
    # pprint(result)
    
    # ordersMod.EndAuctionPriceAndLiquidity(context, market)
    # ordersMod.EndAuctionBidAsk(context, market, bestBid=1000, bestAsk=1100)


    time.sleep(13)
    marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    market_data = marketsTrading.GetMarketData(market)

    print("Market data is finally:")
    pprint(market_data)

    lp = marketsTrading.GetLiqProvOrders(context, marketId=market)
    lpdict = marketsTrading.GetLPResponseData(lp)

    print("Market LP orders are finally:")
    pprint(lp)

    final_balance = int(
        accountsMod.GetPartyAccountBal(context, ruser, "General", market)
        or 0
    )
    print("Final balance:")
    pprint(final_balance)

    orders = ordersMod.GetOrdersByParty(pubKey)["orders"]
    assert len(orders) == 4


    #lp = marketsTrading.GetLiqProvOrders(context,partyId=traders[3], marketId=market)
    #lpdict = marketsTrading.GetLPResponseData(lp)
    #assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")


# All orders created by an LP commitment must be pegged orders (0038-OLIQ-003)
def test_RepriceLPOrders(
        context,
        traders,
        market,
):
    """
    Liquidity orders are repriced when reference price
    changes.
    """
    
    ## astsMod.DepositAsset(context,
    ##     partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=50000000
    ## )
    ## astsMod.DepositAsset(context,partyId=ruser, pubKey=pubKey, assetId="VOTE", amount=1000)
    
    buy_shape, sell_shape = [[2, "bestBidPrice", -5], [2, "midPrice", -5]], [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    liquidity_prov = build_liquidity_dict(traders[3], 15000, "0.01", buy_shape, sell_shape)
    ordersMod.ProvideLiquidity(
        marketId=context["AssetID_Enacted"],
        trader=traders[3],
        commitment=200000,
        fee="0.000001",
        buyshape=buy_shape,
        sellshape=sell_shape,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context, market, traders, openBook=True)
    # EndAuctionBidAsk(newMarketId, traders, bestBid=1050, bestAsk=1060)
    
    # Now submit a limit order on each side
    ordersMod.Limit_Order_Submit(context,
        market=market,
        size=200,
        price=1400,
        side="Sell",
        trader=traders[0],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=market,
        size=200,
        price=1300,
        side="Buy",
        trader=traders[1],
        tforce="GTC",
    )
    time.sleep(2)
    
    # Fetch and disply LP orders and LP response
    lp = marketsTrading.GetLiqProvOrders(context, partyId=traders[3], marketId=market)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    time.sleep(5)
    
    # Fetch and verify orders 
    order = ordersMod.Get_Order_ById(lpdict.get("sells")[0])
    print(order)
    ordersMod.Verify_Order(context,
        order,
        marketId=market,
        partyId=traders[3],
        price="1205",
        tif="GTC",
        status="Active",
        side="Sell",
        kind="Limit",
    )
    time.sleep(3)
        
    order = ordersMod.Get_Order_ById(lpdict.get("sells")[1])
    print(order)
    ordersMod.Verify_Order(context,
        order,
        marketId=market,
        partyId=traders[3],
        price="1055",
        tif="GTC",
        status="Active",
        side="Sell",
        kind="Limit",
    )
    
    order = ordersMod.Get_Order_ById(lpdict.get("buys")[0])
    print(order)
    ordersMod.Verify_Order(context,
        order,
        marketId=market,
        partyId=traders[3],
        price="895",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )
    
    order = ordersMod.Get_Order_ById(lpdict.get("buys")[1])
    print(order)
    ordersMod.Verify_Order(context,
        order,
        marketId=market,
        partyId=traders[3],
        price="1045",
        tif="GTC",
        status="Active",
        side="Buy",
        kind="Limit",
    )


# Filled orders are replaced immediately to confirm to the LP commitment shapes (0038-OLIQ-004)
def test_TradeLPOrder(
context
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
    
    buy_shape, sell_shape = [2, "bestBidPrice", -2], [13, "bestOfferPrice", 2]
    liquidity_prov = build_liquidity_dict(traders[3], 37000, "0.01", buy_shape, sell_shape)
    
    
    ordersMod.EndAuctionPriceAndLiquidity(context, market, traders, openBook=True)
    # EndAuctionBidAsk(newMarketId, traders)
    
    marketsTrading.CheckMarketData(marketId=market, state="Continuous")
    lp = marketsTrading.GetLiqProvOrders(context, partyId=traders[3], marketId=market)
    print(lp)
    
    # Fetch LP response data and test for sell/buy orders
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict_init.get("sells")
    assert "" not in lpdict_init.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_init.get("status")
    
    # Submit market order
    ordersMod.Market_Order_Submit(context,
        market=market, size=2, side="Sell", trader=context["traders"][2], tforce="FOK"
    )
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=20)
    
    # Submit limit order on each side
    ordersMod.Limit_Order_Submit(context,
        market=market,
        size=1,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.Limit_Order_Submit(context,
        market=market,
        size=1,
        price=1050,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    
    # Get TransactionFrBal list and test liq fee distrib 
    allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    pubkey = context["pubkeys"][traders[3]]
    txfrList = marketsTrading.GetTxfrBalListFromEBus(allevts, fromAcct=pubkey, toAcct=pubkey)
    # print(txfrList)
    lfeedistList = [(conftest.txferTypeDict.get("LiqDistFee")["Name"], 18)]
    txfrFList = [x in txfrList for x in lfeedistList]
    assert any(
        txfrFList
    ), f"No liq fee distrib txfer of 41 for { pubkey }, Txfers: {txfrList}"
    # time.sleep(2)
    
    
    # Check account balance 
    assert (
        accountsMod.GetPartyAccountBal(context, traders[3], "Bond", context["AssetID_Enacted"], marketId=market)
        == "37000"
    )
    
    # Fetch liquidity proivision orders and test they exist and are active
    lp = marketsTrading.GetLiqProvOrders(context,partyId=traders[3], marketId=market)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert len(lpdict.get("buys")) == 1
    assert len(lpdict.get("sells")) == 1
    # ordersMod.CheckLPOrders(lpd=lpdict_init, status='Cancelled')
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")

def test_TradeReplenishLP(
        context
):
    """
    LP orders are traded
    during Cont. trading with the Market orders.
    LP orders are constantly being replenished.
    """
    
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=35)
    buy_shape, sell_shape = [2, "bestBidPrice", -2], [13, "bestOfferPrice", 2]
    liquidity_prov = build_liquidity_dict(traders[3], 135000, "0.000001", buy_shape, sell_shape)
    
    ordersMod.ProvideLiquidity(
        marketId=market,
        trader=traders[4],
        commitment=200000,
        fee="0.000001",
        buyshape=buy_shape,
        sellshape=sell_shape,
    )
    
    ordersMod.EndAuctionPriceAndLiquidity(context, market, traders, openBook=True)
    marketsTrading.CheckMarketData(marketId=market, state="Continuous")
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    assert (
        accountsMod.GetPartyAccountBal(context, traders[3], "Bond", context["AssetID_Enacted"], marketId=market)
        == "21247"
    )
    for i in range(25):
        ordersMod.Market_Order_Submit(context,
            market=market, size=2, side="Sell", trader=context["traders"][2], tforce="FOK"
        )
        ordersMod.Limit_Order_Submit(context,
            market=market,
            size=1,
            price=1060,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
        ordersMod.Limit_Order_Submit(context,
            market=market,
            size=1,
            price=1050,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
        time.sleep(2)
        marketsTrading.CheckMarketData(marketId=market, state="Continuous")

    # assert accountsMod.GetPartyAccountBal(
    #     ruser, 'Bond', context["AssetID_Enacted"],
    #     marketId=newMarketId) == '37000'
    lp = marketsTrading.GetLiqProvOrders(context,partyId=traders[3], marketId=market)
    print(lp)
    # lpdict = marketsTrading.GetLPResponseData(lp)
    # print(lpdict)
    # assert '' not in lpdict.get('sells')
    # assert conftest.liqProvisionDict.get('Active')['Name'] in \
    #        lpdict.get('status')
    # assert '' not in lpdict.get('buys')
    # assert len(lpdict.get('buys')) == 1
    # assert len(lpdict.get('sells')) == 1
    # ordersMod.CheckLPOrders(lpd=lpdict, status='Active')


# Order from liquidity provision and from normal order submission are correctly cumulated in order book's total size (0034-PROB-001);
def test_MarketDepthLevel2(context):
    """
    Tests the marketdepth if there are both Buy
    and Sells orders in the book in a different
    prices.
    """
    for i in range(len(traders)):
        ordersMod.Cancel_Order(context,market=context["MrktID_Enacted"], trader=traders[i])
    for i in range(1, 3):
        ordersMod.Limit_Order_Submit(context,
            market=context["MrktID_Enacted"],
            size=2,
            price=5 * i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
    for i in range(1, 3):
        ordersMod.Limit_Order_Submit(context,
            market=context["MrktID_Enacted"],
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
        marketId=context["MrktID_Enacted"], buydepth=buyDepth, selldepth=sellDepth
    )


# LP pegged volume is pushed inside price monitoring bounds(0034-PROB-002);

# LP pegged volume is pushed by Price Monitoring lower bound(0034-PROB-003);

# LP Volume being pushed by limit of Probability of Trading (capped at 1e-8)(0034-PROB-004).

# Probability of trading decreases away from the mid-price


# If amending a commitment size would reduce the market's supplied liquidity below the target stake, the amendment will be rejected (see 0035 Liquidity Monitoring) (0038-OLIQ-005)
def test_CeaseLPBellowTargetStake(
context
):
    """
    Party tries to stops providing LP, but the
    request is Rejected as it is below the target
    stake threshold.
    """
    
    # Provide liquidity
    buy_shape = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    sell_shape = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    liquidity_prov = build_liquidity_dict(traders[3], 26000, "0.01", buy_shape, sell_shape)
    ordersMod.EndAuctionPriceAndLiquidity(context, market, traders, openBook=True)
    marketsTrading.EndLiqMonAuct(context, market, traders)
    ordersMod.ProvideLiquidity(marketId=market, trader=traders[3], commitment=0, buyshape=None, sellshape=None)

    # allevts = marketsTrading.EBusGetAllEvents(auct_ebus)
    # print(allevts)
    
    # Check balance of general and margin accounts
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=traders[3], accType="General", assetId=context["AssetID_Enacted"], expbal=4954612
    )
    accountsMod.WaitUpdatePartyAccountBal(context,
        party=traders[3], accType="Margin", assetId=context["AssetID_Enacted"], expbal=19388
    )
    
    # Fetch LP orders, check balance and LP orders being active
    lp = marketsTrading.GetLiqProvOrders(context,partyId=traders[3], marketId=market)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert accountsMod.GetPartyAccountBal(context, traders[3], "Bond", context["AssetID_Enacted"]) == "26000"
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
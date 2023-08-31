import logging
import time
import pytest
import settings
from modules.govMod import governMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from settings import *
from modules.utils import utils


@pytest.fixture(scope="function", autouse=True)
def setup(context):
    # market
    context["MarketSLA"] = governMod.market(context, prefix="MarketSLA", reset=True, create_new=True)
    # counter party trader
    context["counter_party"] = marketsTrading.traders(context, count=1, deposit=True, trader_type="traders")[0]
    settings.context = context
    yield
    ordersMod.cancel_all_market_orders(context, market=context["MarketSLA"])


def cancel_lps(context):
    if "MarketSLA" in context:
        logging.info("cancelling existing liquidity provisions and its open orders")
        lp = LiquidityProvider(market_id=context["MarketSLA"], sla_provider=settings.context[settings.sla_party][0])
        lp.cancel_market_lps()


@pytest.mark.liquidity
@pytest.mark.full
def test_OpenAuctLPGFA(context, proposer):
    """
    LPs can submit GFA orders and do not count towards an LPs liquidity commitment (0044-LIME-069)
    """
    # create a new market
    _market = governMod.Market(
        context=context,
        proposer=proposer,
        assetId=context["AssetID"],
    )
    _market.propose(proposer, state="Enacted")
    marketsTrading.wait_for_market_state(_market.id, "STATE_PENDING")
    assert marketsTrading.get_market(marketId=_market.id)["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"
    auction_market = _market.id

    liq_trader = settings.context[settings.sla_party][0]
    trader = context["counter_party"]

    liquidity_provision = LiquidityProvider(
        market_id=auction_market, sla_provider=liq_trader, fee=0.22, commit_amount=500_000
    )

    liquidity_provision.amend_provision(fee=0.22, commit_amount=500_000)

    ref1, ord1 = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        size=5,
<<<<<<< HEAD
=======
        price=980,
        side="Buy",
        trader=context["traders"][1],
        tforce="GFA",
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders)
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=10)
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=5,
        price=1250,
        side="Sell",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.limit_order_submit(
        context, market=newMarketId, size=5, price=1150, side="Buy", trader=ruser, tforce="GTC"
    )
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    time.sleep(2)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    # print(allevts)
    liq_prov = LiquidityProvider()
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert len(lpdict.get("buys")) == 2
    assert len(lpdict.get("sells")) == 2
    # check marketValue proxy
    # ts = marketsTrading.CalcAssertTargetStakeForMarket(
    #     busEvents=allevts,
    #     marketId=newMarketId)
    # txfrList = marketsTrading.GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey,
    #     toAcct=pubKey)
    # lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 22)
    #                 ]
    # txfrFList = [x in txfrList for x in lfeedistList]
    # assert any(txfrFList), f"No liq fee distrib txfer of 22 for {pubKey}"
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="General", assetId=context["AssetID"], expbal=49675187
    )
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="Margin", assetId=context["AssetID"], expbal=124813
    )
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"], marketId=newMarketId) == "200000"


def test_OpenAuctLPPegged(context):
    """
    Liquidity is provided during an Opening Auction.
    Buy Pegged order is also provided by the LP during
    Open Auction which contributes to the party's LP.
    No Buy Pegged orders are deployed.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=50000000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -50], [7, "midPrice", -50]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 50], [5, "midPrice", 50]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.pegged_order_submit(
        context,
        market=newMarketId,
        size=1000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=-50,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders, openBook=True)

    lp = LiquidityProvider().GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    # check marketValue proxy
    # ts = marketsTrading.CalcAssertTargetStakeForMarket(
    #     busEvents=allevts,
    #     marketId=newMarketId)
    # txfrList = marketsTrading.GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey,
    #     toAcct=pubKey)
    # lfeedistList = [(conftest.txferTypeDict.get('LiqDistFee')['Name'], 630)]
    # txfrFList = [x in txfrList for x in lfeedistList]
    # assert any(txfrFList)
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="General", assetId=context["AssetID"], expbal=49172208
    )
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="Margin", assetId=context["AssetID"], expbal=627792
    )
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"], marketId=newMarketId) == "200000"
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/3365")
def test_ReplenishLPExpirePeggedGTT(context):
    """
    Liquidity is provided during an Opening Auction.
    Pegged GTT order is also provided by the LP during
    Order expires before the Open Auction ends so
    it doesn't contributes to the party's LP.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=50000000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -5], [7, "midPrice", -5]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 5], [5, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders, openBook=True)
    print(newMarketId)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    liq_prov = LiquidityProvider()
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    ordersMod.pegged_order_submit(
        context,
        market=newMarketId,
        size=50,
        side="Buy",
        trader=ruser,
        tforce="GTT",
        pegRef="bestBidPrice",
        pegOffset=-40,
        expireInSecs=6,
    )
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    time.sleep(8)
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="General", assetId=context["AssetID"], expbal=49642470
    )
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="Margin", assetId=context["AssetID"], expbal=157530
    )
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"], marketId=newMarketId) == "200000"
    ordersMod.CheckLPOrders(lpd=lpdict_init, status="Active")


def test_ContLPPegged(context):
    """
    Liquidity is provided during an Opening Auction.
    Pegged order is also provided by the LP
    during Cont. trading and that order counts
    towards the party's LP.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=50000000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=35)

    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -3]]
    # [7, 'midPrice', -5]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 5]]
    # [5, 'midPrice', 5]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders, openBook=True)
    liq_prov = LiquidityProvider()
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    # lpdict_init = marketsTrading.GetLPResponseData(lp)
    ordersMod.pegged_order_submit(
        context,
        market=newMarketId,
        size=50,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=-10,
    )
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    time.sleep(5)
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="General", assetId=context["AssetID"], expbal=49621870
    )
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="Margin", assetId=context["AssetID"], expbal=178130
    )
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"], marketId=newMarketId) == "200000"
    # ordersMod.CheckLPOrders(lpd=lpdict_init, status='Active', sides='buys')
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")


def test_LPOpenAuctThenCont(context):
    """
    Provides Liquidity in both OpenAuction and Cont. trading.
    Liquidity provided in Cont. trading replaces the liq.
    from Opening Auction.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=50000000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 44000
    liqProvDict["fee"] = "0.04"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -50]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 50]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders, openBook=True)
    time.sleep(3)
    liq_prov = LiquidityProvider()
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict_init.get("sells")
    assert "" not in lpdict_init.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_init.get("status")
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=5,
        price=10000,
        side="Sell",
        trader=context["traders"][2],
        tforce="GFN",
    )
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=5,
        price=9000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GFN",
    )
    bshape = [[10, "bestBidPrice", -20]]
    sshape = [[5, "bestOfferPrice", 30]]
    liq_prov.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=50000,
        fee="0.01",
        buyshape=bshape,
        sellshape=sshape,
    )
    time.sleep(3)
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    time.sleep(3)
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"]) == "50000"
    ordersMod.CheckLPOrders(lpd=lpdict_init, status="Cancelled", sides="buys")
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")


# to finish once 3282 fixed
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3282")
def test_CloseOutLPFromLPOrders(context):
    """
    LP party gets closed out as the LP orders get traded
    and party's position is distressed.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=6000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    ruser_1 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_1, good_wallet_pass())
    context["pubkeys"][ruser_1] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser_1, pubKey=pubKey, asset_id=context["AssetID"], amount=100000000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 6000
    liqProvDict["fee"] = "0.02"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -2]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 5]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[7, "bestBidPrice", -2]]
    sshape = [[3, "bestOfferPrice", 5]]
    liq_prov = LiquidityProvider()
    liq_prov.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_1,
        commitment=600000,
        fee="0.05",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders)
    # EndAuctionBidAsk(newMarketId, traders)
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=1,
>>>>>>> develop
        price=1000,
        side="Sell",
        trader=liq_trader,
        tforce="GFA",
        confirm_status="Active",
    )

    ref2, ord2 = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        size=5,
        price=300,
        side="Buy",
        trader=liq_trader,
        tforce="GFA",
        confirm_status="Active",
    )

    ordersMod.limit_order_submit(
        context,
        market=auction_market,
        size=5,
        price=900,
        side="Sell",
        trader=trader,
        tforce="GTC",
        confirm_status="Active",
    )
    ordersMod.limit_order_submit(
        context,
        market=auction_market,
        size=5,
        price=951,
        side="Buy",
        trader=trader,
        tforce="GTC",
        confirm_status="Active",
    )

    logging.info(marketsTrading.get_market_state(auction_market))

    ordersMod.submit_price_orders_volume(context, auction_market)

    marketsTrading.wait_for_market_state(auction_market, "STATE_ACTIVE")

    # order gets cancelled as soon as trading mode becomes Continuous
    assert ordersMod.get_order_by_id(orderId=ord1)["status"] == "STATUS_CANCELLED"
    assert ordersMod.get_order_by_id(orderId=ord2)["status"] == "STATUS_CANCELLED"


@pytest.mark.liquidity
@pytest.mark.full
def test_CeaseLP(context):
    """
    When LP decreases their commitment to zero are rejected (0044-LIME-067)
    """
<<<<<<< HEAD
    market = context["MarketSLA"]
    sla_trader = settings.context[settings.sla_party][0]
    trader = context["counter_party"]

    liq_provision = LiquidityProvider(market_id=market, sla_provider=sla_trader, fee=0.3, commit_amount=3905)

    submit_matching_trades(context, market, sla_trader, trader, 10, 10)

    bond_balance = get_full_balance(context, traders=[sla_trader])[2]

    liq_provision.amend_provision(commit_amount=0, fee=0.3, error_msg="commitment amount is too low")

    assert bond_balance == get_full_balance(context, traders=[sla_trader])[2]
=======
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 0
    liqProvDict["fee"] = "0.02"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -5]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 5]]
    governMod.FailPreparepropose_new_market(
        context,
        proposer=ruser,
        assetId=context["AssetID"],
        errmsg="proposal commitment amount is 0 or missing",
        liqProv=liqProvDict,
    )


def test_CeaseLPOpenAuction(context):
    """
    Stops providing initial liquidity when sending
    additional liquidity with zero commitment during
    an Opening Auction.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=5000000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -50], [2, "midPrice", -5]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    liq_prov = LiquidityProvider()
    liq_prov.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=0,
        fee=None,
        buyshape=None,
        sellshape=None,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders, openBook=True)
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get("Cancelled")["Name"] in lpdict.get("status")
    time.sleep(3)
    assert accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID"]) == "0"
    assert accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID"]) == "5000000"
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"]) == "0"
    assert conftest.liqProvisionDict.get("Cancelled")["Name"] in lpdict.get("status")


def test_CeaseLPAboveTargetStake(context):
    """
    Party tries to stops providing LP, the
    request is Accepted as it is above the target
    stake threshold.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=500000)
    ruser_1 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_1, good_wallet_pass())
    context["pubkeys"][ruser_1] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser_1, pubKey=pubKey, asset_id=context["AssetID"], amount=90000000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser_1,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser_1
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser_1,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[2, "bestBidPrice", -15], [8, "midPrice", -25]]
    sshape = [[15, "bestOfferPrice", 45], [19, "midPrice", 65]]
    liq_prov = LiquidityProvider()
    liq_prov.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=15000,
        fee="0.02",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders, openBook=True)
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="41000")
    liq_prov.ProvideLiquidity(marketId=newMarketId, trader=ruser, commitment=0, buyshape=None, sellshape=None)

    # allevts = marketsTrading.EBusGetAllEvents(auct_ebus)
    # print(allevts)
    time.sleep(5)
    lp = LiquidityProvider().GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    jsons = ordersMod.orders_by_party(context, ruser)
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="26000")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID"]) == "0"
    assert int(accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID"])) == 500000
    assert conftest.liqProvisionDict.get("Cancelled")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"]) == "0"
>>>>>>> develop


@pytest.mark.liquidity
@pytest.mark.full
def test_DecreaseCommitSuffFunds(context):
    """
    When LP decreases their commitment are not charged (0044-LIME-065)
    """
    trader = context["counter_party"]
    market = context["MarketSLA"]
    sla_trader = settings.context[settings.sla_party][0]

    liquidity_provision = LiquidityProvider(market_id=market, sla_provider=sla_trader, fee=0.3, commit_amount=3905)
    liquidity_provision.amend_provision(commit_amount=3905, fee=0.3)

    submit_matching_trades(context, market, trader, sla_trader, 1000, 1000)

    bond_acc = get_full_balance(context, traders=sla_trader)[2]
    full_balance = sum(get_full_balance(context, traders=sla_trader))

    # decrease the commitment amount by half of original commitment amount
    liquidity_provision.amend_provision(commit_amount=2000, fee=0.3)

    # wait till bond balance is reduced to amended balance
    accountsMod.wait_for_balances_less(
        traders=[sla_trader],
        comparison_balances=[bond_acc],
        type="Bond",
        market=market,
        asset=context["AssetID"],
        wait=20,
    )

    # not charged for decreasing the balance
    assert full_balance == sum(get_full_balance(context, traders=sla_trader))


@pytest.mark.liquidity
@pytest.mark.full
def test_IncreaseValidCommit(context):
    """
    The LP can increase their commitment at any time without incurring fee (0044-LIME-061)
    """
    trader = context["counter_party"]
    market = context["MarketSLA"]

    sla_trader = settings.context[settings.sla_party][0]

    liquidity_provision = LiquidityProvider(market_id=market, sla_provider=sla_trader, fee=0.3, commit_amount=3905)
    liquidity_provision.amend_provision(commit_amount=3905, fee=0.3)

    orders = submit_matching_trades(context, market, trader, sla_trader, 1000, 1000, return_ref=True)

    trades = marketsTrading.get_trade_for_orders(orders=orders)

    # no liquidity fee charged
    assert trades[0]["buyerFee"]["liquidityFee"] == "0"
    assert trades[0]["sellerFee"]["liquidityFee"] == "300000000000000000000000"

    liquidity_provision.amend_provision(commit_amount=6000, fee=0.2)

    orders = submit_matching_trades(context, market, trader, sla_trader, 1000, 1000, return_ref=True)

    trades = marketsTrading.get_trade_for_orders(orders=orders)

    # no liquidity fee charged
    assert trades[0]["buyerFee"]["liquidityFee"] == "0"
    assert trades[0]["sellerFee"]["liquidityFee"] == "200000000000000000000000"


@pytest.mark.liquidity
@pytest.mark.full
def test_IncreaseInvalidCommit(context):
    """
    When LP increases their commitment higher than their account balance are rejected
    and old provision persists (0044-LIME-063)
    """
    market = context["MarketSLA"]
    trader = context["counter_party"]
    sla_trader = settings.context[settings.sla_party][0]

    liquidity_provision = LiquidityProvider(market_id=market, sla_provider=sla_trader, fee=0.3, commit_amount=3905)
    liquidity_provision.amend_provision(commit_amount=settings.sla_default_commitment, fee=0.3)

    astsMod.deposit_asset(
        context,
        trader_id=sla_trader,
        pubKey=context["pubkeys"][sla_trader],
        asset_id=context["AssetID"],
        amount=1000000,
    )

    submit_matching_trades(context, market, trader, sla_trader, 10, 10)

    before_balance = get_full_balance(context, traders=[sla_trader])

    bond_balance = get_full_balance(context, traders=[sla_trader])[2]

    liquidity_provision.already_scaled = True
    liquidity_provision.amend_provision(
        commit_amount=sum(before_balance) * 2000, error_msg="commitment submission not allowed"
    )

    # above provision change did not change the bond balance
    assert bond_balance == get_full_balance(context, traders=[sla_trader])[2]

    orders = submit_matching_trades(context, market, trader, sla_trader, 1000, 1000, return_ref=True)
    trades = marketsTrading.get_trade_for_orders(orders=orders)
    # no liquidity fee charged
    assert trades[0]["buyerFee"]["liquidityFee"] == "0"
    assert trades[0]["sellerFee"]["liquidityFee"] == "300000000000000000000000"


@pytest.mark.liquidity
@pytest.mark.full
def test_ZeroFee(context):
    """
    The resulting liquidity-fee-factor is never less than zero (0042-LIQF-003)
    """
    market = context["MarketSLA"]
    sla_trader = settings.context[settings.sla_party][0]
    trader = context["counter_party"]

    liquidity_provision = LiquidityProvider(market_id=market, sla_provider=sla_trader, fee=0.3, commit_amount=3905)
    liquidity_provision.amend_provision(commit_amount=3905, fee=0.3)

    submit_matching_trades(context, market, trader, sla_trader, 1, 1000)
    liquidity_provision.amend_provision(commit_amount=3905, fee=0)

    orders = submit_matching_trades(context, market, trader, sla_trader, 1, 1000, True)
    trades = marketsTrading.get_trade_for_orders(orders=orders)

    # no liquidity fee charged
    assert trades[0]["sellerFee"]["liquidityFee"] == "0"
    assert trades[0]["buyerFee"]["liquidityFee"] == "0"

    bond_balance = get_full_balance(context, traders=[sla_trader])[2]
    liquidity_provision.amend_provision(fee=-1, error_msg="invalid liquidity provision fee")

    # old provision persists
    assert bond_balance == get_full_balance(context, traders=[sla_trader])[2]


@pytest.mark.liquidity
@pytest.mark.full
def test_GtThanMaxFee(context):
    """
    When LP amends the Fee Factor greater than maximumLiquidityFeeFactorLevel
    are rejected (0044-LIME-070)
    """
    market = context["MarketSLA"]
    sla_trader = settings.context[settings.sla_party][0]

    liquidity_provision = LiquidityProvider(market_id=market, sla_provider=sla_trader, fee=0.3, commit_amount=3905)
    liquidity_provision.amend_provision(commit_amount=3905, fee=0.3)

    value = float(
        networkMod.get_network_param("market.liquidity.maximumLiquidityFeeFactorLevel").network_parameter.value
    )
    bond_balance = get_full_balance(context, traders=[sla_trader])[2]
    liquidity_provision.amend_provision(
        commit_amount=5000,
        fee=value + 1,
        error_msg="invalid liquidity provision fee",
    )
    assert bond_balance == get_full_balance(context, traders=[sla_trader])[2]


@pytest.mark.liquidity
@pytest.mark.full
def test_InsufficientCommitment(context):
    """
    When LP increases their commitment higher than their account balance are rejected and old provision persists (0044-LIME-063)
    """
    market = context["MarketSLA"]
    sla_trader = settings.context[settings.sla_party][0]

    liquidity_provision = LiquidityProvider(market_id=market, sla_provider=sla_trader, fee=0.3, commit_amount=3905)

    liquidity_provision.amend_provision(commit_amount=3905, fee=0.3)

    [gen_acc, margin_acc, bond_acc] = get_full_balance(context, traders=[sla_trader])

    assert gen_acc == 0

    liquidity_provision.amend_provision(commit_amount=1900, fee=0.1)

    assert bond_acc > get_full_balance(context, traders=[sla_trader])[2]

    bond_acc = get_full_balance(context, traders=[sla_trader])[2]

    liquidity_provision.already_scaled = True

    liquidity_provision.amend_provision(commit_amount=sum(get_full_balance(context, traders=sla_trader)), fee=0.1)

    assert bond_acc < get_full_balance(context, traders=[sla_trader])[2]

    bond_acc = get_full_balance(context, traders=[sla_trader])[2]

    liquidity_provision.amend_provision(
        commit_amount=sum(get_full_balance(context, traders=sla_trader) * 2),
        fee=0.1,
        error_msg="commitment submission not allowed",
    )

<<<<<<< HEAD
    assert bond_acc == get_full_balance(context, traders=[sla_trader])[2]
=======

def test_NoBuyShape(context):
    """
    Provides Liquidity Provision without the Buy shape
    LP Submission is Rejected.
    """
    liqProvDict = dict()
    liqProvDict["provider"] = traders[2]
    liqProvDict["commitment"] = 10000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[]]
    liqProvDict["sell_shape"] = [[10, "bestOfferPrice", 500]]
    governMod.FailPreparepropose_new_market(
        context,
        proposer=traders[2],
        assetId=context["AssetID"],
        errmsg="empty SIDE_BUY shape",
        liqProv=liqProvDict,
    )


def test_NoSellShape(context):
    """
    Provides Liquidity Provision without the Sell shape
    LP Submission is Rejected.
    """
    liqProvDict = dict()
    liqProvDict["provider"] = traders[2]
    liqProvDict["commitment"] = 10000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -500]]
    liqProvDict["sell_shape"] = [[]]
    governMod.FailPreparepropose_new_market(
        context,
        proposer=traders[2],
        assetId=context["AssetID"],
        errmsg="empty SIDE_SELL shape",
        liqProv=liqProvDict,
    )


def test_TradeReplenishLP(context):
    """
    LP orders are traded
    during Cont. trading with the Market orders.
    LP orders are constantly being replenished.
    """
    ruser_1 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_1, good_wallet_pass())
    context["pubkeys"][ruser_1] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser_1, pubKey=pubKey, asset_id=context["AssetID"], amount=50000000)
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=140000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 135000
    liqProvDict["fee"] = "0.000001"
    liqProvDict["buy_shape"] = [
        [2, "bestBidPrice", -2],
    ]
    liqProvDict["sell_shape"] = [
        [13, "bestOfferPrice", 2],
    ]
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=35)
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    liq_prov = LiquidityProvider()
    liq_prov.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_1,
        commitment=200000,
        fee="0.000001",
        buyshape=liqProvDict["buy_shape"],
        sellshape=liqProvDict["sell_shape"],
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders, openBook=True)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    # print(allevts)
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"], marketId=newMarketId) == "21247"
    for i in range(25):
        ordersMod.market_order_submit(
            context, market=newMarketId, size=2, side="Sell", trader=context["traders"][2], tforce="FOK"
        )
        ordersMod.limit_order_submit(
            context,
            market=newMarketId,
            size=1,
            price=1060,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
        ordersMod.limit_order_submit(
            context,
            market=newMarketId,
            size=1,
            price=1050,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
        time.sleep(2)
        marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")

    # assert accountsMod.GetPartyAccountBal(
    #     ruser, 'Bond', context["AssetID"],
    #     marketId=newMarketId) == '37000'
    lp = LiquidityProvider().GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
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


def test_LPValidThenInvalid(context):
    """
    Provides Liquidity Provision which is Accepted.
    Trader resubmits LP which gets Rejected.
    Initial submission is still Active.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=1000000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[10, "bestBidPrice", 10], [13, "midPrice", -15]]
    sshape = [[10, "bestOfferPrice", -20], [13, "bestOfferPrice", 10]]
    liq_prov = LiquidityProvider()
    liq_prov.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=200000,
        fee="0.01",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders)
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=1,
        price=1900,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=1,
        price=1500,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    time.sleep(4)
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    print(lp)
    # check LP is still active, commitment etc.

    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="General", assetId=context["AssetID"], expbal=788199
    )
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="Margin", assetId=context["AssetID"], expbal=61801
    )
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"]) == "150000"
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")


def test_CloseOutLPWithLimitTrades(context):
    """
    Trader has been closed out shortly after
    providing Liquidity during Cont.Trading.
    by placing Limit Orders.
    """
    ruser_1 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_1, good_wallet_pass())
    context["pubkeys"][ruser_1] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser_1, pubKey=pubKey, asset_id=context["AssetID"], amount=500000)
    ruser_2 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_2, good_wallet_pass())
    context["pubkeys"][ruser_2] = pubKey
    print(pubKey)
    astsMod.deposit_asset(context, trader_id=ruser_2, pubKey=pubKey, asset_id=context["AssetID"], amount=28600)
    astsMod.deposit_asset(
        context,
        trader_id=ruser_2,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    ruser_3 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_3, good_wallet_pass())
    context["pubkeys"][ruser_3] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser_3, pubKey=pubKey, asset_id=context["AssetID"], amount=10000000)
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Account")["Val"],
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("LiqProvision")["Val"],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]
    liqProvDict = dict()
    liqProvDict["provider"] = ruser_2
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -5]]
    liqProvDict["sell_shape"] = [[2, "bestOfferPrice", 5]]
    marketId = governMod.propose_new_market(
        context,
        proposer=ruser_2,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.submit_price_orders_volume(context, marketId, traders)
    ordersMod.EndAuctionBidAsk(context, marketId, traders)
    time.sleep(15)
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=25)
    marketsTrading.CheckMarketData(marketId=marketId, state="Continuous")
    ordersMod.limit_order_submit(
        context, market=marketId, size=10, price=5000, side="Sell", trader=ruser_3, tforce="GTC"
    )
    ordersMod.limit_order_submit(
        context, market=marketId, size=7, price=4500, side="Sell", trader=ruser_2, tforce="GTC"
    )
    ordersMod.limit_order_submit(
        context, market=marketId, size=28, price=4500, side="Buy", trader=ruser_1, tforce="GTC"
    )

    time.sleep(5)
    assert (
        marketsTrading.CheckTradesForParty(context, partyId=ruser_3, direction="buyer", nettradeType="CloseOutGood")
        == 1
    )
    assert (
        marketsTrading.CheckTradesForParty(context, partyId=ruser_2, direction="seller", nettradeType="CloseOutBad")
        == 1
    )
    marketsTrading.CheckNetworkOrder(context, partyId=ruser_2, side="Buy")
    marketsTrading.wait_for_party_positions(
        context, ruser_2, openVolume=0, unrealisedPNL=0, realisedPNL=-28726, averageEntryPrice=0
    )
    # wait_for_market_acc_balance(marketId=marketId,
    #                    acctype='Insurance',
    #                    asset=context["AssetID"],
    #                    balance='28201')
    marketsTrading.AssertLastTrade(
        context, marketId=marketId, price="5000", buyer=ruser_2, seller="networkMod", size="7"
    )
    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvents)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=context["pubkeys"][ruser_2],
        toAcct=context["pubkeys"][ruser_2],
    )
    assert (conftest.txferTypeDict.get("Confiscated")["Name"], 28201) in txfrList
    accountsMod.CheckTraderAcctBal(context, ruser_2, context["AssetID"], "General", 0)
    accountsMod.CheckTraderAcctBal(context, ruser_2, context["AssetID"], "Bond", 0)
    accountsMod.CheckTraderAcctBal(context, ruser_2, context["AssetID"], "Margin", 0)
    liq_prov = LiquidityProvider()
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser_2, marketId=marketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert conftest.liqProvisionDict.get("Cancelled")["Name"] in lpdict.get("status")
    astsMod.deposit_asset(
        context,
        trader_id=ruser_2,
        pubKey=context["pubkeys"][ruser_2],
        asset_id=context["AssetID"],
        amount=90000000,
    )
    bshape = [[10, "bestBidPrice", -10], [13, "midPrice", -15]]
    sshape = [[10, "bestOfferPrice", 20], [13, "midPrice", 10]]
    liq_prov.ProvideLiquidity(
        marketId=marketId,
        trader=ruser_2,
        commitment=1000,
        fee="0.01",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.limit_order_submit(
        context, market=marketId, size=4, price=1200, side="Sell", trader=ruser_3, tforce="GTC"
    )

    accbal = int(accountsMod.GetPartyAccountBal(context, ruser_2, "Bond", context["AssetID"], marketId=marketId))
    i = 0
    while accbal != 1000:
        time.sleep(1)
        i += 1
        accbal = int(accountsMod.GetPartyAccountBal(ruser_2, "Bond", context["AssetID"], marketId=marketId))
        if i > 15:
            assert False, f"Bond acc bal: {accbal}, Exp: 1000"
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser_2, marketId=marketId)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")


def test_CancelAllOrdersMarketLiqMon(context):
    """
    Provides Liquidity during Opening Auction.
    During Liq Mon trader cancels all
    of the orders for the market.
    """

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=90000000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders)
    liq_prov = LiquidityProvider()
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    lpdict_init = marketsTrading.GetLPResponseData(lp)
    ordersMod.cancel_order(context, market=newMarketId, trader=ruser)
    ordersMod.EndAuctionBidAsk(context, newMarketId, traders, bestBid=1050, bestAsk=1060)
    time.sleep(3)
    ordersMod.CheckLPOrders(lpd=lpdict_init, status="Active")
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="General", assetId=context["AssetID"], expbal=89771235
    )
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="Margin", assetId=context["AssetID"], expbal=78765
    )
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"]) == "150000"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="150000")


def test_CancelAllOrdersPartyCont(context):
    """
    Provides Liquidity during Opening Auction.
    During Cont. trading trader cancels all
    of the orders for the party. LP orders
    cannot be cancelled and are Active.
    """

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=90000000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders)
    ordersMod.EndAuctionBidAsk(context, newMarketId, traders, bestBid=1050, bestAsk=1060)
    ordersMod.cancel_order(context, trader=ruser)
    time.sleep(6)
    lp = LiquidityProvider().GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="General", assetId=context["AssetID"], expbal=89771235
    )
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="Margin", assetId=context["AssetID"], expbal=78765
    )
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"]) == "150000"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="150000")
    # jsons = GetOrdersByParty(ruser)
    # print(jsons)


def test_WashTradeTradeLP(context):
    """
    Liquidity orders are not Traded as it
    will create a Wash Trade.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=95500000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[2, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders, openBook=True)
    # limit_order_submit(market=newMarketId,
    #                    size=100,
    #                    price=800,
    #                    side='Sell',
    #                    trader=context["traders"][0],
    #                    tforce='GTC',
    #                    )
    oref, oid = ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=1300,
        price=9500,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=newMarketId,
            trader=ruser,
            ordRef=oref,
            size=1300,
            price=9500,
            side="Buy",
            status="Stopped",
            reason="SelfTrading",
            tforce="GTC",
            ordtype="Limit",
        )
        is not None
    )


def test_MarginCheckFailLPAfterUncross(context):
    """
    Liquidity orders fail margin check after uncrossing.
    All of the LP orders should be Rejected or Cancelled.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=550)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    ruser_2 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_2, good_wallet_pass())
    context["pubkeys"][ruser_2] = pubKey
    astsMod.deposit_asset(
        context,
        trader_id=ruser_2,
        pubKey=context["pubkeys"][ruser_2],
        asset_id=context["AssetID"],
        amount=90000000,
    )
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 150
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [[52, "bestBidPrice", -5], [2, "midPrice", -5]]
    liqProvDict["sell_shape"] = [[13, "bestOfferPrice", 5], [13, "midPrice", 5]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [[10, "bestBidPrice", -10], [13, "midPrice", -15]]
    sshape = [[10, "bestOfferPrice", 20], [13, "midPrice", 10]]
    liq_prov = LiquidityProvider()
    liq_prov.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_2,
        commitment=30000,
        fee="0.01",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders)
    marketsTrading.EndLiqMonAuct(context, newMarketId, traders)
    # check LP orders not Stopped/Cancelled
    time.sleep(5)
    jsons = ordersMod.orders_by_party(context, ruser)
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
            jsons["orders"][i]["status"] == conftest.statusDict.get("Rejected")["Name"]
            or jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
        )
>>>>>>> develop


@pytest.mark.liquidity
@pytest.mark.full
def test_CloseOutWithLPOrder(context):
    """
    Distressed LP is cancelled automatically or closeout of LP order which doesn't meet minimum margin are cancelled (0044-LIME-071)
    """

    # A trader with very low balance is created as part of test set up

    market = context["MarketSLA"]

    party_to_be_distressed = marketsTrading.traders(
        context, count=1, deposit=True, deposit_amount=1300, new_trader_set=True, trader_type="distressed"
    )[0]
    tr2 = context["counter_party"]

    # Get the initial party balances
    [party_gen_acc_bal, party_margin_acc_bal, bond_acc_bal] = get_full_balance(
        context, traders=[party_to_be_distressed]
    )

    liquidity_provision = LiquidityProvider(
        market_id=market,
        sla_provider=party_to_be_distressed,
        commit_amount=100,
        fee=0.01,
        ref=utils.stringRand(10),
    )

    liquidity_provision.new_provision()

    # Place an order for the trader to be distressed - this order will be filled
    ordersMod.limit_order_submit(
        context, market=market, size=2, price=105, side="Sell", trader=party_to_be_distressed, tforce="GTC"
    )
    ordersMod.reset_market(context, market, state_reqd="TRADING_MODE_MONITORING_AUCTION")

    ordersMod.limit_order_submit(
        context, market=market, size=1, price=5000, side="Sell", trader=party_to_be_distressed, tforce="GTC"
    )

    ordersMod.limit_order_submit(context, market=market, size=200, price=4000, side="Sell", trader=tr2, tforce="GTC")

    # Place most of the order as a pegged order so we can check the settlement was performed after pegged orders
    # are back on the book
    ord_ref2, _ = ordersMod.limit_order_submit(
        context, market=market, size=1, price=4000, side="Buy", trader=tr2, tforce="GTC"
    )
    ordersMod.pegged_order_submit(
        context, market=market, size=199, trader=tr2, tforce="GTC", pegRef="bestBidPrice", side="Buy", pegOffset=0
    )
    ordersMod.limit_order_submit(context, market=market, size=200, price=3500, side="Buy", trader=tr2, tforce="GTC")

    # Leave auction
    ordersMod.reset_market(context, market, keep_orders=True)
    ordersMod.WaitOrderFilled(ord_ref2)

    # Check for Distressed Event for the Party
    market_id = context["MarketSLA"] if market is None else market
    evtBusTypeList = [busEventTypeDict.get("Distressed")["Name"]]

    events = utils.scan_events(
        evts=evtBusTypeList, tmout=time.time() + 10, marketId=market, pubkey=context["pubkeys"][party_to_be_distressed]
    )
    assert len(events) == 1, f"Expected 1 BUS_EVENT_TYPE_SETTLE_DISTRESSED event, got {len(events)}"

    logging.info(f"Captured BUS_EVENT_TYPE_SETTLE_DISTRESSED event: {events}")
    event = json.loads(events[0])["settleDistressed"]

    liquidity_provision.wait_for_lp_status("STATUS_CANCELLED")


@pytest.mark.liquidity
@pytest.mark.full
def test_MultiMarketOneLP(context):
    """
    Party submits LP on two markets.
    Both LP Submissions are Active.
    """
    market = context["MarketSLA"]
    market2 = governMod.market(context, prefix="Market2")
    sla_trader = settings.context[settings.sla_party][0]
    trader = context["counter_party"]

    commitment1, commitment2 = 1000, 2000

    liquidity_provision = LiquidityProvider(market_id=market, sla_provider=sla_trader, fee=0.3, commit_amount=3905)
    liquidity_provision.amend_provision(commit_amount=3905, fee=0.3)

    liquidity_provision1 = LiquidityProvider(
        market_id=market2,
        sla_provider=sla_trader,
        commit_amount=commitment2,
        fee=0.01,
        ref=utils.stringRand(10),
    )

    liquidity_provision1.amend_provision(fee=0.029, commit_amount=2000)

    submit_matching_trades(context, market, trader, sla_trader, 1000, 1000)
    submit_matching_trades(context, market2, trader, sla_trader, 1000, 1000)

    liquidity_provision.wait_for_lp_status("STATUS_ACTIVE")
    liquidity_provision1.wait_for_lp_status("STATUS_ACTIVE")

    accountsMod.get_balances(traders=[sla_trader], type="Bond", asset=context["AssetID"], market=market)


def submit_matching_trades(context, market, sla_trader, trader, size, price, return_ref=False):
    ref1, ord1 = ordersMod.limit_order_submit(
        context,
        market=market,
        price=price,
        size=size,
        side="Buy",
        trader=sla_trader,
        tforce="GTC",
        confirm_status="Active",
    )

    ref2, ord2 = ordersMod.limit_order_submit(
        context,
        market=market,
        price=price,
        size=size,
        side="Sell",
        trader=trader,
        tforce="GTC",
        confirm_status="Filled",
    )
    marketsTrading.wait_for_trade(marketId=market, ord1=ord1)
    if return_ref:
        return [[ref1, ord1], [ref2, ord2]]
    return ord1, ord2


def get_full_balance(context, traders, market_name="MarketSLA"):
    if type(traders) != list and traders != None:
        traders = [traders]
    balance = [
        accountsMod.get_balances(
            traders=traders, market=context[market_name], asset=context["AssetID"], type="General"
        )[0],
        accountsMod.get_balances(traders=traders, market=context[market_name], asset=context["AssetID"], type="Margin")[
            0
        ],
        accountsMod.get_balances(traders=traders, market=context[market_name], asset=context["AssetID"], type="Bond")[
            0
        ],
    ]
    logging.info(f"account balance {balance=}")
    return balance

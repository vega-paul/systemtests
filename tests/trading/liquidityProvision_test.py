import calendar
import math
import random

import grpc
import json
import pytest
import time
import requests
import pytz
import datetime
import logging
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from modules.walletMod import walletsMod
from modules.govMod import governMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.orderMod import ordersMod
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules import *
from settings import *
from modules.utils import utils

traders = []
for n in range(5):
    traders.append(utils.stringRand(10))


def test_OpenAuctLPGFA(context, auction_market, lp_trader, trader):
    """
    Liquidity is provided during an Opening Auction only.
    GFA orders are also provided by the LP.
    GFA orders do not count towards LP obligations.
    When LP trader submits order higher than the commitment amount then Bond fund is not deducted
    """

    liq_provision = LiquidityProvider(
        market_id=auction_market,
        sla_provider=lp_trader[0],
        commit_amount=100,
        fee=0.2,
        ref=utils.stringRand(10),
    )

    liq_provision.new_provision()

    prev_balance = sum(get_full_balance(context, lp_trader))

    ref1, ord1 = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        size=5,
        price=1400,
        side="Sell",
        trader=lp_trader[0],
        tforce="GFA",
        confirm_status="Active",
    )

    ref2, ord2 = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        size=5,
        price=300,
        side="Buy",
        trader=lp_trader[0],
        tforce="GFA",
        confirm_status="Active",
    )

    ordersMod.submit_price_orders_volume(context, auction_market)

    ordersMod.limit_order_submit(
        context,
        market=auction_market,
        size=5,
        price=900,
        side="Sell",
        trader=trader,
        tforce="GTC",
        confirm_status="Filled",
    )

    marketsTrading.wait_for_market_state(auction_market, "STATE_ACTIVE")

    # order gets cancelled as soon as trading mode becomes Continuous
    assert ordersMod.get_order_by_id(orderId=ord1)["status"] == "STATUS_CANCELLED"
    assert ordersMod.get_order_by_id(orderId=ord2)["status"] == "STATUS_CANCELLED"

    curr_balance = sum(get_full_balance(context, lp_trader))

    assert prev_balance == curr_balance


def get_full_balance(context, traders):
    return [
        accountsMod.get_balances(traders=traders, asset=context["AssetID"], type="General")[0],
        accountsMod.get_balances(traders=traders, asset=context["AssetID"], type="Margin")[0],
        accountsMod.get_balances(traders=traders, asset=context["AssetID"], type="Bond")[0],
    ]


def test_OpenAuctLPPegged(context, auction_market, traders):
    """
    Liquidity is provided during an Opening Auction.
    Buy Pegged order is also provided by the LP during
    Open Auction which contributes to the party's LP.
    """

    ruser = traders[4]
    bond_asset = 20
    price, offset = 1000, 50

    liq_provision = LiquidityProvider(
        market_id=auction_market,
        sla_provider=ruser,
        commit_amount=bond_asset,
        fee=0.2,
        ref=utils.stringRand(10),
    )

    liq_provision.new_provision()

    prev_balance = sum(get_full_balance(context, [ruser]))

    ord_ref, ord_id = ordersMod.pegged_order_submit(
        context,
        market=auction_market,
        size=price,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=offset,
    )

    logging.info(f"get pegged order details {ordersMod.get_order_by_id(orderId=ord_id)}")

    ordersMod.submit_price_orders_volume(context, auction_market)

    current_balance = sum(get_full_balance(context, [ruser]))

    assert prev_balance == current_balance


def test_ZeroCommitment(context, market, lp_trader):
    """
    Provides Liquidity Provision with zero commitment.
    LP Submission is Rejected
    """
    liq_provision = LiquidityProvider(
        market_id=market,
        sla_provider=lp_trader,
        commit_amount=0,
        fee=0.2,
        ref=utils.stringRand(10),
    )
    liq_provision.new_provision(error_msg="proposal commitment amount is 0 or missing")

    lp = LiquidityProvider(market_id=market).get_lps_by_market()
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert lpdict["status"] == "Cancelled"


def test_ZeroCommitment_auction(context, auction_market, lp_trader):
    """
    Provides Liquidity Provision shapes but zero commitment.
    LP Submission is Rejected
    """
    liq_provision = LiquidityProvider(
        market_id=auction_market,
        sla_provider=lp_trader[0],
        commit_amount=0,
        fee=0.2,
        ref=utils.stringRand(10),
    )
    liq_provision.new_provision(error_msg="proposal commitment amount is 0 or missing")


def test_CeaseLPOpenAuction(context, lp_trader, market, trader):
    """
    amend liquidity with zero commitment during
    an Opening Auction.
    """
    ruser = lp_trader[0]
    bond_asset = 2000
    auction_market = market

    liq_provision = LiquidityProvider(
        market_id=auction_market,
        sla_provider=ruser,
        commit_amount=bond_asset,
        fee=0.2,
        ref=utils.stringRand(10),
    )

    liq_provision.new_provision()

    liq_provision.wait_for_lp_status(status="STATUS_PENDING")

    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        price=10,
        size=10,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        confirm_status="Active",
    )

    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        price=10,
        size=10,
        side="Sell",
        trader=trader,
        tforce="GTC",
        confirm_status="Filled",
    )

    liq_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    liq_provision.amend_provision(commit_amount=0, error_msg="commitment amount is too low")
    liq_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    liq_provision.amend_provision(commit_amount=10)
    liq_provision.wait_for_lp_status(status="STATUS_ACTIVE")


def test_DecreaseCommitSuffFunds(context, trader, lp_trader, market, liquidity_provision):
    """
    Decrease the commitment from initial liquidity when sending
    additional liquidity with smaller commitment amount.
    """

    ruser = lp_trader[0]

    liquidity_provision.new_provision()

    orig_bond_balance = get_full_balance(context, [ruser])[2]

    liquidity_provision.wait_for_lp_status(status="STATUS_PENDING")

    submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    # get the full balance before changing the commitment amount
    prev_full_balance = sum(get_full_balance(context, lp_trader))

    # status is active
    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    # decrease the commitment amount by half of original commitment amount
    liquidity_provision.amend_provision(commit_amount=liquidity_provision.raw_commit_amount / 2)

    # get the full balance after changing th commitment amount
    prev_bond_balance = get_full_balance(context, [ruser])[2]
    curr_full_balance = sum(get_full_balance(context, lp_trader))

    # there are no penalty for decreasing the commitment amount
    assert prev_full_balance == curr_full_balance
    submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    # get bond balance after order fill
    curr_bond_balance = get_full_balance(context, [ruser])[2]

    # bond not slashed
    assert curr_bond_balance == prev_bond_balance


def submit_matching_trades(context, market, trader, ruser, param, param1):
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context, market=market, price=1000, size=1000, side="Buy", trader=ruser, tforce="GTC", confirm_status="Active"
    )

    ord_ref_2, ord_id_2 = ordersMod.limit_order_submit(
        context, market=market, price=1000, size=1000, side="Sell", trader=trader, tforce="GTC", confirm_status="Filled"
    )

    marketsTrading.wait_for_trade(marketId=market, ord1=ord_id_1)

    return ord_id_1, ord_id_2


def test_IncreaseValidCommit(context, trader, lp_trader, market, liquidity_provision):
    """

    If a liquidity provider with an active liquidity provision at the start of an epoch increases their
    liquidity provision staked commitment during the epoch, the amended committed level will take affect
    immediately and the protocol will attempt to increase the bond to the new level if they do not have
    sufficient collateral in the settlement asset of the market to meet new commitment amount then the
    amendment will be rejected and old commitment amount is retained (0044-LIME-030)

    """
    ruser = lp_trader[0]

    liquidity_provision.new_provision()

    liquidity_provision.wait_for_lp_status(status="STATUS_PENDING")

    submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    prev_bond_balance = get_full_balance(context, [ruser])[2]  # bond balance

    liquidity_provision.amend_provision(commit_amount=prev_bond_balance * 2)

    submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    curr_bond_balance = get_full_balance(context, [ruser])[2]  # bond balance

    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    assert curr_bond_balance == (prev_bond_balance * 2)


def test_IncreaseInvalidCommitRejected(context, trader, lp_trader, market, liquidity_provision):
    """
    If a liquidity provider with an active liquidity provision at the start of an epoch increases their
    liquidity provision staked commitment during the epoch, the amended committed level will take affect
    immediately and the protocol will attempt to increase the bond to the new level if they do not have
    sufficient collateral in the settlement asset of the market to meet new commitment amount then the
    amendment will be rejected and old commitment amount is retained (0044-LIME-030)
    """

    ruser = lp_trader[0]

    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=context["pubkeys"][lp_trader[0]],
        asset_id=context["AssetID"],
        amount=1000000,
    )

    liquidity_provision.new_provision()

    liquidity_provision.wait_for_lp_status(status="STATUS_PENDING")

    submit_matching_trades(context, market, trader, ruser, 10, 10)

    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    before_balance = get_full_balance(context, [ruser])

    liquidity_provision.amend_provision(commit_amount=before_balance[0], error_msg="commitment submission not allowed")

    after_balance = get_full_balance(context, [ruser])

    assert before_balance == after_balance

    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")


def test_ZeroFee(context, trader, lp_trader, market, liquidity_provision):
    """
    LP Submission with the zero fees
    LP Submission is Accepted
    """

    ruser = lp_trader[0]

    liquidity_provision.new_provision()

    liquidity_provision.wait_for_lp_status(status="STATUS_PENDING")

    ord_id1, ord_id2 = submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    assert marketsTrading.get_trade_for_orders([ord_id1])[0]["sellerFee"]["liquidityFee"] == "0"

    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    liquidity_provision.amend_provision(fee=0)

    submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    assert marketsTrading.get_trade_for_orders([ord_id1])[0]["sellerFee"]["liquidityFee"] == "0"

    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    submit_matching_trades(context, market, trader, ruser, 10, 10)


def test_GtThanMaxFee(context, market, lp_trader):
    """
    LP Submission with the fee bid that is greater
    than the networkMod parameter max liquidity fee
    LP Submission is Rejected

    Change of market.liquidity.maximumLiquidityFeeFactorLevel will change
    the maximum liquidity fee factor. Any LP orders that have already been
    submitted are unaffected but any new submission or amendments must respect
     the new maximum (those that don't get rejected). (0044-LIME-006)

    """

    liquidity_provision = LiquidityProvider(
        market_id=market,
        sla_provider=lp_trader[0],
        commit_amount=1000,
        fee=1.01,
        ref=utils.stringRand(10),
    )

    liquidity_provision.new_provision(error_msg="invalid liquidity provision fee")
    liquidity_provision.wait_for_lp_status(status="STATUS_REJECTED")


def test_MultiTraderLPSameFees(context, trader, lp_trader, market, liquidity_provision):
    """
    Two traders provide valid liquidity for the same market and diff fees
    during an Opening Auction.
    Both LP Submissions are Active.
    """

    ruser = lp_trader[0]

    liquidity_provision.new_provision()

    liquidity_provision1 = LiquidityProvider(
        market_id=market,
        sla_provider=trader,
        commit_amount=1000,
        fee=0.01,
        ref=utils.stringRand(10),
    )

    liquidity_provision1.new_provision()

    assert len(liquidity_provision.get_lps_by_market()) == 3

    ord_id1, ord_id2 = submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    trader_liq_fee = marketsTrading.get_trade_for_orders([ord_id1])[0]["sellerFee"]["liquidityFee"]

    ord_id1, ord_id2 = submit_matching_trades(context, market, ruser, trader, 1000, 1000)

    ruser_liq_fee = marketsTrading.get_trade_for_orders([ord_id1])[0]["sellerFee"]["liquidityFee"]

    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    liquidity_provision1.wait_for_lp_status(status="STATUS_ACTIVE")

    assert trader_liq_fee != ruser_liq_fee
    assert trader_liq_fee > ruser_liq_fee


def test_WithdrawGenAccTradeLps(context, trader, lp_trader, market, liquidity_provision):
    """
    Provides Liquidity Provision but withdraws
    all the funds from the Gen. acc.
    LP Submission is accepted.
    LP orders are being traded
    """

    ruser = lp_trader[0]
    liquidity_provision.new_provision()
    pubkey = context["pubkeys"][ruser]

    [gen_acc, margin_acc, bond_acc] = get_full_balance(context, [ruser])

    astsMod.WithdrawAsset(context, trader=ruser, assetId=context["AssetID"], amount=gen_acc)

    [gen_acc, margin_acc, bond_acc] = get_full_balance(context, [ruser])

    assert gen_acc == 0
    assert margin_acc > 0

    ord_id1, ord_id2 = submit_matching_trades(context, market, ruser, trader, 1000, 1000)
    [gen_acc, margin_acc, bond_acc] = get_full_balance(context, [ruser])

    liquidity_provision.wait_for_lp_status(status="STATUS_CANCELLED")


def test_InsufficientCommitment(ontext, trader, lp_trader, market):
    """
    LP Submission where trader has 0 funds in the General acc.
    LP Submission is Rejected
    """

    ruser = lp_trader[0]
    pubkey = context["pubkeys"][ruser]

    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=0)
    [gen_acc, margin_acc, bond_acc] = get_full_balance(context, [ruser])
    assert gen_acc == 0

    liquidity_provision = LiquidityProvider(
        market_id=market,
        sla_provider=trader,
        commit_amount=1000,
        fee=0.01,
        ref=utils.stringRand(10),
    )
    liquidity_provision.new_provision()

    liquidity_provision.wait_for_lp_status(status="STATUS_REJECTED")


def test_LPValidThenInvalid(context, market, lp_trader, trader):
    """
    Provides Liquidity Provision which is Accepted.
    Trader resubmits LP which gets Rejected.
    Initial submission is still Active.
    """

    liquidity_provision = LiquidityProvider(
        market_id=market,
        sla_provider=lp_trader[0],
        commit_amount=1000,
        fee=0.01,
        ref=utils.stringRand(10),
    )
    liquidity_provision.new_provision()

    submit_matching_trades(context, market, trader, lp_trader[0], 1000, 1000)
    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    liquidity_provision2 = LiquidityProvider(
        market_id=market,
        sla_provider=lp_trader[0],
        commit_amount=2000,
        fee=0.1,
        ref=utils.stringRand(10),
    )
    liquidity_provision2.new_provision()

    liquidity_provision2.wait_for_lp_status(status="STATUS_REJECTED")

    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")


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


def test_CloseOutWithLPOrder(context):
    """
    Distressed trader has been closed out.
    Network order is created via one of the
    LP orders.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    print(pubKey)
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
    liqProvDict["commitment"] = 36000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [
        [2, "bestBidPrice", -5],
    ]
    liqProvDict["sell_shape"] = [
        [13, "bestOfferPrice", 5],
    ]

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
    ordersMod.EndAuctionBidAsk(context, newMarketId, traders, bestBid=1000, bestAsk=1100)
    time.sleep(3)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    liq_prov = LiquidityProvider()
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    print(lp)
    ruser_1 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_1, good_wallet_pass())
    context["pubkeys"][ruser_1] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser_1, pubKey=pubKey, asset_id=context["AssetID"], amount=2178)
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=5)

    oref, oid = ordersMod.market_order_submit(
        context, market=newMarketId, size=2, side="Sell", trader=ruser_1, tforce="FOK"
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=newMarketId,
            trader=ruser_1,
            size=2,
            status="Filled",
            ordRef=oref,
            tforce="FOK",
            ordtype="Market",
        )
        is not None
    )
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=1,
        price=600,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=1,
        price=700,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    time.sleep(4)
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    # print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert accountsMod.GetPartyAccountBal(context, ruser_1, "General", context["AssetID"]) == "0"
    assert accountsMod.GetPartyAccountBal(context, ruser_1, "Margin", context["AssetID"]) == "0"
    # allEvents = marketsTrading.EBusGetAllEvents(ebus)
    # print(allEvents)


def test_InvalidAssetLP(context, lp_trader, market):
    """
    Liquidity is provided by the party who doesn't
    have valid asset for the market.
    """
    asset = astsMod.create_asset(context=context, asset_name="dummy_asset", quantum=10**18)

    liquidity_provision1 = LiquidityProvider(
        asset_id=asset,
        market_id=market,
        sla_provider=lp_trader[0],
        commit_amount=1000,
        fee=0.01,
        ref=utils.stringRand(10),
    )

    liquidity_provision1.new_provision(error_msg="test")

    liquidity_provision1.wait_for_lp_status(status="STATUS_REJECTED")


def test_MultiMarketOneLP(context):
    """
    Party submits LP on two markets.
    Both LP Submissions are Active.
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
    # auct_ebus = utils.scan_events(
    #     grpc_stub_trd_data, auct_evtBusTypeList, tmout=20)

    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 200000
    liqProvDict["fee"] = "0.02"
    liqProvDict["buy_shape"] = [[10, "bestBidPrice", -10], [13, "midPrice", -15]]
    liqProvDict["sell_shape"] = [[10, "bestOfferPrice", 20], [13, "midPrice", 10]]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders, openBook=True)
    liqProvDict["commitment"] = 400000
    newMarketId_1 = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId_1, traders, openBook=True)
    liq_prov = LiquidityProvider()
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    time.sleep(5)
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"], marketId=newMarketId) == "200000"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="200000")
    lp = liq_prov.GetLiqProvOrders(context, partyId=ruser, marketId=newMarketId_1)
    print(lp)
    lpdict = marketsTrading.GetLPResponseData(lp)
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")
    time.sleep(5)
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert accountsMod.GetPartyAccountBal(ruser, "Bond", context["AssetID"], marketId=newMarketId_1) == "400000"
    marketsTrading.CheckMarketData(marketId=newMarketId_1, sstake="400000")


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3337")
def test_BondSlashParty(context):
    """
    Party provides liquidity for the market
    during an Opening Auction. Party suffers
    bond slashing as it's unable to meet the
    margin requirements.
    """
    evtBusTypeList = [conftest.busEventTypeDict.get("Txfer")["Val"]]
    parties = []
    for m in range(2):
        parties.append(utils.stringRand(10))
    tradersDict = {}
    for trader in parties:
        if trader not in tradersDict:
            pubKey = walletsMod.wallet_create_auth(trader, good_wallet_pass())
            tradersDict[trader] = pubKey
    astsMod.deposit_asset(context, t_dict=tradersDict, asset_id=context["AssetID"], amount=50000000)
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    print(pubKey)
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=88000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    liqProvDict = dict()
    liqProvDict["commitment"] = 1000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [
        [2, "bestBidPrice", -5],
    ]
    liqProvDict["sell_shape"] = [
        [13, "bestOfferPrice", 5],
    ]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        horizon=[5, 10],
        probability=[0.95, 0.99],
        auctExt=[6, 8],
        liqProv=liqProvDict,
    )

    bshp = [[2, "bestBidPrice", -3]]
    sshp = [[13, "bestOfferPrice", 6]]
    fees = ["0.01", "0.02", "0.03", "0"]
    commitments = [10000, 100000, 40000, 50000]
    liq_prov = LiquidityProvider()
    for party in parties[1:]:
        c = random.choice(commitments)
        f = random.choice(fees)
        liq_prov.ProvideLiquidity(
            marketId=newMarketId,
            trader=party,
            commitment=c,
            fee=f,
            buyshape=bshp,
            sellshape=sshp,
            ref=party,
        )
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=25)
    ordersMod.submit_price_orders_volume(context, newMarketId, traders, openBook=True)
    time.sleep(2)
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=2,
        price=1300,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=2,
        price=800,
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
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=1,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    # for i in range(2):
    #     ordersMod.limit_order_submit(context,market=newMarketId,
    #                        size=5,
    #                        price=5050 + i,
    #                        side='Buy',
    #                        trader=ruser,
    #                        tforce='GTC',
    #                        )
    time.sleep(2)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    for i in range(10):
        ordersMod.limit_order_submit(
            context,
            market=newMarketId,
            size=10,
            price=5045 + i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
        ordersMod.limit_order_submit(
            context,
            market=newMarketId,
            size=10,
            price=5060 - i,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )

    # astsMod.DepositAsset(context,partyId=ruser,
    #              pubKey=pubKey,
    #              assetId=context["AssetID"],
    #              amount=9000000)
    allevts = marketsTrading.EBusGetAllEvents(ebus)
    txfrList = marketsTrading.GetTxfrBalListFromEBus(allevts, fromAcct=pubKey)
    lfeedistList = [(conftest.txferTypeDict.get("BondSlashing")["Name"], 22)]
    # to confirm amount once bond slashing fixed
    if txfrList:
        print(txfrList)
        txfrFList = [x in txfrList for x in lfeedistList]
        assert any(txfrFList), f"No BondSlashing of 22 for: {pubKey}"
    else:
        assert False, f"No txfers for: {pubKey}"
    # print(allevts)
    # print(pubKey)


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/3337")
def test_MultiPartyBondSlash(context):
    """
    Bond Accounts slashed after orders fail Margin check.
    """
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Trade")["Val"],
        # conftest.busEventTypeDict.get('Auction')['Val'],
        # conftest.busEventTypeDict.get(
        #     'LiqProvision')['Val'],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]
    parties = []
    for m in range(5):
        parties.append(utils.stringRand(10))
    tradersDict = {}
    for trader in parties:
        if trader not in tradersDict:
            pubKey = walletsMod.wallet_create_auth(trader, good_wallet_pass())
            tradersDict[trader] = pubKey
    astsMod.deposit_asset(context, t_dict=tradersDict, asset_id=context["AssetID"], amount=170000)
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=108000)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    liqProvDict = dict()
    liqProvDict["commitment"] = 1000
    liqProvDict["fee"] = "0.01"
    liqProvDict["buy_shape"] = [
        [2, "bestBidPrice", -5],
    ]
    liqProvDict["sell_shape"] = [
        [13, "bestOfferPrice", 5],
    ]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        enactTimeOffset=20,
        state="Passed",
        horizon=[5, 10],
        probability=[0.95, 0.99],
        auctExt=[6, 8],
        liqProv=liqProvDict,
    )

    bshp = [[2, "bestBidPrice", -3], [7, "midPrice", -2]]
    sshp = [[13, "bestOfferPrice", 5], [5, "midPrice", 5]]
    fees = ["0.01", "0.02", "0.03", "0"]
    commitments = [10000, 20000, 30000, 40000]
    i = 0
    liq_prov = LiquidityProvider()
    for party in parties[1:]:
        # c = random.choice(commitments)
        # f = random.choice(fees)
        liq_prov.ProvideLiquidity(
            marketId=newMarketId,
            trader=party,
            commitment=commitments[i],
            fee=fees[i],
            buyshape=bshp,
            sellshape=sshp,
            ref=party,
        )
        i += 1
    ordersMod.submit_price_orders_volume(context, newMarketId, traders, openBook=True)
    time.sleep(2)
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=2,
        price=1300,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=2,
        price=800,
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
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=1,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    time.sleep(2)
    marketsTrading.CheckMarketData(marketId=newMarketId, state="Continuous")
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=20)
    for i in range(5):
        ordersMod.limit_order_submit(
            context,
            market=newMarketId,
            size=10,
            price=5045 + i,
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
        )
        ordersMod.limit_order_submit(
            context,
            market=newMarketId,
            size=10,
            price=5060 - i,
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
        )
        ordersMod.pegged_order_submit(
            context,
            market=newMarketId,
            size=2,
            side="Buy",
            trader=parties[0],
            tforce="GTC",
            pegRef="bestBidPrice",
            pegOffset=-3,
        )
        ordersMod.pegged_order_submit(
            context,
            market=newMarketId,
            size=3,
            side="Sell",
            trader=parties[1],
            tforce="GTC",
            pegRef="bestOfferPrice",
            pegOffset=1,
        )
        ordersMod.pegged_order_submit(
            context,
            market=newMarketId,
            size=4,
            side="Buy",
            trader=parties[2],
            tforce="GTC",
            pegRef="midPrice",
            pegOffset=-2,
        )
        # cancel_order(market=newMarketId,
        #              trader=parties[2])
    # LiquidityProvider().ProvideLiquidity(marketId=newMarketId, trader=ruser,
    #                  commitment=1500,
    #                  fee='0.02',
    #                  buyshape=bshp,
    #                  sellshape=sshp, ref=ruser)
    # limit_order_submit(market=newMarketId,
    #                    size=3,
    #                    price=1055,
    #                    side='Buy',
    #                    trader=context["traders"][0],
    #                    tforce='GTC',
    #                    )
    # limit_order_submit(market=newMarketId,
    #                    size=3,
    #                    price=1054,
    #                    side='Sell',
    #                    trader=context["traders"][1],
    #                    tforce='GTC',
    #                    )
    allevts = marketsTrading.EBusGetAllEvents(ebus)
    print(allevts)
    # add checks on bond slashing

    # txfrList = marketsTrading.GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey)
    # assert ((conftest.txferTypeDict.get('BondLow')['Name'],
    #          1500) in txfrList)
    # # print(allevts)
    # lp = LiquidityProvider().GetLiqProvOrders(context,partyId=ruser, marketId=newMarketId)
    # print(lp)
    # lpdict = marketsTrading.GetLPResponseData(lp)
    # assert '' not in lpdict.get('sells')
    # assert conftest.liqProvisionDict.get('Active')['Name'] in \
    #        lpdict.get('status')
    # assert '' not in lpdict.get('buys')
    # ebus = utils.scan_events(
    #     grpc_stub_trd_data, evtBusTypeList, tmout=25)
    # LiquidityProvider().ProvideLiquidity(marketId=newMarketId, trader=ruser,
    #                  commitment=0,
    #                  fee='0.00000000001',
    #                  buyshape=bshp,
    #                  sellshape=sshp, ref=ruser)
    # limit_order_submit(market=newMarketId,
    #                    size=4,
    #                    price=1056,
    #                    side='Buy',
    #                    trader=context["traders"][0],
    #                    tforce='GTC',
    #                    )
    # limit_order_submit(market=newMarketId,
    #                    size=4,
    #                    price=1053,
    #                    side='Sell',
    #                    trader=context["traders"][1],
    #                    tforce='GTC',
    #                    )
    # allevts = marketsTrading.EBusGetAllEvents(ebus)
    # txfrList = marketsTrading.GetTxfrBalListFromEBus(
    #     allevts,
    #     fromAcct=pubKey)
    # assert ((conftest.txferTypeDict.get('BondHigh')['Name'],
    #          1500) in txfrList)


def test_LPFeeFactorFromMany(context):
    """
    Three traders provide liquidity for the same market
    during an Opening Auction. They all supply
    different fees.Fee that meets the target stake is used
    for trading. As the targetStake moves LP is unable
    to withdraw stake that would fall below the target stake.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=100000)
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
    astsMod.deposit_asset(context, trader_id=ruser_1, pubKey=pubKey, asset_id=context["AssetID"], amount=50000000)
    ruser_2 = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_2, good_wallet_pass())
    context["pubkeys"][ruser_2] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser_2, pubKey=pubKey, asset_id=context["AssetID"], amount=50000000)
    liqProvDict = dict()
    liqProvDict["provider"] = ruser
    liqProvDict["commitment"] = 20000
    liqProvDict["fee"] = "0.05"
    liqProvDict["buy_shape"] = [
        [10, "bestBidPrice", -5],
    ]
    liqProvDict["sell_shape"] = [
        [10, "bestOfferPrice", 5],
    ]
    newMarketId = governMod.propose_new_market(
        context,
        proposer=ruser,
        voter=traders[2],
        assetId=context["AssetID"],
        sgm=20.0,
        state="Passed",
        liqProv=liqProvDict,
    )
    bshape = [
        [10, "bestBidPrice", -10],
    ]
    sshape = [
        [10, "bestOfferPrice", 20],
    ]
    liq_prov = LiquidityProvider()
    liq_prov.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_1,
        commitment=20000,
        fee="0.04",
        buyshape=bshape,
        sellshape=sshape,
    )
    bshape = [
        [10, "bestBidPrice", -10],
    ]
    sshape = [
        [10, "bestOfferPrice", 20],
    ]
    liq_prov.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_2,
        commitment=15000,
        fee="0.3",
        buyshape=bshape,
        sellshape=sshape,
    )
    ordersMod.submit_price_orders_volume(context, newMarketId, traders, openBook=True)
    (Mfee, Lfee, Ifee) = marketsTrading.GetFeeFactorForMarket(newMarketId)
    assert Lfee == 0.05, "Expected Liq. fee. factor of 0.3"
    evtBusTypeList = [
        conftest.busEventTypeDict.get("Trade")["Val"],
        conftest.busEventTypeDict.get("Txfer")["Val"],
    ]
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=7)
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=5,
        price=1050,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=5,
        price=1040,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=newMarketId,
        trader=context["traders"][1],
        size=5,
        price=1040,
        status="Filled",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )
    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    assert marketsTrading.FindTradeInEventBus(
        context,
        allEvents,
        sOrdId=ord_id,
        buyer=traders[0],
        seller=traders[1],
        price=1050,
        size=5,
        sliqFee=263,
    )
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=7)
    ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=5,
        price=1070,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_ref, ord_id = ordersMod.limit_order_submit(
        context,
        market=newMarketId,
        size=5,
        price=1060,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    ord_id_1 = ordersMod.find_and_verify_order_event(
        context,
        market=newMarketId,
        trader=context["traders"][1],
        size=5,
        price=1060,
        status="Filled",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
    )
    allEvents = marketsTrading.EBusGetAllEvents(ebus)
    assert marketsTrading.FindTradeInEventBus(
        context,
        allEvents,
        sOrdId=ord_id_1,
        buyer=traders[0],
        seller=traders[1],
        price=1070,
        size=5,
        sliqFee=1605,
    )
    # time.sleep(5)
    # print(allEvents)
    liq_prov.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser,
        commitment=1000,
        fee="0.15",
        buyshape=bshape,
        sellshape=sshape,
    )
    time.sleep(3)
    (Mfee, Lfee, Ifee) = marketsTrading.GetFeeFactorForMarket(newMarketId)
    assert Lfee == 0.3, "Expected Liq. fee. factor of 0.3"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="55000")
    liq_prov.ProvideLiquidity(
        marketId=newMarketId,
        trader=ruser_2,
        commitment=50000,
        fee="0.20",
        buyshape=bshape,
        sellshape=sshape,
    )
    time.sleep(3)
    (Mfee, Lfee, Ifee) = marketsTrading.GetFeeFactorForMarket(newMarketId)
    assert Lfee == 0.2, "Expected Liq. fee. factor of 0.2"
    marketsTrading.CheckMarketData(marketId=newMarketId, sstake="90000")
    lpPartyList = marketsTrading.get_market_data(newMarketId, "liqProviderParties")
    assert len(lpPartyList) == 3, f"Expected 3 LP parties for market:{newMarketId}"

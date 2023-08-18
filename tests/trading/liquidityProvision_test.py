import logging
from datetime import time

import settings
from modules.govMod import governMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.orderMod import ordersMod
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from settings import *
from modules.utils import utils


def test_OpenAuctLPGFA(context, auction_market, lp_trader, trader):
    """
    Liquidity is provided during an Opening Auction only.
    GFA orders are also provided by the LP.
    GFA orders do not count towards LP obligations.
    When LP trader submits order higher than the commitment amount then Bond fund is not deducted
    """

    liquidity_provision = LiquidityProvider(
        market_id=auction_market, sla_provider=lp_trader[0], fee=0.2, commit_amount=5000
    )
    liquidity_provision.new_provision()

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

    assert prev_balance <= curr_balance


def get_full_balance(context, traders):
    return [
        accountsMod.get_balances(traders=traders, asset=context["AssetID"], type="General")[0],
        accountsMod.get_balances(traders=traders, asset=context["AssetID"], type="Margin")[0],
        accountsMod.get_balances(traders=traders, asset=context["AssetID"], type="Bond")[0],
    ]


def test_OpenAuctLPPegged(context, auction_market, traders):
    """
    New AC Needed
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


def test_ZeroCommitment(lp_trader):
    """
    Provides Liquidity Provision with zero commitment.
    LP Submission is Rejected
    """
    context = settings.get_context()
    market = context["MarketID"]
    liq_provision = LiquidityProvider(
        market_id=market,
        sla_provider=lp_trader[0],
        commit_amount=0,
        fee=0.2,
        ref=utils.stringRand(10),
    )
    liq_provision.new_provision(error_msg="liquidity_provision_submission.commitment_amount (is not a valid number)")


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
    liq_provision.new_provision(error_msg="liquidity_provision_submission.commitment_amount (is not a valid number)")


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
    LP can decrease their commitment and it will take affect immediately
    without incurring penalties (in open auciton) (0044-LIME-051)
    """

    ruser = lp_trader[0]

    if len(liquidity_provision.get_lps_by_market()) > 0:
        liquidity_provision.new_provision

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
    bond_balance_before_trade = get_full_balance(context, [ruser])[2]
    curr_full_balance = sum(get_full_balance(context, lp_trader))

    # there are no penalty for decreasing the commitment amount
    assert prev_full_balance == curr_full_balance
    submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    # get bond balance after order fill
    bond_balance_after_trade = get_full_balance(context, [ruser])[2]

    # bond not slashed
    assert bond_balance_before_trade == bond_balance_after_trade


def submit_matching_trades(context, market, ruser, trader, size, price):
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context, market=market, price=price, size=size, side="Buy", trader=ruser, tforce="GTC", confirm_status="Active"
    )

    ord_ref_2, ord_id_2 = ordersMod.limit_order_submit(
        context,
        market=market,
        price=price,
        size=size,
        side="Sell",
        trader=trader,
        tforce="GTC",
        confirm_status="Filled",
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

    if len(liquidity_provision.get_lps_by_market()) > 0:
        liquidity_provision.new_provision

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

    if len(liquidity_provision.get_lps_by_market()) > 0:
        liquidity_provision.new_provision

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

    if len(liquidity_provision.get_lps_by_market()) > 0:
        liquidity_provision.new_provision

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
        fee=1.51,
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

    if len(liquidity_provision.get_lps_by_market()) > 0:
        liquidity_provision.new_provision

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

    if len(liquidity_provision.get_lps_by_market()) > 0:
        liquidity_provision.new_provision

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

    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubkey, asset_id=context["AssetID"], amount=0)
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


def test_MarginCheckFailLPAfterUncross(context, auction_market, lp_trader, trader):
    """
    Liquidity orders fail margin check after uncrossing.
    All of the LP orders should be Rejected or Cancelled.
    """

    liquidity_provision = LiquidityProvider(
        market_id=auction_market,
        sla_provider=lp_trader[0],
        commit_amount=1000,
        fee=0.01,
        ref=utils.stringRand(10),
    )
    liquidity_provision.new_provision()
    liquidity_provision.wait_for_lp_status(status="STATUS_PENDING")

    ordersMod.reset_market(context, auction_market, state_reqd="TRADING_MODE_MONITORING_AUCTION")

    ord_ref_1, o_id_1 = ordersMod.limit_order_submit(
        context,
        market=auction_market,
        size=500000000000,
        price=220000,
        side="Buy",
        trader=lp_trader[0],
        tforce="GTT",
        expireInSecs=120,
        confirm_status="Rejected",
        reason="ORDER_ERROR_MARGIN_CHECK_FAILED",
    )


def test_CloseOutWithLPOrder(context, market, traders):
    """
    Distressed trader has been closed out.
    Network order is created via one of the
    LP orders.
    """
    # A trader with very low balance is created as part of test set up
    party_to_be_distressed = marketsTrading.traders(
        context, count=1, deposit=True, deposit_amount=1300, new_trader_set=True, trader_type="distressed"
    )[0]
    tr1, tr2 = traders[0], traders[1]

    # Get the initial party balances
    [party_gen_acc_bal, party_margin_acc_bal, bond_acc_bal] = get_full_balance(context, party_to_be_distressed)

    # Assert that the acc balance of party is equal to the initial deposit and margin is zero
    assert party_gen_acc_bal == astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1300)
    assert party_margin_acc_bal == 0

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
    ordersMod.reset_market(context, market, state_reqd="TRADING_MODE_MONITORING_AUCTION", keep_orders=True)

    ordersMod.limit_order_submit(
        context, market=market, size=1, price=5000, side="Sell", trader=party_to_be_distressed, tforce="GTC"
    )

    ordersMod.limit_order_submit(context, market=market, size=200, price=4000, side="Sell", trader=tr1, tforce="GTC")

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

    # Get the final balances for distressed party
    [party_gen_acc_bal, party_margin_acc_bal, bond_acc_bal] = get_full_balance(context, party_to_be_distressed)

    assert party_gen_acc_bal == 0
    assert party_margin_acc_bal == 0

    # Check for Distressed Event for the Party
    market_id = context["MarketID"] if market is None else market
    evtBusTypeList = [busEventTypeDict.get("Distressed")["Name"]]

    events = utils.scan_events(
        evts=evtBusTypeList, tmout=time.time() + 10, marketId=market, pubkey=context["pubkeys"][party_to_be_distressed]
    )
    assert len(events) == 1, f"Expected 1 BUS_EVENT_TYPE_SETTLE_DISTRESSED event, got {len(events)}"

    logging.info(f"Captured BUS_EVENT_TYPE_SETTLE_DISTRESSED event: {events}")
    event = json.loads(events[0])["settleDistressed"]

    liquidity_provision.wait_for_lp_status("STATUS_CANCELLED")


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


def test_MultiMarketOneLP(context, lp_trader, market, trader):
    """
    Party submits LP on two markets.
    Both LP Submissions are Active.
    """
    market2 = governMod.market(context, prefix="Market2")

    commitment1, commitment2 = 1000, 2000

    liquidity_provision = LiquidityProvider(
        market_id=market,
        sla_provider=lp_trader[0],
        commit_amount=commitment1,
        fee=0.01,
        ref=utils.stringRand(10),
    )

    liquidity_provision1 = LiquidityProvider(
        market_id=market2.id,
        sla_provider=lp_trader[0],
        commit_amount=commitment2,
        fee=0.01,
        ref=utils.stringRand(10),
    )

    liquidity_provision.new_provision()
    liquidity_provision1.new_provision()

    liquidity_provision.wait_for_lp_status("STATUS_PENDING")
    liquidity_provision1.wait_for_lp_status("STATUS_PENDING")

    submit_matching_trades(context, market, trader, lp_trader[0], 1000, 1000)
    submit_matching_trades(context, market2, trader, lp_trader[0], 1000, 1000)

    liquidity_provision.wait_for_lp_status("STATUS_ACTIVE")
    liquidity_provision1.wait_for_lp_status("STATUS_ACTIVE")

    # bond account balance is summation of lps commitment amount
    assert get_full_balance(context, trader)[2] == astsMod.scale_to_asset_decimal_places(
        amount=commitment2 + commitment1, asset=context["AssetID"]
    )

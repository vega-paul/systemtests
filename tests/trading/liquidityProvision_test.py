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
def setup(context, market):
    cancel_lps(context)
    yield
    ordersMod.cancel_all_market_orders(context, market=context["MarketID"])
    cancel_lps(context)


def cancel_lps(context):
    if "MarketID" in context:
        logging.info("cancelling existing liquidity provisions and its open orders")
        lp = LiquidityProvider(market_id=context["MarketID"])
        lp.cancel_market_lps()


@pytest.mark.liquidity
@pytest.mark.full
def test_OpenAuctLPGFA(context, market, trader):
    """
    LPs can submit GFA orders. GFA orders do not count towards LP obligations (0044-LIME-069)
    """
    liq_trader = settings.context[settings.sla_party][0]

    submit_matching_trades(context, market, liq_trader, trader, 1, 1000)
    submit_matching_trades(context, market, trader, liq_trader, 1, 1000)

    ordersMod.reset_market(context, market, state_reqd="TRADING_MODE_OPENING_AUCTION")

    liquidity_provision = LiquidityProvider(market_id=market, sla_provider=liq_trader, fee=0.2, commit_amount=5000)
    liquidity_provision.new_provision()

    prev_balance = sum(get_full_balance(context, traders=liq_trader))

    ref1, ord1 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=5,
        price=1400,
        side="Sell",
        trader=liq_trader,
        tforce="GFA",
        confirm_status="Active",
    )

    ref2, ord2 = ordersMod.limit_order_submit(
        context,
        market=market,
        size=5,
        price=300,
        side="Buy",
        trader=liq_trader,
        tforce="GFA",
        confirm_status="Active",
    )

    ordersMod.submit_price_orders_volume(context, market)

    ordersMod.limit_order_submit(
        context,
        market=market,
        size=5,
        price=900,
        side="Sell",
        trader=trader,
        tforce="GTC",
        confirm_status="Filled",
    )

    marketsTrading.wait_for_market_state(market, "STATE_ACTIVE")

    # order gets cancelled as soon as trading mode becomes Continuous
    assert ordersMod.get_order_by_id(orderId=ord1)["status"] == "STATUS_CANCELLED"
    assert ordersMod.get_order_by_id(orderId=ord2)["status"] == "STATUS_CANCELLED"

    curr_balance = sum(get_full_balance(context, traders=[liq_trader]))

    assert prev_balance <= curr_balance


def get_full_balance(context, traders, market_name="MarketID"):
    return [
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


@pytest.mark.liquidity
@pytest.mark.full
def test_CeaseLPOpenAuction(context, market, trader):
    """
    When LP decreases their commitment to zero are rejected (0044-LIME-067)
    """
    ruser = settings.context[settings.sla_party][0]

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

    bond_balance = get_full_balance(context, traders=[ruser])[2]
    liq_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    liq_provision.amend_provision(commit_amount=0, error_msg="commitment amount is too low")
    liq_provision.wait_for_lp_status(status="STATUS_ACTIVE")
    assert bond_balance == get_full_balance(context, traders=[ruser])[2]


@pytest.mark.liquidity
@pytest.mark.full
def test_DecreaseCommitSuffFunds(context, trader, market):
    """
    When LP decreases their commitment are not charged (0044-LIME-065)
    """

    ruser = settings.context[settings.sla_party][0]

    liquidity_provision = LiquidityProvider(market_id=market, sla_provider=ruser, fee=0.2, commit_amount=5000)
    liquidity_provision.new_provision()

    submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    # status is active
    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    # get the full balance before changing the commitment amount
    prev_full_balance = sum(get_full_balance(context, traders=[ruser]))

    # decrease the commitment amount by half of original commitment amount
    liquidity_provision.amend_provision(commit_amount=50_000)

    # get the full balance after changing th commitment amount
    bond_balance_before_trade = get_full_balance(context, traders=[ruser])[2]
    curr_full_balance = sum(get_full_balance(context, traders=[ruser]))

    # there are no penalty for decreasing the commitment amount
    assert prev_full_balance == curr_full_balance
    submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    # get bond balance after order fill
    bond_balance_after_trade = get_full_balance(context, traders=[ruser])[2]

    # bond not slashed
    assert bond_balance_before_trade == bond_balance_after_trade


def submit_matching_trades(context, market, ruser, trader, size, price):
    ref1, ord1 = ordersMod.limit_order_submit(
        context, market=market, price=price, size=size, side="Buy", trader=ruser, tforce="GTC", confirm_status="Active"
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

    return ord1, ord2


@pytest.mark.liquidity
@pytest.mark.full
def test_IncreaseValidCommit(context, trader, market):
    """
    The LP can increase their commitment at any time without incurring fee (0044-LIME-061)
    """
    ruser = settings.context[settings.sla_party][0]

    liquidity_provision = LiquidityProvider(market_id=market, sla_provider=ruser, fee=0.2, commit_amount=5000)
    liquidity_provision.new_provision()

    submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    prev_bond_balance = get_full_balance(context, traders=[ruser])[2]  # bond balance

    liquidity_provision.amend_provision(commit_amount=500_000)

    submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    curr_bond_balance = get_full_balance(context, traders=[ruser])[2]  # bond balance

    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")


@pytest.mark.liquidity
@pytest.mark.full
def test_IncreaseInvalidCommitRejected(context, trader, market):
    """
    When LP increases their commitment higher than their account balance are rejected
    and old provision persists (0044-LIME-063)
    """

    ruser = settings.context[settings.sla_party][0]

    liquidity_provision = LiquidityProvider(market_id=market, sla_provider=ruser, fee=0.2, commit_amount=5000)
    liquidity_provision.new_provision()

    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=context["pubkeys"][ruser],
        asset_id=context["AssetID"],
        amount=1000000,
    )

    submit_matching_trades(context, market, trader, ruser, 10, 10)
    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")
    before_balance = get_full_balance(context, traders=[ruser])  # asset rounding factor
    liquidity_provision.amend_provision(
        commit_amount=before_balance[0] * 0.05, error_msg="commitment submission not allowed"
    )
    after_balance = get_full_balance(context, traders=[ruser])
    assert before_balance == after_balance
    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")


@pytest.mark.liquidity
@pytest.mark.full
def test_ZeroFee(context, trader, market):
    """
    The resulting liquidity-fee-factor is never less than zero (0042-LIQF-003)n
    """

    ruser = settings.context[settings.sla_party][0]

    liquidity_provision = LiquidityProvider(
        market_id=market,
        sla_provider=ruser,
        commit_amount=1000,
        fee=0,
        ref=utils.stringRand(10),
    )
    liquidity_provision.new_provision()
    liquidity_provision.amend_provision(fee=0)
    ruser = ruser
    submit_matching_trades(context, market, trader, ruser, 1000, 1000)
    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")
    liquidity_provision.amend_provision(fee=-1, error_msg="invalid liquidity provision fee")


@pytest.mark.liquidity
@pytest.mark.full
def test_GtThanMaxFee(context, market):
    """
    When LP amends the Fee Factor greater than maximumLiquidityFeeFactorLevel
    are rejected (0044-LIME-070)
    """

    ruser = settings.context[settings.sla_party][0]

    liquidity_provision = LiquidityProvider(
        market_id=market,
        sla_provider=ruser,
        commit_amount=1000,
        fee=0.02,
        ref=utils.stringRand(10),
    )
    liquidity_provision.new_provision()

    value = float(
        networkMod.get_network_param("market.liquidity.maximumLiquidityFeeFactorLevel").network_parameter.value
    )

    liquidity_provision.amend_provision(
        fee=value + 1,
        error_msg="invalid liquidity provision fee",
    )


@pytest.mark.liquidity
@pytest.mark.full
def test_MultiTraderLPSameFees(context, trader, market):
    """
    Two traders provide valid liquidity for the same market and diff fees
    during an Opening Auction.
    Both LP Submissions are Active.
    Through the LiquidityProvisions API, I can list all active liquidity providers for a market (0044-LIME-001)
    """
    ruser = settings.context[settings.sla_party][0]

    liquidity_provision = LiquidityProvider(market_id=market, sla_provider=ruser, fee=0.2, commit_amount=5000)
    liquidity_provision.new_provision()

    liquidity_provision1 = LiquidityProvider(
        market_id=market,
        sla_provider=trader,
        commit_amount=1000,
        fee=0.01,
        ref=utils.stringRand(10),
    )

    liquidity_provision1.new_provision()

    assert len(liquidity_provision.get_lps_by_market()) == 2

    submit_matching_trades(context, market, trader, ruser, 1000, 1000)

    submit_matching_trades(context, market, ruser, trader, 1000, 1000)

    liquidity_provision.wait_for_lp_status(status="STATUS_ACTIVE")

    liquidity_provision1.wait_for_lp_status(status="STATUS_ACTIVE")


@pytest.mark.liquidity
@pytest.mark.full
def test_InsufficientCommitment(context, trader, market):
    """
    If they do not have sufficient collateral the transaction is rejected in entirety.
    This means that any change in fee bid is not applied and that the
    old-commitment-amount is retained.
    """

    ruser = settings.context[settings.sla_party][0]
    pubkey = context["pubkeys"][ruser]

    # topup traders with zero balance
    ruser = marketsTrading.traders(
        context,
        count=1,
        deposit=True,
        deposit_amount=0,
        new_trader_set=False,
        trader_type="sla_party",
    )

    [gen_acc, margin_acc, bond_acc] = get_full_balance(context, traders=[ruser])
    assert gen_acc == 0

    liquidity_provision = LiquidityProvider(
        market_id=market,
        sla_provider=trader,
        commit_amount=1000,
        fee=0.01,
        ref=utils.stringRand(10),
    )
    liquidity_provision.new_provision()
    liquidity_provision.amend_provision(commit_amount=1000, fee=0.01)

    liquidity_provision.wait_for_lp_status(status="STATUS_REJECTED")


@pytest.mark.liquidity
@pytest.mark.full
def test_CloseOutWithLPOrder(context, market, traders):
    """
    Initiate closeout of the LPs order and/or positions as normal if their
    margin does not meet the minimum maintenance margin level required.
    (NB: this should involve no change) New AC required
    """
    # A trader with very low balance is created as part of test set up
    party_to_be_distressed = marketsTrading.traders(
        context, count=1, deposit=True, deposit_amount=1300, new_trader_set=True, trader_type="distressed"
    )[0]
    tr1, tr2 = traders[0], traders[1]

    # Get the initial party balances
    [party_gen_acc_bal, party_margin_acc_bal, bond_acc_bal] = get_full_balance(
        context, traders=[party_to_be_distressed]
    )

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

    liquidity_provision.amend_provision(commit_amount=100, fee=0.01)

    # Place an order for the trader to be distressed - this order will be filled
    ordersMod.limit_order_submit(
        context, market=market, size=2, price=105, side="Sell", trader=party_to_be_distressed, tforce="GTC"
    )
    ordersMod.reset_market(context, market, state_reqd="TRADING_MODE_MONITORING_AUCTION")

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
    [party_gen_acc_bal, party_margin_acc_bal, bond_acc_bal] = get_full_balance(
        context, traders=[party_to_be_distressed]
    )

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


@pytest.mark.liquidity
@pytest.mark.full
def test_InvalidAssetLP(context, market):
    """
    Liquidity is provided by the party who doesn't
    have valid asset for the market. Negative scenario.
    """
    ruser = settings.context[settings.sla_party][0]

    asset = astsMod.create_asset(context=context, asset_name="dummy_asset", quantum=10**18)

    liquidity_provision1 = LiquidityProvider(
        asset_id=asset,
        market_id=market,
        sla_provider=ruser,
        commit_amount=1000,
        fee=0.01,
        ref=utils.stringRand(10),
    )

    liquidity_provision1.new_provision()

    liquidity_provision1.wait_for_lp_status(status="STATUS_REJECTED")


@pytest.mark.liquidity
@pytest.mark.full
def test_MultiMarketOneLP(context, market, trader):
    """
    Party submits LP on two markets.
    Both LP Submissions are Active.
    New AC Needed
    """
    market2 = governMod.market(context, prefix="Market2")
    ruser = settings.context[settings.sla_party][0]

    commitment1, commitment2 = 1000, 2000

    liquidity_provision = LiquidityProvider(
        market_id=market,
        sla_provider=ruser,
        commit_amount=commitment1,
        fee=0.01,
        ref=utils.stringRand(10),
    )
    liquidity_provision.new_provision()

    liquidity_provision1 = LiquidityProvider(
        market_id=market2,
        sla_provider=ruser,
        commit_amount=commitment2,
        fee=0.01,
        ref=utils.stringRand(10),
    )

    liquidity_provision1.new_provision()

    submit_matching_trades(context, market, trader, ruser, 1000, 1000)
    submit_matching_trades(context, market2, trader, ruser, 1000, 1000)

    liquidity_provision.wait_for_lp_status("STATUS_ACTIVE")
    liquidity_provision1.wait_for_lp_status("STATUS_ACTIVE")

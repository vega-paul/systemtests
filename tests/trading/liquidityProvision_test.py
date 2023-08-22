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
    market = context["MarketSLA"]
    sla_trader = settings.context[settings.sla_party][0]
    trader = context["counter_party"]

    liq_provision = LiquidityProvider(market_id=market, sla_provider=sla_trader, fee=0.3, commit_amount=3905)

    submit_matching_trades(context, market, sla_trader, trader, 10, 10)

    bond_balance = get_full_balance(context, traders=[sla_trader])[2]

    liq_provision.amend_provision(commit_amount=0, fee=0.3, error_msg="commitment amount is too low")

    assert bond_balance == get_full_balance(context, traders=[sla_trader])[2]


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

    assert bond_acc == get_full_balance(context, traders=[sla_trader])[2]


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

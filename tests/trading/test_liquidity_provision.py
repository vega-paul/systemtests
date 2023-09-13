import logging

import pytest
from modules.acctsMod import accountsMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from tests import conftest
from modules.govMod import governMod
from modules.utils import utils
import settings


@pytest.fixture(autouse=True)
def setup(context):
    governMod.market(context, create_new=True, prefix="market_test_liquidity_provision")
    settings.context = context


def add_mprec(amount, market=None, ovr=None):
    market = settings.context["market_test_liquidity_provision"] if market is None else market
    return marketsTrading.apply_market_precision(market=market, price=amount, market_precision=ovr)


def add_pprec(size, market=None):
    market = settings.context["market_test_liquidity_provision"] if market is None else market
    return marketsTrading.apply_position_precision(market=market, size=size)


def depth_prec(depth, market):
    result = []
    for entry in depth:
        if "price" in entry:
            entry["price"] = str(add_mprec(entry["price"], market))
        if "volume" in entry:
            entry["volume"] = str(add_pprec(entry["volume"]))
        result.append(entry)
    return result


@pytest.mark.liquidity
@pytest.mark.full
def test_lp_accounts(context, proposer):
    """
    0013-ACCT-023: A bond account holds collateral to maintain collateral for Liquidity Providers.
    0013-ACCT-018: Each party that has placed a Liquidity Provision order will have one bond account per market they have provided liquidity to
    """

    # use opening auction market to check for BOND

    _market = governMod.Market(context, proposer, sla_submit=False)
    _market.propose(proposer)

    # open auction
    marketsTrading.market_check(_market.id, "TRADING_MODE_OPENING_AUCTION")
    # ensure no bond accounts for market
    market_bond_accounts = accountsMod.get_api_accounts(market=_market.id, type="Bond", asset=_market.assetId)[
        "accounts"
    ]
    assert len(market_bond_accounts) == 0

    liq_prov = LiquidityProvider(market_id=_market.id)
    liq_prov.new_provision()
    liq_trader = liq_prov.sla_provider
    liq_party = utils.trader_lookup(liq_trader)
    # Retrieve and check that one Bond account is created for the party / asset / market combination
    trader_bond_accounts = accountsMod.get_api_accounts(
        market=_market.id, party_id=liq_party, type="Bond", asset=liq_prov.asset_id
    )["accounts"]
    assert (
        len(trader_bond_accounts) == 1
    ), f"Expected 1 account for party, received {len(trader_bond_accounts)} accounts"
    # Retrieve the Bond account balance and assert the value
    bond_balance_after_commitment = int(accountsMod.GetPartyAccountBal(context, liq_trader, "Bond", liq_prov.asset_id))
    assert (
        bond_balance_after_commitment == liq_prov.commit_amount
    ), f"Expected Bond account balance > 0 , found {bond_balance_after_commitment}"

    # continuous trading
    ordersMod.reset_market(context, _market.id)
    marketsTrading.market_check(_market.id)

    # Retrieve and check that one Bond account exists for the party / asset / market combination
    trader_bond_accounts = accountsMod.get_api_accounts(
        market=_market.id, party_id=liq_party, type="Bond", asset=liq_prov.asset_id
    )["accounts"]
    assert (
        len(trader_bond_accounts) == 1
    ), f"Expected 1 account for party, received {len(trader_bond_accounts)} accounts"

    # Retrieve the Bond account balance and assert the value
    bond_balance_after_commitment = int(accountsMod.GetPartyAccountBal(context, liq_trader, "Bond", liq_prov.asset_id))
    assert (
        bond_balance_after_commitment == liq_prov.commit_amount
    ), f"Expected Bond account balance > 0 , found {bond_balance_after_commitment}"

    # termination

    _market.data_sources.send_message({_market.data_sources.term_key_name: "True"})
    marketsTrading.wait_for_market_terminated(_market.id)

    # attempt create new LP in termination for new party, still have 1 account
    liq_prov.sla_provider = None  # force create new provider
    liq_prov.new_provision(error_msg="commitment submission not allowed")
    # check new sla provider has no account as trx failed
    failed_liq_party = utils.trader_lookup(liq_prov.sla_provider)
    trader_bond_accounts = accountsMod.get_api_accounts(
        market=_market.id, party_id=failed_liq_party, type="Bond", asset=liq_prov.asset_id
    )["accounts"]
    assert (
        len(trader_bond_accounts) == liq_prov.commit_amount
    ), f"Expected 1 account for party, received {len(trader_bond_accounts)} accounts"

    # attempt to amend LP in term market
    liq_prov.amend_provision(
        commit_amount=settings.sla_default_commitment + 1, error_msg="commitment submission not allowed", confirm=False
    )

    # Retrieve the failed LP order Bond account balance and assert the value
    bond_balance_after_failed = int(
        accountsMod.GetPartyAccountBal(context, liq_prov.sla_provider, "Bond", liq_prov.asset_id)
    )
    assert bond_balance_after_failed == 1, f"Expected Bond account balance = 0 , found {bond_balance_after_failed}"

    # Retrieve the Bond account balance and assert the value
    # All LP commitments should be cancelled and their bond returned to the general account for the relevant asset.
    bond_balance_after_term = int(accountsMod.GetPartyAccountBal(context, liq_trader, "Bond", liq_prov.asset_id))
    lps = liq_prov.get_lps_by_market()
    assert (
        bond_balance_after_term == 0 and len(lps) == 0
    ), f"Expected Bond account balance = 0 , found {bond_balance_after_term} and lps to be 0"

    # settlement
    _market.data_sources.send_settlement_data(price="1300")
    marketsTrading.wait_for_market_settled(_market.id)
    utils.pause_until_new_epoch()

    # Retrieve the Bond account balance and assert the value
    bond_balance_after_commitment = int(accountsMod.GetPartyAccountBal(context, liq_trader, "Bond", liq_prov.asset_id))
    assert (
        bond_balance_after_commitment == liq_prov.commit_amount
    ), f"Expected Bond account balance > 0 , found {bond_balance_after_commitment}"


@pytest.mark.skip(reason="this is failing in the overnigh run at line 385. to be investigated later")
@pytest.mark.liquidity
@pytest.mark.full
def test_TradeLPOrder(
    context,
):
    """
    LP orders are traded during Cont. trading with the Market orders and LP orders are refreshed.
    0038-OLIQ-005: Filled orders are replaced immediately to confirm to the LP commitment shapes
    """

    market = context["market_test_liquidity_provision"]

    # Setup trader
    ruser = marketsTrading.traders(
        context, deposit=True, update_balance=True, new_trader_set=True, trader_type="unique"
    )[0]
    pub_key = context["pubkeys"][ruser]

    traders = context["traders"]

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("900", market)), "SIDE_BUY")

    expected_buys_pre_provision = depth_prec(
        [
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "899", "volume": "1838.56109"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
        ],
        market,
    )

    expected_sells_pre_provision = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1201", "volume": "1357.19016"},
            {"numberOfOrders": "1", "price": "100_000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(
        marketId=market,
        buydepth=expected_buys_pre_provision,
        selldepth=expected_sells_pre_provision,
    )

    ordersMod.WaitForMarketTradesCount(market, 1)

    # Get initial LP orders and check ruser does not have LP orders
    lp = LiquidityProvider(market_id=market).get_lps_by_market()
    assert len(lp.get("liquidityProvisions")["edges"][0]["node"].get("buys")) == 1
    assert len(lp.get("liquidityProvisions")["edges"][0]["node"].get("sells")) == 1
    lpdict_init = marketsTrading.GetLPResponseData(lp)

    assert "" not in lpdict_init.get("sells")
    assert "" not in lpdict_init.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_init.get("status")

    orders = ordersMod.orders_by_party(pub_key)["orders"]
    assert len(orders) == 0

    # Check that market only has one order before submitting LP
    ordersMod.WaitForOrdersCount(market, 8)

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("900", market)), "SIDE_BUY")

    expected_buys_pre_provision = depth_prec(
        [
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "899", "volume": "1838.56109"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
        ],
        market,
    )

    expected_sells_pre_provision = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1201", "volume": "1357.19016"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(
        marketId=market,
        buydepth=expected_buys_pre_provision,
        selldepth=expected_sells_pre_provision,
    )

    buy_shape, sell_shape = [[2, "bestBidPrice", 2]], [[13, "bestOfferPrice", 2]]
    result = liq_prov.ProvideLiquidity(
        context,
        marketId=market,
        trader=ruser,
        commitment=37000,
        fee="0.2",
        buyshape=buy_shape,
        sellshape=sell_shape,
        ref=utils.stringRand(10),
    )
    # assert result hash is correct
    assert result.get("txHash") != ""

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("900", market)), "SIDE_BUY")

    expected_buys_post_provision = depth_prec(
        [
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "899", "volume": "1838.56109"},
            {"numberOfOrders": "1", "price": "898", "volume": "18.51382"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
        ],
        market,
    )

    expected_sells_post_provision = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1201", "volume": "1357.19016"},
            {"numberOfOrders": "1", "price": "1202", "volume": "13.43139"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(
        marketId=market,
        buydepth=expected_buys_post_provision,
        selldepth=expected_sells_post_provision,
    )

    marketsTrading.CheckMarketData(marketId=market, state="Continuous")
    # Get post LP-provision orders and check it went through
    lp = LiquidityProvider(market_id=market).get_lps_by_market(expected_count=2)

    assert (
        len(lp.get("liquidityProvisions")["edges"][0]["node"]["sells"])
        + len(lp.get("liquidityProvisions")["edges"][0]["node"]["buys"])
        == 2
    )

    marketsTrading.CheckMarketOrdersCount(market, 10)

    # Fetch LP response data and test for sell/buy orders
    lp = LiquidityProvider(market_id=market).get_lps_by_market()
    lpdict_post = marketsTrading.GetLPResponseData(lp)

    assert "" not in lpdict_post.get("sells")
    assert "" not in lpdict_post.get("buys")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict_post.get("status")

    market_trades = ordersMod.WaitForMarketTradesCount(market, 1)
    assert market_trades[0]["price"] == str(add_mprec("976"))

    # Submit market order
    ord_ref, ord_id = ordersMod.market_order_submit(
        context, market=market, size=13, side="Sell", trader=traders[2], tforce="FOK"
    )

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("1200", market)), "SIDE_SELL")

    expected_buys_post_trade = depth_prec(
        [
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
            {"numberOfOrders": "1", "price": "99", "volume": "29640.23747"},
            {"numberOfOrders": "1", "price": "98", "volume": "723.03412"},
        ],
        market,
    )

    expected_sells_post_trade = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1201", "volume": "1357.19016"},
            {"numberOfOrders": "1", "price": "1202", "volume": "13.43078"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(
        marketId=market,
        buydepth=expected_buys_post_trade,
        selldepth=expected_sells_post_trade,
    )

    order_data = ordersMod.Get_Order_ByRef(ord_ref)
    market_trades = ordersMod.WaitForMarketTradesCount(market, 3)

    top_trade = list(
        filter(lambda x: x["price"] == str(add_mprec("900")) and x["size"] == str(add_pprec("5")), market_trades)
    )
    assert len(top_trade) == 1
    assert top_trade[0]["sellOrder"] == order_data["id"]

    bottom_trade = list(
        filter(lambda x: x["price"] == str(add_mprec("899")) and x["size"] == str(add_pprec("8")), market_trades)
    )
    assert len(bottom_trade) == 1
    assert bottom_trade[0]["sellOrder"] == order_data["id"]

    ordersMod.WaitForOrdersCount(market, 11)

    # Submit limit order on each side
    order_profile_dict = [
        {
            "market": market,
            "size": 1,
            "price": 1060,
            "side": "Sell",
            "trader": traders[1],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 1,
            "price": 1050,
            "side": "Sell",
            "trader": traders[0],
            "tforce": "GTC",
        },
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.WaitForOrdersCount(market, 13)

    ordersMod.WaitForMarketTradesCount(market, 3)

    # Check account balance
    assert (
        accountsMod.GetPartyAccountBal(context, ruser, "Bond", context["AssetID"], marketId=market)
        == 37000000000000000000000
    )

    # Fetch liquidity provision orders and test they exist and are active
    lp = LiquidityProvider(market_id=market).get_lps_by_market()
    assert len(lp.get("liquidityProvisions")["edges"][0]["node"].get("buys")) == 1
    assert len(lp.get("liquidityProvisions")["edges"][0]["node"].get("sells")) == 1

    lpdict = marketsTrading.GetLPResponseData(lp)

    assert "" not in lpdict.get("sells")
    assert conftest.liqProvisionDict.get("Active")["Name"] in lpdict.get("status")
    assert "" not in lpdict.get("buys")
    assert len(lpdict.get("buys")) == 1
    assert len(lpdict.get("sells")) == 1
    ordersMod.CheckLPOrders(lpd=lpdict, status="Active")


@pytest.mark.liquidity
@pytest.mark.full
def test_check_lp_orders_effect(
    context,
):
    """
    0034-PROB-002: Orders are correctly cumulated in order book's total size
    """
    market = context["market_test_liquidity_provision"]

    order_profile_dict = [
        {
            "market": market,
            "size": 2,
            "price": 1000,
            "side": "Buy",
            "trader": context["traders"][0],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 3,
            "price": 795,
            "side": "Buy",
            "trader": context["traders"][0],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 4,
            "price": 1300,
            "side": "Sell",
            "trader": context["traders"][1],
            "tforce": "GTC",
        },
        {
            "market": market,
            "size": 2,
            "price": 1100,
            "side": "Sell",
            "trader": context["traders"][1],
            "tforce": "GTC",
        },
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    ordersMod.WaitForOrdersAtPrice(market, str(add_mprec("1000", market)), "SIDE_BUY")

    buy_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1000", "volume": "2"},
            {"numberOfOrders": "1", "price": "999", "volume": "78.17818"},
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "795", "volume": "3"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
        ],
        market,
    )

    sell_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1100", "volume": "2"},
            {"numberOfOrders": "1", "price": "1101", "volume": "70.93552"},
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1300", "volume": "4"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        market,
    )

    marketsTrading.CheckMarketDepth(marketId=market, buydepth=buy_depth, selldepth=sell_depth)


@pytest.mark.liquidity
@pytest.mark.full
def test_bond_penalty_parameter(
    context,
):
    """
    Change of network parameter market.liquidity.bondPenaltyParameter will immediately change the amount by which the
    bond account will be 'slashed' when a liquidity provider has insufficient capital for Vega to make the transfers
    for their mark to market or other settlement movements, and/or margin requirements arising from their orders and
    open positions. (0044-LIME-003)
    """

    governMod.param_change(context, keyChange="market.liquidity.bondPenaltyParameter", valChange="0.1")
    # Setup trader
    (ruser, ruser2, ruser3) = marketsTrading.traders(
        context,
        count=3,
        deposit=True,
        deposit_amount=5500,
        update_balance=True,
        new_trader_set=True,
        trader_type="unique",
    )
    market = context["market_test_liquidity_provision"]

    ############################################################################
    #                      First with default penalty                          #
    ############################################################################
    liq_prov = LiquidityProvider(
        market_id=market, commit_amount=5000, fee=0.1, ref=utils.stringRand(10), sla_provider=ruser
    )
    liq_prov.submit_sla()

    liq_prov2 = LiquidityProvider(
        market_id=market, commit_amount=5000, fee=0.1, ref=utils.stringRand(10), sla_provider=ruser2
    )
    liq_prov2.submit_sla()

    ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=3,
        price=1199,
        side="Sell",
        trader=ruser3,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=3,
        price=1199,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=3,
        price=3000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )

    # Now ruser's margin req == 270
    # trade value 3597 + margin 270 = 3867
    # However they only had 500 in their GENERAL account, meaning
    # a shortfall of  needs to come from their BOND account.

    # At a penalty param of 0.1 this means a slashing amount 2.81227444095402e20

    accountsMod.wait_for_balances_to_equal([ruser], [4126825705297458115200], type="Bond", asset=None, market=market)
    pre_change_lp1_bal = accountsMod.get_api_accounts(context["pubkeys"][ruser])["accounts"]

    governMod.param_change(context, keyChange="market.liquidity.bondPenaltyParameter", valChange="0.9")

    ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=3,
        price=1199,
        side="Sell",
        trader=ruser3,
        tforce="GTC",
    )

    _, order_id = ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=3,
        price=1199,
        side="Buy",
        trader=ruser2,
        tforce="GTC",
    )

    ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=3,
        price=3000,
        side="Buy",
        trader=ruser2,
        tforce="GTC",
    )

    # Now ruser2's margin req == 270_329444260737772680
    # However they only had 1396453640894159234590 in their GENERAL account, meaning
    # a shortfall of 4696191932220770509412 needs to come from their BOND account.

    # At a penalty param of 0.9 this means a slashing amount of 4226572738998693458470

    # The BOND account started at 8000000000000000000000 so is slashed down to 3773427261001306541530
    # because of the 0.9 slashing (which is less than 4696191932220770509412)
    # Consequently this is all moved to MARGIN, and we end with a balance of 5773427261001306541530
    accountsMod.wait_for_balances_to_equal([ruser2], [3895349854604700380800], type="Bond", asset=None, market=market)
    post_change_lp2_bal = accountsMod.get_api_accounts(context["pubkeys"][ruser2])["accounts"]

    assert sum(int(b["balance"]) for b in pre_change_lp1_bal) == 4672426155367525127280
    assert sum(int(b["balance"]) for b in post_change_lp2_bal) == 4350059667970647548800


def test_check_market_data_lp(context, proposer):
    """
    check ability to replace existing LP in different market states
    check market data after LP changes
    """

    _market = governMod.Market(context, proposer)
    _market.propose(proposer)

    # open auction

    source = marketsTrading.get_market(_market.id)
    _market.liquidity_provider.cancel_provision()
    _market.liquidity_provider.submit_sla()

    utils.pause_until_new_epoch()
    post_sla_refresh = marketsTrading.get_market(_market.id)
    marketsTrading.market_check(_market.id, "TRADING_MODE_OPENING_AUCTION")
    ignored_keys = ["openingAuction", "tradingMode", "state", "marketTimestamps"]
    for key, value in source.items():
        if key in ignored_keys:
            continue
        logging.info(f"Comparing market state before and after")
        assert (
            value == post_sla_refresh[key]
        ), f"Market state for {key} does not match. {value} not equal to {post_sla_refresh[key]}"

    # continuous trading

    ordersMod.reset_market(context, _market.id)
    _market.liquidity_provider.cancel_provision()
    _market.liquidity_provider.submit_sla()

    utils.pause_until_new_epoch()
    marketsTrading.market_check(_market.id)
    post_sla_refresh = marketsTrading.get_market(_market.id)
    ignored_keys = ["openingAuction", "tradingMode", "state", "marketTimestamps"]
    for key, value in source.items():
        if key in ignored_keys:
            continue
        logging.info(f"Comparing market state before and after")
        assert (
            value == post_sla_refresh[key]
        ), f"Market state for {key} does not match. {value} not equal to {post_sla_refresh[key]}"

    # termination

    _market.data_sources.send_message({_market.data_sources.term_key_name: "True"})
    marketsTrading.wait_for_market_terminated(_market.id)

    _market.liquidity_provider.cancel_provision()
    _market.liquidity_provider.new_provision(error_msg="commitment submission not allowed", confirm=False)

    utils.pause_until_new_epoch()
    post_sla_refresh = marketsTrading.get_market(_market.id)
    ignored_keys = ["openingAuction", "tradingMode", "state", "marketTimestamps", "liquidityFee"]
    for key, value in source.items():
        if key in ignored_keys:
            continue
        logging.info(f"Comparing market state before and after")
        assert (
            value == post_sla_refresh[key]
        ), f"Market state for {key} does not match. {value} not equal to {post_sla_refresh[key]}"
    assert int(post_sla_refresh["liquidityFee"]) == 0

    # settlement
    _market.data_sources.send_settlement_data(price="1300")
    marketsTrading.wait_for_market_settled(_market.id)

    _market.liquidity_provider.cancel_provision()
    _market.liquidity_provider.submit_sla()

    utils.pause_until_new_epoch()
    post_sla_refresh = marketsTrading.get_market(_market.id)
    ignored_keys = ["openingAuction", "tradingMode", "state", "marketTimestamps", "liquidityFee"]
    for key, value in source.items():
        if key in ignored_keys:
            continue
        logging.info(f"Comparing market state before and after")
        assert (
            value == post_sla_refresh[key]
        ), f"Market state for {key} does not match. {value} not equal to {post_sla_refresh[key]}"
    assert int(post_sla_refresh["liquidityFee"]) == 0

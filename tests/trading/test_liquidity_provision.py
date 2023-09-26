import logging
import time

import pytest
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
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

    bond_balance_after_commitment = accountsMod.wait_for_balance_not(
        0, liq_trader, type="Bond", asset=liq_prov.asset_id
    )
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
        len(trader_bond_accounts) == 0
    ), f"Expected 0 accounts for party, received {len(trader_bond_accounts)} accounts"

    # attempt to amend LP in term market
    liq_prov.amend_provision(
        commit_amount=settings.sla_default_commitment + 1, error_msg="commitment submission not allowed", confirm=False
    )

    # Retrieve the failed LP order Bond account balance and assert the value
    bond_balance_after_failed = int(
        accountsMod.GetPartyAccountBal(context, liq_prov.sla_provider, "Bond", liq_prov.asset_id)
    )
    assert bond_balance_after_failed == 0, f"Expected Bond account balance = 0 , found {bond_balance_after_failed}"

    # Retrieve the Bond account balance and assert the value
    # All LP commitments should be cancelled and their bond returned to the general account for the relevant asset.
    bond_balance_after_term = int(accountsMod.GetPartyAccountBal(context, liq_trader, "Bond", liq_prov.asset_id))
    lps = liq_prov.get_lps_by_market()

    assert (
        bond_balance_after_term == liq_prov.commit_amount and len(lps) == 1
    ), f"Expected Bond account balance = {liq_prov.commit_amount} , found {bond_balance_after_term} and lps to be 1"

    # settlement
    _market.data_sources.send_settlement_data(price="1300")
    marketsTrading.wait_for_market_settled(_market.id)
    utils.pause_until_new_epoch()

    # Retrieve the Bond account balance and assert the value
    bond_balance_after_commitment = int(accountsMod.GetPartyAccountBal(context, liq_trader, "Bond", liq_prov.asset_id))
    assert (
        bond_balance_after_commitment == 0
    ), f"Expected Bond account balance = 0 , found {bond_balance_after_commitment=} {liq_prov.commit_amount=}"


@pytest.mark.liquidity
@pytest.mark.full
def test_check_lp_orders_effect(context, traders):
    """
    0034-PROB-002: Orders are correctly cumulated in order book's total size
    """

    ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=2,
        price=1000,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=3,
        price=795,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=4,
        price=1300,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["market_test_liquidity_provision"],
        size=2,
        price=1100,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
    )
    ordersMod.WaitForOrdersAtPrice(
        context["market_test_liquidity_provision"],
        str(add_mprec("1000", context["market_test_liquidity_provision"])),
        "SIDE_BUY",
    )

    buy_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1000", "volume": "2"},
            {"numberOfOrders": "1", "price": "900", "volume": "5"},
            {"numberOfOrders": "1", "price": "795", "volume": "3"},
            {"numberOfOrders": "1", "price": "100", "volume": "1"},
            {"numberOfOrders": "1", "price": "1", "volume": "390500"},
        ],
        context["market_test_liquidity_provision"],
    )

    sell_depth = depth_prec(
        [
            {"numberOfOrders": "1", "price": "1100", "volume": "2"},
            {"numberOfOrders": "1", "price": "1200", "volume": "5"},
            {"numberOfOrders": "1", "price": "1300", "volume": "4"},
            {"numberOfOrders": "1", "price": "10000", "volume": "0.00001"},
            {"numberOfOrders": "1", "price": "100000", "volume": "1"},
        ],
        context["market_test_liquidity_provision"],
    )

    marketsTrading.CheckMarketDepth(
        marketId=context["market_test_liquidity_provision"], buydepth=buy_depth, selldepth=sell_depth
    )


@pytest.mark.liquidity
@pytest.mark.full
def test_bond_penalty_parameter_hope(
    context,
):
    """
    Changing the market.liquidity.bondPenaltyParameter changes the amount by which a
    liquidity provider is slashed if they are unable to cover margin (0044-LIME-003)
    """
    default_bond_penalty_param = networkMod.get_network_param(
        "market.liquidity.bondPenaltyParameter"
    ).network_parameter.value
    updated_bond_penalty_param = 0.9
    assert (
        float(default_bond_penalty_param) < updated_bond_penalty_param
    ), f"Test pre-requisite, network param market.liquidity.bondPenaltyParameter must be < {updated_bond_penalty_param}"

    # Setup trader
    (ruser, ruser2) = marketsTrading.traders(
        context,
        count=2,
        deposit=True,
        deposit_amount=10000,
        new_trader_set=True,
        trader_type="unique",
    )
    market = context["market_test_liquidity_provision"]

    ############################################################################
    #                      First with default penalty                          #
    ############################################################################

    lp1 = LiquidityProvider(market_id=market, commit_amount=8000, fee=0.1, sla_provider=ruser)
    lp1.submit_sla()
    utils.pause_until_new_epoch()

    lp2 = LiquidityProvider(market_id=market, commit_amount=8000, fee=0.1, sla_provider=ruser2)
    lp2.submit_sla()

    ordersMod.limit_order_submit(
        context,
        market=market,
        size=100,
        price=950,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )

    # wait for general to empty to confirm slashing
    accountsMod.wait_for_balances_to_equal([ruser], [0], type="General")

    # searching for the event where bond is used to cover margin
    # this will trigger bond penalty
    search_list = [
        market,
        settings.txferTypeDict["MarginLow"]["Name"],
        settings.get_context()["pubkeys"][lp1.sla_provider],
        settings.accTypeDict["Bond"]["Name"],
        settings.accTypeDict["Margin"]["Name"],
    ]
    # get margin events in ledger
    lp1_margin_ledger = utils.scan_events(
        settings.busEventTypeDict.get("Txfer")["Name"],
        search_list=search_list,
        tmout=time.time() + 5,
    )
    assert len(lp1_margin_ledger) == 1
    lp1_margin_low_entry = utils.get_entry_from_ledger_event(
        lp1_margin_ledger,
        market,
        lp1.sla_provider,
        settings.txferTypeDict["MarginLow"]["Name"],
        settings.accTypeDict["Bond"]["Name"],
        settings.accTypeDict["Margin"]["Name"],
    )
    lp1_shortfall = int(lp1_margin_low_entry["amount"])
    assert lp1_shortfall > 0, f"margin shortfall must be more than 0, {lp1_margin_low_entry}"

    lp1_bond_penalty = int(lp1_shortfall * float(default_bond_penalty_param))
    error_tolerance = 0.000000000000001
    lp1_expected_bond_penalty_min_range = int(lp1_bond_penalty * (1 - error_tolerance))
    lp1_expected_bond_penalty_max_range = int(lp1_bond_penalty * (1 + error_tolerance))

    lp1_bond_slash_ledger_event = utils.get_bond_slashing_ledger_events(market, lp1.sla_provider)
    assert (
        len(lp1_bond_slash_ledger_event) == 1
    ), f"expecting one bond slashing event for {lp1.sla_provider}, {lp1_bond_slash_ledger_event}"
    logging.info(f"ledger event for bond slashing - {lp1_bond_slash_ledger_event}")
    lp1_bond_slashing_entry = utils.get_entry_from_ledger_event(
        lp1_bond_slash_ledger_event,
        market,
        lp1.sla_provider,
        settings.txferTypeDict["BondSlashing"]["Name"],
        settings.accTypeDict["Bond"]["Name"],
        settings.accTypeDict["Insurance"]["Name"],
    )
    lp1_bond_slash_amount = int(lp1_bond_slashing_entry["amount"])
    assert (
        lp1_expected_bond_penalty_min_range <= lp1_bond_slash_amount <= lp1_expected_bond_penalty_max_range
    ), f"bond penalty not within tolerable range, {lp1_expected_bond_penalty_min_range=} {lp1_expected_bond_penalty_max_range=} {lp1_bond_slashing_entry=}"

    ############################################################################
    #                      Now with updated penalty                            #
    ############################################################################

    governMod.param_change(
        context, keyChange="market.liquidity.bondPenaltyParameter", valChange=str(updated_bond_penalty_param)
    )
    utils.pause_until_new_epoch()

    ordersMod.limit_order_submit(
        context,
        market=market,
        size=100,
        price=950,
        side="Buy",
        trader=ruser2,
        tforce="GTC",
    )

    # wait for general to empty to confirm slashing
    accountsMod.wait_for_balances_to_equal([ruser2], [0], type="General")

    # searching for the event where bond is used to cover margin
    # this will trigger bond penalty
    search_list = [
        market,
        settings.txferTypeDict["MarginLow"]["Name"],
        settings.get_context()["pubkeys"][lp2.sla_provider],
        settings.accTypeDict["Bond"]["Name"],
        settings.accTypeDict["Margin"]["Name"],
    ]
    # get margin events in ledger
    margin_ledger = utils.scan_events(
        settings.busEventTypeDict.get("Txfer")["Name"],
        search_list=search_list,
        tmout=time.time() + 5,
    )
    assert len(margin_ledger) == 1
    margin_low_entry = utils.get_entry_from_ledger_event(
        margin_ledger,
        market,
        lp2.sla_provider,
        settings.txferTypeDict["MarginLow"]["Name"],
        settings.accTypeDict["Bond"]["Name"],
        settings.accTypeDict["Margin"]["Name"],
    )
    lp2_shortfall = int(margin_low_entry["amount"])
    assert lp2_shortfall > 0, f"margin shortfall must be more than 0, {margin_low_entry}"

    lp2_bond_penalty = int(lp2_shortfall * updated_bond_penalty_param)
    error_tolerance = 0.000000000000001
    lp2_expected_bond_penalty_min_range = int(lp2_bond_penalty * (1 - error_tolerance))
    lp2_expected_bond_penalty_max_range = int(lp2_bond_penalty * (1 + error_tolerance))

    lp2_bond_slash_ledger_event = utils.get_bond_slashing_ledger_events(market, lp2.sla_provider)
    assert (
        len(lp2_bond_slash_ledger_event) == 1
    ), f"expecting one bond slashing event for {lp2.sla_provider}, {lp2_bond_slash_ledger_event}"
    logging.info(f"ledger event for bond slashing - {lp2_bond_slash_ledger_event}")
    lp2_bond_slashing_entry = utils.get_entry_from_ledger_event(
        lp2_bond_slash_ledger_event,
        market,
        lp2.sla_provider,
        settings.txferTypeDict["BondSlashing"]["Name"],
        settings.accTypeDict["Bond"]["Name"],
        settings.accTypeDict["Insurance"]["Name"],
    )
    lp2_bond_slash_amount = int(lp2_bond_slashing_entry["amount"])
    assert (
        lp2_expected_bond_penalty_min_range <= lp2_bond_slash_amount <= lp2_expected_bond_penalty_max_range
    ), f"bond penalty not within tolerable range, {lp2_expected_bond_penalty_min_range=} {lp2_expected_bond_penalty_max_range=} {lp2_bond_slashing_entry=}"


@pytest.mark.liquidity
@pytest.mark.full
def test_bond_penalty_parameter(
    context,
):
    """
    Changing the market.liquidity.bondPenaltyParameter changes the amount by which a
    liquidity provider is slashed if they are unable to cover margin (0044-LIME-003)
    """

    governMod.param_change(context, keyChange="market.liquidity.bondPenaltyParameter", valChange="0.1")
    utils.pause_until_new_epoch()

    # Setup trader
    (ruser, ruser2) = marketsTrading.traders(
        context,
        count=2,
        deposit=True,
        deposit_amount=10000,
        new_trader_set=True,
        trader_type="unique",
    )

    market = context["market_test_liquidity_provision"]

    ############################################################################
    #                      First with default penalty                          #
    ############################################################################

    LiquidityProvider(market_id=market, commit_amount=8000, fee=0.1, sla_provider=ruser).submit_sla()
    utils.pause_until_new_epoch()
    LiquidityProvider(market_id=market, commit_amount=8000, fee=0.1, sla_provider=ruser2).submit_sla()

    ordersMod.limit_order_submit(
        context,
        market=market,
        size=100,
        price=950,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )

    # wait for general to empty to confirm slashing

    accountsMod.wait_for_balances_to_equal([ruser], [0], type="General")
    pre_change_lp1_bal = accountsMod.get_api_accounts(context["pubkeys"][ruser])["accounts"]

    governMod.param_change(context, keyChange="market.liquidity.bondPenaltyParameter", valChange="0.9")
    utils.pause_until_new_epoch()

    ordersMod.limit_order_submit(
        context,
        market=market,
        size=100,
        price=950,
        side="Buy",
        trader=ruser2,
        tforce="GTC",
    )

    # wait for general to empty to confirm slashing
    accountsMod.wait_for_balances_to_equal([ruser2], [0], type="General")
    post_change_lp1_bal = accountsMod.get_api_accounts(context["pubkeys"][ruser2])["accounts"]

    assert sum(int(b["balance"]) for b in pre_change_lp1_bal) == 9583615586326160505600
    assert sum(int(b["balance"]) for b in post_change_lp1_bal) == 6252540276935444550400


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

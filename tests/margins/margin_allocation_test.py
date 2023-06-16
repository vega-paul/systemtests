import pytest

from modules.acctsMod import accountsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from settings import *


@pytest.mark.full
@pytest.mark.mara
@pytest.mark.parametrize(
    "tif, duration",
    [
        ("GTC", None),
        ("GFN", None),
        ("GTT", 300),
    ],
)
def test_margin_changes_in_continuous_trading_for_pegged_orders(context, proposer, tif, duration):
    """
    Margin is correctly calculated for all pegged order types in continuous trading:
    Pegged GTT (0011-MARA-010)
    Pegged GTC (0011-MARA-011)
    Pegged GFN (0011-MARA-012)
    """

    asset = context["AssetID"]

    market_setup = governMod.Market(context, proposer)
    market_setup.propose(proposer)
    market = market_setup.id
    ordersMod.reset_market(context, market)

    traders = marketsTrading.traders(context, count=4, new_trader_set=True)
    tr1, tr2, tr3, tr4 = traders
    start_margin_balance = accountsMod.get_balances(traders, type="Margin", asset=asset, market=market)[0]
    assert start_margin_balance == 0, f"Start margin balances are: {start_margin_balance}"

    # place a pegged order and record margin
    peg_ref, peg_id = ordersMod.pegged_order_submit(
        context,
        market=market,
        size=1000,
        side="Buy",
        trader=tr1,
        pegRef="bestBidPrice",
        pegOffset=0,
        tforce=tif,
        expireInSecs=duration,
        confirm_order=True,
        confirm_status="Active",
    )

    margin_balance_tr1_after_order = accountsMod.wait_for_balance_not(
        start_margin_balance, trader=tr1, type="Margin", asset=asset, market=market, wait=10
    )

    ordersMod.amend_order(context, market, tr1, peg_id, sizeDelta=-999)
    successful_attempt = accountsMod.wait_for_balance_not(
        margin_balance_tr1_after_order, trader=tr1, type="Margin", asset=asset, market=market, wait=10
    )


@pytest.mark.full
@pytest.mark.mara
@pytest.mark.parametrize("tif, duration", [("GTC", None), ("GFA", None), ("GTT", 300)])
def test_margin_changes_in_auction_mode_for_limit_orders(context, proposer, tif, duration):
    """
    Margin is correctly calculated for all order types in auction mode:
    Limit GTT (0011-MARA-013)
    Limit GTC (0011-MARA-014)
    Limit GFA (0011-MARA-015)
    """
    asset = context["AssetID"]
    # set a continuous market
    market_setup = governMod.Market(context, proposer)
    market_setup.propose(proposer)
    market = market_setup.id
    ordersMod.reset_market(context, market, keep_orders=True)
    # create a new trader
    tr1 = marketsTrading.traders(context, count=1, new_trader_set=True)[0]
    start_margin_balance = accountsMod.get_balances(
        [
            tr1,
        ],
        type="Margin",
        asset=asset,
        market=market,
    )[0]
    assert start_margin_balance == 0
    if tif == "GFA":
        # move to auction mode early for GFA orders, so we can place them
        ordersMod.reset_market(context, market, keep_orders=True, state_reqd="TRADING_MODE_MONITORING_AUCTION")

    # place an order to trigger some margin balance
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context, market=market, size=1, price=960, side="Buy", trader=tr1, tforce=tif, expireInSecs=duration
    )
    post_order_balance = accountsMod.wait_for_balance_not(
        start_margin_balance, tr1, type="Margin", asset=asset, market=market
    )
    # move to auction mode later for other order types
    if tif != "GFA":
        ordersMod.reset_market(context, market, keep_orders=True, state_reqd="TRADING_MODE_MONITORING_AUCTION")

    logging.info(f"\nMARKET DEPTH\n{marketsTrading.get_market_depth(market)}\n")
    logging.info(f"\nMARKET DETAILS\n{marketsTrading.get_market(market)}\n")
    # increase the order volume to trigger a margin balance change
    ordersMod.amend_order(context, market, tr1, ord_id_buy, sizeDelta=1000)

    post_amend_margin_balance = accountsMod.wait_for_balance_not(
        post_order_balance, tr1, type="Margin", asset=asset, market=market
    )

    ordersMod.amend_order(context, market, tr1, ord_id_buy, sizeDelta=-1000)

    # make sure the opposite doesn't happen: margin account balance is not decreased in auction mode
    with pytest.raises(AssertionError, match="Balances for traders not unequal to comparison balances."):
        post_second_amend_margin_balance = accountsMod.wait_for_balance_not(
            post_amend_margin_balance, tr1, type="Margin", asset=asset, market=market
        )

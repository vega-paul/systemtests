import logging
import time

import pytest

import settings
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.spotMod import spotMod
from modules.utils import utils
from modules.oraclesMod import oracleMod
from modules.networkMod import networkMod
from modules.lpMod.liqProvMod import LiquidityProvider

pytestmark = [pytest.mark.full, pytest.mark.market_states]


def test_propose_state_change_no_price(market, proposer):
    """
    A governance proposal to close a market which doesn't specify the final settlement price gets rejected by the
    markets which require it (non-spot). (0028-GOVE-108)
    """
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Terminate", submit_price=False)
    proposal_state_update.propose(proposer, state="Failed", proposal_exception_expected=True)
    assert (
        "missing settlement price for governance initiated futures market termination"
        in proposal_state_update.error_details
    )
    marketsTrading.wait_for_market_state(market, expected_state="STATE_ACTIVE")


def test_suspended_market_no_trades(context, market, proposer):
    """
    0028-GOVE-116
    A market suspended by the governance vote does not allow trade generation or margin account balance reduction
    """

    # suspend the market
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Suspend", submit_price=False)
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_state(market, "STATE_SUSPENDED_VIA_GOVERNANCE")
    marketsTrading.market_check(market, "TRADING_MODE_SUSPENDED_VIA_GOVERNANCE")

    # place an order, check for non-zero margin balance
    traders = marketsTrading.traders(context, count=2, new_trader_set=True)
    order_ref1, order_id1 = ordersMod.limit_order_submit(
        context, market=market, size=20, price=960, side="Buy", trader=traders[0], tforce="GTC"
    )
    margin_balance = accountsMod.wait_for_balance_not(0, traders[0], type="Margin", market=market)

    # amend order to reduce the size, check no margin is released
    ordersMod.amend_order(context, market, traders[0], order_id1, sizeDelta=-10)
    accountsMod.wait_for_balances_to_equal([traders[0]], [margin_balance], type="Margin", market=market)

    # now place a matching order but check it doesn't trade
    order_ref2, order_id2 = ordersMod.limit_order_submit(
        context, market=market, size=10, price=960, side="Sell", trader=traders[1], tforce="GTC"
    )
    marketsTrading.get_trade_for_orders([(order_ref1, order_id1), (order_ref2, order_id2)], expected_orders=False)

    # now resume the market
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Resume", submit_price=False)
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_state(market, expected_state="STATE_ACTIVE", wait_timeout=10)
    marketsTrading.market_check(market, "TRADING_MODE_CONTINUOUS")

    # and check that the orders are uncrossed
    marketsTrading.wait_for_trade(marketId=market, ord1=order_id1, ord2=order_id2)


@pytest.mark.parametrize(
    "market_type",
    ["market"],
)
def test_handle_earlier_enacted_proposal(market_type, proposer, traders, request):
    """
    When there's already been a market closure governance proposal successfully voted in for a given market, but not
    yet enacted it is still possible to submit additional market closure governance proposals for that market. If
    another market closure governance proposal gets voted it and it has an earlier enactment time then it's the final
    settlement price of that proposal which gets used. (0028-GOVE-110)
    """
    market = request.getfixturevalue(market_type)
    proposal_state_update = governMod.UpdateMarketStateProposal(
        market, update_type="Terminate", enactTimeOffSec=30, settle_price=100, submit_price=market_type == "market"
    )
    proposal_state_update.propose(proposer, state="Passed")
    proposal_state_update2 = governMod.UpdateMarketStateProposal(
        market, update_type="Terminate", settle_price=1000, submit_price=market_type == "market"
    )
    proposal_state_update2.propose(proposer)
    governMod.wait_for_proposal_state(proposal_state_update.id, state="STATE_FAILED", wait=30)

    # check settlement at the enacted proposal price

    md = marketsTrading.get_market_data(market)
    assert (
        int(md["lastTradedPrice"]) == proposal_state_update2.settle_price
        if market_type == "market"
        else md["lastTradedPrice"]
    )
    assert md["marketState"] == "STATE_CLOSED"


@pytest.mark.parametrize(
    "market_type",
    ["market"],
)
def test_enact_closed_no_effect(market_type, proposer, traders, request):
    """
    Attempt to enact a market closure proposal on a closed market has no effect (0028-GOVE-111)
    """

    market = request.getfixturevalue(market_type)
    proposal_state_update = governMod.UpdateMarketStateProposal(
        market, update_type="Terminate", settle_price=1000, submit_price=market_type == "market"
    )
    proposal_state_update.propose(proposer)
    proposal_state_update = governMod.UpdateMarketStateProposal(
        market, update_type="Terminate", settle_price=1000, submit_price=market_type == "market"
    )
    proposal_state_update.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert proposal_state_update.rejection_reason == "PROPOSAL_ERROR_INVALID_MARKET"


@pytest.mark.parametrize(
    "market_type",
    ["market"],
)
def test_suspend_to_vote_then_resume(market_type, proposer, traders, request):
    """
    Governance vote to suspend a market that's currently in continuous trading mode puts it into auction mode at vote
    enactment time. The only way to put the market back into continuous trading mode is with a successful governance
    vote to resume the market. (0028-GOVE-113)
    """
    market = request.getfixturevalue(market_type)
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Suspend", submit_price=False)
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_state(market, "STATE_SUSPENDED_VIA_GOVERNANCE")
    marketsTrading.market_check(market, "TRADING_MODE_SUSPENDED_VIA_GOVERNANCE")

    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Resume")
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_state(market, expected_state="STATE_ACTIVE", wait_timeout=10)
    marketsTrading.market_check(market, "TRADING_MODE_CONTINUOUS")

    # further resume proposals fail and have no effect on states
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Resume")
    proposal_state_update.propose(proposer, state="Failed", proposal_exception_expected=True)
    marketsTrading.wait_for_market_state(market, expected_state="STATE_ACTIVE", wait_timeout=10)
    marketsTrading.market_check(market, "TRADING_MODE_CONTINUOUS")


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/9161")
@pytest.mark.parametrize(
    "market_type",
    ["market"],
)
def test_suspend_already_auction(market_type, proposer, traders, spot_traders):
    """
    Governance vote to suspend a market that's currently in auction trading mode keeps it in auction mode at vote
    enactment time. Even if the trigger that originally put the market into auction mode is no longer violated the
    market must remain in auction. (0028-GOVE-114)

    Resuming a market with other auction triggers active does not put it out of auction until those triggers allow to
    do so. 0028-GOVE-115

    """

    # Move market state to auction
    if market_type == "market":
        market = governMod.market(
            settings.context,
            reset=True,
            price_monitoring_triggers={"horizon": 1, "probability": "0.99", "auctionExtension": 10},
        )

        # submit order outside price mon boundary to force auction
        ordersMod.limit_order_submit(
            settings.context,
            market=market,
            size=1,
            price=5000,
            side="Buy",
            trader=traders[0],
            tforce="GTC",
        )
        marketsTrading.market_check(marketId=market, reqd_state="TRADING_MODE_MONITORING_AUCTION")
    else:
        spot_proposal = spotMod.SpotMarketProposal(
            price_mon_triggers={"horizon": 1, "probability": "0.99", "auctionExtension": 10}
        )
        spot_proposal.propose(proposer)
        market = spotMod.SpotMarket.from_proposal(spot_proposal)
        market.reset_market()

        # submit order outside price mon boundary to force auction
        ordersMod.limit_order_submit(
            settings.context,
            market=market.id,
            size=1,
            price=5000,
            side="Buy",
            trader=spot_traders[0],
            tforce="GTC",
        )
        marketsTrading.market_check(marketId=market.id, reqd_state="TRADING_MODE_MONITORING_AUCTION")

    # market proposal to suspend
    proposal_state_update = governMod.UpdateMarketStateProposal(
        market, update_type="Suspend", enactTimeOffSec=settings.PROPOSAL_BASE_TIME + 15, submit_price=False
    )
    proposal_state_update.propose(proposer)

    # wait full 10s to ensure we stay suspended
    marketsTrading.wait_for_market_state(market, "STATE_SUSPENDED", wait_timeout=True)

    # check bounds are removed proving that we are held in auction because of proposal to suspend
    marketsTrading.check_price_mon_bounds_state(market, has_bounds=False)
    assert marketsTrading.get_market_data(market, marketData="marketTradingMode") == "TRADING_MODE_MONITORING_AUCTION"

    # Resuming a market with other auction triggers active does not put it out of
    # auction until those triggers allow to do so
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Resume")
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_state(market, "STATE_SUSPENDED", wait_timeout=True)

    # Add orders needed to reach no open positions on the market
    order_profile_dict = [
        {"market": market, "size": 5, "price": 1001, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
        {"market": market, "size": 5, "price": 951, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
        {"market": market, "size": 5, "price": 900, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
        {"market": market, "size": 5, "price": 1200, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
        {"market": market, "size": 1, "price": 100, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
        {"market": market, "size": 1, "price": 100100, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
    ]
    utils.submit_to_pool(settings.context, ordersMod.limit_order_submit, order_profile_dict)

    marketsTrading.wait_for_market_state(market, "STATE_SUSPENDED", timeout=5, wait_timeout=True)


@pytest.mark.parametrize(
    "market_type",
    ["market"],
)
def test_enact_close_on_settled(market_type, proposer, request):
    """
    Enacting a market closure governance proposal on a market that is in a settled state has no effect.
    0028-GOVE-137
    """
    market = request.getfixturevalue(market_type)
    proposal_state_update = governMod.UpdateMarketStateProposal(
        market, update_type="Terminate", settle_price=1000, submit_price=market_type == "market"
    )
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_closed(market)

    # this should have no effect as already settled
    proposal_state_update = governMod.UpdateMarketStateProposal(
        market, update_type="Terminate", settle_price=1000, submit_price=market_type == "market"
    )
    proposal_state_update.propose(proposer, "Failed", proposal_exception_expected=True)
    marketsTrading.wait_for_market_closed(market)


@pytest.mark.parametrize(
    "market_type",
    ["market"],
)
def test_use_correct_settled_price(market_type, proposer, traders, request):
    """
    Enacting a market closure governance proposal on a market that is not in a settled state always uses the price
     supplied with the proposal for final settlement, even when the oracle settlement price is available at that time..
     0028-GOVE-138
    """

    _market = request.getfixturevalue(market_type)
    # submit multiple proposals and ensure settle price from first one enacted is used
    enact_time = int(time.time() + 10)
    market_profile = [
        {
            "market_id": _market,
            "proposer": proposer,
            "update_type": "Terminate",
            "settle_price": 101,
            "proposal_exception_expected": True,
            "enact_time": enact_time,
        },
        {
            "market_id": _market,
            "proposer": proposer,
            "update_type": "Terminate",
            "settle_price": 102,
            "proposal_exception_expected": True,
            "enact_time": enact_time,
            "submit_price": market_type == "market",
        },
        {
            "market_id": _market,
            "proposer": proposer,
            "update_type": "Terminate",
            "settle_price": 103,
            "proposal_exception_expected": True,
            "enact_time": enact_time,
            "submit_price": market_type == "market",
        },
    ]
    pool = utils.return_pool(workers=3)
    pool_wallet_response = utils.submit_to_pool(
        settings.context,
        governMod.just_propose_state,
        market_profile,
        pool=pool,
        send_context=False,
    )
    assert len(pool_wallet_response) == 3, f"Not all proposal responses were returned {pool_wallet_response}"

    # get events for new_proposer and ensure earliest block-seq is enacted state
    sorted_rows_by_block_seq = sorted(pool_wallet_response, key=lambda d: d["id"])
    first_proposal = sorted_rows_by_block_seq[0]
    assert first_proposal["proposal"]["state"] == "STATE_ENACTED"

    md = marketsTrading.get_market_data(_market)
    assert (
        md["lastTradedPrice"] == first_proposal["proposal"]["terms"]["updateMarketState"]["changes"]["price"]
        if market_type == "market"
        else md["lastTradedPrice"]
    )
    assert md["marketState"] == "STATE_CLOSED"

    if market_type == "market":
        # for markets oracles only - ensure oracle settlement trx has no effect
        datasource_pubkey = settings.context["pubkeys"][traders[0]]
        data_sources = oracleMod.DataSource()
        data_sources.external_term_spec(public_key=datasource_pubkey)
        data_sources.external_settle_spec(
            public_key=datasource_pubkey,
            filter_value="100",
            filter_condition="GtThan",
        )
        _market2 = governMod.Market(settings.context, proposer)
        _market2.propose(proposer)
        ordersMod.reset_market(settings.context, _market2.id)

        proposal_state_update = governMod.UpdateMarketStateProposal(
            _market2.id, update_type="Terminate", settle_price=1000, submit_price=market_type == "market"
        )
        proposal_state_update.propose(proposer)
        marketsTrading.wait_for_market_closed(_market2.id)

        # send oracle -> should be ignored -> already settled

        data_sources.send_message(
            message={data_sources.settle_key_name: str(101)},
            error="the network could not process the transaction: no one listens to the public keys that signed this oracle data (ABCI code 70)",
        )

        md = marketsTrading.get_market_data(_market2.id)
        assert (
            int(md["lastTradedPrice"]) == proposal_state_update.settle_price
            if market_type == "market"
            else md["lastTradedPrice"]
        )
        assert md["marketState"] == "STATE_CLOSED"


@pytest.mark.parametrize(
    "market_type",
    ["market"],
)
def test_terminate_markets(market_type, proposer, request):
    """
    Successful enactment of a market closure proposal changes the state of the market to closed. (0028-GOVE-139)
    """

    market = request.getfixturevalue(market_type)
    proposal_state_update = governMod.UpdateMarketStateProposal(
        market, update_type="Terminate", settle_price=1000, submit_price=market_type == "market"
    )
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_closed(market)

    # terminate when suspended
    if market_type == "market":
        market = governMod.market(settings.context, reset=True, create_new=True)

    else:
        spot_proposal = spotMod.SpotMarketProposal()
        spot_proposal.propose(proposer)
        market = spotMod.SpotMarket.from_proposal(spot_proposal)
        market.reset_market()
        market = market.id

    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Suspend", submit_price=False)
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_suspended(market)

    proposal_state_update = governMod.UpdateMarketStateProposal(
        market, update_type="Terminate", settle_price=1000, submit_price=market_type == "market"
    )
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_closed(market)


def test_terminate_future_market_no_price(market, proposer):
    """
    A governance proposal to close a market which doesn't specify the final settlement price gets rejected by the
    markets which require it (non-spot). (0028-GOVE-108)
    """
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Terminate", submit_price=False)
    proposal_state_update.propose(proposer, proposal_exception_expected=True)
    assert (
        proposal_state_update.error_details
        == "missing settlement price for governance initiated futures market termination"
    )


@pytest.mark.parametrize(
    "market_type, settle_price",
    [("market", 500), ("market", 1010)],
)
def test_auction_uncrosses_at_termination_settle_price(market_type, settle_price, proposer, traders, spot_traders):
    """
    Enacting a market closure governance proposal on a market which is in auction (of any type except the opening
    auction) uncrosses that auction at the current uncrossing price, generates the trades and then proceeds to close it
     using the final price (if applicable to the market type). (0028-GOVE-136)
    """

    traders = marketsTrading.traders(
        settings.context,
        count=2,
        deposit=None,
        update_balance=False,
        asset_to_deposit="AssetID",
        deposit_amount=100_000_000,
        trader_type="test_traders",
        new_trader_set=True,
    )
    # Move market state to auction
    if market_type == "market":
        market = governMod.market(
            settings.context,
            create_new=True,
            continuous=False,
        )
        ordersMod.reset_market(settings.context, market=market, state_reqd="TRADING_MODE_MONITORING_AUCTION")
        market_settlement_asset = marketsTrading.get_product(market)["settlementAsset"]
        starting_balances = accountsMod.get_balances(traders, asset=market_settlement_asset)

        # orders for settlement<trade price
        r1, i1 = ordersMod.limit_order_submit(
            settings.context,
            market=market,
            size=5,
            price=1000,
            side="Buy",
            trader=traders[0],
            tforce="GTC",
        )
        r2, i2 = ordersMod.limit_order_submit(
            settings.context,
            market=market,
            size=5,
            price=1000,
            side="Sell",
            trader=traders[1],
            tforce="GTC",
            confirm_order=True,
        )

        marketsTrading.market_check(marketId=market, reqd_state="TRADING_MODE_MONITORING_AUCTION")

    else:
        spot_proposal = spotMod.SpotMarketProposal(
            price_mon_triggers={"horizon": 5, "auctionExtension": 10, "probability": "0.95"}
        )
        spot_proposal.propose(proposer)
        market = spotMod.SpotMarket.from_proposal(spot_proposal)
        market.reset_market()
        priced = 5000
        # submit order outside price mon boundary to force auction
        _, _ = ordersMod.limit_order_submit(
            settings.context,
            market=market.id,
            side="Buy",
            price=priced,
            trader=spot_traders[0],
            tforce="GTC",
        )
        _, gtc_match_id = ordersMod.limit_order_submit(
            settings.context, market=market.id, side="Sell", price=priced, trader=spot_traders[1], tforce="GTC"
        )
        marketsTrading.wait_for_market_state(market.id, "STATE_SUSPENDED")

        priced = 987
        _, _ = ordersMod.limit_order_submit(
            settings.context,
            market=market.id,
            side="Buy",
            price=priced,
            trader=spot_traders[0],
            tforce="GTC",
        )
        _, gtc_match_id = ordersMod.limit_order_submit(
            settings.context, market=market.id, side="Sell", price=priced, trader=spot_traders[1], tforce="GTC"
        )

        market = market.id

    # now terminate - proceeds to close it using the final price - n/a for spot markets

    proposal_state_update = governMod.UpdateMarketStateProposal(
        market,
        update_type="Terminate",
        settle_price=int(settle_price),
        submit_price=market_type == "market",
        already_scaled=False,
    )
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_closed(market)

    trade = marketsTrading.wait_for_trade(marketId=market, ord1=i1, ord2=i2, wait_time=10, return_trade=True)
    # calculate trade outcomes, scale values and convert to int
    assert trade["buyerFee"]["infrastructureFee"] == trade["sellerFee"]["infrastructureFee"]
    seller_pay_fees = 0
    seller_pay_maker = 0
    trade_size = int(int(trade["size"]) / (10**5))
    trade_price = int(int(trade["price"]) / (10**5))
    settlement_price = int(settle_price)
    infra_fees = int(trade["buyerFee"]["infrastructureFee"]) / (10**18)
    base_price_diff = abs(trade_price - settlement_price)

    if settlement_price > trade_price:
        buy_side_diff = ((base_price_diff * trade_size) + seller_pay_maker) - infra_fees
        sell_side_diff = ((base_price_diff * trade_size) - seller_pay_fees) + infra_fees
    else:
        buy_side_diff = ((base_price_diff * trade_size) + seller_pay_maker) + infra_fees
        sell_side_diff = ((base_price_diff * trade_size) - seller_pay_fees) - infra_fees

    buy_side_diff = astsMod.scale_to_asset_decimal_places(asset=market_settlement_asset, amount=buy_side_diff)
    sell_side_diff = astsMod.scale_to_asset_decimal_places(asset=market_settlement_asset, amount=sell_side_diff)

    if settlement_price > trade_price:
        accountsMod.check_account_balances(
            traders, starting_balances, [+buy_side_diff, -sell_side_diff], wait=30, asset=market_settlement_asset
        )
    else:
        accountsMod.check_account_balances(
            traders, starting_balances, [-buy_side_diff, +sell_side_diff], wait=30, asset=market_settlement_asset
        )


@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_gov_suspend_market_with_shared_eth_oracles(proposer):
    """
    Oracle data sources shared between multiple markets are not deactivated if one of the markets sharing the oracle
    data sources is terminated and settled using governance proposals. Now the status of the data sources should still
    be ACTIVE as Market2 is still using them. (0028-GOVE-152)
    """
    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec(eth_call_trigger_every=5, eth_block_trigger_time_increment=1)
    data_sources.ethereum_settle_spec(filter_value="100", eth_block_trigger_time_increment=1)

    _market1 = governMod.Market(settings.context, proposer, data_sources=data_sources)
    _market1.propose(proposer)
    ordersMod.reset_market(settings.context, _market1.id)
    termination_ds_1, settlement_ds_1 = networkMod.get_data_sources(_market1.id)
    assert termination_ds_1["status"] == "STATUS_ACTIVE"
    assert settlement_ds_1["status"] == "STATUS_ACTIVE"

    # Create another with exactly the same data sources

    _market2 = governMod.Market(settings.context, proposer, data_sources=data_sources)
    _market2.propose(proposer)
    ordersMod.reset_market(settings.context, _market2.id)
    termination_ds_2, settlement_ds_2 = networkMod.get_data_sources(_market2.id)
    assert termination_ds_2["status"] == "STATUS_ACTIVE"
    assert settlement_ds_2["status"] == "STATUS_ACTIVE"

    # The termination spec ID for both the markets should be the same
    assert (
        termination_ds_1["id"] == termination_ds_2["id"]
    ), f"Termination data source spec ID do not match {termination_ds_1['id']} vs {termination_ds_2['id']} "
    # And the settlement spec ID for both the markets should be the same
    assert (
        settlement_ds_1["id"] == settlement_ds_2["id"]
    ), f"Settlement data source spec ID for both markets are the same {settlement_ds_1['id']} and {settlement_ds_2['id']}"

    # Now Settle market1 via market governance
    proposal_state_update = governMod.UpdateMarketStateProposal(_market1.id, update_type="Terminate", settle_price=1000)
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_closed(_market1.id)

    # Now check the status of the data sources attached to the market - they should be ACTIVE
    termination_ds, settlement_ds = networkMod.get_data_sources(_market1.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # Once again check the status of the data sources attached to the market2
    termination_ds, settlement_ds = networkMod.get_data_sources(_market2.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # And market2 is still ACTIVE
    marketsTrading.wait_for_market_state(market_id=_market2.id, expected_state="STATE_ACTIVE", wait_timeout=True)

    # Now , terminate and settle the market2
    data_sources.eth_send_termination_value(True)
    marketsTrading.wait_for_market_terminated(_market2.id)

    settle_price = 130
    data_sources.eth_send_settlement_data(price=settle_price)

    marketsTrading.wait_for_market_settled(_market2.id)
    marketsTrading.wait_for_oracle_spec_deactivation(_market2.id, including_settlement=True)


@pytest.mark.future
@pytest.mark.ethereum_oracles
def test_gov_resumed_market_can_be_terminated_settled_using_eth_oracles(proposer):
    """
    Ensure that when a market is suspended and then resumed via a governance proposal we can still terminate and settle
    the market using ethereum oracle. (0028-GOVE-153)
    """
    # Create a new market using eth oracles for termination and settlement
    data_sources = oracleMod.DataSource()
    data_sources.ethereum_term_spec()
    data_sources.ethereum_settle_spec(filter_value="15")

    market = governMod.Market(settings.context, proposer, data_sources=data_sources)
    market.propose(proposer)
    ordersMod.reset_market(settings.context, market.id)

    # Check and make sure the data sources are ACTIVE
    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # Now suspend the market
    proposal_state_update = governMod.UpdateMarketStateProposal(market.id, update_type="Suspend", submit_price=False)
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_state(market.id, "STATE_SUSPENDED_VIA_GOVERNANCE")
    marketsTrading.market_check(market.id, "TRADING_MODE_SUSPENDED_VIA_GOVERNANCE")

    # Once again check the status of the data sources attached to the market - they should be ACTIVE
    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # Now resume the market via market governance
    proposal_state_update = governMod.UpdateMarketStateProposal(market.id, update_type="Resume")
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_state(market.id, expected_state="STATE_ACTIVE", wait_timeout=10)
    marketsTrading.market_check(market.id, "TRADING_MODE_CONTINUOUS")

    # Once again check the status of the data sources attached to the market
    termination_ds, settlement_ds = networkMod.get_data_sources(market.id)
    assert termination_ds["status"] == "STATUS_ACTIVE"
    assert settlement_ds["status"] == "STATUS_ACTIVE"

    # Now , terminate and settle the market
    data_sources.eth_send_termination_value(True)
    marketsTrading.wait_for_market_terminated(market.id)

    settle_price = 30
    data_sources.eth_send_settlement_data(price=settle_price)

    marketsTrading.wait_for_market_settled(market.id)
    marketsTrading.wait_for_oracle_spec_deactivation(market.id, including_settlement=True)


def test_close_market_in_open_auction(proposer, opening_auction_future_market, traders):
    """
    Enacting a market closure governance proposal on a market which is in opening auction closes it immediately without
    generating any trades. (0028-GOVE-135)
    """
    market_id = opening_auction_future_market.id

    # generate some orders
    governMod.param_change(settings.context, keyChange="market.auction.minimumDuration", valChange="1m")
    marketsTrading.market_check(market_id, "TRADING_MODE_OPENING_AUCTION")

    oref1, oid1 = ordersMod.limit_order_submit(
        settings.context,
        market=market_id,
        size=1,
        price=1000,
        side="Buy",
        trader=traders[0],
        tforce="GFA",
    )

    oref2, oid2 = ordersMod.limit_order_submit(
        settings.context,
        market=market_id,
        size=1,
        price=1000,
        side="Sell",
        trader=traders[1],
        tforce="GFA",
    )

    marketsTrading.market_check(market_id, "TRADING_MODE_OPENING_AUCTION")

    ordersMod.wait_for_order_status(oref2, status="STATUS_ACTIVE")
    ordersMod.wait_for_order_status(oref1, status="STATUS_ACTIVE")

    proposal_state_update = governMod.UpdateMarketStateProposal(market_id, update_type="Terminate", submit_price=1000)

    marketsTrading.market_check(market_id, "TRADING_MODE_OPENING_AUCTION")
    proposal_state_update.propose(proposer)

    marketsTrading.wait_for_market_state(market_id, expected_state="STATE_CANCELLED")

    ordersMod.wait_for_order_status(oref2, status="STATUS_CANCELLED")
    ordersMod.wait_for_order_status(oref1, status="STATUS_CANCELLED")

    # ensure GFAs do not trade
    marketsTrading.GetTradesForMarket(market_id, expected_count=0)


def test_els_required_to_propose(context, market, proposer):
    """
    0028-GOVE-117
    Verify that a party with 0 balance of the governance token, but with sufficient ELS
    can submit a market change proposal successfully.
    """

    # make an LP who will not have enough VEGA tokens to vote but will have enough ELS
    stake_holder_profiles = [("below_min_update_market", 1, governMod.minimum_proposer_stake("UpdateMarket") - 1)]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles, deposit=False)

    els_proposer = context["below_min_update_market"][0][0]
    els_proposer_pk = context["below_min_update_market"][0][1]
    astsMod.deposit_asset(context, trader_id=els_proposer, asset_id=context["AssetID"], amount=500000)

    liq_prov = LiquidityProvider(
        market_id=market,
        asset_id=context["AssetID"],
        sla_provider=els_proposer,
        commit_amount=200000,
        fee=0.01,
    )
    liq_prov.new_provision()
    liq_prov.wait_for_lp_state(state_reqd="STATUS_ACTIVE")
    assert float(marketsTrading.get_party_els(market, els_proposer_pk)) < 1.0

    # set the network parameter such that the els_proposer has insufficient ELS and goverance tokens to propose
    governMod.param_change(context, "governance.proposal.updateMarket.minProposerEquityLikeShare", "1")
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Terminate", submit_price=1000)
    proposal_state_update.propose(els_proposer, state="Rejected", proposal_exception_expected=True)
    assert proposal_state_update.rejection_reason == "PROPOSAL_ERROR_INSUFFICIENT_TOKENS"

    # now lets relax the ELS requirement and propose again, it should now work
    governMod.param_change(context, "governance.proposal.updateMarket.minProposerEquityLikeShare", "0.1")
    assert float(marketsTrading.get_party_els(market, els_proposer_pk)) > 0.1
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Terminate", submit_price=1000)
    proposal_state_update.propose(els_proposer, voter_profile=[proposer], vote_profile=["Y"])
    marketsTrading.wait_for_market_state(market, expected_state="STATE_CLOSED")

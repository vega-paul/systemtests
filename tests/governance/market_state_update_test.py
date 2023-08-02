import logging
import time

import pytest

import settings
import tests.conftest
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import wait_for_trade
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.spotMod import spotMod
from modules.utils import utils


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


@pytest.mark.parametrize(
    "market_type",
    ["market", "spot_market"],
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
        market, update_type="Terminate", enactTimeOffset=30, settle_price=100, submit_price=market_type == "market"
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
        md["lastTradedPrice"] == proposal_state_update2.settle_price
        if market_type == "market"
        else md["lastTradedPrice"]
    )
    assert md["marketState"] == "STATE_CLOSED"


@pytest.mark.parametrize(
    "market_type",
    ["market", "spot_market"],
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
    ["market", "spot_market"],
)
def test_suspend_to_vote_then_resume(market_type, proposer, traders, request):
    """
    Governance vote to suspend a market that's currently in continuous trading mode puts it into auction mode at vote
    enactment time. The only way to put the market back into continuous trading mode is with a successful governance
    vote to resume the market. (0028-GOVE-113)
    """
    market = request.getfixturevalue(market_type)
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Suspend")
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


@pytest.mark.parametrize(
    "market_type",
    ["market", "spot_market"],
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
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Suspend")
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_state(market, "STATE_SUSPENDED")
    assert marketsTrading.get_market_data(market, marketData="marketTradingMode") == "TRADING_MODE_MONITORING_AUCTION"

    # attempt to take market to continuous  - should stay pending

    if market_type == "market":
        # submit buys, market should stay in opening auction
        order_profile_dict = [
            {"market": market, "size": 1, "price": 960, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
            {"market": market, "size": 1, "price": 1000, "side": "Buy", "trader": traders[0], "tforce": "GTC"},
            {"market": market, "size": 1, "price": 1000, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
            {"market": market, "size": 1, "price": 1200, "side": "Sell", "trader": traders[1], "tforce": "GTC"},
        ]
        ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    else:
        order_profile_dict = [
            {
                "market": market,
                "size": 1,
                "price": 950,
                "side": "Buy",
                "trader": spot_traders[0],
                "tforce": "GTC",
            },
            {
                "market": market,
                "size": 1,
                "price": 950,
                "side": "Sell",
                "trader": spot_traders[1],
                "tforce": "GTC",
            },
        ]

        utils.submit_to_pool(settings.context, ordersMod.limit_order_submit, order_profile_dict)
    marketsTrading.wait_for_market_state(market, "STATE_SUSPENDED", timeout=5, wait_timeout=True)

    # Resuming a market with other auction triggers active does not put it out of auction until those triggers allow to
    # do so
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Resume")
    proposal_state_update.propose(proposer)

    marketsTrading.wait_for_market_state(market, "STATE_ACTIVE", timeout=5, wait_timeout=True)


@pytest.mark.parametrize(
    "market_type",
    ["market", "spot_market"],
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
    ["market", "spot_market"],
)
def test_use_correct_settled_price(market_type, proposer, request):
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
            "submit_price": market_type == "market",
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
        _market2 = governMod.Market(settings.context, proposer)
        _market2.propose(proposer)
        ordersMod.reset_market(settings.context, _market2.id)

        proposal_state_update = governMod.UpdateMarketStateProposal(
            _market2.id, update_type="Terminate", settle_price=1000, submit_price=market_type == "market"
        )
        proposal_state_update.propose(proposer)
        marketsTrading.wait_for_market_closed(_market2.id)

        # send oracle -> should be ignored -> already settled

        _market2.oracle.send_message(
            message={_market2.oracle.settle_key_name: str(10)},
            error="the network could not process the transaction: no one listens to the public keys that signed this oracle data (ABCI code 70)",
        )

        md = marketsTrading.get_market_data(_market2.id)
        assert (
            md["lastTradedPrice"] == proposal_state_update.settle_price
            if market_type == "market"
            else md["lastTradedPrice"]
        )
        assert md["marketState"] == "STATE_CLOSED"


@pytest.mark.parametrize(
    "market_type",
    ["market", "spot_market"],
)
def test_(market_type, proposer, request):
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

    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Suspend")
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
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_state(market, expected_state="STATE_CLOSED")


@pytest.mark.parametrize(
    "market_type",
    ["market", "spot_market"],
)
def test_auction_uncrosses_at_termination_settle_price(market_type, proposer, traders, spot_traders):
    """
    Enacting a market closure governance proposal on a market which is in auction (of any type except the opening
    auction) uncrosses that auction at the current uncrossing price, generates the trades and then proceeds to close it
     using the final price (if applicable to the market type). (0028-GOVE-136)
    """
    # Move market state to auction
    if market_type == "market":
        market = governMod.market(
            settings.context,
            reset=True,
            create_new=True,
            price_monitoring_triggers={"horizon": 1, "probability": "0.99", "auctionExtension": 100},
        )
        # submit order outside price mon boundary to force auction

        order_profile_dict = [
            {
                "market": market,
                "size": 1,
                "price": 1300,
                "side": "Buy",
                "trader": traders[0],
                "tforce": "GTC",
            },
            {
                "market": market,
                "size": 1,
                "price": 1300,
                "side": "Sell",
                "trader": traders[1],
                "tforce": "GTC",
            },
        ]
        order_list = utils.submit_to_pool(settings.context, ordersMod.limit_order_submit, order_profile_dict)
        marketsTrading.market_check(marketId=market, reqd_state="TRADING_MODE_MONITORING_AUCTION")
        indicative_price = (1300 + 1300) / 2 * 100000
    else:
        spot_proposal = spotMod.SpotMarketProposal(
            price_mon_triggers={"horizon": 1, "probability": "0.99", "auctionExtension": 10}
        )
        spot_proposal.propose(proposer)
        market = spotMod.SpotMarket.from_proposal(spot_proposal)
        market.reset_market()

        # submit orders to cross outside price mon boundary to force auction
        ordersMod.limit_order_submit(
            settings.context,
            market=market.id,
            size=1,
            price=5000,
            side="Buy",
            trader=spot_traders[0],
            tforce="GTC",
        )
        ordersMod.limit_order_submit(
            settings.context,
            market=market.id,
            size=1,
            price=5000,
            side="Sell",
            trader=spot_traders[1],
            tforce="GTC",
        )
        marketsTrading.market_check(marketId=market.id, reqd_state="TRADING_MODE_MONITORING_AUCTION")
        # submit orders to uncross on termination
        buy_price = sell_price = 950
        order_profile_dict = [
            {
                "market": market.id,
                "size": 1,
                "price": buy_price,
                "side": "Buy",
                "trader": spot_traders[0],
                "tforce": "GTC",
            },
            {
                "market": market.id,
                "size": 1,
                "price": sell_price,
                "side": "Sell",
                "trader": spot_traders[1],
                "tforce": "GTC",
            },
        ]

        orders = utils.submit_to_pool(settings.context, ordersMod.limit_order_submit, order_profile_dict)
        marketsTrading.market_check(marketId=market.id, reqd_state="TRADING_MODE_MONITORING_AUCTION")
        indicative_price = (buy_price + sell_price) / 2 * 100000
        market = market.id
    # now terminate - proceeds to close it using the final price - n/a for spot markets

    proposal_state_update = governMod.UpdateMarketStateProposal(
        market, update_type="Terminate", settle_price=1000, submit_price=market_type == "market", already_scaled=False
    )
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_closed(market)

    trades = marketsTrading.get_trade_for_orders(order_list, expected_orders=True, wait_time=10)[0]
    assert trades["price"] == "13000000"
    md = marketsTrading.get_market_data(market)
    assert (
        md["lastTradedPrice"] == proposal_state_update.settle_price
        if market_type == "market"
        else md["lastTradedPrice"]
    )
    assert md["marketState"] == "STATE_CLOSED"
    assert md["markPrice"] == "1000"

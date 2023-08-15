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
        md["lastTradedPrice"] == proposal_state_update2.settle_price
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
    proposal_state_update = governMod.UpdateMarketStateProposal(market, update_type="Suspend", submit_price=False)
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
    assert proposal_state_update.error_details == "missing settlement price for governance initiated futures market termination"


@pytest.mark.parametrize(
    "market_type",
    ["market"],
)
def test_auction_uncrosses_at_termination_settle_price(market_type, proposer, traders):
    """
    Enacting a market closure governance proposal on a market which is in auction (of any type except the opening
    auction) uncrosses that auction at the current uncrossing price, generates the trades and then proceeds to close it
     using the final price (if applicable to the market type). (0028-GOVE-136)
    """
    # Move market state to auction
    if market_type == "market":
        traders = traders[:-3]
        market = governMod.market(
            settings.context,
            create_new=True,
            continuous=False,

        )
        ordersMod.reset_market(settings.context, market=market, state_reqd="TRADING_MODE_MONITORING_AUCTION")
        market_details = marketsTrading.get_market(marketId=market)
        market_settlement_asset = market_details["tradableInstrument"]["instrument"]["future"]["settlementAsset"]
        # buy_initial_balance, sell_initial_balance = accountsMod.get_balances(traders, asset=market_settlement_asset, type="General")
        starting_balances = accountsMod.get_balances(traders, asset=market_settlement_asset)
        # set expected values for fees, according to test defaults
        # maker_fee = 0
        # liq_fee = 300
        # infra_fee = 1
        # taker_fee = infra_fee + maker_fee + liq_fee
        #
        # # place matching orders that will generate a trade
        # ask = 1000
        # bid = 1000
        # settlement_data = 1000

        order1 = ordersMod.limit_order_submit(
            settings.context,
            market=market,
            size=5,
            price=1000,
            side="Buy",
            trader=traders[0],
            tforce="GTC",
        )
        order2ref, order2id = ordersMod.limit_order_submit(
            settings.context,
            market=market,
            size=5,
            price=1000,
            side="Sell",
            trader=traders[1],
            tforce="GTC",
            confirm_order=True,
        )

        # uncrossing_price=987
        # _, _ = ordersMod.limit_order_submit(
        #     settings.context,
        #     market=market,
        #     side="Buy",
        #     price=uncrossing_price,
        #     trader=traders[0],
        #     tforce="GTC",
        # )
        # _, gtc_match_id = ordersMod.limit_order_submit(
        #     settings.context, market=market, side="Sell", price=uncrossing_price, trader=traders[1], tforce="GTC"
        # )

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

        priced=987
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
        uncrossing_price = (5000 + 987) / 2
        market = market.id

    # now terminate - proceeds to close it using the final price - n/a for spot markets

    md = marketsTrading.get_market_data(market)

    proposal_state_update = governMod.UpdateMarketStateProposal(
        market, update_type="Terminate", settle_price=500, submit_price=market_type == "market", already_scaled=False
    )
    proposal_state_update.propose(proposer)
    marketsTrading.wait_for_market_closed(market)

    # calculate trade outcomes, scale values and convert to int
    seller_pay_fees = 150 + 50
    seller_pay_maker = 0
    trade_price = 1000
    settlement_price = 500
    buy_side_diff = (trade_price - settlement_price) + seller_pay_maker
    sell_side_diff = abs(settlement_price - trade_price) - seller_pay_fees - seller_pay_maker

    buy_side_diff = astsMod.scale_to_asset_decimal_places(asset=market_settlement_asset, amount=buy_side_diff)
    sell_side_diff = astsMod.scale_to_asset_decimal_places(asset=market_settlement_asset, amount=sell_side_diff)

    buy_end_balance, sell_end_balance = accountsMod.get_balances(traders, asset=market_settlement_asset,
                                                                         type="General")

    accountsMod.check_account_balances(traders, starting_balances, [-2480000000, +975000000], wait=30, asset=market_settlement_asset)


    accountsMod.check_account_balances(
        traders, [buy_initial_balance, sell_initial_balance], diff=[buy_side_diff, sell_side_diff], wait=30, asset=market_settlement_asset
    )

    # market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    # trade = next((t for t in market_trades if t["sellOrder"] == gtc_match_id), None)
    #
    # maker_fee = 0
    # liq_fee = 148.05 #int(trade["buyerFee"]["liquidityFee"])
    # infra_fee = 0.4935 # int(trade["buyerFee"]["infrastructureFee"])
    # settle_price = 1000 # int(proposal_state_update.settle_price)
    # taker_fee = infra_fee + maker_fee + liq_fee
    # buy_side_win = 1 * (maker_fee + settle_price - uncrossing_price)
    # sell_side_loss = 1 * (taker_fee + settle_price - uncrossing_price)
    # scaled_win = astsMod.scale_to_asset_decimal_places(asset=market_settlement_asset, amount=buy_side_win)
    # scaled_loss = astsMod.scale_to_asset_decimal_places(asset=market_settlement_asset, amount=sell_side_loss)
    #
    # assert trade["price"] == str(marketsTrading.apply_market_precision(market=market, price=uncrossing_price))
    #
    # marketsTrading.wait_for_market_state(market, expected_state="STATE_CLOSED")
    #
    # buy_final_balance, sell_final_balance = accountsMod.get_balances(traders, asset=market_settlement_asset, type="General")
    #
    # logging.info(f"{trade=}")
    # logging.info(f"{buy_side_win=} {scaled_win=}")
    # logging.info(f"{sell_side_loss=} {scaled_loss=}")
    # logging.info(f"starting_balances={buy_initial_balance=}")
    # logging.info(f"ending_balances={sell_final_balance=}")
    # logging.info(f"Expected final balance of buyer to be {buy_initial_balance} - {scaled_win}")
    # logging.info(f"Expected final balance of seller to be {sell_final_balance} - {scaled_loss}")
    #
    # assert sell_final_balance == sell_initial_balance - scaled_loss
    # assert buy_final_balance == buy_initial_balance - scaled_win
    #
    #
    # md = marketsTrading.get_market_data(market)
    # assert (
    #     md["lastTradedPrice"] == str(proposal_state_update.settle_price)
    #     if market_type == "market"
    #     else md["lastTradedPrice"]
    # )
    # assert md["marketState"] == "STATE_CLOSED"
    # assert md["markPrice"] == str(proposal_state_update.settle_price)

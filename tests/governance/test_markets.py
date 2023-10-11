import json
import logging
import time

import pytest

import grpc
from modules.acctsMod import accountsMod
import settings
from modules.assetsMod import astsMod
from modules.networkMod import networkMod
from modules.utils import utils
from modules.marketTrad import marketsTrading
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.govMod import governMod
from modules.govMod.governMod import Market, Asset
from modules.orderMod import ordersMod
from modules.rewardMod import rewardMod
from modules.vegacapsule.network import Network
from settings import busEventTypeDict, INVALID_TEST_ASSET_ID
from modules.apiMod import apiMod
from modules.lnlMod import lnlMod

from vega import (
    governance_pb2 as gov,
)


context = None


api = apiMod.get_api()


@pytest.fixture(scope="module", autouse=True)
def setup_market_proposals(context):
    """
    When calculating the participation rate of an auction,
    the participation rate of the votes takes in to account
    the total supply of the governance asset
    0028-GOVE-018
    """
    networkMod.stakeholders(context, ("valid_proposer", 1, governMod.token_threshold(type="Asset")))
    asset = Asset(decimals=12)
    asset.propose(context["valid_proposer"][0][0])
    context["asset_precision_12"] = asset.id
    marketsTrading.traders(
        context, 2, deposit=True, asset_to_deposit="asset_precision_12", trader_type="market_traders"
    )
    networkMod.stakeholders(
        context,
        ("valid_proposer", 1, governMod.token_threshold(type="Asset")),
        asset_to_deposit="asset_precision_12",
        force_new=True,
    )
    context["valid_proposer_traders"] = [x[0] for x in context["valid_proposer"]]
    return


@pytest.mark.markets
@pytest.mark.full
def test_NoInstrumentName(context):
    """
    Fails to create a proposal for a market where
    instrument name is not specified.
    """
    proposer = context["valid_proposer_traders"][0]
    market = Market(context, proposer, ins_name="", rmod_tau=0.324334, rmodp_mu=2, rmodp_sgm=2)
    market.propose(proposer, wallet_exception_expected=True)
    assert "proposal_submission.terms.change.new_market.changes.instrument.name" in market.wallet_response


@pytest.mark.markets
@pytest.mark.full
def test_NoInstrumentCode(context):
    """
    Ensure proposal declines if no instrument code submitted
    """
    proposer = context["valid_proposer_traders"][0]
    market = Market(context, proposer=proposer, ins_code="")
    market.propose(proposer, state="Declined", wallet_exception_expected=True)
    assert "proposal_submission.terms.change.new_market.changes.instrument.code" in market.wallet_response


@pytest.mark.markets
@pytest.mark.full
def test_product_no_settlement_asset(context):
    """
    A product of any type cannot be created without specifying at least one settlement asset (0051-PROD-001, 0051-PROD-007)
    """
    proposer = context["valid_proposer_traders"][0]
    market = Market(
        context,
        proposer=proposer,
        product="Future",
        assetId=None,
        auto_select_asset=False,
    )
    market.propose(proposer, state="Declined", wallet_exception_expected=True)
    assert (
        "proposal_submission.terms.change.new_market.changes.instrument.product.future.settlement_asset"
        in market.wallet_response
    )
    proposer = context["valid_proposer_traders"][0]
    market = Market(
        context,
        proposer=proposer,
        product="Perpetual",
        assetId=None,
        auto_select_asset=False,
    )
    market.propose(proposer, state="Declined", wallet_exception_expected=True)
    assert (
        "proposal_submission.terms.change.new_market.changes.instrument.product.perps.settlement_asset"
        in market.wallet_response
    )


@pytest.mark.markets
@pytest.mark.full
def test_cannot_update_settlement_asset():
    """
    0051-PROD-003
    It is not possible to change settlement asset via governance.
    """
    proto = gov.UpdateFutureProduct
    assert "settlement_asset" not in dir(proto)


@pytest.mark.markets
@pytest.mark.full
def test_product_invalid_settlement_asset(context, roll_epoch):
    """
    The settlement asset or assets must exist at the time when the product is created (0051-PROD-002)
    """
    proposer = context["valid_proposer_traders"][0]
    asset = governMod.Asset(name="asset_product_declined")
    asset.propose(proposer, state="Declined", no_vote=True)

    market = Market(context, proposer=proposer, assetId=asset.id, product="Future")
    market.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "assets is not enabled" in market.error_details
    assert "assets is not enabled" in market.tx_error
    # Set the asset id to some invalid value and use that asset as the settlement asset
    asset_id = INVALID_TEST_ASSET_ID
    market = Market(context, proposer=proposer, assetId=asset_id, product="Future")
    market.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "asset does not exist" in market.error_details
    assert "asset does not exist" in market.tx_error


@pytest.mark.markets
@pytest.mark.full
def test_perpetual_product_invalid_settlement_asset(context, roll_epoch):
    """
    The settlement asset or assets must exist at the time when the product is created (0051-PROD-008)
    """
    proposer = context["valid_proposer_traders"][0]
    asset = governMod.Asset(name="asset_product_declined")
    asset.propose(proposer, state="Declined", no_vote=True)

    market = Market(context, proposer=proposer, assetId=asset.id, product="Perpetual")
    market.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "assets is not enabled" in market.error_details
    assert "assets is not enabled" in market.tx_error
    # Set the asset id to some invalid value and use that asset as the settlement asset
    asset_id = INVALID_TEST_ASSET_ID
    market = Market(context, proposer=proposer, assetId=asset_id, product="Perpetual")
    market.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "asset does not exist" in market.error_details
    assert "asset does not exist" in market.tx_error


@pytest.mark.full
@pytest.mark.markets
def test_mkt_asset_diff_precision(context, roll_epoch):
    """
     As a user, I can propose a market with a different precision than its settlement asset
    This proposal is valid if the precision is NOT greater than the settlement asset (0070-MKTD-001)
    This proposal is NOT valid if the precision is greater than the settlement asset (0070-MKTD-002)
    """

    proposer = context["valid_proposer_traders"][0]
    market = Market(context, proposer, dec=19, assetId=context["asset_precision_12"])
    market.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert "market cannot have more decimal places than assets" in market.tx_error
    assert market.rejection_reason == "PROPOSAL_ERROR_TOO_MANY_MARKET_DECIMAL_PLACES"

    proposer = context["valid_proposer_traders"][0]
    market = Market(context, proposer, dec=5, assetId=context["asset_precision_12"])
    market.propose(proposer)


@pytest.mark.markets
def test_mkt_ord_events_precision(context):
    """
    As a user all orders placed (either directly or through LP)
    are shown in events with prices in market precision (0070-MKTD-003)
    """
    proposer = context["valid_proposer_traders"][0]
    market = Market(context, proposer, dec=5, pos_dec=5, assetId=context["asset_precision_12"])
    market.propose(proposer)
    ordersMod.reset_market(context, market.id, asset_to_use="asset_precision_12")
    tr1 = context["market_traders"][0]
    tr2 = context["market_traders"][1]
    size_array = [100000, 100000, 110000, 110000, 10000, 10000, 112390, 112390]
    prec_size_array = []
    for size in size_array:
        prec_size_array.append(marketsTrading.apply_position_precision(market=market.id, size=size))
    order_profile_dict = [
        {"market": market.id, "size": 1, "price": 1, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 1, "side": "Sell", "trader": tr2, "tforce": "GTC"},
        {"market": market.id, "size": 1.1, "price": 1.00001, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market.id, "size": 1.1, "price": 1.00001, "side": "Sell", "trader": tr2, "tforce": "GTC"},
        {"market": market.id, "size": 0.1, "price": 0.00001, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market.id, "size": 0.1, "price": 0.00001, "side": "Sell", "trader": tr1, "tforce": "GTC"},
        {"market": market.id, "size": 1.1239, "price": 1.1239, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market.id, "size": 1.1239, "price": 1.1239, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    worker_logs = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    event_orders = utils.scan_events(busEventTypeDict.get("Order")["Name"], marketId=market.id, OnlyFirstOrder=False)
    # check precision on all orders returned at various states
    order_sizes = {}
    for idx, worker in enumerate(worker_logs):
        order_id = worker[1]
        order_sizes[order_id] = size_array[idx]

    found = 0
    for event in event_orders:
        event_order = json.loads(event)
        event_order_id = event_order["order"]["id"]
        try:
            check_size = order_sizes[event_order_id]
        except KeyError:
            continue
        else:
            found += 1
            event_order_size = event_order["order"]["size"]
            assert int(event_order_size) == check_size
    if found < len(order_sizes):
        raise AssertionError("Couldnt confirm all order sizes in test - that is unexpected")


@pytest.mark.full
@pytest.mark.markets
@pytest.mark.markets_user_precision_prices
def test_user_precision_prices(context):
    """
    As a user I should see the market data prices using market precision. (0070-MKTD-005)
    """
    proposer = context["valid_proposer_traders"][0]
    market = Market(context, proposer, dec=5, pos_dec=5, assetId=context["asset_precision_12"])
    market.propose(proposer)
    ordersMod.reset_market(context, market.id, asset_to_use="asset_precision_12")
    tr1 = context["market_traders"][0]
    tr2 = context["market_traders"][1]

    price = 976
    size = 10
    order_profile_dict = [
        {"market": market.id, "price": price, "side": "Buy", "size": size, "trader": tr1, "tforce": "GTC"},
        {"market": market.id, "price": price, "side": "Sell", "size": size, "trader": tr2, "tforce": "GTC"},
    ]

    limit_results = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    order_data = ordersMod.Get_Order_ByRef(limit_results[1][0])

    pubkey_1 = context["pubkeys"][tr1]
    pubkey_2 = context["pubkeys"][tr2]
    evtBusTypeList = [busEventTypeDict.get("Trade")["Name"]]
    events = utils.scan_events(
        evts=evtBusTypeList,
        tmout=time.time() + 10,
        marketId=market.id,
        search_list=[pubkey_1, pubkey_2],
    )

    assert events is not None, f"Couldnt find trade using market {market.id} pubkey {pubkey_1} or {pubkey_2}"
    trade = json.loads(events[0])["trade"]
    assert trade["price"] == str(marketsTrading.apply_market_precision(market=market.id, price=price))
    assert trade["size"] == str(marketsTrading.apply_position_precision(market=market.id, size=size))

    # wait for certianty that market data has been updated before checking all prices/sizes
    marketsTrading.wait_for_market_data_update(
        market.id, "markPrice", str(marketsTrading.apply_market_precision(market=market.id, price=price))
    )
    md = marketsTrading.get_market_data(marketId=market.id)
    assert md["bestBidPrice"] == str(marketsTrading.apply_market_precision(market=market.id, price=900))
    assert md["bestBidVolume"] == str(marketsTrading.apply_position_precision(market=market.id, size=5))
    assert md["bestOfferPrice"] == str(marketsTrading.apply_market_precision(market=market.id, price=1200))
    assert md["bestOfferVolume"] == str(marketsTrading.apply_position_precision(market=market.id, size=5))
    assert md["bestStaticBidPrice"] == str(marketsTrading.apply_market_precision(market=market.id, price=900))
    assert md["bestStaticBidVolume"] == str(marketsTrading.apply_position_precision(market=market.id, size=5))
    assert md["bestStaticOfferPrice"] == str(marketsTrading.apply_market_precision(market=market.id, price=1200))
    assert md["bestStaticOfferVolume"] == str(marketsTrading.apply_position_precision(market=market.id, size=5))
    assert md["midPrice"] and md["staticMidPrice"] == str(
        marketsTrading.apply_market_precision(market=market.id, price=1050)
    )
    marketsTrading.wait_for_market_data_update(
        market.id, "openInterest", str(marketsTrading.apply_position_precision(market=market.id, size=15))
    )
    assert md["targetStake"] == str(
        astsMod.scale_to_asset_decimal_places(asset=context["asset_precision_12"], amount=4047.228)
    )
    assert md["suppliedStake"] == str(
        astsMod.scale_to_asset_decimal_places(
            asset=context["asset_precision_12"], amount=settings.sla_default_commitment
        )
    )
    assert md["liquidityProviderFeeShare"][0]["averageEntryValuation"] == str(
        astsMod.scale_to_asset_decimal_places(
            asset=context["asset_precision_12"], amount=settings.sla_default_commitment
        )
    )


@pytest.mark.full
@pytest.mark.markets
def test_user_offsets_precision(context):
    """
    As a user, offsets specified in pegged orders represent the smallest incremental value to
    tick away from the pegged price of a pegged order according to the market precision(0070-MKTD-007)
    """
    proposer = context["valid_proposer_traders"][0]
    market = Market(context, proposer, dec=6, pos_dec=6, assetId=context["asset_precision_12"])
    market.propose(proposer)
    ordersMod.reset_market(context, market.id, asset_to_use="asset_precision_12")
    tr1 = context["market_traders"][0]

    # assert buy and sell pegged offsets using market precision
    _, buy_ord_id = ordersMod.pegged_order_submit(
        context,
        market=market.id,
        size=10,
        side="Buy",
        trader=tr1,
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=10,
        ord_ref="buy_pegged_order_offset",
    )
    _, sell_ord_id = ordersMod.pegged_order_submit(
        context,
        market=market.id,
        size=10,
        side="Sell",
        trader=tr1,
        tforce="GTC",
        pegRef="bestOfferPrice",
        pegOffset=10,
        ord_ref="sell_pegged_order_offset",
    )
    buy_ord_details = ordersMod.get_order_by_id(buy_ord_id)
    sell_ord_details = ordersMod.get_order_by_id(sell_ord_id)

    assert sell_ord_details["peggedOrder"]["offset"] == str(marketsTrading.apply_market_precision(market.id, price=10))
    assert buy_ord_details["peggedOrder"]["offset"] == str(marketsTrading.apply_market_precision(market.id, price=10))


@pytest.fixture
def price_bounds_precision_market_and_traders(context):
    """
    Return the market and traders IDs
    """
    proposer = context["valid_proposer_traders"][0]
    market = Market(
        context,
        proposer,
        dec=6,
        pos_dec=6,
        assetId=context["asset_precision_12"],
        price_mon_triggers={"horizon": 5, "auctionExtension": 10, "probability": "0.95"},
    )

    market.propose(proposer)
    ordersMod.reset_market(context, market.id, asset_to_use="asset_precision_12")
    assert marketsTrading.market_check(marketId=market.id) is None
    return market.id, context["market_traders"]


def get_price_monitoring_value(market_id, trade_price):
    """Pass in the market ID and the desired price monitoring value"""
    md = marketsTrading.get_market_data(marketId=market_id)
    logging.info(f"Price monitoring bounds in market data:\n{md}")
    assert "priceMonitoringBounds" in md, f"Market has no 'priceMonitoringBounds' data?"
    bounds = md["priceMonitoringBounds"][0]
    assert marketsTrading.market_check(marketId=market_id) is None
    price = None
    if trade_price == "minValid":
        price = bounds["minValidPrice"]
    elif trade_price == "maxValid":
        price = bounds["maxValidPrice"]
    elif trade_price == "minValid-1":
        price = int(bounds["minValidPrice"]) - 1
    elif trade_price == "maxValid+1":
        price = int(bounds["maxValidPrice"]) + 1
    return price


@pytest.mark.full
@pytest.mark.markets
@pytest.mark.parametrize("trade_price", ["minValid", "maxValid", "minValid-1", "maxValid+1"])
def test_price_monitoring_boundaries(context, price_bounds_precision_market_and_traders, trade_price):
    """
    0070-MKTD-006 - Price bounds are calculated in asset precision, but enforced rounded to the closest value in market precision in range
    0043-MKTL-002 - orders priced out of bounds will trigger price monitoring auction
    """
    marketId, [tr1, tr2] = price_bounds_precision_market_and_traders
    price = get_price_monitoring_value(marketId, trade_price)

    order_profile_dict = [
        {
            "market": marketId,
            "price": price,
            "side": "Buy",
            "size": 1,
            "trader": tr1,
            "tforce": "GTC",
            "already_scaled": True,
        },
        {
            "market": marketId,
            "price": price,
            "side": "Sell",
            "size": 1,
            "trader": tr2,
            "tforce": "GTC",
            "already_scaled": True,
        },
    ]
    limit_results = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict, already_scaled=True)
    if trade_price == "minValid":
        # lets trade exactly at minValidPrice - we should NOT fall into price mon auction
        found_filled = 0
        now = time.time()
        while found_filled != 2 and now + 20 > time.time():
            found_filled = 0
            for idx, order in enumerate(limit_results):
                status = ordersMod.Get_Order_ByRef(limit_results[idx][0])["status"]
                if status == "STATUS_FILLED":
                    found_filled += 1
        assert found_filled == 2, f"Orders priced at price monintoring boundaries are not both filled"
        assert (
            marketsTrading.market_check(marketId=marketId) is None
        ), f"Market is no continous after orders priced at price monintoring boundaries"
    elif trade_price == "maxValid":
        for idx, order in enumerate(limit_results):
            assert ordersMod.Get_Order_ByRef(limit_results[idx][0])["status"] == "STATUS_FILLED"
        assert marketsTrading.market_check(marketId=marketId) is None
    elif trade_price in ["minValid-1", "maxValid+1"]:
        order_dataBuy = ordersMod.Get_Order_ByRef(limit_results[0][0])
        order_dataSell = ordersMod.Get_Order_ByRef(limit_results[1][0])
        assert order_dataBuy["status"] == "STATUS_ACTIVE"
        assert order_dataSell["status"] == "STATUS_ACTIVE"
        assert marketsTrading.market_check(marketId=marketId, reqd_state="TRADING_MODE_MONITORING_AUCTION") is None


@pytest.mark.full
@pytest.mark.markets
def test_market_modified_parameters_in_pending_state(context):
    """
    0028-GOVE-072 - A market change that's to modify any parameters on a market in pending state (i.e. voting has successfully completed on the
    market creation and the market is in the opening auction) will run voting rules the same as market creation proposals i.e. LPs don't get a vote.
    """

    # Get a market in pending state
    proposer_0 = context["valid_proposer_traders"][0]

    market = Market(
        context=context,
        proposer=proposer_0,
    )

    market.propose(proposer_0)
    marketsTrading.wait_for_market_state(market.id, "STATE_PENDING")

    # Make an LP who will not have enough VEGA tokens to vote but will have enough ELS
    stake_holder_profiles = [("below_min_update_market", 1, governMod.minimum_proposer_stake("UpdateMarket") - 1)]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles, deposit=False)

    els_proposer = context["below_min_update_market"][0][0]
    els_proposer_pk = context["below_min_update_market"][0][1]
    astsMod.deposit_asset(context, trader_id=els_proposer, asset_id=context["AssetID"], amount=500000)

    liq_prov = LiquidityProvider(
        market_id=market.id,
        asset_id=context["AssetID"],
        sla_provider=els_proposer,
        commit_amount=200000,
        fee=0.01,
    )
    liq_prov.new_provision()
    liq_prov.wait_for_lp_state(state_reqd="STATUS_ACTIVE")
    assert float(marketsTrading.get_party_els(market.id, els_proposer_pk)) < 1.0

    # set the network parameter "minProposerEquityLikeShare" to 0 to make seure the ELS voter is not taken into account
    governMod.param_change(context, "governance.proposal.updateMarket.minProposerEquityLikeShare", "0")

    updated_market = governMod.UpdateMarket(
        context, market.id, proposer_0, price_mon_triggers={"horizon": 5, "auctionExtension": 10, "probability": "0.95"}
    )
    updated_market.propose(
        proposer_0,
        voter_profile=els_proposer,
        state="Rejected",
        proposal_exception_expected=True,
        vote_exception_expected={"0": True},
    )

    # The market update must go under the same steps as when creting a market
    marketsTrading.wait_for_market_state(market.id, "STATE_PENDING")

    updated_market = governMod.UpdateMarket(
        context, market.id, proposer_0, price_mon_triggers={"horizon": 2, "auctionExtension": 10, "probability": "0.95"}
    )
    updated_market.propose(proposer_0)
    marketsTrading.wait_for_market_details_update(
        market.id,
        ["priceMonitoringSettings", "parameters", "triggers"],
        [{"horizon": "2", "probability": "0.95", "auctionExtension": "10"}],
    )


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
def test_successor_market_with_invalid_parent_fails(context, proposer):
    """
    Ensure successor markets with an invalid parent id are rejected
    """
    market = Market(context, proposer=proposer, parent_market_id="deadbeef")
    market.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert market.rejection_reason == "PROPOSAL_ERROR_INVALID_SUCCESSOR_MARKET"


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.future
def test_can_enact_and_trade_on_a_successor_market(context, proposer, traders):
    """
    Ensure a market can be proposed, specifying a parent market.
    0001-MKTF-006 The parent market is visible via APIs in the form of the MarketID of the parent market.
    0001-MKTF-007 The success market is visible via APIs in the form of the MarketID of the successor market.
    0081-SUCM-003 - It is possible for the successor to specify different trading termination and settlement oracle data

    """
    tr1 = traders[0]
    tr2 = traders[1]

    # First we need to create a valid parent market
    parent = Market(context, proposer)
    parent.propose(proposer)

    # Get the market into continuous with some trivial traders
    ordersMod.reset_market(context, parent.id)

    # Now create the child market.
    child = Market(context, proposer, parent_market_id=parent.id, insurance_pool_fraction=0.5)
    child.propose(proposer)

    # Get the market into continuous with some trivial traders
    ordersMod.reset_market(context, child.id, asset_to_use="asset_precision_12")
    # Do some more trades to prove that things diverge.
    order_profile_dict = [
        {"market": child.id, "size": 1, "price": 1, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": child.id, "size": 1, "price": 1, "side": "Sell", "trader": tr2, "tforce": "GTC"},
        {"market": child.id, "size": 1.1, "price": 1.00001, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": child.id, "size": 1.1, "price": 1.00001, "side": "Sell", "trader": tr2, "tforce": "GTC"},
        {"market": child.id, "size": 0.1, "price": 0.00001, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": child.id, "size": 0.1, "price": 0.00001, "side": "Sell", "trader": tr1, "tforce": "GTC"},
        {"market": child.id, "size": 1.1239, "price": 1.1239, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": child.id, "size": 1.1239, "price": 1.1239, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    orders = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    api_parent = marketsTrading.get_market(parent.id)
    api_successor = marketsTrading.get_market(child.id)

    assert api_parent["successorMarketId"] == child.id
    assert api_successor["parentMarketId"] == parent.id

    # Terminate parent
    parent.data_sources.send_termination_value("True")
    marketsTrading.wait_for_market_terminated(parent.id)
    # Check child is still active.
    marketsTrading.wait_for_market_state(market_id=child.id, expected_state="STATE_ACTIVE")
    # Terminate child
    child.data_sources.send_termination_value("True")
    marketsTrading.wait_for_market_terminated(child.id)


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
@pytest.mark.parametrize("insurance_pool_fraction", ["-1", "100", "ALL", "None", "Some", "1.01", ""])
def test_successor_market_with_invalid_insurance_pool_fraction(context, insurance_pool_fraction, proposer):
    """
    Ensure successor markets with an invalid insurance pool fraction are rejected
    0081-SUCM-001 Market proposal may specify parent market ID. If it does then it must also specify
    insurance pool fraction.
    """
    # First we need to create a valid parent market
    parent = Market(context, proposer)
    parent.propose(proposer)

    # Now we create the child and use the parent we created
    child = Market(context, proposer, parent_market_id=parent.id, insurance_pool_fraction=insurance_pool_fraction)
    child.propose(proposer, state="Rejected", wallet_exception_expected=True)


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
def test_list_successor_markets_parent_only(context, proposer):
    """
    ListSuccessorMarkets should return the first market in the succession line
    when there are no child markets.
    """
    parent = Market(context, proposer)
    parent.propose(proposer)

    markets = marketsTrading.list_successor_markets(parent.id, True)["successorMarkets"]["edges"]
    assert len(markets) == 1
    assert markets[0]["node"]["market"]["id"] == parent.id


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
@pytest.mark.future
def test_list_successor_markets_parent_and_children(context, proposer):
    """
    ListSuccessorMarkets should return the market requested and all its children
    when include_full_history is False.
    0081-SUCM-013 - When fetching a market that is part of a "parent / successor chain", we should see both the parent and each successor marketID
    """
    parent = Market(context, proposer)
    parent.propose(proposer)

    child1 = Market(context, proposer, parent_market_id=parent.id, insurance_pool_fraction=0.5)
    child1.propose(proposer)

    child2 = Market(context, proposer, parent_market_id=child1.id, insurance_pool_fraction=0.5)
    child2.propose(proposer)

    child3 = Market(context, proposer, parent_market_id=child2.id, insurance_pool_fraction=0.5)
    child3.propose(proposer)

    # All markets must leave opening auction to be listed in the chain
    for market in [parent, child1, child2, child3]:
        ordersMod.reset_market(context, market.id)

    markets = marketsTrading.list_successor_markets(child1.id, False)["successorMarkets"]["edges"]
    assert len(markets) == 3
    # by default, if no pagination is provided, the default pagination lists items newest to oldest
    # we must check that the market ids are returned in the right order
    # and that the parent and child linking is correct
    assert markets[0]["node"]["market"]["id"] == child3.id
    assert markets[0]["node"]["market"]["parentMarketId"] == child2.id
    assert "successorMarketId" not in markets[0]["node"]["market"]

    assert markets[1]["node"]["market"]["id"] == child2.id
    assert markets[1]["node"]["market"]["parentMarketId"] == child1.id
    assert markets[1]["node"]["market"]["successorMarketId"] == child3.id

    assert markets[2]["node"]["market"]["id"] == child1.id
    assert markets[2]["node"]["market"]["parentMarketId"] == parent.id
    assert markets[2]["node"]["market"]["successorMarketId"] == child2.id


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
@pytest.mark.future
def test_list_successor_markets_full_history(context, proposer):
    """
    It is possible to fetch a market "parent / successor chain" containing the initial market and the full successor line via:
    0081-SUCM-012 - GRPC
    0081-SUCM-023 - GraphQL
    0081-SUCM-024 - REST
    """
    parent = Market(context, proposer)
    parent.propose(proposer)

    child1 = Market(context, proposer, parent_market_id=parent.id, insurance_pool_fraction=0.5)
    child1.propose(proposer)

    child2 = Market(context, proposer, parent_market_id=child1.id, insurance_pool_fraction=0.5)
    child2.propose(proposer)

    child3 = Market(context, proposer, parent_market_id=child2.id, insurance_pool_fraction=0.5)
    child3.propose(proposer)

    # All markets must leave opening auction to be listed in the chain
    for market in [parent, child1, child2, child3]:
        ordersMod.reset_market(context, market.id)

    # GRPC
    markets = marketsTrading.list_successor_markets(child1.id, True)["successorMarkets"]["edges"]
    assert len(markets) == 4
    # by default, if no pagination is provided, the default pagination lists items newest to oldest
    assert markets[0]["node"]["market"]["id"] == child3.id
    assert markets[1]["node"]["market"]["id"] == child2.id
    assert markets[2]["node"]["market"]["id"] == child1.id
    assert markets[3]["node"]["market"]["id"] == parent.id

    # GraphQL
    successor_markets_graphql_query = (
        'query {successorMarkets (marketId:"%s" fullHistory:true) {edges {node {market {id}}}}}' % child1.id
    )
    successor_markets_graphql = apiMod.API.execute_graphql_query(successor_markets_graphql_query)
    graphql_markets = successor_markets_graphql["successorMarkets"]["edges"]
    assert len(graphql_markets) == 4
    assert graphql_markets[0]["node"]["market"]["id"] == child3.id
    assert graphql_markets[1]["node"]["market"]["id"] == child2.id
    assert graphql_markets[2]["node"]["market"]["id"] == child1.id
    assert graphql_markets[3]["node"]["market"]["id"] == parent.id

    # REST
    successor_endpoint = f"/api/v2/successor_markets/{child1.id}"
    data_node_url = settings.get_base_url()["data_rest_url"]
    response = api.get_rest(rest_base_url=data_node_url, urls=[successor_endpoint], params={"includeFullHistory": True})
    rest_markets = response.json()["successorMarkets"]["edges"]
    assert len(rest_markets) == 4
    assert rest_markets[0]["node"]["market"]["id"] == child3.id
    assert rest_markets[1]["node"]["market"]["id"] == child2.id
    assert rest_markets[2]["node"]["market"]["id"] == child1.id
    assert rest_markets[3]["node"]["market"]["id"] == parent.id


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
def test_list_successor_markets_bad_market_id(context, proposer):
    """
    ListSuccessorMarkets should return an error if the market_id provided is invalid
    """
    try:
        marketsTrading.list_successor_markets("invalid", True)
    except grpc.RpcError as e:
        assert e.args[0].code == grpc.StatusCode.INVALID_ARGUMENT
        return
    else:
        assert False, "Expected RpcError"


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
@pytest.mark.future
def test_parent_and_successor_market_have_same_product_and_assets(context, asset, proposer):
    """
    - A parent and successor markets must have the same:
        TBD: - product
        0001-MKTF-009 - settlement asset(s)
        0001-MKTF-010 - margin asset(s).
    """
    # First we need to create a valid parent market
    parent = Market(context, proposer)
    parent.propose(proposer)

    new_asset = Asset()
    new_asset.propose(proposer)
    # Now we create the child and use the parent we created
    child = Market(context, proposer, assetId=new_asset.id, parent_market_id=parent.id, insurance_pool_fraction="0.5")
    child.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert child.rejection_reason == "PROPOSAL_ERROR_INVALID_SUCCESSOR_MARKET"
    assert f"must use asset {asset}" in child.error_details

    child = Market(
        context, proposer, assetId=asset, ins_quote="WRONG", parent_market_id=parent.id, insurance_pool_fraction="0.5"
    )
    child.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert child.rejection_reason == "PROPOSAL_ERROR_INVALID_SUCCESSOR_MARKET"
    assert f"must use quote name {parent.ins_quote}" in child.error_details


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
@pytest.mark.skip("https://github.com/vegaprotocol/vega/issues/8707")
def test_modify_the_parent_of_a_pending_market(context, proposer):
    """
    0028-GOVE-071 - In particular a market change proposal that's to modify the parent market on a market in pending state (i.e. voting has successfully completed and the market is in the opening auction) will be accepted and if it's the enactment time happens to be before the opening auction ends then the parent is used (assuming the proposed parent doesn't already have a successor). ()
    """

    # First we need to create valid parent markets
    parent1 = Market(context, proposer)
    parent1.propose(proposer)
    parent2 = Market(context, proposer)
    parent2.propose(proposer)

    # Propose a child with an enactment long enough to allow time to change things.
    child = Market(context, proposer, enactTimeOffset=60, parent_market_id=parent1.id)
    child.propose(proposer, state="Passed")

    updated_market = governMod.UpdateMarket(context, child.id, proposer, parent_market_id=parent2.id)
    updated_market.propose(proposer)

    assert marketsTrading.get_market(child.id)["parentMarketId"] == parent2.id


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
@pytest.mark.future
def test_successor_can_be_enacted_when_parent_in_opening_auction(context, proposer, traders):
    """
    0081-SUCM-009 Successor markets can be enacted when the parent market is in opening auction
    """
    parent = Market(context, proposer=proposer)
    parent.propose(proposer, state="Passed")

    child1 = Market(context, proposer=proposer, parent_market_id=parent.id, insurance_pool_fraction=0.5)
    child1.propose(proposer)

    assert parent.state == "STATE_PASSED"
    assert child1.state == "STATE_ENACTED"

    assert governMod.CheckFinalProposalState(context, "", "Enacted", propId=parent.id, max_wait=30)
    assert governMod.CheckFinalProposalState(context, "", "Enacted", propId=child1.id, max_wait=30)

    # This is unlikely to ever happen where the parent market is not a child market and the successor to the parent is
    # enacted  before the parent. In this case, there has been no trading on the parent, and therefore no equity like
    # shares to be passed on to the successor.
    md_parent_equity_like_share = marketsTrading.wait_for_equity_like_share(parent.id, 1)
    md_child_equity_like_share = marketsTrading.wait_for_equity_like_share(child1.id, 0)

    # Now we do a little trading on the first successor market to establish some ELS for that market
    tr1 = traders[0]
    tr2 = traders[1]
    # Get the market into continuous with some trivial traders
    ordersMod.reset_market(context, child1.id)
    # Do some more trades to prove that things diverge.
    order_profile_dict = [
        {"market": child1.id, "size": 1, "price": 1, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": child1.id, "size": 1, "price": 1, "side": "Sell", "trader": tr2, "tforce": "GTC"},
        {"market": child1.id, "size": 1.1, "price": 1.00001, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": child1.id, "size": 1.1, "price": 1.00001, "side": "Sell", "trader": tr2, "tforce": "GTC"},
        {"market": child1.id, "size": 0.1, "price": 0.00001, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": child1.id, "size": 0.1, "price": 0.00001, "side": "Sell", "trader": tr2, "tforce": "GTC"},
        {"market": child1.id, "size": 1.1239, "price": 1.1239, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": child1.id, "size": 1.1239, "price": 1.1239, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    # That field is set to 1 here....
    orders = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    md_child1_equity_like_share = marketsTrading.wait_for_equity_like_share_greater(child1.id, 0)

    # Now we propose the next two successors in the succession chain
    child2 = Market(context, proposer=proposer, parent_market_id=child1.id, insurance_pool_fraction=0.5)
    child2.propose(proposer, state="Passed")

    child3 = Market(context, proposer=proposer, parent_market_id=child2.id, insurance_pool_fraction=0.5)
    child3.propose(proposer)

    # The ELS of child2 should still be 0 as it has not been enacted, and the ELS of child3 should be the
    # same as that of child1
    md_child2 = marketsTrading.get_market_data(child2.id)
    md_child2_els = md_child2["liquidityProviderFeeShare"][0]["equityLikeShare"]
    assert md_child2_els == "0"

    ordersMod.reset_market(context, child3.id)
    md_child3 = marketsTrading.get_market_data(child3.id)
    md_child3_els = int(md_child3["liquidityProviderFeeShare"][0]["equityLikeShare"])
    assert md_child3_els == md_child1_equity_like_share

    # Now enact child2 and make sure it goes into continuous trading
    assert governMod.CheckFinalProposalState(context, "", "Enacted", propId=child2.id, max_wait=30)
    ordersMod.reset_market(context, child2.id)

    md_child2 = marketsTrading.get_market_data(child2.id)
    md_child3 = marketsTrading.get_market_data(child3.id)

    md_child2_els = int(md_child2["liquidityProviderFeeShare"][0]["equityLikeShare"])
    md_child3_els = int(md_child3["liquidityProviderFeeShare"][0]["equityLikeShare"])

    # Now that child2 has been enacted, the ELS of child2 and child3 should be the same as that of child1
    assert md_child2_els == md_child1_equity_like_share
    assert md_child3_els == md_child1_equity_like_share


@pytest.mark.future
@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.network_infra
def test_settled_markets_saved_in_checkpoint_for_time_window(context, proposer, traders):
    """
    0081-SUCM-016 - After a LNL checkpoint restart the successor (child) / parent market state is preserved where applicable inc. the LPs ELS
    0081-SUCM-029 - A market which has been settled, but is still inside successor expiry window, is retained in a checkpoint, and can be used by a successor market after restart
    0081-SUCM-032 - For a parent and child (explicitly: the child has left opening auction), after a checkpoint restart, parent and child both enter opening auction again. It is not possible to propose a new market which attempts to succeed that parent.
    """
    successor_window = 90
    # Ensure the time window allows time to do checkpoint restart.
    governMod.param_change(
        context, keyChange="market.liquidity.successorLaunchWindowLength", valChange=f"{successor_window}s"
    )

    parent1 = Market(context, proposer=proposer)
    parent1.propose(proposer)
    ordersMod.reset_market(context, parent1.id)

    # Propose a child which we will check maintains its relationship with the parent after checkpoint.
    child1 = Market(context, proposer=proposer, parent_market_id=parent1.id, insurance_pool_fraction=0.5)
    child1.propose(proposer)
    ordersMod.reset_market(context, child1.id)

    # Store data from before checkpoint to check it is retained
    parent_els = marketsTrading.wait_for_equity_like_share_greater(parent1.id, 0)
    child_els = marketsTrading.wait_for_equity_like_share_greater(child1.id, 0)
    family_tree = marketsTrading.list_successor_markets(parent1.id, True)["successorMarkets"]["edges"]

    # Propose a second parent, which we can use to check settled markets are persisted in checkpoints.
    parent2 = Market(context, proposer=proposer)
    parent2.propose(proposer)

    # Do some trading
    ordersMod.reset_market(context, parent2.id)

    # Now terminate/settle
    parent2.data_sources.send_termination_value("True")
    parent2.data_sources.send_settlement_data(price=500)
    marketsTrading.wait_for_market_settled(parent2.id)
    settled_at = time.time()

    Network.restart_network_from_checkpoint()

    # SUCM-032, ensure parent and child are back in opening auction.
    marketsTrading.wait_for_market_state(parent1.id, "STATE_PENDING")
    marketsTrading.wait_for_market_state(child1.id, "STATE_PENDING")

    # Check new child can't succeed parent
    child3 = Market(context, proposer=proposer, parent_market_id=parent1.id, insurance_pool_fraction=0.5)
    child3.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert child3.rejection_reason == "PROPOSAL_ERROR_INVALID_SUCCESSOR_MARKET"
    assert f"the parent market was already succeeded by a prior proposal" in child3.error_details

    # Now check data node APIs.
    # Not restored until opening auction finishes. https://github.com/vegaprotocol/vega/issues/8912
    LiquidityProvider(market_id=parent1.id).submit_sla()
    ordersMod.reset_market(context, parent1.id)
    LiquidityProvider(market_id=child1.id).submit_sla()
    ordersMod.reset_market(context, child1.id)
    assert marketsTrading.get_market(child1.id)["parentMarketId"] == parent1.id
    assert marketsTrading.get_market(parent1.id)["successorMarketId"] == child1.id
    marketsTrading.wait_for_equity_like_share(parent1.id, parent_els)
    marketsTrading.wait_for_equity_like_share(child1.id, child_els)

    new_family_tree = marketsTrading.list_successor_markets(parent1.id, True)["successorMarkets"]["edges"]
    assert len(family_tree) == len(new_family_tree)
    assert not lnlMod.json_compare(family_tree, new_family_tree, exclude=["cursor", "marketTimestamps"])

    assert time.time() < settled_at + (successor_window - 5), f"Test did not take place fast enough to be valid."
    child2 = Market(context, proposer=proposer, parent_market_id=parent2.id, insurance_pool_fraction=0.5)
    child2.propose(proposer)

    # Do some trading on child to prove it enacted.
    ordersMod.reset_market(context, child2.id)


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.network_infra
@pytest.mark.future
def test_settled_succeeded_parent_remembered(context, proposer, traders):
    """
    0081-SUCM-031 - A market which has been settled, and already has a child which has succeeded it, is retained in a checkpoint. Market can be queried via APIs and settled market state can be retrieved. Both child and parent retain parent/child links in market state, and are listed in "successor chain" API request
    """
    # Ensure the time window allows time to do checkpoint restart.
    #
    # market.liquidity.successorLaunchWindowLength
    # is a network parameter specifying how long, after a market has settled, the LPs virtual stakes are retained and
    # the insurance pool is left undistributed to allow a successor to be defined.
    governMod.param_change(context, keyChange="market.liquidity.successorLaunchWindowLength", valChange="2s")

    parent = Market(context, proposer=proposer)
    parent.propose(proposer)
    ordersMod.reset_market(context, parent.id)

    # Propose a child which we will check maintains its relationship with the parent after checkpoint.
    child = Market(context, proposer=proposer, parent_market_id=parent.id, insurance_pool_fraction=0.5)
    child.propose(proposer)
    ordersMod.reset_market(context, child.id)

    # Now terminate/settle
    parent.data_sources.send_termination_value("True")
    parent.data_sources.send_settlement_data(price=500)
    marketsTrading.wait_for_market_settled(parent.id)

    marketsTrading.wait_for_successor_window_passed(parent.id)

    # Store data from before checkpoint to check it is retained
    marketsTrading.wait_for_equity_like_share_greater(parent.id, 0)
    child_els = marketsTrading.wait_for_equity_like_share_greater(child.id, 0)
    family_tree = marketsTrading.list_successor_markets(parent.id, True)["successorMarkets"]["edges"]

    Network.restart_network_from_checkpoint()

    child.liquidity_provider.submit_sla()  # resubmit LP as restart stops existing LPs
    # Check all the data is remembered even though the parent has been settled and would otherwise be forgotten.
    # https://github.com/vegaprotocol/vega/issues/8912 means we have to leave opening auction before any of this is true
    ordersMod.reset_market(context, child.id)
    assert marketsTrading.get_market(child.id)["parentMarketId"] == parent.id

    # settled markets (parent) are not restored after checkpoints
    with pytest.raises(AssertionError, match="Failed to retrieve markets using GetMarket"):
        marketsTrading.get_market(parent.id)

    new_family_tree = marketsTrading.list_successor_markets(child.id, True)["successorMarkets"]["edges"]
    assert len(family_tree) > len(new_family_tree)
    assert lnlMod.json_compare(
        family_tree, new_family_tree, exclude=["cursor", "marketTimestamps"]
    )  # returns mismatch=True which is expected as parent has gone

    # Amend liquidity for child to replace original commitment and fee
    child.liquidity_provider.amend_provision(
        commit_amount=settings.sla_default_commitment + 100,
        fee=float(child.liquidity_provider.fee) + 0.01,
        already_scaled=False,
    )

    # Check the els of the first child
    marketsTrading.wait_for_equity_like_share(child.id, child_els)


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.network_infra
@pytest.mark.future
def test_expired_settled_market_not_saved_in_checkpoint(context, proposer, traders):
    """
    0081-SUCM-030 - A market which has been settled, and beyond the successor expiry window, is not retained in a checkpoint, and cannot be used by a successor market after restart
    """
    # Ensure the time window allows time to do checkpoint restart.
    governMod.param_change(context, keyChange="market.liquidity.successorLaunchWindowLength", valChange="2s")

    parent = Market(context, proposer=proposer)
    parent.propose(proposer)
    ordersMod.reset_market(context, parent.id)

    # Now terminate/settle
    parent.data_sources.send_termination_value("True")
    parent.data_sources.send_settlement_data(price=500)
    marketsTrading.wait_for_market_settled(parent.id)

    marketsTrading.wait_for_successor_window_passed(parent.id)

    Network.restart_network_from_checkpoint()

    # Propose a child which should fail because the market was not stored in the checkpoint
    child = Market(context, proposer=proposer, parent_market_id=parent.id, insurance_pool_fraction=0.5)
    child.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert child.rejection_reason == "PROPOSAL_ERROR_INVALID_SUCCESSOR_MARKET"
    assert f"market to succeed does not exist" in child.error_details
    # Check the market isn't found in the APIs.
    with pytest.raises(AssertionError, match=r".*Failed to retrieve markets.*"):
        marketsTrading.get_market(parent.id, wait=0.2)
    with pytest.raises(grpc.RpcError, match=r".*NotFound error.*"):
        new_family_tree = marketsTrading.list_successor_markets(parent.id, True)["successorMarkets"]["edges"]


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
@pytest.mark.future
def test_first_child_is_only_successor(context, proposer, traders):
    """
    0081-SUCM-014 - With two successor markets in opening auction, that have the same parent market, and one additional market in the state "Proposed". Get one of the two markets to leave the opening auction (passage of time, LP commitment, crossing trade). The other market in auction and the proposed market should both be "Rejected" and all LP funds will be released
    """
    parent = Market(context, proposer=proposer)
    parent.propose(proposer)

    # Propose two children which will go straight into opening auction, and a third which will be "Proposed
    child1 = Market(context, proposer=proposer, parent_market_id=parent.id, insurance_pool_fraction=0.5)
    child1.propose(proposer)
    child2 = Market(context, proposer=proposer, parent_market_id=parent.id, insurance_pool_fraction=0.5)
    child2.propose(proposer)
    child3 = Market(
        context,
        proposer=proposer,
        parent_market_id=parent.id,
        insurance_pool_fraction=0.5,
        closeTimeOffset=60,
        enactTimeOffset=61,
    )
    child3.propose(proposer, state="Open")

    ordersMod.reset_market(context, market=child1.id)
    # Check child 2 and 3 are now rejected
    marketsTrading.wait_for_market_state(child2.id, expected_state="STATE_REJECTED")
    marketsTrading.wait_for_market_state(child3.id, expected_state="STATE_REJECTED")


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
@pytest.mark.future
def test_first_child_is_only_successor_overlapping_proposals(context, proposer, traders):
    """
    0081-SUCM-028 - Propose two markets which are attempting to succeed the same parent, and which have an overlapping voting period. Ensure the first child passes governance and enters opening auction. Ensure that the second child is also able to enter opening auction. The first to complete opening auction becomes the successor, and the other is rejected.
    """
    parent = Market(context, proposer=proposer)
    parent.propose(proposer)

    # Propose two children which will go straight into opening auction, and a third which will be "Proposed
    child1 = Market(
        context,
        proposer=proposer,
        parent_market_id=parent.id,
        insurance_pool_fraction=0.5,
        closeTimeOffset=8,
        enactTimeOffset=9,
    )
    child1.propose(proposer, state="Open")
    child1.vote()
    child2 = Market(
        context,
        proposer=proposer,
        parent_market_id=parent.id,
        insurance_pool_fraction=0.5,
        closeTimeOffset=8,
        enactTimeOffset=9,
    )
    child2.propose(proposer, state="Open")
    child2.vote()
    marketsTrading.wait_for_market_state(child1.id, "STATE_PENDING")
    marketsTrading.wait_for_market_state(child2.id, "STATE_PENDING")

    # Submit SLA so that auction can be left later if everything else is satisfied.
    child1.submit_sla()
    child2.submit_sla()

    child3 = Market(
        context,
        proposer=proposer,
        parent_market_id=parent.id,
        insurance_pool_fraction=0.5,
        closeTimeOffset=60,
        enactTimeOffset=61,
    )
    child3.propose(proposer, state="Open")

    ordersMod.reset_market(context, market=child1.id)
    # Check child 2 and 3 are now rejected
    marketsTrading.wait_for_market_state(child2.id, expected_state="STATE_REJECTED")
    marketsTrading.wait_for_market_state(child3.id, expected_state="STATE_REJECTED")


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
@pytest.mark.future
def test_parent_of_successor_in_proposed_state(context, proposer):
    """
    0081-SUCM-008 - Successor markets cannot be enacted if the parent market is still in the "proposed" state. There is no virtual stake to copy over and no insurance pool balance to transfer
    """
    # Make a parent which will still be "proposed" when the new market leaves opening auction
    parent = Market(context, proposer=proposer, closeTimeOffset=22, enactTimeOffset=23)
    parent.propose(proposer, state="Open")  # no LP orders will be submitted

    # Propose a child and attempt to enact it
    child1 = Market(
        context, proposer=proposer, parent_market_id=parent.id, insurance_pool_fraction=0.5, sla_submit=False
    )
    child1.propose(proposer, state="Passed")

    # Check child is rejected when it attempts to enact.
    marketsTrading.wait_for_market_state(child1.id, expected_state="STATE_REJECTED")
    assert marketsTrading.get_market_data(child1.id, "marketTradingMode") == "TRADING_MODE_NO_TRADING"

    # Propose another child which enacts later and check this can work.
    child_enactment_offset = utils.nanoseconds_to_seconds(parent.enactment_time + 1) - time.time()
    child2 = Market(
        context,
        proposer=proposer,
        parent_market_id=parent.id,
        insurance_pool_fraction=0.5,
        sla_submit=False,
        enactTimeOffset=child_enactment_offset,
    )
    child2.propose(proposer, state="Passed")

    # Now finish enacting parent:
    parent.vote()
    utils.scan_events(
        evts=busEventTypeDict.get("Proposal")["Name"],
        ref=parent.ref,
        state="STATE_ENACTED",
        prop=parent.id,
        tmout=time.time() + 10,
        rows_reqd=1,
    )
    marketsTrading.wait_for_market_state(market_id=parent.id, expected_state="STATE_PENDING")

    LiquidityProvider(market_id=child2.id).submit_sla()

    marketsTrading.wait_for_market_state(market_id=child2.id, expected_state="STATE_PENDING")
    LiquidityProvider(market_id=parent.id).submit_sla()

    ordersMod.reset_market(context, market=parent.id)
    ordersMod.reset_market(context, market=child2.id)


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
@pytest.mark.future
@pytest.mark.parametrize("terminate_in", ["auction", "continuous"])
def test_propose_successor_on_expired_terminated_market(context, proposer, traders, terminate_in):
    """
    0081-SUCM-018 - Propose a successor market which specifies a parent which is settled, and for which the successor time window has expired. The proposal is declined.
    """
    if terminate_in == "continuous":
        continuous_case = True
    else:
        assert terminate_in == "auction"
        continuous_case = False

    # Ensure param set low so that we can't do it.
    governMod.param_change(context, keyChange="market.liquidity.successorLaunchWindowLength", valChange="7s")
    parent = Market(context, proposer=proposer)
    parent.propose(proposer)

    if continuous_case:
        ordersMod.reset_market(context, parent.id)

    # Terminate and settle market
    parent.data_sources.send_termination_value("True")
    parent.data_sources.send_settlement_data(500)

    if not continuous_case:
        marketsTrading.wait_for_market_state(parent.id, expected_state="STATE_CANCELLED")
    else:
        marketsTrading.wait_for_market_settled(parent.id)

    # Propose one market and see what happens once the expiry window has passed.
    child1 = Market(
        context,
        proposer=proposer,
        parent_market_id=parent.id,
        insurance_pool_fraction=0.5,
        closeTimeOffset=5,
        enactTimeOffset=6,
        sla_submit=False,
    )
    child1.propose(
        proposer, state="Open" if continuous_case else "Rejected", proposal_exception_expected=not continuous_case
    )

    # Manually vote so that the proposal will pass once the window expires. We can check it succeeds without the parent
    if continuous_case:
        child1.vote()

    marketsTrading.wait_for_successor_window_passed(parent.id)
    # Propose another
    child2 = Market(context, proposer=proposer, parent_market_id=parent.id, insurance_pool_fraction=0.5)
    child2.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert child2.rejection_reason == "PROPOSAL_ERROR_INVALID_SUCCESSOR_MARKET"
    assert f"market to succeed does not exist" in child2.error_details

    if continuous_case:
        child1.submit_sla()
        # Check child 1 is valid, can leave opening auction, and does not list "parent" as parent.
        ordersMod.reset_market(context, child1.id)
        successor_markets = marketsTrading.list_successor_markets(child1.id)["successorMarkets"]["edges"]
        assert len(successor_markets) == 1
        assert successor_markets[0]["node"]["market"]["id"] == child1.id
        assert "parentMarketId" not in successor_markets[0]["node"]["market"]


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.full
@pytest.mark.future
def test_parent_rejected_before_child_closes(context, proposer):
    """
    0081-SUCM-027 - Parent market is rejected and proposal closed down before a successor market reaches vote closing/enacted
    """
    # Make a parent which will be declined before the child leaves opening auction
    parent = Market(context, proposer=proposer, closeTimeOffset=9, enactTimeOffset=10, sla_submit=False)
    parent.propose(proposer, state="Open")

    # Propose two children, one of which you vote for. Check both fail to succeed the parent when it is rejected.
    child1 = Market(
        context,
        proposer=proposer,
        parent_market_id=parent.id,
        insurance_pool_fraction=0.5,
        sla_submit=False,
        closeTimeOffset=11,
        enactTimeOffset=12,
    )
    child1.propose(proposer, state="Open")
    child2 = Market(
        context,
        proposer=proposer,
        parent_market_id=parent.id,
        insurance_pool_fraction=0.5,
        sla_submit=False,
        closeTimeOffset=11,
        enactTimeOffset=12,
    )
    child2.propose(proposer, state="Open")
    child2.vote()

    marketsTrading.wait_for_market_state(parent.id, expected_state="STATE_REJECTED", timeout=15)
    marketsTrading.wait_for_market_state(child1.id, expected_state="STATE_REJECTED", timeout=15)
    marketsTrading.wait_for_market_state(child2.id, expected_state="STATE_REJECTED", timeout=15)

    governMod.wait_for_proposal_state(parent.id, "STATE_DECLINED", wait=15)
    governMod.wait_for_proposal_state(child1.id, "STATE_REJECTED", wait=15)
    governMod.wait_for_proposal_state(child2.id, "STATE_REJECTED", wait=15)


@pytest.mark.successor_markets
@pytest.mark.markets
@pytest.mark.network_infra
@pytest.mark.troubleshoot
@pytest.mark.future
def test_successor_markets_snapshots(context, proposer, new_node_generator):
    """
    0081-SUCM-017 - After snapshot restart the successor (child) / parent market state is preserved where applicable inc. the LPs ELS
    """
    # Need a long expiry window to make sure a settled market stays in the snapshot.
    governMod.param_change(context, keyChange="market.liquidity.successorLaunchWindowLength", valChange="180s")

    # this node will be stopped and restored from a snapshot after the market is settled, before we propose a successor
    new_node = new_node_generator()["network_node"]
    new_node.wait_until_ready()

    # Create a parent, do some trading. Confirm ELS is non-zero.
    parent = Market(context, proposer=proposer)
    parent.propose(proposer)
    # Propose a new market using that as parent. Check the new node is still running.
    child = Market(
        context,
        proposer=proposer,
        parent_market_id=parent.id,
        insurance_pool_fraction=0.5,
    )
    child.propose(proposer)
    ordersMod.reset_market(context, child.id)

    ordersMod.reset_market(context, parent.id)
    parent_equity_like_share = marketsTrading.wait_for_equity_like_share_greater(parent.id, 0)
    assert parent_equity_like_share > 0

    parent.data_sources.send_termination_value("True")
    parent.data_sources.send_settlement_data(500)
    marketsTrading.wait_for_market_settled(parent.id)

    # wait for next snapshot then restart the node from that snapshot
    snapshot_block = utils.wait_for_new_snapshot()
    new_node.stop()
    new_node.start(snapshot="local", height=snapshot_block)

    # Wait until it's caught up then check its version is the new one
    new_node.wait_until_ready()

    assert marketsTrading.get_market(child.id)["parentMarketId"] == parent.id
    assert marketsTrading.get_market(parent.id)["successorMarketId"] == child.id
    Network.node_up(new_node, target_block_height=int(networkMod.get_api_statistics().statistics.block_height))


@pytest.mark.network_history
@pytest.mark.markets
@pytest.mark.successor_markets
@pytest.mark.full
@pytest.mark.future
def test_successor_markets_in_net_history(context, proposer, clean_up_restored_datanodes):
    """
    0081-SUCM-026 - A data node restored from network history includes the full succession chain for a market.
    """
    # Need a long expiry window to make sure a settled market stays in the snapshot.
    governMod.param_change(context, keyChange="market.liquidity.successorLaunchWindowLength", valChange="2s")

    # Create a parent, do some trading. Confirm ELS is non-zero.
    parent = Market(context, proposer=proposer)
    parent.propose(proposer)
    ordersMod.reset_market(context, parent.id)

    # Now create the child market.
    child = Market(context, proposer, parent_market_id=parent.id, insurance_pool_fraction=0.5)
    child.propose(proposer)

    # Get the market into continuous with some trivial traders
    ordersMod.reset_market(context, child.id)

    parent.data_sources.send_termination_value("True")
    parent.data_sources.send_settlement_data(500)
    marketsTrading.wait_for_market_settled(parent.id)

    marketsTrading.wait_for_successor_window_passed(parent.id)

    parent_data = marketsTrading.get_market(parent.id)
    child_data = marketsTrading.get_market(child.id)
    history = marketsTrading.list_successor_markets(parent.id, True)["successorMarkets"]["edges"]

    # Then wait for a new snapshot to be created
    utils.wait_for_new_snapshot()

    # Then create a new datanode from latest network history
    datanode = networkMod.add_datanode(
        context=context,
        datanode_start_block="FROM_LATEST",
        core_node_start_block="FROM_OLD_SNAPSHOT",
        enable_rate_limiting=False,
    )

    with datanode:
        other_dn_parent = marketsTrading.get_market(parent.id)
        other_dn_child = marketsTrading.get_market(child.id)
        other_dn_history = marketsTrading.list_successor_markets(parent.id, True)["successorMarkets"]["edges"]

    assert other_dn_parent == parent_data
    assert other_dn_child == child_data
    assert other_dn_history == history


@pytest.mark.full
@pytest.mark.gov_transfers
@pytest.mark.successor_markets
@pytest.mark.future
def test_can_transfer_from_parent_to_child_insurance_pool(context, proposer, asset, traders):
    """
    0028-GOVE-093 - For successor markets we allow transfer between Market insurance pool account of parent market to Market insurance pool account of child market
    """

    # Create parent and child. Get both into continuous trading.
    parent = Market(context, proposer)
    parent.propose(proposer)
    ordersMod.reset_market(context, parent.id)
    child = Market(context, proposer, parent_market_id=parent.id, insurance_pool_fraction=0.5)
    child.propose(proposer)
    ordersMod.reset_market(context, child.id, asset_to_use="asset_precision_12")

    # Transfer to parent insurance pool. Must go via reward pool since direct transfer is invalid.
    rewardMod.fund_global_reward_account(
        context=settings.context,
        token_amount=1,
        asset_id=asset,
        from_account=traders[0],
    )
    _transfer = governMod.GovernanceTransfer(
        source_type="Reward",
        destination_type="Insurance",
        destination=parent.id,
        asset_id=asset,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.pre_source_balance - int(_transfer.calc_transfer_amount)
    assert post_destination_balance == _transfer.pre_destination_balance + int(_transfer.calc_transfer_amount)

    # now transfer back to insurance

    _transfer = governMod.GovernanceTransfer(
        source_type="Insurance",
        source=parent.id,
        destination_type="Insurance",
        destination=child.id,
        asset_id=asset,
    )

    _transfer.propose(proposer)
    _transfer.confirm_transfer_persisted()

    # confirm balances received
    post_source_balance = _transfer.get_source_account_balance()
    post_destination_balance = _transfer.get_destination_account_balance()
    assert post_source_balance == _transfer.pre_source_balance - _transfer.calc_transfer_amount
    assert post_destination_balance == _transfer.pre_destination_balance + _transfer.calc_transfer_amount


@pytest.mark.network_history
@pytest.mark.liquidity_provider
@pytest.mark.full
@pytest.mark.parametrize(
    "test_market1, test_market2, all_traders",
    [
        ("market_future", "new_market_future", "traders"),
    ],
)
def test_lp_fee_account_in_net_history(
    test_market1, test_market2, all_traders, request, proposer, clean_up_restored_datanodes
):
    """
    A datanode restored from network history will contain
    each market's aggregate LP fee accounts which were created
    prior to the restore and these can be retrieved via APIs
    on the new datanode. (0044-LIME-036)
    """
    _market1 = request.getfixturevalue(test_market1)
    _market2 = request.getfixturevalue(test_market2)
    _traders = request.getfixturevalue(all_traders)

    lp_trader = _traders[0]
    trader1 = _traders[1]
    trader2 = _traders[2]
    logging.info(f"{lp_trader=} {trader1=} {trader2=}")
    asset_m1 = _market1.proposal.assetId
    asset_m2 = _market2.proposal.assetId

    lp_m1 = LiquidityProvider(_market1.id, asset_id=asset_m1, sla_provider=lp_trader)
    lp_m1.submit_sla()
    lp_m2 = LiquidityProvider(_market2.id, asset_id=asset_m2, sla_provider=lp_trader)
    lp_m2.submit_sla()

    # Need a longer epoch length to ensure the
    # ACCOUNT_TYPE_LP_LIQUIDITY_FEES is not distributed before the new dn has caught up
    context = settings.get_context()
    utils.reset_epoch(context, "8m")
    governMod.param_change(
        context,
        proposer=proposer,
        voter=proposer,
        keyChange="market.liquidity.providersFeeCalculationTimeStep",
        valChange="1s",
    )
    start_epoch = networkMod.getEpochData().epoch.seq
    logging.info(f"start_epoch {start_epoch=}")

    # market1 cross orders to generate lp fees
    cross_orders_profile_dict = [
        {"market": _market1.id, "size": 1, "price": 951, "side": "Sell", "trader": trader1, "tforce": "GTC"},
        {"market": _market1.id, "size": 1, "price": 951, "side": "Buy", "trader": trader2, "tforce": "GTC"},
    ]

    market1_cross_orders_submitted = ordersMod.submit_limit_orders_to_pool(cross_orders_profile_dict)
    for order in market1_cross_orders_submitted:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_FILLED")

    # market2 cross orders to generate lp fees
    cross_orders_profile_dict = [
        {"market": _market2.id, "size": 2, "price": 951, "side": "Sell", "trader": trader1, "tforce": "GTC"},
        {"market": _market2.id, "size": 2, "price": 951, "side": "Buy", "trader": trader2, "tforce": "GTC"},
    ]

    market2_cross_orders_submitted = ordersMod.submit_limit_orders_to_pool(cross_orders_profile_dict)
    for order in market2_cross_orders_submitted:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_FILLED")

    # get account balances before restore
    # Pre test condition to have a balance > 0
    market1_agg_lp_fees_acct_balance = accountsMod.wait_for_balances_greater(
        [lp_trader], [0], type="Aggregate_LPFees", asset=asset_m1, market=_market1.id
    )

    # get account balances before restore
    # Pre test condition to have a balance > 0
    market2_agg_lp_fees_acct_balance = accountsMod.wait_for_balances_greater(
        [lp_trader], [0], type="Aggregate_LPFees", asset=asset_m2, market=_market2.id
    )

    # Then wait for a new snapshot to be created
    utils.wait_for_new_snapshot()

    # Then create a new datanode from latest network history
    datanode = networkMod.add_datanode(
        context=context,
        datanode_start_block="FROM_LATEST",
        core_node_start_block="FROM_OLD_SNAPSHOT",
        enable_rate_limiting=False,
    )

    with datanode:
        market1_new_dn_agg_lp_fees_acct_balance = accountsMod.get_balances(
            [lp_trader], "Aggregate_LPFees", asset=asset_m1, market=_market1.id
        )
        market2_new_dn_agg_lp_fees_acct_balance = accountsMod.get_balances(
            [lp_trader], "Aggregate_LPFees", asset=asset_m2, market=_market2.id
        )

    current_epoch = networkMod.getEpochData().epoch.seq
    assert start_epoch == current_epoch, "precondition for test, must be in one epoch"
    assert market1_agg_lp_fees_acct_balance[0] == market1_new_dn_agg_lp_fees_acct_balance[0]
    assert market2_agg_lp_fees_acct_balance[0] == market2_new_dn_agg_lp_fees_acct_balance[0]


@pytest.mark.full
@pytest.mark.successor_market
@pytest.mark.future
@pytest.mark.parametrize(
    "same_asset, child_product_type, should_pass",
    [
        (True, "Future", True),
        (False, "Future", False),
        (True, "Perpetual", False),
        (False, "Perpetual", False),
    ],
)
def test_parent_and_child_markets_have_same_settlement_and_margin_assets(
    context, proposer, asset, same_asset, child_product_type, should_pass
):
    """
    0081-SUCM-002 - The product type, settlement asset and margin asset must match between parent and successor;
    if not proposal is rejected (futures to perpetuals):
    """
    asset_id = asset
    parent = Market(context, proposer, assetId=asset_id)
    parent.propose(proposer)
    ordersMod.reset_market(context, parent.id)

    if not same_asset:
        market_asset = Asset()
        market_asset.propose(proposer)
        asset_id = market_asset.id

    child = Market(
        context,
        proposer,
        parent_market_id=parent.id,
        insurance_pool_fraction=0.5,
        assetId=asset_id,
        product=child_product_type,
    )

    if should_pass:
        child.propose(proposer, state="Passed")
        api_successor = marketsTrading.get_market(child.id)
        assert api_successor["parentMarketId"] == parent.id
    else:
        child.propose(proposer, state="Rejected", proposal_exception_expected=True)
        assert child.rejection_reason == "PROPOSAL_ERROR_INVALID_SUCCESSOR_MARKET"

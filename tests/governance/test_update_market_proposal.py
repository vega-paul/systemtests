from decimal import Decimal

import deepdiff
import pytest
from modules.acctsMod import accountsMod

from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from settings import *
from modules.utils import utils
from decorators import *
from modules.govMod.governMod import Market, UpdateMarket, wait_for_proposal_state
from modules.acctsMod.accountsMod import check_account_balances, get_balances
from modules.oraclesMod import oracleMod


@timefunc
@pytest.fixture(autouse=True, scope="module")
def update_market_setup(context):
    if not governMod.network_param_equals("validators.epoch.length", "5s"):
        governMod.param_change(context, "validators.epoch.length", "5s")

    vote_token = governMod.token_threshold(type="UpdateMarket")
    spam_min_vote = Decimal(networkMod.get_network_param("spam.protection.voting.min.tokens").network_parameter.value)

    min_proposal_token = governMod.token_threshold(type="NetworkParam")
    stake_holder_profiles = [
        ("threshold_voter", 2, min_proposal_token),
        ("valid_proposer", 2, vote_token),
        ("spam_min_voter", 2, spam_min_vote),
    ]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context["threshold_voter_traders"] = [x[0] for x in context["threshold_voter"]]
    context["valid_proposer_traders"] = [x[0] for x in context["valid_proposer"]]
    context["spam_min_voter_traders"] = [x[0] for x in context["spam_min_voter"]]
    marketsTrading.traders(context, 2, trader_type="mktupd_traders", deposit=True, new_trader_set=True)


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.updatemarket
def test_update_market(context):
    """
    As the vega network, if a proposal is accepted and the duration required
    before change takes effect is reached, the changes are applied (0028-GOVE-033)
    here we use default offsets

    No updates to market should return same market data

    Verify that a market change proposal gets enacted if enough LPs participate and vote for. (0028-GOVE-027)
    """
    proposer = context["valid_proposer_traders"][0]

    # proposer is lp provider to provide ELS for update
    market = Market(context, proposer)
    market.propose(proposer)
    new_market = marketsTrading.get_market(market.id)
    logging.info(f"market before {new_market}")

    updated_market = UpdateMarket(context, market.id, proposer, data_sources=market.data_sources)
    updated_market.propose(proposer)
    no_update_market = marketsTrading.get_market(market.id)
    logging.info(f"market after {no_update_market}")
    assert len(deepdiff.DeepDiff(new_market, no_update_market, ignore_order=True)) == 0


@pytest.mark.updatemarket
@pytest.mark.full
def test_upd_mkt_majority_vote_for_majority_not_reached(context):
    """
    Verify that a market change proposal does not get enacted if enough LPs participate and vote for BUT governance
    tokens holders participate beyond threshold and vote against (majority not reached). (0028-GOVE-032)

    """
    voter1 = context["spam_min_voter_traders"][0]
    voter2 = context["spam_min_voter_traders"][1]
    voter3 = context["threshold_voter_traders"][0]

    proposer = context["valid_proposer_traders"][0]
    market = Market(context, proposer)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    # provide liquidity from the other two stakeholders
    liq_prov_1 = LiquidityProvider(market_id=market.id, sla_provider=voter1, commit_amount=3000000, fee=0.3)
    liq_prov_1.new_provision()
    liq_prov_2 = LiquidityProvider(market_id=market.id, sla_provider=voter2, commit_amount=3000000, fee=0.3)
    liq_prov_2.new_provision()

    updated_market = UpdateMarket(context, market.id, proposer)
    updated_market.propose(
        proposer, state="Declined", voter_profile=[voter1, voter2, voter3], vote_profile=["Y", "Y", "N"]
    )
    wait_for_proposal_state(prop_id=updated_market.id, state="STATE_DECLINED")
    assert updated_market.declined_reason == "PROPOSAL_ERROR_MAJORITY_THRESHOLD_NOT_REACHED"


@pytest.mark.full
@pytest.mark.updatemarket
def test_upd_mkt_oracle(context):
    """
    Verify that an enacted market change proposal that changes trading terminated oracle
    and price settlement oracle can be settled using transactions from the new oracle keys. (0028-GOVE-012)
    """

    # enact a market with specific oracle condition for negative test
    proposer = context["valid_proposer_traders"][0]
    traders = context["mktupd_traders"][:2]
    assetId = context["AssetID"]
    starting_balances = get_balances(traders, asset=assetId)
    logging.info(f"Starting balances {starting_balances}")
    randomstring = utils.stringRand(5)
    settle_key_name = "oracle.test.settlement" + randomstring
    term_key_name = "oracle.test.termination" + randomstring

    data_sources = oracleMod.DataSource()
    public_key = context["pubkeys"][proposer]
    data_sources.external_term_spec(public_key=public_key, filter_value=False, key_name=term_key_name)
    data_sources.external_settle_spec(
        public_key=public_key, filter_value="1000", filter_condition="GtThanEqual", key_name=settle_key_name
    )

    # propose, terminate and settle first market
    _market = governMod.Market(
        context=context,
        proposer=proposer,
        assetId=assetId,
        dec=3,
        pos_dec=3,
        data_sources=data_sources,
    )
    _market.propose(proposer)
    assetId = marketsTrading.get_product(_market.id)["settlementAsset"]

    check_account_balances(traders, starting_balances, [0, 0], wait=5, asset=assetId)  # commitment removed from balance
    ordersMod.reset_market(context, _market.id)

    # send termination trx from oracle - it should fail
    # wait full timeout length to ensure doesnt terminate
    data_sources.send_message(message={data_sources.term_key_name: "True"}, exception_expected=True)
    marketsTrading.wait_for_market_state(_market.id, "STATE_ACTIVE", timeout=10, wait_timeout=True)

    # submit some orders to cross to create position
    tr1 = context["mktupd_traders"][0]
    tr2 = context["mktupd_traders"][1]
    price = 970.1
    size = 4.1
    settlement_data = 1
    wrong_price = 2

    # Submit the orders in individually as we need the SELL order to be placed first and the BUY after that
    # This is because we need the trade aggressor to be SIDE_BUY for the calculation / balance differences to be correct
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=size,
        price=price,
        side="Sell",
        trader=tr2,
        tforce="GTC",
        already_scaled=False,
    )

    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=size,
        price=price,
        side="Buy",
        trader=tr1,
        tforce="GTC",
        already_scaled=False,
    )

    ordersMod.WaitOrderFilled(order_ref=ord_ref_buy)

    # proposer changes oracle spec condition

    data_sources.external_term_spec(public_key=public_key, filter_value=True, key_name=term_key_name)
    data_sources.external_settle_spec(
        public_key=public_key,
        filter_value=marketsTrading.apply_market_precision(
            override_market_precision=_market.dec, price=settlement_data
        ),
        filter_condition="Equals",
        key_name=settle_key_name,
    )

    updated_market = UpdateMarket(context, _market.id, proposer, data_sources=data_sources)

    updated_market.propose(proposer)

    data_sources.send_message(message={data_sources.term_key_name: "True"})
    marketsTrading.wait_for_market_terminated(_market.id)

    # proposer attempts settlement with price exceeding updated settlement condition
    data_sources.send_settlement_data(price=wrong_price, exception_expected=True)

    with pytest.raises(AssertionError):
        marketsTrading.wait_for_market_settled(_market.id, timeout=10)
    # now send the proper settlement message
    data_sources.send_settlement_data(price=settlement_data)
    # Market settles and balances/fees transferred - confirms settlement was successful
    marketsTrading.wait_for_market_settled(_market.id)
    trade = json.loads(
        utils.scan_events(busEventTypeDict.get("Trade")["Name"], search_list=[ord_id_sell, ord_id_buy], rows_reqd=1)[0]
    )["trade"]

    set_price = marketsTrading.apply_market_precision(market=_market.id, price=settlement_data)
    buyer_diff, seller_diff = marketsTrading.calc_balance_diffs(assetId, trade, settlement_data=set_price)
    assert buyer_diff == -5186420050000000000000
    assert seller_diff == 3989219640000000000000
    check_account_balances(traders, starting_balances, [buyer_diff, seller_diff], wait=35, asset=assetId)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.updatemarket
def test_update_oracle_after_termination(context):
    """
    Test that an already terminated market can still be updated with a
    market update proposal to change the settlement data-sourcing.
    Supports: https://github.com/vegaprotocol/vega/issues/8453
    """

    # enact a market with specific oracle condition for negative test
    proposer = context["valid_proposer_traders"][0]
    traders = context["mktupd_traders"][:2]
    assetId = context["AssetID"]
    starting_balances = get_balances(traders, asset=assetId)
    logging.info(f"Starting balances {starting_balances}")
    randomstring = utils.stringRand(5)
    settle_key_name = "oracle.test.settlement" + randomstring
    term_key_name = "oracle.test.termination" + randomstring

    term_time = time.time() + 30
    data_sources = oracleMod.DataSource()
    data_sources.external_settle_spec(
        public_key=utils.trader_lookup(proposer),
        key_name=settle_key_name,
        filter_value="1000",
        filter_condition="GtThanEqual",
    )
    data_sources.internal_term_spec(filter_value=int(term_time), filter_condition="GtThanEqual")

    # propose, terminate and settle first market
    _market = governMod.Market(
        context=context,
        proposer=proposer,
        assetId=assetId,
        dec=3,
        pos_dec=3,
        data_sources=data_sources,
    )
    _market.propose(proposer)
    ordersMod.reset_market(context, _market.id)
    marketsTrading.wait_for_market_terminated(_market.id, timeout=50)

    # proposer changes oracle spec condition
    data_sources.external_settle_spec(
        public_key=utils.trader_lookup(proposer),
        key_name=settle_key_name,
        filter_value=marketsTrading.apply_market_precision(override_market_precision=_market.dec, price="100"),
        filter_condition="Equals",
    )
    data_sources.internal_term_spec(
        filter_value=int(term_time),  # the internal timestamp is kept the same but it is now in the past
        filter_condition="GtThanEqual",
    )

    updated_market = UpdateMarket(context, _market.id, proposer, data_sources=data_sources)

    updated_market.propose(proposer)

    # check we're still terminated
    marketsTrading.wait_for_market_terminated(_market.id)

    # would have settled with the old oracle filter, check it doesn't
    data_sources.send_settlement_data(price="2000", exception_expected=True)
    with pytest.raises(AssertionError):
        marketsTrading.wait_for_market_settled(_market.id, timeout=10)

    # now send a message that would work with the new filter
    data_sources.send_settlement_data(price="100")
    marketsTrading.wait_for_market_settled(_market.id)


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/5305")
@pytest.mark.full
@pytest.mark.updatemarket
def test_upd_mkt_price_mon_bounds(context):
    """
    Verify that an enacted market change proposal that changes price monitoring bounds enters a
    price monitoring auction upon the new bound being breached (0028-GOVE-034)
    """
    # enact a market with active price monitoring
    proposer = context["valid_proposer_traders"][0]
    market = Market(
        context,
        proposer,
        assetId=context["AssetID"],
        price_mon_triggers={"horizon": 5, "auctionExtension": 10, "probability": "0.95"},
    )

    market.propose(proposer)
    ordersMod.reset_market(context, market.id)
    assert marketsTrading.market_check(marketId=market.id) is None

    # proposer changes price mon spec
    updated_market = UpdateMarket(
        context, market.id, proposer, price_mon_triggers={"horizon": 5, "auctionExtension": 10, "probability": "0.8"}
    )
    updated_market.propose(proposer)

    # get price bounds
    minValidPrice = marketsTrading.return_price_bounds(market.id)[0]
    assert marketsTrading.market_check(marketId=market.id) is None

    # now attempt trade inside price bounds -> continuous
    tr1 = context["valid_proposer_traders"][0]
    tr2 = context["valid_proposer_traders"][1]
    size = marketsTrading.apply_position_precision(market=market.id, size=4.1)
    order_profile_dict = [
        {
            "market": market.id,
            "price": minValidPrice,
            "side": "Buy",
            "size": size,
            "trader": tr1,
            "tforce": "GTC",
            "already_scaled": True,
        },
        {
            "market": market.id,
            "price": minValidPrice,
            "side": "Sell",
            "size": size,
            "trader": tr2,
            "tforce": "GTC",
            "already_scaled": True,
        },
    ]
    orders = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    marketsTrading.wait_for_trade(market.id, orders[0][1], orders[1][1])

    # ensure market state still continuous
    assert marketsTrading.market_check(marketId=market.id) is None

    # get price bounds again as previous trade may adjust boundaries
    maxValidPrice = marketsTrading.return_price_bounds(market.id)[1]
    order_profile_dict = [
        {
            "market": market.id,
            "price": maxValidPrice,
            "side": "Buy",
            "size": size,
            "trader": tr1,
            "tforce": "GTC",
            "already_scaled": True,
        },
        {
            "market": market.id,
            "price": maxValidPrice,
            "side": "Sell",
            "size": size,
            "trader": tr2,
            "tforce": "GTC",
            "already_scaled": True,
        },
    ]
    orders = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    marketsTrading.wait_for_trade(market.id, orders[0][1], orders[1][1])

    # ensure market state still continuous
    assert marketsTrading.market_check(marketId=market.id) is None

    time.sleep(5)
    # now attempt trade outside price bounds -> auction
    adj = marketsTrading.apply_market_precision(market=market.id, price=1)
    min_valid_price_outside = int(marketsTrading.return_price_bounds(market.id)[0]) - adj
    order_profile_dict = [
        {
            "market": market.id,
            "price": min_valid_price_outside,
            "side": "Buy",
            "size": size,
            "trader": tr1,
            "tforce": "GTC",
            "already_scaled": True,
        },
        {
            "market": market.id,
            "price": min_valid_price_outside,
            "side": "Sell",
            "size": size,
            "trader": tr2,
            "tforce": "GTC",
            "already_scaled": True,
        },
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    assert marketsTrading.market_check(marketId=market.id, reqd_state="TRADING_MODE_MONITORING_AUCTION") is None

    # submit orders to cross inside boundries to move back leave price monitoring
    ordersMod.leave_price_mon_auction(context, market.id)
    assert marketsTrading.market_check(marketId=market.id) is None
    # now attempt trade outside price bounds -> auction
    time.sleep(5)
    max_valid_price_outside = int(marketsTrading.return_price_bounds(market.id)[1]) + adj
    order_profile_dict = [
        {
            "market": market.id,
            "price": max_valid_price_outside,
            "side": "Buy",
            "size": size,
            "trader": tr1,
            "tforce": "GTC",
            "already_scaled": True,
        },
        {
            "market": market.id,
            "price": max_valid_price_outside,
            "side": "Sell",
            "size": size,
            "trader": tr2,
            "tforce": "GTC",
            "already_scaled": True,
        },
    ]
    utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    assert marketsTrading.market_check(marketId=market.id, reqd_state="TRADING_MODE_MONITORING_AUCTION") is None


@pytest.mark.full
@pytest.mark.updatemarket
def test_upd_mkt_targetstake_timewindow(context):
    """
    Verify that an enacted market change proposal that reduces market.stake.target.timeWindow
    leads to a reduction in target stake if recent open interest is less than historical open
     interest (0028-GOVE-031)
    """
    traders = marketsTrading.traders(context, count=2, trader_type="tm_traders", deposit=True, new_trader_set=True)
    context["tm_traders"] = traders
    proposer = context["valid_proposer_traders"][0]
    time_window_default = 20
    market = Market(
        context,
        proposer,
        time_window=time_window_default,
        scaling_factor=1,
        triggering_ratio=1,
        auction_extension=1,
    )
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    # capture start time of 60s time window for max_io calc
    start_time = time.time()
    tr1 = context["tm_traders"][0]
    tr2 = context["tm_traders"][1]
    order_profile_dict = [
        {"market": market.id, "price": 990, "side": "Buy", "size": 10, "trader": tr1, "tforce": "GTC"},
        {"market": market.id, "price": 990, "side": "Sell", "size": 10, "trader": tr2, "tforce": "GTC"},
    ]
    orders = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.WaitOrderFilled(orders[0][0])

    now_first_period = time.time()
    time_left = time_window_default - (now_first_period - start_time)
    logging.info(f"In time period after market enactment - remaining time {time_left}s")
    time.sleep(time_window_default - (now_first_period - start_time))  # leaves timewindow time_window_default
    start_second_period = time.time()

    # measure openInterest over previous time period
    first_oi = marketsTrading.get_market_data(market.id, "openInterest")  # for previous time window
    assert first_oi == "1500000"  # includes orders during reset market
    order_profile_dict = [
        {"market": market.id, "price": 990, "side": "Sell", "size": 5, "trader": tr1, "tforce": "GTC"},
        {"market": market.id, "price": 990, "side": "Buy", "size": 5, "trader": tr2, "tforce": "GTC"},
    ]
    orders = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.WaitOrderFilled(orders[0][0])

    now_second_period = time.time()
    time_left = time_window_default - (now_second_period - start_second_period)
    logging.info(f"In time period once 1st time window elapsed - remaining time {time_left}s")
    time.sleep(time_left)  # leaves timewindow time_window_default

    # max_OI is taking the largest openinterest across the 60s time_window
    second_oi = marketsTrading.get_market_data(market.id, "openInterest")
    assert second_oi == "1000000"

    # reduce time window by 50%
    updated_market = UpdateMarket(context, market.id, proposer, time_window=5, scaling_factor=1.0)
    updated_market.propose(proposer)

    post_update_oi = marketsTrading.get_market_data(market.id, "openInterest")
    # because reduced time_window we should only pick up max_oi over new time window rather than the default time window
    # should now ignore orders during reset market
    assert second_oi == "1000000"


@pytest.mark.updatemarket
@pytest.mark.full
def test_party_requirements_for_update_market_trx(context):
    """
    Verify that if `governance.proposal.updateMarket.minProposerEquityLikeShare = 0.00001` and if a party has no
    equity-like share in the market, but meets the `governance.proposal.updateMarket.minProposerBalance`
    threshold then said party can submit a market change proposal 0028-GOVE-134
    """
    governMod.param_change(context, "governance.proposal.updateMarket.minProposerEquityLikeShare", "0.00001")
    min_proposer_els = float(
        networkMod.get_network_param(
            "governance.proposal.updateMarket.minProposerEquityLikeShare"
        ).network_parameter.value
    )
    min_proposer_balance = governMod.minimum_proposer_stake("UpdateMarket")
    stake_holder_profiles = [("below_min_update_market", 1, min_proposer_balance - 1)]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles, deposit=False)
    proposer = context["valid_proposer_traders"][0]
    update_proposer = context["valid_proposer_traders"][1]
    update_proposer_pk = context["pubkeys"][update_proposer]

    # Party meets the minProposerBalance and has no ELS - enacts

    market = Market(context, proposer)
    market.propose(proposer)
    els = marketsTrading.get_party_els(market.id, update_proposer_pk)
    assert els == 0
    updated_market = UpdateMarket(context, market.id, update_proposer)
    updated_market.propose(update_proposer)

    # Party meets the minProposerBalance and ELS<minProposerEquityLikeShare - proposal enacts

    governMod.param_change(context, "governance.proposal.updateMarket.minProposerEquityLikeShare", "0.5")
    market = Market(context, proposer)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)
    # submit LP to get a positive ELS - desposit enough tokens to satisfy LP
    astsMod.deposit_asset(context, trader_id=update_proposer, asset_id=context["AssetID"], amount=500000)

    lp_ref = utils.stringRand(10)
    liq_prov = LiquidityProvider(
        market_id=market.id,
        asset_id=context["AssetID"],
        sla_provider=update_proposer,
        commit_amount=200000,
        fee=0.01,
        ref=lp_ref,
    )
    liq_prov.new_provision()
    utils.pause_until_new_epoch()
    lp = liq_prov.get_lps_by_market_trader(expected_count=1)
    assert lp[0]["node"]["status"] == "STATUS_ACTIVE"

    els = marketsTrading.get_party_els(market.id, update_proposer_pk, wait=True)
    assert els > 0
    updated_market = UpdateMarket(context, market.id, update_proposer)
    updated_market.propose(update_proposer)

    # party has less than minProposerBalance staked and an ELS<minProposerEquityLikeShare - proposal rejects

    below_update_proposer = context["below_min_update_market"][0][0]
    below_update_proposer_pk = context["below_min_update_market"][0][1]
    market = Market(context, proposer)
    market.propose(proposer)
    els = marketsTrading.get_party_els(market.id, below_update_proposer_pk)
    assert els < min_proposer_els
    updated_market = UpdateMarket(context, market.id, below_update_proposer)
    updated_market.propose(below_update_proposer, state="Rejected", proposal_exception_expected=True)
    assert updated_market.rejection_reason == "PROPOSAL_ERROR_INSUFFICIENT_TOKENS"

    # Party does not meet the minProposerBalance and ELS>minProposerEquityLikeShare  - fails to meet participation
    # threshold - proposal declines

    governMod.param_change(context, "governance.proposal.updateMarket.minProposerEquityLikeShare", "0.3")
    min_proposer_els = float(
        networkMod.get_network_param(
            "governance.proposal.updateMarket.minProposerEquityLikeShare"
        ).network_parameter.value
    )

    market = Market(context, proposer)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    # submit LP to get a positive ELS - deposit enough tokens to satisfy LP

    # For the update markets you have the possibility to submit a proposal or vote for the proposal with either enough
    # stake or enough lp share, it's not required to have one or the other, only one of those is enough.
    # Now when the vote closes, the first of these count which reach the required participation for the vote to pass,
    # makes the vote pass. e.g: lp share > requiredParticipation OR stake > requiredParticipation.
    astsMod.deposit_asset(context, trader_id=below_update_proposer, asset_id=context["AssetID"], amount=500000)

    lp_ref = utils.stringRand(10)
    liq_prov = LiquidityProvider(
        market_id=market.id,
        asset_id=context["AssetID"],
        sla_provider=below_update_proposer,
        commit_amount=200000,
        fee=0.01,
        ref=lp_ref,
    )
    liq_prov.new_provision()

    utils.pause_until_new_epoch()
    lp = liq_prov.get_lps_by_market_trader(expected_count=1)
    assert lp[0]["node"]["status"] == "STATUS_ACTIVE"

    els = marketsTrading.get_party_els(market.id, below_update_proposer_pk, wait=True)
    assert els > 0 and els > min_proposer_els
    updated_market = UpdateMarket(context, market.id, below_update_proposer)
    updated_market.propose(below_update_proposer, state="Declined", proposal_exception_expected=True)
    assert updated_market.declined_reason == "PROPOSAL_ERROR_MAJORITY_THRESHOLD_NOT_REACHED"


@pytest.mark.updatemarket
@pytest.mark.full
def test_network_proposals_requiredParticipationLP_param_change_impact(context):
    """
    0028-GOVE-065
    Change of the network parameter governance.proposal.updateMarket.requiredParticipationLP will immediately change the
    required LP vote participation (measured in ELS) a market change proposal requires for all future proposals.
    Proposals that have already been submitted are not affected.
    """

    sh1 = context["valid_proposer_traders"][0]
    sh2 = context["spam_min_voter_traders"][0]
    sh3 = context["spam_min_voter_traders"][1]

    # propose a market with a valid proposer
    market = Market(context, proposer=sh1)
    market.propose(sh1)
    ordersMod.reset_market(context, market.id)

    # provide liquidity from the other two stakeholders
    liq_prov1 = LiquidityProvider(market_id=market.id, sla_provider=sh2, commit_amount=2000000, fee=0.3)
    liq_prov1.new_provision()

    liq_prov2 = LiquidityProvider(market_id=market.id, sla_provider=sh3, commit_amount=3000, fee=0.3)
    liq_prov2.new_provision()

    proposal_dict = [
        {"proposer": sh1, "keyChange": "governance.proposal.updateMarket.requiredMajority", "valChange": "0.5"},
        {"proposer": sh1, "keyChange": "governance.proposal.updateMarket.requiredMajorityLP", "valChange": "0.5"},
        {"proposer": sh1, "keyChange": "governance.proposal.updateMarket.requiredParticipationLP", "valChange": "0"},
    ]
    utils.submit_to_pool(context, governMod.param_change, proposal_dict)

    market_upd = UpdateMarket(context, proposer=sh1, marketId=market.id)
    market_upd.propose(sh1, voter_profile=[sh2, sh3], vote_profile=["Y", "N"], state="Enacted")

    market_upd = UpdateMarket(context, proposer=sh1, marketId=market.id, enactTimeOffset=20)
    market_upd.propose(sh1, voter_profile=[sh2, sh3], vote_profile=["Y", "N"], state="Passed")
    governMod.param_change(context, "governance.proposal.updateMarket.requiredParticipationLP", "0.99")
    assert governMod.GetProposalByID(market_upd.id)["data"]["proposal"]["state"] == "STATE_PASSED"
    wait_for_proposal_state(prop_id=market_upd.id, state="STATE_ENACTED", wait=20)

    market_upd = UpdateMarket(context, proposer=sh1, marketId=market.id)
    market_upd.propose(sh1, voter_profile=[sh2, sh3], vote_profile=["Y", "N"], state="Declined")


@pytest.mark.updatemarket
@pytest.mark.full
def test_network_proposals_requiredMajorityLP_param_change_impact(context):
    """
    0028-GOVE-066
    Change of the network parameter governance.proposal.updateMarket.requiredMajorityLP will immediately change the
    required LP vote majority (measured in ELS) a market change proposal requires for all future proposals. Proposals
    that have already been submitted are not affected.
    """

    sh1 = context["valid_proposer_traders"][0]
    sh2 = context["spam_min_voter_traders"][0]
    sh3 = context["spam_min_voter_traders"][1]

    # propose a market with a valid proposer
    market = Market(context, proposer=sh1)
    market.propose(sh1)
    ordersMod.reset_market(context, market.id)

    # provide liquidity from the other two stakeholders
    liq_prov1 = LiquidityProvider(market_id=market.id, sla_provider=sh2, commit_amount=2000000, fee=0.3)
    liq_prov1.new_provision()

    liq_prov2 = LiquidityProvider(market_id=market.id, sla_provider=sh3, commit_amount=3000, fee=0.3)
    liq_prov2.new_provision()

    proposal_dict = [
        {"proposer": sh1, "keyChange": "governance.proposal.updateMarket.requiredMajority", "valChange": "0.5"},
        {"proposer": sh1, "keyChange": "governance.proposal.updateMarket.requiredMajorityLP", "valChange": "0.5"},
        {"proposer": sh1, "keyChange": "governance.proposal.updateMarket.requiredParticipationLP", "valChange": "0"},
    ]
    utils.submit_to_pool(context, governMod.param_change, proposal_dict)

    market_upd = UpdateMarket(context, proposer=sh1, marketId=market.id)
    market_upd.propose(sh1, voter_profile=[sh2, sh3], vote_profile=["Y", "N"], state="Enacted")

    market_upd = UpdateMarket(context, proposer=sh1, marketId=market.id, enactTimeOffset=20)
    market_upd.propose(sh1, voter_profile=[sh2, sh3], vote_profile=["Y", "N"], state="Passed")
    governMod.param_change(context, "governance.proposal.updateMarket.requiredMajorityLP", "0.99")
    assert governMod.GetProposalByID(market_upd.id)["data"]["proposal"]["state"] == "STATE_PASSED"
    wait_for_proposal_state(prop_id=market_upd.id, state="STATE_ENACTED", wait=20)

    market_upd = UpdateMarket(context, proposer=sh1, marketId=market.id)
    market_upd.propose(sh1, voter_profile=[sh2, sh3], vote_profile=["Y", "N"], state="Declined")


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/9239")
@pytest.mark.updatemarket
@pytest.mark.full
def test_reject_update_due_to_ELS(context, opening_auction_future_market, traders):
    """
    Verify that a party with 0 balance of the governance token and insufficient ELS sees their market change proposal rejected after submission. (0028-GOVE-118)
    """

    # market is opening auction
    market = opening_auction_future_market

    min_proposal_token = governMod.token_threshold(type="UpdateMarket")
    stake_holder_profiles = [("lp_proposer_for_update", 1, min_proposal_token)]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    vega_trader_lp = context["lp_proposer_for_update"][0][0]

    # submit orders to increase target stake

    oref1, oid1 = ordersMod.limit_order_submit(
        context,
        market=market.id,
        size=1,
        price=1000,
        side="Buy",
        trader=traders[0],
        tforce="GFA",
    )

    oref2, oid2 = ordersMod.limit_order_submit(
        context,
        market=market.id,
        size=1,
        price=1000,
        side="Sell",
        trader=traders[1],
        tforce="GFA",
    )

    marketsTrading.market_check(market.id, "TRADING_MODE_OPENING_AUCTION")

    ordersMod.wait_for_order_status(oref2, status="STATUS_ACTIVE")
    ordersMod.wait_for_order_status(oref1, status="STATUS_ACTIVE")

    min_proposer_els = float(
        networkMod.get_network_param(
            "governance.proposal.updateMarket.minProposerEquityLikeShare"
        ).network_parameter.value
    )

    # one party submits sufficient liquidity commitment
    lp = LiquidityProvider(market_id=market.id)
    lp.new_provision()
    lp.wait_for_lp_state()

    # submit insufficient liquidity commitment
    lp = LiquidityProvider(market_id=market.id, sla_provider=vega_trader_lp, commit_amount=1)
    lp.new_provision()
    lp.wait_for_lp_state()

    # LP provider attempts market update = should be declined
    els = marketsTrading.get_party_els(market_id=market.id, pubkey=utils.trader_lookup(vega_trader_lp))
    assert els < min_proposer_els
    market_upd = UpdateMarket(context, proposer=vega_trader_lp, marketId=market.id)
    market_upd.propose(vega_trader_lp, state="Declined", proposal_exception_expected=True)
    assert market_upd.declined_reason == "PROPOSAL_ERROR_PARTICIPATION_THRESHOLD_NOT_REACHED"


@pytest.mark.updatemarket
@pytest.mark.full
def test_update_during_voting(context, proposer):
    """
    A market that's attempting to modify any parameters on a market in proposed state (i.e. voting hasn't completed)
    will be rejected. (0028-GOVE-069)
    """
    _m = governMod.Market(context, proposer, closeTimeOffset=30, enactTimeOffset=32)
    _m.propose(proposer, state="Open")
    market_upd = UpdateMarket(context, marketId=_m.id, proposer=proposer)
    market_upd.propose(proposer, state="Rejected", proposal_exception_expected=True)
    assert market_upd.rejection_reason == "PROPOSAL_ERROR_INVALID_MARKET"
    assert market_upd.error_details == "original market proposal is still open"


@pytest.mark.updatemarket
@pytest.mark.full
def test_update_market_commitmentMinTimeFraction(context, proposer, new_traders):
    """
    0044-LIME-089
    If a liquidity provider has
      fraction_of_time_on_book = 0.3,
      market.liquidity.commitmentMinTimeFraction = 0.0,
      market.liquidity.sla.nonPerformanceBondPenaltySlope = 0.7,
      market.liquidity.sla.nonPerformanceBondPenaltyMax = 0.6
    and the market parameter change market.liquidity.commitmentMinTimeFraction = 0.6 is enacted during the epoch
    then at the end of the current epoch LP will not forfeit any of their bond stake.
    If the LP has fraction_of_time_on_book = 0.3 at the end of the next epoch at the end of the next epoch,
    the LP will have their bond slashed.
    """
    batch = utils.BatchProposals()
    batch.add_np(
        "market.liquidity.sla.nonPerformanceBondPenaltyMax", "0.6", state="Enacted", proposal_exception_expected=False
    )
    batch.add_np(
        "market.liquidity.sla.nonPerformanceBondPenaltySlope", "0.7", state="Enacted", proposal_exception_expected=False
    )
    batch.create_proposers(2)
    batch.submit()

    # 20s makes it easier to arrange test
    utils.reset_epoch(context=context, epoch_len="20s")

    market = Market(context, proposer=proposer, sla_commitment_min_time_fraction=0)  # , sla_submit=False)
    market.propose(proposer)

    lp_trader = new_traders[0]
    trader1 = new_traders[1]
    trader2 = new_traders[2]

    lp = LiquidityProvider(market.id, market.assetId, sla_provider=lp_trader, commit_amount=400)
    lp.new_provision()

    # lp orders to meet sla
    lp_buy_or, lp_buy_oi = ordersMod.limit_order_submit(
        context=context, market=market.id, size=20000, price=97, side="Buy", trader=lp_trader, tforce="GTC"
    )

    lp_sell_or, _ = ordersMod.limit_order_submit(
        # context=context, market=market.id, size=20000, price=102, side="Sell", trader=lp_trader, tforce="GTC"
        context=context,
        market=market.id,
        size=20000,
        price=97,
        side="Sell",
        trader=lp_trader,
        tforce="GTC",
    )

    for lp_or in [lp_buy_or, lp_sell_or]:
        ordersMod.wait_for_order_status(order_ref=lp_or, status="STATUS_ACTIVE")

    # move market to continuous trading
    cross_order_profile_dict = [
        {"market": market.id, "size": 1, "price": 99, "side": "Buy", "trader": trader1, "tforce": "GTC"},
        {"market": market.id, "size": 1, "price": 99, "side": "Sell", "trader": trader2, "tforce": "GTC"},
    ]
    cross_orders_submitted = ordersMod.submit_limit_orders_to_pool(cross_order_profile_dict)
    for order in cross_orders_submitted:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_FILLED")

    mkt_trad_mode = marketsTrading.get_market_data(marketId=market.id, marketData="marketTradingMode")
    assert mkt_trad_mode == "TRADING_MODE_CONTINUOUS"

    # test
    utils.pause_until_new_epoch()
    start_epoch = networkMod.getEpochData().epoch.seq
    logging.info(f"start_epoch {start_epoch=}")

    # sleep for 6 seconds in a 20s epoch
    time.sleep(6)

    # cancel order so that lp does not meet their sla for the rest of epoch
    # lp has fraction of time on book = 6s so 6s/20s = 0.3
    ordersMod.cancel_order(context=context, market=market.id, trader=lp_trader, orderId=lp_buy_oi, confirm_cancel=True)

    # update market parameter
    _update = governMod.UpdateMarket(
        context, marketId=market.id, proposer=proposer, sla_commitment_min_time_fraction=0.6
    )
    _update.propose(proposer)

    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Test pre-requisite, we should be in {start_epoch=}"
    # ledger event could have multiple entries
    # filter to a specific entry
    bond_penalty_event_start_epoch = utils.get_bond_penalty_ledger_events(market.id, lp.sla_provider, start_epoch)

    assert len(bond_penalty_event_start_epoch) == 0, f"Bond penalty not expected {bond_penalty_event_start_epoch=}"

    # Test2 Next epoch bond penalty applies
    # lp orders to meet sla
    lp_buy_or2, lp_buy_oi2 = ordersMod.limit_order_submit(
        context=context, market=market.id, size=20000, price=970, side="Buy", trader=lp_trader, tforce="GTC"
    )

    ordersMod.wait_for_order_status(order_ref=lp_buy_or2, status="STATUS_ACTIVE")

    # new epoch
    utils.pause_until_new_epoch()

    current_epoch = networkMod.getEpochData().epoch.seq
    logging.info(f"current_epoch {current_epoch=}")

    # sleep for 6 seconds in a 20s epoch
    time.sleep(6)

    # cancel order so that lp does not meet their sla for the rest of epoch
    # lp has fraction of time on book = 6s so 6s/20s = 0.3
    ordersMod.cancel_order(context=context, market=market.id, trader=lp_trader, orderId=lp_buy_oi2, confirm_cancel=True)

    assert current_epoch == networkMod.getEpochData().epoch.seq, f"Test pre-requisite, we should be in {current_epoch=}"
    # ledger event could have multiple entries
    # filter to a specific entry
    bond_penalty_event_current_epoch = utils.get_bond_penalty_ledger_events(market.id, lp.sla_provider, current_epoch)
    bond_penalty_entry_current_epoch = utils.get_entry_from_ledger_event(
        events=bond_penalty_event_current_epoch,
        from_market=market.id,
        from_trader=lp.sla_provider,
        transfer_type=txferTypeDict.get("SLABondPenalty")["Name"],
        from_account_type=accTypeDict.get("Bond")["Name"],
        to_account_type=accTypeDict.get("Insurance")["Name"],
    )
    penalty_amount_current_epoch = int(bond_penalty_entry_current_epoch["amount"])

    assert penalty_amount_current_epoch > 0, f"Bond penalty for LP party expected {bond_penalty_entry_current_epoch=}"


@pytest.mark.full
@pytest.mark.updatemarket
def test_update_market_opening_auction(context):
    """
    0028-GOVE-070
    A market change proposal that's to modify any parameters on a market in pending state
    (i.e. voting has successfully completed and the market is in the opening auction) will
    be accepted and if it's the enactment time happens to be before the opening
    auction ends then the proposed modification is enacted.
    """
    proposer = context["valid_proposer_traders"][0]

    # propose market that will stay in pending state
    market = Market(context, proposer, enactTimeOffset=60)
    market.propose(proposer, state="Passed")
    marketsTrading.wait_for_market_state(market.id, expected_state="STATE_PENDING")

    # lets change data-sources to a different key
    wallet_id = context["valid_proposer_traders"][1]
    public_key = context["pubkeys"][wallet_id]
    data_sources = oracleMod.DataSource()
    data_sources.external_term_spec(public_key=public_key)
    data_sources.external_settle_spec(public_key=public_key)

    updated_market = UpdateMarket(context, market.id, proposer, data_sources=data_sources)
    updated_market.propose(proposer)

    # check the market state is still pending
    marketsTrading.wait_for_market_state(market.id, expected_state="STATE_PENDING")

    # and that we can now terminate with the new data source
    data_sources.send_termination_value("True")
    marketsTrading.wait_for_market_state(market.id, expected_state="STATE_CANCELLED")


@pytest.mark.full
@pytest.mark.updatemarket
def test_update_market_els_min(context):
    """
    0028-GOVE-064
    Change of the network parameter governance.proposal.updateMarket.minProposerEquityLikeShare
    will immediately change the minimum proposer ELS for a market change proposal for all future proposals.
    Proposals that have already been submitted are not affected.
    """

    governMod.param_change(context, "governance.proposal.updateMarket.minProposerEquityLikeShare", "0.3")

    # propose a market
    proposer = context["valid_proposer_traders"][0]
    market = Market(context, proposer)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    # make an LP who will not have enough VEGA tokens to vote but will have enough ELS
    stake_holder_profiles = [("below_min_update_market", 1, governMod.minimum_proposer_stake("UpdateMarket") - 1)]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles, deposit=False)

    els_proposer = context["below_min_update_market"][0][0]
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

    # the ELS proposer will now propose a market update which will be accepted and will be in a PASSED state
    updated_market = UpdateMarket(context, market.id, els_proposer, enactTimeOffset=25)
    updated_market.propose(els_proposer, state="Passed", voter_profile=[proposer], vote_profile=["Y"])

    # we change the network parameter such that the ELS proposer no longer has enough ELS to propose
    governMod.param_change(context, "governance.proposal.updateMarket.minProposerEquityLikeShare", "1")
    updated_market2 = UpdateMarket(context, market.id, els_proposer, data_sources=market.data_sources)
    updated_market2.propose(els_proposer, state="Rejected", proposal_exception_expected=True)
    assert updated_market2.rejection_reason == "PROPOSAL_ERROR_INSUFFICIENT_TOKENS"

    # check first update proposal is still in passed state, and wait for it to enact
    first_update_state = governMod.GetProposalByID(updated_market.id)["data"]["proposal"]["state"]
    assert first_update_state == "STATE_PASSED", f"test finished too quick, first update should still be PASSED"
    wait_for_proposal_state(updated_market.id, state="STATE_ENACTED", wait=15)

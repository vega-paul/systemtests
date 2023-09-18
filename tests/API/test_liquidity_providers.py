from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.utils import utils
import settings
import logging

import pytest
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.marketTrad import marketsTrading


@pytest.mark.liquidity
@pytest.mark.full
@pytest.mark.parametrize(
    "test_market1, test_market2, all_traders",
    [
        ("market_future", "new_market_future", "traders"),
    ],
)
def test_liquidity_providers_api(test_market1, test_market2, all_traders, request):
    """
    - Through the LiquidityProviders API, I can list all active liquidity providers fee share information
        GRPC (0044-LIME-057)
        GRAPHQL (0044-LIME-058)
        REST (0044-LIME-059)

    - Through the LiquidityProviders API, liquidity score, average entry valuation and equity-like share
      of each active LP can be obtained
        GRPC (0042-LIQF-050)
        GRAPHQL (0042-LIQF-051)
        REST (0042-LIQF-052)
    Note: By Liquidity score we mean averageScore in liquidityFeeShare block in the response

    Setup: All active LPs
        2 markets
        2 lps
        market1 - default, lp1 lp2 commit liquidity
        market2 - default, lp1 commit liquidity
    """
    _market1 = request.getfixturevalue(test_market1)
    _market2 = request.getfixturevalue(test_market2)
    traders = request.getfixturevalue(all_traders)

    default_lp = settings.context[settings.sla_party][0]
    lp1_trader = traders[0]
    lp2_trader = traders[1]
    trader1 = traders[2]
    trader2 = traders[3]
    logging.info(f"{default_lp=} {lp1_trader=} {lp2_trader=} {trader1=} {trader2=}")
    assetId = _market1.proposal.assetId
    commitment = settings.sla_default_commitment

    # Create lps for market1
    lp1_market1 = LiquidityProvider(_market1.id, assetId, lp1_trader, commitment, 0.3)
    lp1_market1.new_provision()
    lp1_market1.wait_for_lp_state()

    lp2_market1 = LiquidityProvider(_market1.id, assetId, lp2_trader, "10000", 0.2)
    lp2_market1.new_provision()
    lp2_market1.wait_for_lp_state()

    default_lp_market1 = _market1.proposal.liquidity_provider.sla_provider

    # Create lps for market2
    lp1_market2 = LiquidityProvider(_market2.id, assetId, lp1_trader, commitment, 0.03)
    lp1_market2.new_provision()
    lp1_market2.wait_for_lp_state()

    default_lp_market2 = _market2.proposal.liquidity_provider.sla_provider

    # if els > 0 then we can assume feeshare emitted in market data event
    assert marketsTrading.get_party_els(_market1.id, settings.get_context()["pubkeys"][lp1_trader]) > 0
    assert marketsTrading.get_party_els(_market1.id, settings.get_context()["pubkeys"][lp2_trader]) > 0
    assert marketsTrading.get_party_els(_market1.id, settings.get_context()["pubkeys"][default_lp_market1]) > 0
    assert marketsTrading.get_party_els(_market2.id, settings.get_context()["pubkeys"][lp1_trader]) > 0
    assert marketsTrading.get_party_els(_market2.id, settings.get_context()["pubkeys"][lp1_trader]) > 0
    assert marketsTrading.get_party_els(_market2.id, settings.get_context()["pubkeys"][default_lp_market2]) > 0

    # gql query - all lps for market
    market_gql = lp1_market1.gql_get_market_fee_share()
    check_response_market_fee_share_param(market_gql, _market1.id, [lp1_trader, lp2_trader, default_lp_market1])

    # REST - all lps for market
    market_rest = lp1_market1.rest_get_market_fee_share()
    check_response_market_fee_share_param(market_rest, _market1.id, [lp1_trader, lp2_trader, default_lp_market1])

    # grpc - all lps for market
    market_grpc = lp1_market1.get_market_fee_share()
    check_response_market_fee_share_param(market_grpc, _market1.id, [lp1_trader, lp2_trader, default_lp_market1])

    lp1_party = settings.context["pubkeys"][lp1_trader]

    # gql - all markets for lp
    lp_gql = lp1_market1.gql_get_lp_fee_share()
    check_response_lp_fee_share_param(lp_gql, [_market1.id, _market2.id], lp1_party)

    # rest - all markets for lp
    lp_rest = lp1_market1.rest_get_lp_fee_share()
    check_response_lp_fee_share_param(lp_rest, [_market1.id, _market2.id], lp1_party)

    # grpc - all markets for lp
    lp_grpc = lp1_market1.get_lp_fee_share()
    check_response_lp_fee_share_param(lp_grpc, [_market1.id, _market2.id], lp1_party)

    # gql query - lp and market
    market_lp_gql = lp1_market1.gql_get_lp_market_fee_share()
    check_response_lp_market_fee_share_param(market_lp_gql, _market1.id, lp1_party)

    # rest query - lp and market
    market_lp_rest = lp1_market1.rest_get_lp_market_fee_share()
    check_response_lp_market_fee_share_param(market_lp_rest, _market1.id, lp1_party)

    # grpc query - lp and market
    market_lp = lp1_market1.get_lp_market_fee_share()
    check_response_lp_market_fee_share_param(market_lp, _market1.id, lp1_party)


@pytest.mark.liquidity
@pytest.mark.full
@pytest.mark.parametrize(
    "test_market, all_traders",
    [
        ("new_market_future", "traders"),
    ],
)
def test_not_active_liquidity_providers_api(test_market, all_traders, request):
    """
    Inactive LPs are not returned
    - Through the LiquidityProviders API, I can list all active liquidity providers fee share information
        GRPC (0044-LIME-057)
        GRAPHQL (0044-LIME-058)
        REST (0044-LIME-059)
    """
    _market = request.getfixturevalue(test_market)
    traders = request.getfixturevalue(all_traders)

    lp1_trader = traders[0]
    lp2_trader = traders[1]
    trader1 = traders[2]
    trader2 = traders[3]
    logging.info(f"{lp1_trader=} {lp2_trader=} {trader1=} {trader2=}")
    assetId = _market.proposal.assetId
    commitment = settings.sla_default_commitment

    # lp commitment is provided in the fixture
    # we need the lp object to query the api
    lp1 = LiquidityProvider(_market.id, assetId, lp1_trader, commitment, 0.3)
    lp1.submit_sla()

    lp2 = LiquidityProvider(_market.id, assetId, lp2_trader, commitment, 0.2)
    lp2.new_provision()

    # cross orders to generate lp fees
    lp2_orders_profile_dict = [
        {"market": _market.id, "size": 1, "price": 991, "side": "Sell", "trader": lp2_trader, "tforce": "GTC"},
        {"market": _market.id, "size": 1, "price": 921, "side": "Buy", "trader": lp2_trader, "tforce": "GTC"},
    ]

    lp2_orders_submitted = ordersMod.submit_limit_orders_to_pool(lp2_orders_profile_dict)
    for order in lp2_orders_submitted:
        ordersMod.wait_for_order_status(order_ref=order[0], status="STATUS_ACTIVE")

    lp2.cancel_provision()
    lp2.wait_for_lp_state(state_reqd="STATUS_CANCELLED", live=False)

    # if els > 0 then we can assume feeshare emitted in market data event
    assert marketsTrading.get_party_els(_market.id, settings.get_context()["pubkeys"][lp1_trader]) > 0

    # default lp + lp1
    grpc_response = lp1.get_market_fee_share()
    assert len(grpc_response["liquidityProviders"]["edges"]) == 2

    rest_response = lp1.rest_get_market_fee_share()
    assert len(rest_response["liquidityProviders"]["edges"]) == 2

    graphql_response = lp1.gql_get_market_fee_share()
    assert len(graphql_response["liquidityProviders"]["edges"]) == 2


@pytest.mark.liquidity
@pytest.mark.full
def test_liquidity_provisions_for_party_api(market_future, proposer):
    """
    0044-LIME-087
    When a LP commits liquidity on market 1, on market 2 this LP has no liquidity commitment
    when I request for all LP provisions through ListLiquidityProvisions api for this party,
    then only LP provisions for market 1 is returned.
    """
    # market1 = market_future
    # market2 = market_proposal
    market_proposal = governMod.Market(settings.get_context(), proposer)
    market_proposal.propose(proposer)
    lp1: LiquidityProvider = market_future.proposal.liquidity_provider
    lp2: LiquidityProvider = market_proposal.liquidity_provider

    assert (
        lp1.sla_provider != lp2.sla_provider
    ), f"Test pre-requisite, LPs must be unique {lp1.sla_provider=} {lp2.sla_provider=}"

    all_markets_for_lp2 = lp2.get_lps_by_trader()
    assert len(all_markets_for_lp2) == 1
    assert all_markets_for_lp2[0]["node"]["marketId"] == market_proposal.id
    assert all_markets_for_lp2[0]["node"]["status"] == "STATUS_ACTIVE"
    assert all_markets_for_lp2[0]["node"]["partyId"] == settings.get_context()["pubkeys"][lp2.sla_provider]

    lp1: LiquidityProvider = market_future.proposal.liquidity_provider
    all_markets_for_lp1 = lp1.get_lps_by_trader()
    assert len(all_markets_for_lp1) == 1
    assert all_markets_for_lp1[0]["node"]["marketId"] == market_future.id
    assert all_markets_for_lp1[0]["node"]["status"] == "STATUS_ACTIVE"
    assert all_markets_for_lp1[0]["node"]["partyId"] == settings.get_context()["pubkeys"][lp1.sla_provider]


def check_response_lp_market_fee_share_param(market_lp_response, market_id1, lp1_party):
    lp_data_per_lp_market = market_lp_response["liquidityProviders"]["edges"]
    assert len(lp_data_per_lp_market) == 1, "Not all lps returned in api response"

    assert lp_data_per_lp_market[0]["node"]["marketId"] == market_id1
    assert lp_data_per_lp_market[0]["node"]["partyId"] == lp1_party
    check_fee_share(lp_data_per_lp_market[0]["node"], lp1_party)


def check_response_lp_fee_share_param(lp_response, lp1_markets, lp1_party):
    lp1_markets = lp1_markets
    lp_data_per_lp = lp_response["liquidityProviders"]["edges"]
    assert len(lp_data_per_lp) == 2, "Not all lps returned in api response"

    for i in range(len(lp_data_per_lp)):
        market = lp_data_per_lp[i]["node"]["marketId"]
        assert market in lp1_markets, f"Liquidity provider is not committed to {market=}"
        lp1_markets.remove(market)

        assert lp_data_per_lp[i]["node"]["partyId"] == lp1_party
        check_fee_share(lp_data_per_lp[i]["node"], lp1_party)


def check_response_market_fee_share_param(market_response, market_id1, lp_traders):
    lp_parties = []
    for trader in lp_traders:
        lp_parties.append(settings.get_context()["pubkeys"][trader])

    # lp_parties.append(settings.get_context()["pubkeys"][lp_traders[0]])
    # lp_parties.append(settings.get_context()["pubkeys"][lp_traders[1]])
    lp_data_per_market = market_response["liquidityProviders"]["edges"]

    assert len(lp_data_per_market) == len(lp_parties), "Not all lps returned in api response"

    for i in range(len(lp_data_per_market)):
        party = lp_data_per_market[i]["node"]["partyId"]
        assert party in lp_parties, f"Unexpected Liquidity provider {party=} returned in query"
        lp_parties.remove(party)

        assert lp_data_per_market[i]["node"]["marketId"] == market_id1
        check_fee_share(lp_data_per_market[i]["node"], party)


def check_fee_share(lp_data_per_market, party):
    """
    Check we have all fee share fields
    """
    assert len(lp_data_per_market["feeShare"]) == 5
    if "id" in lp_data_per_market["feeShare"]["party"]:
        assert lp_data_per_market["feeShare"]["party"]["id"] == party
    else:
        assert lp_data_per_market["feeShare"]["party"] == party
    assert "equityLikeShare" in lp_data_per_market["feeShare"]
    assert "averageEntryValuation" in lp_data_per_market["feeShare"]
    assert "averageScore" in lp_data_per_market["feeShare"]
    assert "virtualStake" in lp_data_per_market["feeShare"]

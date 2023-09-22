import pytest
from modules.apiMod import apiMod
from modules.acctsMod.accountsMod import wait_for_balances_greater
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.marketTrad.marketsTrading import (
    wait_for_market_terminated,
    wait_for_market_settled,
    wait_for_market_state,
    get_market,
)
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import WaitOrderFilled
from modules.networkMod import networkMod
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import *
from modules.acctsMod import accountsMod
from modules.oraclesMod import oracleMod

api = apiMod.get_api()


@pytest.fixture(scope="module")
def asset(context):
    new_asset = astsMod.create_asset(context, asset_name="lifecycle_asset", decimals=6)
    return new_asset


@pytest.mark.full
@pytest.mark.market_lifecycle
def test_market_rejected(context, proposer, asset):
    """
    0043-MKTL-001 - a proposed market refused by the voters ends in rejected state and orders can't be submitted
    """
    trader = marketsTrading.traders(
        context, count=1, deposit=True, new_trader_set=True, asset_to_deposit="lifecycle_asset"
    )[
        0
    ]  # Only need three traders for this test

    _market = governMod.Market(
        context=context,
        proposer=proposer,
        assetId=context["lifecycle_asset"],
    )
    _market.propose(proposer, vote_profile="N", confirm_vote=True, state="Declined")

    with pytest.raises(AssertionError, match=r".*Unable to.*"):
        failed_order = ordersMod.limit_order_submit(
            context,
            market=_market.id,
            size=5,
            price=1300,
            side="Buy",
            trader=trader,
            tforce="GTC",
        )


@pytest.mark.full
@pytest.mark.future
@pytest.mark.market_lifecycle
@pytest.mark.parametrize("unusual_price, tradeprice", [(200_000, 1000)])
def test_market_lifecycle(context, proposer, asset, unusual_price, tradeprice):
    """
    0043-MKTL-002 - filling all orders on one side of the book will trigger a liquidity auction
    """
    traders = marketsTrading.traders(
        context, count=3, new_trader_set=True, deposit=True, asset_to_deposit="lifecycle_asset"
    )  # Only need three traders for this test

    _market = governMod.Market(
        context=context,
        proposer=proposer,
        assetId=context["lifecycle_asset"],
    )
    _market.propose(proposer, state="Enacted")
    wait_for_market_state(_market.id, "STATE_PENDING")
    assert get_market(marketId=_market.id)["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"
    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(
        context, _market.id, keep_orders=True, asset_to_use="lifecycle_asset"
    )  # We have no orders to keep, but saves a few seconds.
    wait_for_market_state(_market.id, "STATE_ACTIVE")

    assert get_market(marketId=_market.id)["tradingMode"] == "TRADING_MODE_CONTINUOUS"
    order1 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=5,
        price=tradeprice,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    order2ref, order2id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=5,
        price=tradeprice,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
        confirm_order=True,
    )
    WaitOrderFilled(order2ref)
    # Check *some* margin has been taken
    wait_for_balances_greater([traders[0], traders[1]], [0, 0], type="Margin", asset=asset, market=_market.id)

    logging.info(
        "\nSend the market to liquidity monitoring auction state by placing three orders and filling sell side orders on the book"
    )
    for _ in range(3):
        order_3 = ordersMod.limit_order_submit(
            context,
            market=_market.id,
            size=10,
            price=unusual_price,
            side="Buy",
            trader=traders[2],
            tforce="GTC",
        )
    wait_for_market_state(_market.id, "STATE_SUSPENDED")

    logging.info("\nMarket is now suspended! Let's place some crossing GFA orders in AUCTION mode:\n")
    cross_order1 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=100,
        price=1100,
        side="Buy",
        trader=traders[0],
        tforce="GFA",
    )
    cross_order2 = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=100,
        price=1050,
        side="Sell",
        trader=traders[1],
        tforce="GFA",
    )

    # submit LP again as its cancelled
    LiquidityProvider(market_id=_market.id).submit_sla()

    logging.info("\n\nThis is where we add missing orders and get back to normal trading\n")
    ordersMod.submit_price_orders_volume(context, _market.id)

    wait_for_market_state(_market.id, "STATE_ACTIVE")
    assert get_market(marketId=_market.id)["tradingMode"] == "TRADING_MODE_CONTINUOUS"

    logging.info("Terminate trading")
    _market.data_sources.send_message({_market.data_sources.term_key_name: "True"})
    wait_for_market_terminated(_market.id)

    logging.info("Settle the market")
    _market.data_sources.send_settlement_data(price="1300")
    wait_for_market_settled(_market.id)


@pytest.mark.full
@pytest.mark.future
@pytest.mark.market_lifecycle
def test_market_cancelled(
    context,
    proposer,
    asset,
):
    """
    0043-MKTL-003 - Market never leaves opening auction, trading terminated trigger rings, market cancelled
    """
    traders = marketsTrading.traders(
        context, count=3, new_trader_set=True, deposit=True, asset_to_deposit="AssetID"
    )  # Only need three traders for this test

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=50000000)
    market = governMod.Market(
        context=context,
        proposer=ruser,
        assetId=context["AssetID"],
        enactTimeOffset=3 * 24 * 60 * 60,
    )
    market.propose(proposer, state="Passed")
    wait_for_market_state(market.id, "STATE_PENDING")

    # submit LP
    liq_prov = LiquidityProvider(market_id=market.id, sla_provider=ruser, commit_amount=200000, fee=0.01)
    liq_prov.new_provision()

    accountsMod.WaitUpdatePartyAccountBal(
        context,
        party=ruser,
        accType="General",
        assetId=context["AssetID"],
        expbal=astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=49800000),
    )
    assert accountsMod.GetPartyAccountBal(
        context, ruser, "Bond", context["AssetID"], marketId=market.id
    ) == astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=200000)

    # Submit orders for some traders, so that we can confirm their order is closed, and that the market does not uncross
    order_profile_dict = [
        {
            "market": market.id,
            "side": "Buy",
            "price": "950",
            "trader": traders[0],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Sell",
            "price": "950",
            "trader": traders[1],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Sell",
            "price": "950",
            "trader": traders[2],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    assert get_market(marketId=market.id)["tradingMode"] == "TRADING_MODE_OPENING_AUCTION"

    # terminate the market prematurely to get it cancelled
    market.data_sources.send_message(
        pubkey=utils.trader_lookup(ruser), message={market.data_sources.term_key_name: "True"}
    )

    # wait for the market to get cancelled
    wait_for_market_state(market.id, "STATE_CANCELLED", timeout=10)

    # expect the general balance of the LP provider to have gone back to what it was
    accountsMod.WaitUpdatePartyAccountBal(
        context,
        party=ruser,
        accType="General",
        assetId=context["AssetID"],
        expbal=astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=50000000),
    )

    accountsMod.WaitUpdatePartyAccountBal(
        context,
        party=ruser,
        accType="Bond",
        assetId=context["AssetID"],
        expbal=astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=0),
    )

    # check LPs cancelled

    lps = liq_prov.get_lps_by_market()
    assert len(lps) == 0, f"LPs still exist in market after termination"


@pytest.mark.full
@pytest.mark.future
@pytest.mark.market_lifecycle
def test_market_termination_before_voting(
    context,
    proposer,
    asset,
):
    """
    Test for panic caused when market is terminated while voting takes place
    """
    randomstring = utils.stringRand(5)

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=50000000)
    market = governMod.Market(
        context=context,
        proposer=ruser,
        assetId=context["AssetID"],
        enactTimeOffset=3 * 60,
        closeTimeOffset=10,
    )
    market.propose(proposer, state="Open")
    wait_for_market_state(market.id, "STATE_PROPOSED")

    # the market is in proposed state and the proposal is open
    # now let's terminate the market - we expect this to be ignored
    # terminate the market prematurely to get it cancelled
    market.data_sources.send_message({market.data_sources.term_key_name: "True"})

    # nothing should happen
    wait_for_market_state(market.id, "STATE_PROPOSED")

    # now vote to get the proposal rejected
    governMod.SubmitVoteForProposal(context, voter_profile=ruser, propID=market.id, vote_profile="N")
    wait_for_market_state(market.id, "STATE_REJECTED", timeout=20)


@pytest.mark.full
@pytest.mark.market_lifecycle
@pytest.mark.smoke
def test_market_perpetual_termination(
    context,
    proposer,
    asset,
):
    """
    0053-PERP-001: Create a Cash Settled Perpetual Future with the settlement data provided by an external data source
    0053-PERP-002: Create a Cash Settled Perpetual Future for any settlement asset that's configured in Vega.
    It is possible to designate a market as perpetual; this is visible via APIs in market data:
    - 0001-MKTF-005: GRPC
    - 0001-MKTF-011: REST
    - 0001-MKTF-012: GraphQL
    """
    perp_config = governMod.PerpConfig(
        margin_funding_factor="0.1", interest_rate="0.5", clamp_lower_bound="-0.8", clamp_upper_bound="0.7"
    )
    data_sources = oracleMod.DataSource.default_perpetual()
    market = governMod.Market(
        context=context, product="Perpetual", proposer=proposer, market_config=perp_config, data_sources=data_sources
    )
    market.propose(proposer, state="Enacted")
    ordersMod.reset_market(context, market.id)

    # check some API
    # GRPC
    r = marketsTrading.get_market(marketId=market.id)
    assert r["tradableInstrument"]["instrument"].get("perpetual"), f"expected perpetual market to have perpetual field"
    assert marketsTrading.get_market_depth(marketId=market.id), f"unable to get market depth for perpetual market"
    market_data = marketsTrading.get_market_data(marketId=market.id)
    assert market_data, f"unable to get market data for perpetual market"
    assert "productData" in market_data
    assert "perpetualData" in market_data["productData"]
    assert "internalTwap" in market_data["productData"]["perpetualData"]
    assert "externalTwap" in market_data["productData"]["perpetualData"]
    assert "fundingPayment" in market_data["productData"]["perpetualData"]
    assert "fundingRate" in market_data["productData"]["perpetualData"]

    market_info = marketsTrading.get_market(market.id)
    instrument_data = market_info["tradableInstrument"]["instrument"]
    assert "perpetual" in instrument_data
    perp_data = instrument_data["perpetual"]

    check_perp_fields(perp_config, perp_data)

    # market termination
    proposal = governMod.UpdateMarketStateProposal(market.id, update_type="Terminate", submit_price=True)
    proposal.propose(proposer, state="Enacted")
    wait_for_market_state(market.id, "STATE_CLOSED")

    # GraphQL
    market_graphql_query = (
        'query {market(id:"%s") {tradableInstrument {instrument {product {... on Perpetual { clampLowerBound clampUpperBound marginFundingFactor interestRate __typename}}}}}}'
        % market.id
    )
    market_graphql = apiMod.API.execute_graphql_query(market_graphql_query)
    gql_perp_data = market_graphql["market"]["tradableInstrument"]["instrument"]["product"]
    assert gql_perp_data["__typename"] == "Perpetual"
    check_perp_fields(perp_config, gql_perp_data)

    # REST
    market_endpoint = f"/api/v2/market/{market.id}"
    data_node_url = get_base_url()["data_rest_url"]
    response = api.get_rest(rest_base_url=data_node_url, urls=[market_endpoint])
    rest_instrument_data = response.json()["market"]["tradableInstrument"]["instrument"]
    assert "perpetual" in rest_instrument_data
    rest_perp_data = rest_instrument_data["perpetual"]
    check_perp_fields(perp_config, rest_perp_data)


def check_perp_fields(perp_config, perp_data):
    assert perp_data["marginFundingFactor"] == perp_config.margin_funding_factor
    assert perp_data["interestRate"] == perp_config.interest_rate
    assert perp_data["clampLowerBound"] == perp_config.clamp_lower_bound
    assert perp_data["clampUpperBound"] == perp_config.clamp_upper_bound


@pytest.mark.network_history
@pytest.mark.markets
@pytest.mark.perpetuals
@pytest.mark.full
def test_perpetual_markets_in_net_history(context, proposer, traders, clean_up_restored_datanodes):
    """
    0053-PERP-023 - A perpetual market which is active and has open orders. Wait for a new network history snapshot to be created. Load a new data node from network history. All market data is preserved.
    """
    perp_config = governMod.PerpConfig(
        margin_funding_factor="0.1", interest_rate="0.5", clamp_lower_bound="-0.8", clamp_upper_bound="0.7"
    )
    data_sources = oracleMod.DataSource.default_perpetual()
    market = governMod.Market(
        context=context, product="Perpetual", proposer=proposer, market_config=perp_config, data_sources=data_sources
    )
    market.propose(proposer, state="Enacted")

    # Submit some orders to the market so that it is continuous
    # Submit some orders before and after upgrade to prove 1: Existing orders persist, 2: Can place new orders.
    order_profile_dict = [
        {
            "market": market.id,
            "side": "Buy",
            "price": "900",
            "trader": traders[0],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Buy",
            "price": "950",
            "trader": traders[1],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Sell",
            "price": "950",
            "trader": traders[2],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
        {
            "market": market.id,
            "side": "Sell",
            "price": "1000",
            "trader": traders[3],
            "tforce": "GTC",
            "confirm_datanode": True,
        },
    ]
    orders = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    # Stabilise the funding rate so that we can check all balances stay the same for data node comparison.
    market.data_sources.eth_send_settlement_data(price=950)

    # Then wait for a new snapshot to be created
    utils.wait_for_new_snapshot()

    # Then create a new datanode from latest network history
    datanode = networkMod.add_datanode(
        context=context,
        datanode_start_block="FROM_LATEST",
        core_node_start_block="FROM_OLD_SNAPSHOT",
        enable_rate_limiting=False,
    )

    market_info = marketsTrading.get_market(market.id)
    with datanode:
        other_dn_market_info = marketsTrading.get_market(market.id)

    assert market_info == other_dn_market_info

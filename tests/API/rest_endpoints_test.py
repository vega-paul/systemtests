import logging
import time
import pytest

from decorators import timefunc
from modules.govMod.governMod import NetworkParam
from modules.lnlMod import lnlMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.teamsMod import teamsMod
from modules.utils import utils
from modules.vegacapsule import network, vega_commands
import urllib.parse
from modules.apiMod import apiMod
from modules.assetsMod import astsMod
from settings import api_v2_url, get_base_url, ROOT_DIR, context
from modules.acctsMod import accountsMod
from modules.transferMod import transferMod
from modules.govMod import governMod
from modules.voldiscMod import voldiscMod
import settings

rest_base_url = None
selectors = None
api = apiMod.get_api()


market_id = ""


def get_url_selector(selector, selector_parameters):
    final_selector = selector.format(**selector_parameters)
    return final_selector


@pytest.fixture(scope="session", autouse=True)
def rest_tests_session_setup(pull_selectors):
    global rest_base_url
    global selectors
    # This fixture can only run after the URLs are available. Many tests use the module-level-defined param.
    # TODO: Rework so that they grab it a more sensible way.
    rest_base_url = get_base_url()["data_rest_url"]
    selectors = pull_selectors


@pytest.fixture(scope="module", autouse=True)
def rest_tests_setup(context):
    # Create the Market
    global market_id

    market_id = governMod.market(context, create_new=True, reset=True, continuous=True)

    # Additional traders needed for the following additional orders
    _tr = marketsTrading.traders(context, count=2)

    # Additional orders needed on top of the default ones from submit_price_orders_volume
    # in order to reach multiple orders with best bid price and best offer price
    order_profile_dict = [
        {"market": market_id, "size": 5, "price": 900, "side": "Buy", "trader": _tr[0], "tforce": "GTC"},
        {"market": market_id, "size": 5, "price": 1200, "side": "Sell", "trader": _tr[1], "tforce": "GTC"},
        {"market": market_id, "size": 5, "price": 1001, "side": "Buy", "trader": _tr[0], "tforce": "GTC"},
        {"market": market_id, "size": 5, "price": 1001, "side": "Sell", "trader": _tr[1], "tforce": "GTC"},
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # Wait for market orders by side and price
    ordersMod.wait_for_order_status(order_ref=results[2][0], status="STATUS_FILLED")

    # Add an iceberg order
    ord_ref, id = ordersMod.iceberg_order_submit(
        context,
        market=market_id,
        price=950,
        size=5,
        side="Buy",
        trader=_tr[1],
        tforce="GTC",
        expireInSecs=0,
        confirm_order=True,
        confirm_status=True,
        peak_size=2,
        minimum_visible_size=1,
        post_only=False,
        reduce_only=False,
        ord_ref="REST_TESTING_ICEBERG_ORDER",
    )
    yield
    # Cancel the stop orders if any
    ordersMod.cancel_all_stop_orders()


@timefunc
@pytest.mark.full
@pytest.mark.rest
def test_assets_endpoint(context):
    assets_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListAssets"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[assets_url])
    assets = response.json().get("assets")

    # assert response code is 200 and that we have more than the VEGA asset
    assert response.status_code == 200, f"Response is not 200."
    assert len(assets) > 1, f"Asset list should not be empty."
    assert assets.get("edges") is not None, f"assets edges is null"
    assert assets is not None, f"assets is null"
    assert type(assets.get("edges")) == list, f"assets edges is not a list"
    assert type(assets) == dict, f"assets edges is not a dict"


@timefunc
@pytest.mark.full
@pytest.mark.rest
def test_network_history_status_endpoint(context):
    target_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.GetNetworkHistoryStatus"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[target_url])
    assert response.status_code == 200, f"got response code: {response.status_code}"

    as_json = response.json()
    logging.info(f"GetNetworkHistoryStatus: {as_json}")
    assert len(as_json.get("ipfsAddress")) > 0, f"missing ipfs address on datanode"
    assert len(as_json.get("swarmKey")) > 0, f"missing swarm key on datanode"
    assert len(as_json.get("swarmKeySeed")) > 0, f"missing swarm key seed on datanode"


@timefunc
@pytest.mark.full
@pytest.mark.rest
def test_network_history_segments_endpoint(context):
    # now get the segments ListAllNetworkHistorySegments
    target_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.ListAllNetworkHistorySegments"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[target_url])
    assert response.status_code == 200, f"get response code: {response.status_code}"

    as_json = response.json()
    logging.info(f"ListAllNetworkHistorySegments: {as_json}")
    assert len(as_json.get("segments")) > 0, f"missing network history segments"


@timefunc
@pytest.mark.full
@pytest.mark.rest
def test_network_history_bootstrap_peers_endpoint(context):
    # now get the bootstrap peers
    target_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.GetNetworkHistoryBootstrapPeers"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[target_url])
    assert response.status_code == 200, f"get response code: {response.status_code}"

    as_json = response.json()
    logging.info(f"GetNetworkHistoryBootstrapPeers: {as_json}")
    assert as_json.get("bootstrapPeers") is not None, f"missing bootstrap peers"


@pytest.mark.full
@pytest.mark.rest
def test_asset_endpoint(context):
    assets_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListAssets"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[assets_url])
    assets = response.json().get("assets")

    for asset in assets.get("edges"):
        selector = selectors["datanode.api.v2.TradingDataService.GetAsset"]
        selector_parameters = {"asset_id": asset.get("node").get("id")}
        final_selector = selector.format(**selector_parameters)

        asset_url = urllib.parse.urljoin(api_v2_url, final_selector)

        response = api.get_rest(rest_base_url=rest_base_url, urls=[asset_url])
        asset = response.json()

        assert response.status_code == 200, f"Response is not 200."
        assert asset is not None, f"asset is null"


@pytest.mark.full
@pytest.mark.rest
def test_accounts_endpoint(context):
    accounts_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListAccounts"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[accounts_url])
    accounts = response.json().get("accounts")

    assert response.status_code == 200, f"Response is not 200."
    assert len(accounts) > 1


@pytest.mark.skip("to be refactored")
def test_delegations_endpoint(context):
    delegations_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListDelegations"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[delegations_url])
    delegations = response.json().get("delegations")

    assert response.status_code == 200, f"Response is not 200."
    assert delegations is not None, f"delegations is null"
    assert type(delegations).get("edges") == list, f"{delegations=} is not a list"

    for delegation in delegations.get("edges"):
        assert delegation.get("node") is not None, f"delegation node is null"
        assert type(delegation.get("node")) == dict, f"{delegations=} is not a list"
        assert delegation.get("node").get("party") is not None, f"delegation party is null"
        assert delegation.get("node").get("nodeId") is not None, f"delegation nodeId is null"
        assert delegation.get("node").get("amount") is not None, f"delegation amount is null"
        assert delegation.get("node").get("epochSeq") is not None, f"delegation epochSeq is null"


@pytest.mark.full
@pytest.mark.rest
def test_epochs_endpoint(context):
    epochs_url = selectors["datanode.api.v2.TradingDataService.GetEpoch"]
    response = api.get_rest(rest_base_url=rest_base_url, urls=[epochs_url])
    epoch = response.json().get("epoch")

    assert response.status_code == 200, f"Response is not 200."
    assert epoch.get("seq") is not None, f"there is no epoch seq"
    assert epoch.get("timestamps") is not None, f"there is no epoch timestamps"
    assert epoch.get("validators") is not None, f"there is no epoch validators"
    assert epoch.get("delegations") is not None, f"there is no epoch delegations"


@pytest.mark.full
@pytest.mark.rest
def test_time_endpoint(context):
    time_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.GetVegaTime"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[time_url])
    timestamp = response.json().get("timestamp")

    assert response.status_code == 200, f"Response is not 200."
    assert timestamp is not None, f"{timestamp=} is null"
    assert timestamp != "", f"{timestamp=} is null"


@pytest.mark.full
@pytest.mark.rest
def test_markets_endpoint(context):
    markets_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListLatestMarketData"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[markets_url])
    markets = response.json().get("markets")

    assert response.status_code == 200, f"Response is not 200."
    assert markets is not None, f"markets is null"
    assert type(markets) == list, f"{markets=} is not a list"
    assert len(markets) > 0, f"{markets=} is an empty list"


@pytest.mark.full
@pytest.mark.rest
def test_balance_history_endpoint(context):
    balance_history_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.ListBalanceChanges"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[balance_history_url])
    logging.info(f"RESP: {response}")
    balances = response.json().get("balances")

    assert response.status_code == 200, f"Response is not 200."
    assert balances is not None, f"markets is null"
    assert type(balances) == dict, f"{balances=} is not a list"
    assert len(balances) > 0, f"{balances=} is an empty list"
    assert type(balances.get("edges")) == list, f'{balances.get("edges")=} is not a list'
    assert len(balances.get("edges")) > 0, f'{balances.get("edges")=} is an empty list'


@pytest.mark.full
@pytest.mark.rest
def test_checkpoints_endpoint(context):
    checkpoints_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListCheckpoints"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[checkpoints_url])
    checkpoints = response.json().get("checkpoints")

    assert response.status_code == 200, f"Response is not 200."
    assert checkpoints is not None, f"markets is null"
    assert type(checkpoints) == dict, f"{checkpoints=} is not a dict"
    assert len(checkpoints) > 0, f"{checkpoints=} is an empty dict"
    assert type(checkpoints.get("edges")) == list, f'{checkpoints.get("edges")=} is not a list'
    assert len(checkpoints.get("edges")) > 0, f'{checkpoints.get("edges")=} is an empty list'


@pytest.mark.full
@pytest.mark.rest
def test_deposits_endpoint(context):
    balance_history_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListDeposits"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[balance_history_url])
    deposits = response.json().get("deposits")

    assert response.status_code == 200, f"Response is not 200."
    assert deposits is not None, f"deposits is null"
    assert type(deposits) == dict, f"{deposits=} is not a dict"
    assert len(deposits) > 0, f"{deposits=} is an empty dict"


@pytest.mark.full
@pytest.mark.rest
def test_added_bundles_endpoint(context):
    bundles_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.ListERC20MultiSigSignerAddedBundles"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[bundles_url])
    bundles = response.json().get("bundles")

    assert response.status_code == 200, f"Response is not 200."
    assert bundles is not None, f"bundles is null"
    assert type(bundles) == dict, f"{bundles=} is not a dict"
    assert len(bundles) > 0, f"{bundles=} is an empty dict"


@pytest.mark.full
@pytest.mark.rest
def test_removed_bundles_endpoint(context):
    bundles_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.ListERC20MultiSigSignerRemovedBundles"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[bundles_url])
    bundles = response.json().get("bundles")

    assert response.status_code == 200, f"Response is not 200."
    assert bundles is not None, f"bundles is null"
    assert type(bundles) == dict, f"{bundles=} is not a dict"
    assert len(bundles) > 0, f"{bundles=} is an empty dict"


# TODO: key rotations


@pytest.mark.full
@pytest.mark.rest
def test_liquidity_provisions_endpoint(context):
    """
    Through the LiquidityProvisions API, I can list all active liquidity providers for a market (0044-LIME-001)
    """
    markets_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListMarkets"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[markets_url])
    markets = response.json().get("markets").get("edges")

    for market in markets:
        market_id = market.get("node").get("id")
        liquidity_provisions_url = urllib.parse.urljoin(
            api_v2_url, selectors["datanode.api.v2.TradingDataService.ListLiquidityProvisions"]
        )
        filtered_liquidity_provisions_url = liquidity_provisions_url + f"?marketId={market_id}"
        response = api.get_rest(rest_base_url=rest_base_url, urls=[filtered_liquidity_provisions_url])
        liquidity_provisions = response.json().get("liquidityProvisions")

        logging.info(f"Calling endpoint {rest_base_url}{filtered_liquidity_provisions_url}")

        assert response.status_code == 200, f"Response is not 200."
        assert liquidity_provisions is not None, f"liquidity_provisions is null"
        assert liquidity_provisions.get("edges") is not None, f"liquidity_provisions edges is null"
        assert type(liquidity_provisions) == dict, f"{liquidity_provisions=} is not a dict"
        assert len(liquidity_provisions) > 0, f"{liquidity_provisions=} is an empty dict"
        assert type(liquidity_provisions.get("edges")) == list, f'{liquidity_provisions.get("edges")=} is not a list'


# TODO: add more asserts


@pytest.mark.full
@pytest.mark.rest
def test_margin_levels_endpoint(context):
    margin_levels_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.ListMarginLevels"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[margin_levels_url])
    margin_levels = response.json().get("marginLevels")

    assert response.status_code == 200, f"Response is not 200."
    assert margin_levels is not None, f"margin_levels is null"
    assert type(margin_levels) == dict, f"{margin_levels=} is not a dict"
    assert len(margin_levels) > 0, f"{margin_levels=} is an empty dict"


@pytest.mark.full
@pytest.mark.rest
def test_markets_data_endpoint(context):
    markets_data_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.ListLatestMarketData"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[markets_data_url])
    markets_data = response.json().get("marketsData")

    assert response.status_code == 200, f"Response is not 200."
    assert markets_data is not None, f"markets_data is null"
    assert type(markets_data) == list, f"{markets_data=} is not a list"
    assert len(markets_data) > 0, f"{markets_data=} is an empty list"


@pytest.mark.full
@pytest.mark.rest
def test_markets_endpoint(context):
    # Get the newly created market data
    current_market_data = marketsTrading.get_market_data(market_id)
    logging.info(f"{current_market_data=}")

    markets_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListMarkets"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[markets_url])
    markets = response.json().get("markets")

    assert response.status_code == 200, f"Response is not 200."
    assert markets is not None, f"markets is null"
    assert type(markets) == dict, f"{markets=} is not a list"
    assert len(markets) > 0, f"{markets=} is an empty list"
    assert type(markets.get("edges")) == list, f'{markets.get("edges")=} is not a list'
    assert len(markets.get("edges")) > 0, f'{markets.get("edges")=} is an empty list'


@pytest.mark.full
@pytest.mark.rest
def test_market_endpoint(context, market_id=None):
    markets_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListMarkets"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[markets_url])
    markets = response.json().get("markets")

    for market in markets.get("edges"):
        if market_id is not None:
            if market.get("node").get("id") != market_id:
                continue
        assert response.status_code == 200, f"Response is not 200."
        assert type(market.get("node")) == dict, f"{market=} is not a dict"
        assert len(market.get("node")) > 0, f'{market.get("node")=} is an empty dict'
        assert market.get("node").get("id") is not None, f"market id is null"
        assert (
            market.get("node").get("tradableInstrument").get("instrument").get("id") is not None
        ), f"tradableInstrument id is null"
        assert market.get("node").get("decimalPlaces") is not None, f"decimalPlaces is null"
        assert market.get("node").get("fees") is not None, f"fees is null"
        assert market.get("node").get("openingAuction") is not None, f"openingAuction is null"
        assert market.get("node").get("priceMonitoringSettings") is not None, f"priceMonitoringSettings is null"
        assert (
            market.get("node").get("liquidityMonitoringParameters") is not None
        ), f"liquidityMonitoringParameters is null"
        assert market.get("node").get("tradingMode") is not None, f"tradingMode is null"
        assert market.get("node").get("state") is not None, f"state is null"


@pytest.mark.full
@pytest.mark.rest
def test_network_limits_endpoint(context):
    network_limits_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.GetNetworkLimits"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[network_limits_url])
    network_limits = response.json().get("limits")

    assert response.status_code == 200, f"Response is not 200."
    assert network_limits is not None, f"network_limits is null"
    assert type(network_limits) == dict, f"{network_limits=} is not a dict"
    assert len(network_limits) > 0, f"{network_limits=} is an empty dict"
    assert network_limits.get("canProposeMarket") is not None, f'{network_limits.get("canProposeMarket")=} is null'
    assert network_limits.get("canProposeAsset") is not None, f'{network_limits.get("canProposeAsset")=} is null'
    assert (
        network_limits.get("proposeMarketEnabled") is not None
    ), f'{network_limits.get("proposeMarketEnabled")=} is null'
    assert (
        network_limits.get("proposeAssetEnabled") is not None
    ), f'{network_limits.get("proposeAssetEnabled")=} is null'
    assert network_limits.get("genesisLoaded") is not None, f'{network_limits.get("genesisLoaded")=} is null'
    assert (
        network_limits.get("proposeMarketEnabledFrom") is not None
    ), f'{network_limits.get("proposeMarketEnabledFrom")=} is null'
    assert (
        network_limits.get("proposeAssetEnabledFrom") is not None
    ), f'{network_limits.get("proposeAssetEnabledFrom")=} is null'


@pytest.mark.full
@pytest.mark.rest
def test_network_parameters_endpoint(context):
    network_parameters_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.ListNetworkParameters"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[network_parameters_url])
    network_parameters = response.json().get("networkParameters")

    assert response.status_code == 200, f"Response is not 200."
    assert network_parameters is not None, f"network_parameters is null"
    assert type(network_parameters) == dict, f'{network_parameters.get("edges")=} is not a dict'
    assert len(network_parameters) > 0, f'{network_parameters.get("edges")=} is an empty dict'
    assert type(network_parameters.get("edges")) == list, f'{network_parameters.get("edges")=} is not a list'
    assert len(network_parameters.get("edges")) > 0, f'{network_parameters.get("edges")=} is an empty list'


@pytest.mark.full
@pytest.mark.rest
def test_network_parameter_endpoint(context):
    network_parameters_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.ListNetworkParameters"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[network_parameters_url])
    network_parameters = response.json().get("networkParameters").get("edges")

    for network_parameter in network_parameters:
        parameter_key = network_parameter.get("node").get("key")
        network_parameter_url = urllib.parse.urljoin(
            api_v2_url, selectors["datanode.api.v2.TradingDataService.GetNetworkParameter"].replace("/{key}", "")
        )
        response = api.get_rest(rest_base_url=rest_base_url, urls=[network_parameter_url, parameter_key])
        network_parameter = response.json().get("networkParameter")

        assert response.status_code == 200, f"Response is not 200."
        assert network_parameter is not None, f"network_parameter is null"
        assert type(network_parameter) == dict, f'{network_parameter.get("edges")=} is not a dict'
        assert len(network_parameter) > 0, f'{network_parameter.get("edges")=} is an empty dict'
        assert network_parameter.get("key") is not None, f'{network_parameter.get("key")=} is null'
        assert network_parameter.get("value") is not None, f'{network_parameter.get("key")=} is null'


# TODO: /api/v2/erc20/multisigcontrol/signer/added/bundles
# TODO: /api/v2/vega/keys/rotations
# TODO: /api/v2/erc20/asset/withdrawal/bundle
# TODO: /api/v2/node/signatures - {"code": 3, "message": "InvalidArgument error", "details": [{"@type": "type.googleapis.com/vega.ErrorDetail","code": 10000, "message": "missing ID","inner": ""}]}


@pytest.mark.full
@pytest.mark.rest
def test_nodes_endpoint(context):
    nodes_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListNodes"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[nodes_url])
    nodes = response.json().get("nodes")

    assert response.status_code == 200, f"Response is not 200."
    assert nodes is not None, f"nodes is null"
    assert nodes.get("edges") is not None, f'{nodes.get("edges")=} is null'
    assert type(nodes) == dict, f"{nodes=} is not a dict"
    assert len(nodes) > 0, f"{nodes=} is an empty dict"
    assert type(nodes.get("edges")) == list, f"{nodes=} is not a list"
    assert len(nodes.get("edges")) > 0, f"{nodes=} is an empty list"


@pytest.mark.full
@pytest.mark.rest
def test_node_endpoint(context):
    nodes_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListNodes"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[nodes_url])
    nodes = response.json().get("nodes")

    for node_item in nodes.get("edges"):
        node_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.GetNode"]).replace(
            "/{id}", ""
        )
        response = api.get_rest(rest_base_url=rest_base_url, urls=[node_url, node_item.get("node").get("id")])
        node = response.json().get("node")

        assert response.status_code == 200, f"Response is not 200."
        assert node is not None, f"node is null"
        assert type(node) == dict, f"{node=} is not a dict"
        assert len(node) > 0, f"{node=} is an empty dict"


@pytest.mark.full
@pytest.mark.rest
def test_network_data_endpoint(context):
    network_data_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.GetNetworkData"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[network_data_url])
    network_data = response.json().get("nodeData")

    assert response.status_code == 200, f"Response is not 200."
    assert network_data is not None, f"network_data is null"
    assert type(network_data) == dict, f"{network_data=} is not a dict"
    assert len(network_data) > 0, f"{network_data=} is an empty dict"


@pytest.mark.full
@pytest.mark.rest
@pytest.mark.iceberg
def test_orders_endpoint(context):
    orders_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListOrders"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[orders_url])
    orders = response.json().get("orders")

    for order in orders.get("edges"):
        assert response.status_code == 200, f"Response is not 200."
        assert type(order.get("node")) == dict, f"{order=} is not a dict"
        assert len(order.get("node")) > 0, f'{order.get("node")=} is an empty dict'
        assert order.get("node").get("id") is not None, f"order id is null"
        assert order.get("node").get("marketId") is not None, f"order marketId id is null"
        assert order.get("node").get("partyId") is not None, f"order partyId is null"
        assert order.get("node").get("side") is not None, f"order side is null"
        assert order.get("node").get("price") is not None, f"order price is null"
        assert order.get("node").get("size") is not None, f"order size is null"
        assert order.get("node").get("remaining") is not None, f"order remaining is null"
        assert order.get("node").get("timeInForce") is not None, f"order timeInForce is null"
        assert order.get("node").get("type") is not None, f"order type is null"
        assert order.get("node").get("status") is not None, f"order status is null"
        assert order.get("node").get("expiresAt") is not None, f"order expiresAt is null"
        assert order.get("node").get("reference") is not None, f"order reference is null"
        assert order.get("node").get("updatedAt") is not None, f"order updatedAt is null"
        assert order.get("node").get("batchId") is not None, f"order batchId is null"
        assert order.get("node").get("liquidityProvisionId") is not None, f"order liquidityProvisionId is null"
        assert order.get("cursor") is not None, f"cursor is null"
        if order.get("node").get("reference") == "REST_TESTING_ICEBERG_ORDER":
            logging.info(f"Verifying iceberg order details")
            assert (
                order.get("node").get("icebergOrder").get("peakSize") is not None
            ), f"order icebergOrder.peakSize is null"
            assert (
                order.get("node").get("icebergOrder").get("minimumVisibleSize") is not None
            ), f"order icebergOrder.minimumVisibleSize is null"
            assert (
                order.get("node").get("icebergOrder").get("reservedRemaining") is not None
            ), f"order icebergOrder.reservedRemaining is null"


@pytest.mark.full
@pytest.mark.rest
@pytest.mark.iceberg
def test_order_endpoint(context):
    orders_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListOrders"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[orders_url])
    orders = response.json().get("orders")

    for order_item in orders.get("edges"):
        selector = get_url_selector(
            selector=selectors["datanode.api.v2.TradingDataService.GetOrder"],
            selector_parameters={"order_id": order_item.get("node").get("id")},
        )
        order_url = urllib.parse.urljoin(api_v2_url, selector)
        response = api.get_rest(
            rest_base_url=rest_base_url,
            urls=[
                order_url,
            ],
        )
        order = response.json().get("order")

        assert response.status_code == 200, f"Response is not 200."
        assert type(order) == dict, f"{order=} is not a dict"
        assert len(order) > 0, f"{order=} is an empty dict"
        assert order.get("id") is not None, f"order id is null"
        assert order.get("marketId") is not None, f"order marketId id is null"
        assert order.get("partyId") is not None, f"order partyId is null"
        assert order.get("side") is not None, f"order side is null"
        assert order.get("price") is not None, f"order price is null"
        assert order.get("size") is not None, f"order size is null"
        assert order.get("remaining") is not None, f"order remaining is null"
        assert order.get("timeInForce") is not None, f"order timeInForce is null"
        assert order.get("type") is not None, f"order type is null"
        assert order.get("createdAt") is not None, f"order createdAt is null"
        assert order.get("status") is not None, f"order status is null"
        assert order.get("expiresAt") is not None, f"order expiresAt is null"
        assert order.get("reference") is not None, f"order reference is null"
        assert order.get("updatedAt") is not None, f"order updatedAt is null"
        assert order.get("version") is not None, f"order version is null"
        assert order.get("batchId") is not None, f"order batchId is null"
        assert "peggedOrder" in order, f"order peggedOrder does not exist"
        assert order.get("liquidityProvisionId") is not None, f"order liquidityProvisionId is null"
        if order.get("reference") == "REST_TESTING_ICEBERG_ORDER":
            logging.info(f"Verifying iceberg order details")
            assert order.get("icebergOrder").get("peakSize") is not None, f"order icebergOrder.peakSize is null"
            assert (
                order.get("icebergOrder").get("minimumVisibleSize") is not None
            ), f"order icebergOrder.minimumVisibleSize is null"
            assert (
                order.get("icebergOrder").get("reservedRemaining") is not None
            ), f"order icebergOrder.reservedRemaining is null"


@pytest.mark.full
@pytest.mark.rest
def test_order_versions_endpoint(context):
    orders_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListOrders"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[orders_url])
    orders = response.json().get("orders")

    for order_version_item in orders.get("edges"):
        selector = get_url_selector(
            selector=selectors["datanode.api.v2.TradingDataService.ListOrderVersions"],
            selector_parameters={"order_id": order_version_item.get("node").get("id")},
        )
        order_version_url = urllib.parse.urljoin(api_v2_url, selector)
        response = api.get_rest(rest_base_url=rest_base_url, urls=[order_version_url])
        order_version = response.json().get("orders")

        assert response.status_code == 200, f"Response is not 200."
        assert type(order_version) == dict, f"{order_version=} is not a dict"
        assert len(order_version) > 0, f'{order_version.get("node")=} is an empty dict'
        assert type(order_version.get("edges")) == list, f"{order_version=} is not a list"
        assert len(order_version.get("edges")) > 0, f"is an empty list"
        assert order_version.get("edges")[0].get("node").get("id") is not None, f"order id is null"
        assert order_version.get("edges")[0].get("node").get("marketId") is not None, f"order marketId id is null"
        assert order_version.get("edges")[0].get("node").get("partyId") is not None, f"order partyId is null"
        assert order_version.get("edges")[0].get("node").get("side") is not None, f"order side is null"
        assert order_version.get("edges")[0].get("node").get("price") is not None, f"order price is null"
        assert order_version.get("edges")[0].get("node").get("size") is not None, f"order size is null"
        assert order_version.get("edges")[0].get("node").get("remaining") is not None, f"order remaining is null"
        assert order_version.get("edges")[0].get("node").get("timeInForce") is not None, f"order timeInForce is null"
        assert order_version.get("edges")[0].get("node").get("type") is not None, f"order type is null"
        assert order_version.get("edges")[0].get("node").get("createdAt") is not None, f"order createdAt is null"
        assert order_version.get("edges")[0].get("node").get("status") is not None, f"order status is null"
        assert order_version.get("edges")[0].get("node").get("expiresAt") is not None, f"order expiresAt is null"
        assert order_version.get("edges")[0].get("node").get("reference") is not None, f"order reference is null"
        assert order_version.get("edges")[0].get("node").get("updatedAt") is not None, f"order updatedAt is null"
        assert order_version.get("edges")[0].get("node").get("version") is not None, f"order version is null"
        assert order_version.get("edges")[0].get("node").get("batchId") is not None, f"order batchId is null"
        assert (
            order_version.get("edges")[0].get("node").get("liquidityProvisionId") is not None
        ), f"order liquidityProvisionId is null"


@pytest.mark.full
@pytest.mark.rest
def test_parties_endpoint(context):
    parties_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListParties"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[parties_url])
    parties = response.json().get("parties")

    assert response.status_code == 200, f"Response is not 200."
    assert parties is not None, f"network_data is null"
    assert type(parties) == dict, f"{parties=} is not a dict"
    assert len(parties) > 0, f"{parties=} is an empty dict"
    assert type(parties.get("edges")) == list, f"{parties=} is not a list"
    assert len(parties.get("edges")) > 0, f"{parties=} is an empty list"


@pytest.mark.full
@pytest.mark.rest
def test_party_endpoint(context):
    parties_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListParties"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[parties_url])
    parties = response.json().get("parties")

    for party in parties.get("edges"):
        if party.get("node").get("id") == "network":
            continue

        selector = get_url_selector(
            selector=selectors["datanode.api.v2.TradingDataService.GetParty"],
            selector_parameters={"party_id": party.get("node").get("id")},
        )
        party_url = urllib.parse.urljoin(api_v2_url, selector)
        response = api.get_rest(rest_base_url=rest_base_url, urls=[party_url])
        party = response.json().get("party")

        assert response.status_code == 200, f"Response is not 200."
        assert party is not None, f"network_data is null"
        assert type(party) == dict, f"{party=} is not a dict"
        assert len(party) > 0, f"{party=} is an empty dict"
        assert party.get("id") is not None, f"party with no id"


@pytest.mark.full
@pytest.mark.rest
def test_governance_endpoint(context, proposal_id=None):
    governance_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.ListGovernanceData"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[governance_url])
    governance = response.json().get("connection")
    assert response.status_code == 200, f"Response is not 200."
    assert governance is not None, f"network_data is null"
    assert type(governance) == dict, f"{governance=} is not a dict"
    assert len(governance) > 0, f"{governance=} is an empty dict"
    assert type(governance.get("edges")) == list, f'{governance.get("edges")=} is not a list'
    assert len(governance.get("edges")) > 0, f'{governance.get("edges")=} is an empty list'

    proposals = response.json()["connection"]["edges"]

    for prop in proposals:
        if proposal_id is not None:
            if prop.get("node").get("proposal").get("id") != proposal_id:
                continue

        assert len(prop["node"]["proposal"]["terms"]) == 4


@pytest.mark.full
@pytest.mark.rest
def test_rewards_endpoint(context):
    rewards_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListRewards"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[rewards_url])
    rewards = response.json().get("rewards")

    timeout = 0
    while timeout < 10:
        time.sleep(10)

        response = api.get_rest(rest_base_url=rest_base_url, urls=[rewards_url])
        rewards = response.json().get("rewards")
        if len(rewards) > 0:
            break
        timeout += 1

    assert response.status_code == 200, f"Response is not 200."
    assert rewards is not None, f"network_data is null"
    assert type(rewards) == dict, f"{rewards=} is not a dict"
    assert len(rewards) > 0, f"{rewards=} is an empty dict"
    assert type(rewards.get("edges")) == list, f'{rewards.get("edges")=} is not a list'
    assert len(rewards.get("edges")) > 0, f'{rewards.get("edges")=} is an empty list'


@pytest.mark.full
@pytest.mark.rest
def test_rewards_summaries_endpoint(context):
    rewards_summaries_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.ListRewardSummaries"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[rewards_summaries_url])
    rewards_summaries = response.json().get("summaries")

    timeout = 0
    while timeout < 10:
        time.sleep(10)
        response = api.get_rest(rest_base_url=rest_base_url, urls=[rewards_summaries_url])
        rewards_summaries = response.json().get("summaries")
        if len(rewards_summaries) > 0:
            break
        timeout += 1

    assert response.status_code == 200, f"Response is not 200."
    assert rewards_summaries is not None, f"network_data is null"
    assert type(rewards_summaries) == list, f"{rewards_summaries=} is not a list"
    assert len(rewards_summaries) > 0, f"{rewards_summaries=} is an empty list"


@pytest.mark.full
@pytest.mark.rest
def test_parties_stake_endpoint(context):
    parties_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListParties"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[parties_url])
    parties = response.json().get("parties")

    for party in parties.get("edges"):
        if party.get("node").get("id") == "network":
            continue

        selector = get_url_selector(
            selector=selectors["datanode.api.v2.TradingDataService.GetStake"],
            selector_parameters={"party_id": party.get("node").get("id")},
        )
        parties_stake_url = urllib.parse.urljoin(api_v2_url, selector)

        response = api.get_rest(rest_base_url=rest_base_url, urls=[parties_stake_url])
        parties_stake = response.json()

        assert response.status_code == 200, f"Response is not 200."
        assert parties_stake is not None, f"network_data is null"
        assert type(parties_stake.get("stakeLinkings")) == dict, f"{parties_stake=} is not a list"
        assert (
            parties_stake.get("currentStakeAvailable") is not None
        ), f'{parties_stake.get("currentStakeAvailable")=} is null'


@pytest.mark.full
@pytest.mark.rest
def test_latest_trade_endpoint(context):
    markets_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListMarkets"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[markets_url])
    markets = response.json().get("markets").get("edges")

    for market in markets:
        selector = get_url_selector(
            selector=selectors["datanode.api.v2.TradingDataService.GetLastTrade"],
            selector_parameters={"market_id": market.get("node").get("id")},
        )
        latest_trade_url = urllib.parse.urljoin(api_v2_url, selector)

        response = api.get_rest(rest_base_url=rest_base_url, urls=[latest_trade_url])
        latest_trade = response.json()

        if latest_trade.get("trade") is None:
            continue

        assert response.status_code == 200, f"Response is not 200."
        assert latest_trade is not None, f"network_data is null"
        assert type(latest_trade.get("trade")) == dict, f"{latest_trade=} is not a list"
        assert latest_trade.get("trade").get("id") is not None, f'{latest_trade.get("trade").get("id")=} is null'
        assert (
            latest_trade.get("trade").get("marketId") is not None
        ), f'{latest_trade.get("trade").get("marketId")=} is null'
        assert latest_trade.get("trade").get("price") is not None, f'{latest_trade.get("trade").get("price")=} is null'
        assert latest_trade.get("trade").get("size") is not None, f'{latest_trade.get("trade").get("size")=} is null'
        assert latest_trade.get("trade").get("buyer") is not None, f'{latest_trade.get("trade").get("buyer")=} is null'
        assert (
            latest_trade.get("trade").get("seller") is not None
        ), f'{latest_trade.get("trade").get("seller")=} is null'
        assert (
            latest_trade.get("trade").get("aggressor") is not None
        ), f'{latest_trade.get("trade").get("aggressor")=} is null'
        assert (
            latest_trade.get("trade").get("buyOrder") is not None
        ), f'{latest_trade.get("trade").get("buyOrder")=} is null'
        assert (
            latest_trade.get("trade").get("sellOrder") is not None
        ), f'{latest_trade.get("trade").get("sellOrder")=} is null'
        assert (
            latest_trade.get("trade").get("timestamp") is not None
        ), f'{latest_trade.get("trade").get("timestamp")=} is null'
        assert latest_trade.get("trade").get("type") is not None, f'{latest_trade.get("trade").get("type")=} is null'
        assert (
            latest_trade.get("trade").get("buyerFee") is not None
        ), f'{latest_trade.get("trade").get("buyerFee")=} is null'
        assert (
            latest_trade.get("trade").get("sellerFee") is not None
        ), f'{latest_trade.get("trade").get("sellerFee")=} is null'
        assert (
            latest_trade.get("trade").get("buyerAuctionBatch") is not None
        ), f'{latest_trade.get("trade").get("buyerAuctionBatch")=} is null'
        assert (
            latest_trade.get("trade").get("sellerAuctionBatch") is not None
        ), f'{latest_trade.get("trade").get("sellerAuctionBatch")=} is null'


@pytest.mark.full
@pytest.mark.rest
def test_trades_endpoint(context):
    trades_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListTrades"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[trades_url])
    trades = response.json().get("trades")

    assert response.status_code == 200, f"Response is not 200."
    assert trades is not None, f"network_data is null"
    assert type(trades.get("edges")) == list, f'{trades.get("edges")} is not a list'
    assert type(trades.get("edges")[0].get("node")) == dict, f"{trades=} is not a dict"
    assert trades.get("edges")[0].get("node").get("id") is not None, f'{trades.get("trade").get("id")=} is null'


@pytest.mark.full
@pytest.mark.rest
def test_candle_intervals_endpoint(context):
    candle_intervals_url = urllib.parse.urljoin(
        api_v2_url, selectors["datanode.api.v2.TradingDataService.ListCandleIntervals"]
    )
    response = api.get_rest(rest_base_url=rest_base_url, urls=[candle_intervals_url])
    candle_intervals = response.json().get("intervalToCandleId")

    assert response.status_code == 200, f"Response is not 200."
    assert candle_intervals is not None, f"network_data is null"


@pytest.mark.full
@pytest.mark.rest
def test_market_depth_endpoint(context, market_id=None):
    markets_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListMarkets"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[markets_url])
    markets = response.json().get("markets").get("edges")

    for market in markets:
        if market_id is not None:
            if market.get("node").get("id") != market_id:
                continue
        selector = get_url_selector(
            selector=selectors["datanode.api.v2.TradingDataService.GetLatestMarketDepth"],
            selector_parameters={"market_id": market.get("node").get("id")},
        )
        market_depth_url = urllib.parse.urljoin(api_v2_url, selector)

        response = api.get_rest(rest_base_url=rest_base_url, urls=[market_depth_url])
        market_depth = response.json()

        assert response.status_code == 200, f"Response is not 200."
        assert market_depth is not None, f"network_data is null"
        assert market_depth.get("marketId") is not None, f"marketId is null"
        assert type(market_depth.get("buy")) == list, f"buy is not a list"
        assert type(market_depth.get("sell")) == list, f"buy is not a list"

        # check for lastTrade which may not always be present
        if market_depth.get("lastTrade", None) is not None:
            assert type(market_depth.get("lastTrade")) == dict, f"buy is not a dict"
        assert market_depth.get("sequenceNumber") is not None, f"sequenceNumber is null"


@pytest.mark.full
@pytest.mark.rest
def test_info_endpoint(context):
    info_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.Info"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[info_url])
    info = response.json()

    assert response.status_code == 200, f"Response is not 200."
    assert info is not None, f"network_data is null"
    assert info.get("version") is not None, f"version is null"
    assert info.get("commitHash") is not None, f"commitHash is null"


@pytest.mark.full
@pytest.mark.rest
def test_market_data_latest_endpoint(context, market_id=None):
    markets_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListMarkets"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[markets_url])
    markets = response.json().get("markets")

    for market in markets.get("edges"):
        if market_id is not None:
            if market.get("node").get("id") != market_id:
                continue
            else:
                logging.info(f"Filtered market assert {market_id=} {market=}")
        selector = get_url_selector(
            selector=selectors["datanode.api.v2.TradingDataService.GetLatestMarketData"],
            selector_parameters={"market_id": market.get("node").get("id")},
        )
        latest_market_data_url = urllib.parse.urljoin(api_v2_url, selector)
        response = api.get_rest(rest_base_url=rest_base_url, urls=[latest_market_data_url])
        latest_market_data = response.json().get("marketData")
        logging.info(f"Response assertion {latest_market_data=}")

        assert response.status_code == 200, f"Response is not 200."
        assert type(latest_market_data) == dict, f"{latest_market_data=} is not a dict"
        assert len(latest_market_data) > 0, f"{latest_market_data=} is an empty dict"
        assert latest_market_data.get("markPrice") is not None, f"markPrice is null"
        assert latest_market_data.get("bestBidPrice") is not None, f"bestBidPrice is null"
        assert latest_market_data.get("bestBidPrice") is not None, f"bestBidPrice is null"
        assert latest_market_data.get("bestBidVolume") is not None, f"bestBidVolume is null"
        assert latest_market_data.get("bestOfferPrice") is not None, f"bestOfferPrice is null"
        assert latest_market_data.get("bestOfferVolume") is not None, f"bestOfferVolume is null"
        assert latest_market_data.get("bestStaticBidPrice") is not None, f"bestStaticBidPrice is null"
        assert latest_market_data.get("bestStaticBidVolume") is not None, f"bestStaticBidVolume is null"
        assert latest_market_data.get("bestStaticOfferPrice") is not None, f"bestStaticOfferPrice is null"
        assert latest_market_data.get("bestStaticOfferVolume") is not None, f"bestStaticOfferVolume is null"
        assert latest_market_data.get("midPrice") is not None, f"midPrice is null"
        assert latest_market_data.get("staticMidPrice") is not None, f"staticMidPrice is null"
        assert latest_market_data.get("market") is not None, f"market is null"
        assert latest_market_data.get("timestamp") is not None, f"timestamp is null"
        assert latest_market_data.get("openInterest") is not None, f"openInterest is null"
        assert latest_market_data.get("auctionEnd") is not None, f"auctionEnd is null"
        assert latest_market_data.get("auctionStart") is not None, f"auctionStart is null"
        assert latest_market_data.get("indicativePrice") is not None, f"indicativePrice is null"
        assert latest_market_data.get("indicativeVolume") is not None, f"indicativeVolume is null"
        assert latest_market_data.get("marketTradingMode") is not None, f"marketTradingMode is null"
        assert latest_market_data.get("trigger") is not None, f"trigger is null"
        assert latest_market_data.get("extensionTrigger") is not None, f"extensionTrigger is null"
        assert latest_market_data.get("targetStake") is not None, f"targetStake is null"
        assert latest_market_data.get("suppliedStake") is not None, f"suppliedStake is null"
        assert latest_market_data.get("priceMonitoringBounds") is not None, f"priceMonitoringBounds is null"

        if latest_market_data.get("marketTradingMode") != "TRADING_MODE_OPENING_AUCTION":
            # ELS is optional
            try:
                assert (
                    latest_market_data.get("liquidityProviderFeeShare") is not None
                ), f"liquidityProviderFeeShare is null"
                assert (
                    latest_market_data.get("liquidityProviderFeeShare")[0].get("party") is not None
                ), f"liquidityProviderFeeShare party is null"
                assert (
                    latest_market_data.get("liquidityProviderFeeShare")[0].get("equityLikeShare") is not None
                ), f"liquidityProviderFeeShare equityLikeShare is null"
                assert (
                    latest_market_data.get("liquidityProviderFeeShare")[0].get("averageEntryValuation") is not None
                ), f"liquidityProviderFeeShare averageEntryValuation is null"
            except IndexError:
                continue


@pytest.mark.full
@pytest.mark.rest
def test_estimate_fee_endpoint(context):
    orders_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListOrders"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[orders_url])
    orders = response.json().get("orders")
    logging.info(f"{orders=}")
    for order in orders.get("edges"):
        market_id = order.get("node").get("marketId")
        price = order.get("node").get("price")
        size = order.get("node").get("size")
        price = 0
        size = 0
        selector = get_url_selector(
            selector=selectors["datanode.api.v2.TradingDataService.EstimateFee"],
            selector_parameters={"market_id": market_id},
        )
        estimate_fee_url = urllib.parse.urljoin(api_v2_url, selector)
        filtered_estimate_fee_url = estimate_fee_url + f"?market_id={market_id}&price={price}&size={size}"
        response = api.get_rest(rest_base_url=rest_base_url, urls=[filtered_estimate_fee_url])
        estimated_fee = response.json().get("fee")

        expected_status = 400 if int(price) == 0 or int(size) == 0 else 200
        assert response.status_code == expected_status, f"Response is not {expected_status}."

        if expected_status == 200:
            assert type(estimated_fee) == dict, f"{estimated_fee=} is not a dict"
            assert len(estimated_fee) > 0, f"{estimated_fee=} is an empty dict"
            assert estimated_fee.get("makerFee") is not None, f"makerFee is null"
            assert estimated_fee.get("infrastructureFee") is not None, f"infrastructureFee is null"
            assert estimated_fee.get("liquidityFee") is not None, f"liquidityFee is null"


@pytest.mark.full
@pytest.mark.rest
def test_estimate_margin_endpoint(context):
    orders_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListOrders"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[orders_url])
    orders = response.json().get("orders")

    for order in orders.get("edges"):
        market_id = order.get("node").get("marketId")
        price = order.get("node").get("price")
        size = order.get("node").get("size")
        side = order.get("node").get("side")
        selector = get_url_selector(
            selector=selectors["datanode.api.v2.TradingDataService.EstimateMargin"],
            selector_parameters={"market_id": market_id},
        )
        estimate_margin_url = urllib.parse.urljoin(api_v2_url, selector)
        filtered_estimate_margin_url = (
            estimate_margin_url + f"?market_id={market_id}&price={price}&size={size}&side={side}"
        )
        response = api.get_rest(rest_base_url=rest_base_url, urls=[filtered_estimate_margin_url])
        estimated_margin = response.json().get("marginLevels", None)
        if estimated_margin is not None:
            assert type(estimated_margin) == dict, f"{estimated_margin=} is not a dict"
            assert len(estimated_margin) > 0, f"{estimated_margin=} is an empty dict"
            assert estimated_margin.get("maintenanceMargin") is not None, f"makerFee is null"
            assert estimated_margin.get("searchLevel") is not None, f"infrastructureFee is null"
            assert estimated_margin.get("initialMargin") is not None, f"liquidityFee is null"
            assert estimated_margin.get("collateralReleaseLevel") is not None, f"liquidityFee is null"
            assert estimated_margin.get("partyId") is not None, f"liquidityFee is null"
            assert estimated_margin.get("marketId") is not None, f"liquidityFee is null"
            assert estimated_margin.get("asset") is not None, f"liquidityFee is null"
            assert estimated_margin.get("timestamp") is not None, f"liquidityFee is null"


@pytest.mark.full
@pytest.mark.rest
def test_candle_intervals_endpoint(context):
    markets_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListMarkets"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[markets_url])
    markets = response.json().get("markets").get("edges")

    for market in markets:
        market_id = market.get("node").get("id")
        selector = get_url_selector(
            selector=selectors["datanode.api.v2.TradingDataService.ListCandleIntervals"],
            selector_parameters={"market_id": market_id},
        )
        candle_intervals_url = urllib.parse.urljoin(api_v2_url, selector)
        filtered_candle_intervals_url = candle_intervals_url + f"?market_id={market_id}"
        response = api.get_rest(rest_base_url=rest_base_url, urls=[filtered_candle_intervals_url])
        candle_intervals = response.json().get("intervalToCandleId")

        assert response.status_code == 200, f"Response is not 200."
        assert candle_intervals is not None, f"candle_intervals is null"
        assert type(candle_intervals) == list, f"candle_intervals is not a list"
        assert len(candle_intervals) > 0, f"candle_intervals list is empty"

        intervals = ["1 hour", "6 hours", "1 day", "1 minute", "5 minutes", "15 minutes"]
        for interval in intervals:
            assert interval in [x.get("interval") for x in candle_intervals]

            for candle_id in [x.get("candleId") for x in candle_intervals]:
                selector = get_url_selector(
                    selector=selectors["datanode.api.v2.TradingDataService.ListCandleData"],
                    selector_parameters={"candle_id": candle_id},
                )
                candle_data_url = urllib.parse.urljoin(api_v2_url, selector)
                filtered_candle_data_url = (
                    candle_data_url + f"?candle_id={candle_id}&to_timestamp={int(time.time() * 1000000000)}"
                )
                response = api.get_rest(rest_base_url=rest_base_url, urls=[filtered_candle_data_url])
                candles = response.json().get("candles")

                assert response.status_code == 200, f"Response is not 200."
                assert candles is not None, f"candles is null"
                assert type(candles) == dict, f"candles is not a dict"
                assert type(candles.get("edges")) == list, f"candles is not a list"
                assert len(candles) > 1, f"candles is not empty"
                if len(candles.get("edges")) > 0:
                    for item in candles.get("edges"):
                        assert item.get("node").get("start") is not None
                        assert item.get("node").get("lastUpdate") is not None
                        assert item.get("node").get("high") is not None
                        assert item.get("node").get("low") is not None
                        assert item.get("node").get("open") is not None
                        assert item.get("node").get("close") is not None
                        assert item.get("node").get("volume") is not None


@pytest.mark.full
@pytest.mark.rest
def test_votes_endpoint(context):
    network_params = "app_state.network_parameters"

    marketsTrading.traders(context, 3, trader_type="no_tokens")
    min_proposal_token = governMod.token_threshold(type="NetworkParam")
    stake_holder_profiles = [
        ("threshold_proposer", 4, min_proposal_token),
    ]
    logs = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context["threshold_proposer_traders"] = [x[0] for x in context["threshold_proposer"]]

    proposer = context["threshold_proposer_traders"][0]
    proposer_id = utils.trader_lookup(proposer)

    proposal = NetworkParam(
        context, keyChange="spam.protection.max.votes", valChange=context[network_params]["spam.protection.max.votes"]
    )
    proposal.propose(proposer)
    logging.info(f"Proposal {proposal.id=} with {proposal.state=}.")

    assert proposal.vote_wallet_exception is None, f"Vote failed {proposal.vote_wallet_exception}"

    votes_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListVotes"])
    filtered_votes_url = votes_url + f"?partyId={proposer_id}"
    response = api.get_rest(rest_base_url=rest_base_url, urls=[filtered_votes_url])
    votes = response.json().get("votes")
    logging.info(f"Votes list: {votes}.")
    assert response.status_code == 200, f"Response is not 200."
    assert votes is not None, f"votes is null"
    assert type(votes) == dict, f"candles is not a dict"
    assert type(votes.get("edges")) == list, f"candles is not a list"
    assert len(votes) > 1, f"candles is not empty"


@pytest.mark.full
@pytest.mark.rest
def test_node_signatures_endpoint(context):
    all_nodes = networkMod.get_node_details()
    logging.info(f"{all_nodes=}")


@pytest.mark.full
@pytest.mark.rest
def test_positions_endpoint(context):
    party_id = utils.trader_lookup(context["traders"][0])

    positions_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListAllPositions"])
    filtered_positions_url = positions_url + f"?partyId={party_id}"
    response = api.get_rest(rest_base_url=rest_base_url, urls=[filtered_positions_url])
    positions = response.json().get("positions")

    logging.info(f"Positions: {positions=}")
    assert response.status_code == 200, f"Response is not 200."
    assert positions is not None, f"positions is null"
    assert type(positions) == dict, f"candles is not a dict"
    assert type(positions.get("edges")) == list, f"candles is not a list"
    assert len(positions) > 1, f"candles is not empty"
    assert context["MarketID"] == positions.get("edges")[0].get("node").get("marketId")


@pytest.mark.full
@pytest.mark.rest
def test_transfers_endpoint(context):
    marketsTrading.traders(
        context, count=1, deposit=False, deposit_amount=0, new_trader_set=True, trader_type="no_balance_trader"
    )
    networkMod.stakeholders(
        context, force_new=True, stakeholder_type=("trader", 2, governMod.token_threshold(type="NetworkParam"))
    )

    # Identify the accounts for the from and to accounts
    transfer_from_account = context["trader"][0][0]
    transfer_to_account = context["pubkeys"][context["no_balance_trader"][0]]
    transfer_amount = astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1200)

    # Store the balances before transfer
    accountsMod.GetPartyAccountBal(
        context=context, trader=transfer_from_account, accType="General", asset=context["AssetID"]
    )
    accountsMod.GetPartyAccountBal(
        context=context, trader=context["no_balance_trader"][0], accType="General", asset=context["AssetID"]
    )

    # All set - perform the transfer
    transfers = transferMod.Transfers(
        transfer_submitter=transfer_from_account,
        transfer_asset=context["AssetID"],
        transfer_to_account=transfer_to_account,
        transfer_amount=str(transfer_amount),
    )

    deliver_on = None
    transfer_resp = transfers.transfer_oneoff(deliver_on)
    assert "txHash" in transfer_resp, f"Transfer submission error in wallet {transfer_resp}"

    transfers_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListTransfers"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[transfers_url])
    transfers = response.json().get("transfers")
    assert response.status_code == 200, f"Response is not 200."
    assert transfers is not None, f"transfers is null"
    assert type(transfers) == dict, f"candles is not a dict"
    assert type(transfers.get("edges")) == list, f"candles is not a list"
    assert len(transfers) > 1, f"candles is not empty"


@pytest.mark.full
@pytest.mark.rest
def test_withdrawals_endpoint(context, trader):
    # Set really long checkpoint time so that we know new checkpoints are due to deposit/withdrawal.
    governMod.param_change(context, "network.checkpoint.timeElapsedBetweenCheckpoints", "10m")

    token = network.Token()
    erc20_bridge = network.ERC20Bridge()
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    start_balance = accountsMod.get_balances([trader], asset=vega_asset_id)[0]
    trader_eth = networkMod.get_eth_accounts()[8]
    amount_to_mint = 10
    old_cp = lnlMod.get_latest_checkpoint()
    erc20_bridge.erc20_deposits(context, token, trader, trader_eth, amount_to_mint)
    post_deposit = accountsMod.get_balances([trader], asset=vega_asset_id)[0]
    assert post_deposit == start_balance + astsMod.scale_to_asset_decimal_places(vega_asset_id, amount=amount_to_mint)
    withdrawal_amount = 1
    old_cp = lnlMod.get_latest_checkpoint()
    withdrawal_logs = erc20_bridge.erc20_withdrawals(context, token, trader, trader_eth, withdrawal_amount)
    logging.info(f"{withdrawal_logs=}")
    withdrawal_id = withdrawal_logs.get("withdrawal_id")

    selector = get_url_selector(
        selector=selectors["datanode.api.v2.TradingDataService.GetWithdrawal"],
        selector_parameters={"id": withdrawal_id},
    )
    withdrawal_url = urllib.parse.urljoin(api_v2_url, selector)
    # filtered_withdrawal_url = withdrawal_url + f'/{withdrawal_id}'
    response = api.get_rest(rest_base_url=rest_base_url, urls=[withdrawal_url])
    withdrawal = response.json().get("withdrawal")

    assert response.status_code == 200, f"Response is not 200."
    assert withdrawal is not None, f"withdrawal is null"
    assert withdrawal.get("id"), f"withdrawal id is null"
    assert withdrawal.get("partyId"), f"withdrawal partyId is null"
    assert withdrawal.get("amount"), f"withdrawal amount is null"
    assert withdrawal.get("asset"), f"withdrawal asset is null"
    assert withdrawal.get("status"), f"withdrawal status is null"
    assert withdrawal.get("ref"), f"withdrawal ref is null"
    assert withdrawal.get("createdTimestamp"), f"withdrawal createdTimestamp is null"
    assert withdrawal.get("withdrawnTimestamp"), f"withdrawal withdrawnTimestamp is null"
    assert withdrawal.get("ext"), f"withdrawal ext is null"


@pytest.mark.skip("https://github.com/vegaprotocol/vega/issues/6247")
def test_key_rotation_endpoint(context):
    # First retrieve the node details of the validator for the key rotation
    node = network.Network.list_nodes(mode="validator")[1]

    # Next retrieve the master key for the node which will be the same as the node ID
    node_master_key = vega_commands.get_node_wallet_master_key(node)
    node_master_key = node_master_key["id"]

    # For the retrieved node ID identify and store the validator's current public key
    # This will be the public key that will be rotated
    api_node_details = networkMod.get_node_details()
    for n in api_node_details:
        if n["id"] == node_master_key:
            wallet_current_key = n["pubKey"]

    # For the current validator public key , retrieve and store the stake
    original_party_stake = networkMod.get_parties_stake(partyId=wallet_current_key)
    original_party_stake = original_party_stake["currentStakeAvailable"]
    assert int(original_party_stake) > 0, f"No stake available for the validator public key {wallet_current_key}"

    # For the current validator public key , retrieve and store the delegations
    epoch_seq = networkMod.getEpochData().epoch.seq
    original_party_delegation = networkMod.get_api_delegations(
        party=wallet_current_key, epoch_seq=epoch_seq, node_id=node_master_key
    )
    original_party_delegation = original_party_delegation["delegations"][0]["amount"]
    assert (
        int(original_party_delegation) > 0
    ), f"No delegations available for the validator public key {wallet_current_key}"

    # Next generate a new public key to replace i.e. a new key to rotate with the old key
    wallet_keys = vega_commands.generate_node_wallet_key(node)
    wallet_new_key = wallet_keys["publicKey"]

    # Next isolate the key to a separate wallet - standard security practice
    isolated_wallet = vega_commands.isolate_node_wallet_key(node, wallet_new_key)
    isolated_wallet = isolated_wallet["filePath"]

    # Then import the isolated wallet into the node
    vega_commands.import_node_wallet(node, isolated_wallet)

    # Reload the imported wallet i.e. the new public key into validator memory
    vega_commands.reload_node_wallet(node)

    # Get the block height to set the key rotation transaction target block height
    stats = networkMod.get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)
    target_block = curr_block_height + 5

    # All set - now generate the key rotation transaction and submit
    vega_commands.rotate_node_wallet_key(
        node,
        old_pubkey=wallet_current_key,
        new_pubkey=wallet_new_key,
        target_height=target_block,
        tx_height=curr_block_height,
    )

    # Wait for an epoch for the key rotation transaction to be processed
    utils.pause_until_new_epoch()

    # Check events for the key rotation transaction
    networkMod.check_key_rotation_from_events(
        event_type="KeyRotation",
        node_id=node_master_key,
        old_pubkey=wallet_current_key,
        new_pubkey=wallet_new_key,
        block_height=target_block,
    )

    # Check the Key rotation transactions from the data node
    networkMod.check_key_rotation_from_datanode(
        node_id=node_master_key, old_pubkey=wallet_current_key, new_pubkey=wallet_new_key, block_height=target_block
    )


@pytest.mark.full
@pytest.mark.rest
@pytest.mark.stop_orders
def test_stop_order_endpoint(context, market, traders):
    """
    STOP Orders submission
    API end points should be available to query stop orders with all relevant fields. (0014-ORDT-080)
    """
    # Place an order for a trader , for the stop order to be successful
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=market,
        size=10,
        price=960,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )

    ord_ref, ord_id = ordersMod.stop_order_submit(
        falls_below=False,
        rises_above=True,
        market_id=market,
        price=1200,
        size=10,
        side="Sell",
        trader=context["traders"][0],
        tforce="FOK",
        expire_in_secs=300,
        rises_above_price=980,
        falls_below_price=None,
        falls_below_expiry_strategy="Submit",
        confirm_status="Pending",
        post_only=False,
        reduce_only=True,
    )

    stop_orders_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListStopOrders"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[stop_orders_url])
    stop_orders = response.json().get("orders")
    # Check and make sure atleast one stop order is returned.
    assert len(stop_orders) > 0, "No stop orders retrieved, expecting at least one , investigate!"

    stop_order_found = False
    for stop_order in stop_orders.get("edges"):
        if stop_order["node"]["submission"]["reference"] == ord_ref[0]:
            # Check and assert the data
            stop_order_found = True
            ordersMod.assert_stop_order_fields(
                stop_order=stop_order,
                expire_in_secs=300,
                expiry_strategy="Cancel",
                trigger_direction="TRIGGER_DIRECTION_RISES_ABOVE",
                trigger_price=marketsTrading.apply_market_precision(market, 980),
                status="Pending",
                market_id=market,
                size=marketsTrading.apply_market_precision(market, 10),
                price=marketsTrading.apply_market_precision(market, 1200),
                side="Sell",
                party_id=context["pubkeys"][context["traders"][0]],
                tforce="FOK",
                ord_ref=ord_ref[0],
                ordtype="Limit",
            )
            selector = selectors["datanode.api.v2.TradingDataService.GetStopOrder"]
            selector_parameters = {"order_id": stop_order.get("node").get("stopOrder").get("id")}
            final_selector = selector.format(**selector_parameters)

            stop_order_url = urllib.parse.urljoin(api_v2_url, final_selector)

            response = api.get_rest(rest_base_url=rest_base_url, urls=[stop_order_url])
            stop_order = response.json()
            # Check and assert the data
            ordersMod.assert_stop_order_fields(
                stop_order=stop_order,
                expire_in_secs=300,
                expiry_strategy="Cancel",
                trigger_direction="TRIGGER_DIRECTION_RISES_ABOVE",
                trigger_price=marketsTrading.apply_market_precision(market, 980),
                status="Pending",
                market_id=market,
                size=marketsTrading.apply_market_precision(market, 10),
                price=marketsTrading.apply_market_precision(market, 1200),
                side="Sell",
                party_id=context["pubkeys"][context["traders"][0]],
                tforce="FOK",
                ord_ref=ord_ref[0],
                ordtype="Limit",
                root_element="order",
            )
            break
    assert stop_order_found, f"Expect at least one stop order for reference {ord_ref[0]}, but found none. "


@pytest.fixture()
def referral_set():
    astsMod.create_asset(settings.context, "fees_api_asset", quantum=1)

    context = settings.get_context()
    referer_min_stake = 10000000000000000000
    # First set the network param to 10 tokens
    governMod.param_change(context, keyChange="referralProgram.minStakedVegaTokens", valChange=referer_min_stake)

    referrer = f"referrer_{utils.stringRand(10)}"
    # Then create the list of stakeholders for the test based on the min tokens required for creating a referral set
    stake_holder_profiles = [(referrer, 1, referer_min_stake)]

    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles, asset_to_deposit="fees_api_asset")
    context[referrer] = [x[0] for x in context[referrer]]

    # New referrer
    # Should be able to create a referral code
    referral_set = teamsMod.ReferralSet(referer=context[referrer][0])
    return referral_set


@pytest.fixture()
def fees_market(context):
    return governMod.market(context, reset=True, asset_to_use="fees_api_asset")


@pytest.fixture()
def referees(proposer):
    governMod.param_change(
        settings.context, keyChange="spam.protection.applyReferral.min.funds", valChange="100000", proposer=proposer
    )

    referree_type = f"fees_api_test_" + utils.stringRand(10)
    referees = marketsTrading.traders(
        settings.context, count=2, trader_type=referree_type, deposit=True, asset_to_deposit="fees_api_asset"
    )
    teamsMod.wait_for_referral_balance_snapshot()
    return referees


@pytest.mark.full
@pytest.mark.rest
@pytest.mark.fees
def test_fees_stats_endpoint(proposer, referral_set: teamsMod.ReferralSet, referees, fees_market):
    """
    Rest api test for GetFeesStats
    """
    # create a program with default values
    referral_program_proposal = governMod.CreateReferralProgram()
    referral_program_proposal.propose(proposer)

    teamsMod.get_current_referral_program(referral_program_proposal.id)
    active_vdp = voldiscMod.get_current_volume_discounts(max_wait=5, expect_not_found=True) != None

    utils.pause_until_new_epoch()

    referral_set.create_referral_code()
    referral_set.referee = referees[1]
    referral_set.apply_referral_code()

    referee_party_id = utils.trader_lookup(referral_set.referee)
    referrer_party_id = utils.trader_lookup(referral_set.referer)
    maker_party_id = utils.trader_lookup(referees[0])

    epoch = 0
    for _ in range(2):
        ordersMod.create_a_trade(fees_market, referees[0], referral_set.referee, 100)
        epoch = networkMod.getEpochData().epoch.seq
        utils.pause_until_new_epoch()

    # Fees data is stored in a database as json and the json query are slow
    response = get_fees_stats(market=fees_market, epoch=epoch)
    response2 = get_fees_stats(epoch=epoch, asset=settings.context["fees_api_asset"])

    assert len(response) == 1, f"expected to have fees stats {response}"
    assert response == response2, f"response dont match {response=} {response2=}"

    assert response["feesStats"]["market"] == fees_market, f"response data is {response}"
    assert response["feesStats"]["asset"] == settings.context["fees_api_asset"], f"response data is {response}"
    assert int(response["feesStats"]["epochSeq"]) == epoch, f"response data is {response}"

    logging.info(f"Response is {response}")
    total_rewards_received = response["feesStats"]["totalRewardsReceived"]
    assert len(total_rewards_received) == 1, f"response data is {response}"
    assert total_rewards_received[0]["party"] == referrer_party_id, f"response data is {response}"
    assert int(total_rewards_received[0]["amount"]) > 0, f"response data is {response}"

    referrer_rewards = response["feesStats"]["referrerRewardsGenerated"]
    assert len(referrer_rewards) == 1, f"response data is {response}"
    assert referrer_rewards[0]["referrer"] == referrer_party_id, f"response data is {response}"

    generated_reward = referrer_rewards[0]["generatedReward"]
    assert len(generated_reward) == 1, f"response data is {response}"
    assert generated_reward[0]["party"] == referee_party_id, f"response data is {response}"
    assert int(generated_reward[0]["amount"]) > 0, f"response data is {response}"

    referees_discount = response["feesStats"]["refereesDiscountApplied"]
    assert len(referees_discount) == 1, f"response data is {response}"
    assert referees_discount[0]["party"] == referee_party_id, f"response data is {response}"
    assert int(referees_discount[0]["amount"]) > 0, f"response data is {response}"

    volume_discount = response["feesStats"]["volumeDiscountApplied"]
    assert len(volume_discount) == 1, f"did not expect volume discount {response}"
    assert volume_discount[0]["party"] == referee_party_id, f"invalid party id {response}"
    if not active_vdp:
        assert int(volume_discount[0]["amount"]) == 0, f"response data is {response}"
    else:
        assert int(volume_discount[0]["amount"]) > 0, f"response data is {response}"

    maker_fees_received = response["feesStats"]["totalMakerFeesReceived"]
    assert len(maker_fees_received) > 0, f"response data is {response}"
    assert maker_fees_received[0]["party"] == maker_party_id, f"response data is {response}"
    assert int(maker_fees_received[0]["amount"]) > 0, f"response data is {response}"

    maker_fees_generated = response["feesStats"]["makerFeesGenerated"]
    assert len(maker_fees_generated) > 0, f"response data is {response}"
    assert maker_fees_generated[0]["taker"] == referee_party_id, f"response data is {response}"

    maker_fees_paid = maker_fees_generated[0]["makerFeesPaid"]
    assert len(maker_fees_paid) > 0
    assert maker_fees_paid[0]["party"] == maker_party_id
    assert int(maker_fees_paid[0]["amount"]) > 0, f"response data is {response}"


def get_fees_stats(epoch, market=None, asset=None, wait=10):
    fees_stats_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.GetFeesStats"])

    input_params = {}
    if market and asset is None:
        input_params = {"market_id": market, "epoch_seq": epoch}
    elif asset and market is None:
        input_params = {"asset_id": asset, "epoch_seq": epoch}
    else:
        assert False, f"market and asset are mutually exclusive {market} - {asset}"

    timeout = time.time() + wait
    while time.time() < timeout:
        resp = api.get_rest(rest_base_url=rest_base_url, urls=[fees_stats_url], params=input_params).json()
        logging.info(f"Raw response for FeesStats - {resp}")
        if "feesStats" in resp and len(resp["feesStats"]) > 0:
            logging.info(f"Get response for FeesStats - {resp}")
            return resp
        time.sleep(0.2)

    assert False, f"did not get a reponse after querying the api for {timeout}s"

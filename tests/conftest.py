import logging
import time
import pytest
from modules.marketMod.marketMod import FuturesMarket
import settings
import requests
import yaml
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.spotMod import spotMod
from modules.utils import utils
from modules.vegacapsule import network
from modules.vegacapsule.network import Network, NodeDropper
from settings import *
from modules.govMod import governMod
from modules.teamsMod import teamsMod


# def pytest_runtest_setup(item):
#     """ called before ``pytest_runtest_call(item). """
#     # do some stuff`
#     pass


def setup_module(module):
    logging.info("\n%s" % module.__name__)


@pytest.fixture(scope="session", autouse=True)
def test_run_setup(request, context):
    session_start_time = time.time()
    session_start_block = networkMod.get_api_statistics().statistics.block_height
    st = f"Setup Test Level Session {request.node.name} (block #{session_start_block})"
    logging.info("*" * len(st))
    logging.info(st)
    logging.info("*" * len(st))
    # Store the current context on the class object, so that anything can grab the current context without necessarily
    # having to pass it around
    # TODO: If we stop creating brand new objects in each module, we can store it on the object instead.
    settings.context = context
    # Do self-delegation (if not testing mainnet) so that performance scores, rewards, etc... work.
    if not (MAINNET_TEST_CASE or NO_DATA_NODE_TEST_CASE):
        for n in networkMod.get_node_details():
            # import each nodes wallet into the running wallet service so
            # that we can send transactions to the network as if it were from a node
            ruser, node_wallet_pk = networkMod.wallet_return_token(n["id"])
            context["pubkeys"][ruser] = node_wallet_pk

        networkMod.all_nodes_self_delegate(context, initial_only=True)

    if not (os.getenv("DISABLE_EPOCH_OVERRIDE") or MAINNET_TEST_CASE or NO_DATA_NODE_TEST_CASE):
        # Mainnet test cases don't allow modifying things.
        # LNL (possibly others) doesn't want it
        utils.reset_epoch(context)
    yield

    info = utils.check_for_slow_block_times()
    if info:
        logging.info("All slow blocks founds during run:")
        for l in info.splitlines():
            logging.info(l)

    session_finish_time = time.time()
    session_finish_block = networkMod.get_api_statistics().statistics.block_height
    st_end = f"Teardown Test Level Session {request.node.name} {round(session_finish_time - session_start_time, 2)}s (block #{session_finish_block})"
    logging.info("*" * len(st_end))
    logging.info(st_end)
    logging.info("*" * len(st_end))


def pytest_bdd_before_scenario(request, feature, scenario):
    report = request.node.__scenario_report__
    line = "Scenario: {scenario.name}".format(scenario=report.scenario)


def pytest_bdd_after_scenario(request, feature, scenario):
    report = request.node.__scenario_report__
    line = "Scenario: {scenario.name} PASSED".format(scenario=report.scenario)
    write_line("=" * 120)
    write_line(line)
    write_line("=" * 120)


def pytest_bdd_step_error(request, feature, scenario, step, step_func, step_func_args, exception):
    report = request.node.__scenario_report__.current_step_report
    line = "Step: {step.name} FAILED".format(step=report.step)
    write_line("Err/" * 120)
    write_line(line)
    write_line("Err/" * 120)


def pytest_bdd_before_step(request, feature, scenario, step, step_func):
    report = request.node.__scenario_report__.current_step_report
    line = "Step: {step.name}".format(step=report.step)
    write_line("-" * 120)
    write_line(line)
    write_line("-" * 120)


def pytest_bdd_after_step(request, feature, scenario, step, step_func, step_func_args):
    report = request.node.__scenario_report__.current_step_report
    line = "Step: {step.name} PASSED".format(step=report.step)
    write_line("-" * 120)
    write_line(line)
    write_line("-" * 120)


def write_line(line):
    logging.info(line)


@pytest.fixture(scope="session")
def context(request):
    logging.info(f"use_cache is set to: {USE_CACHE}")
    c = get_cached_context(request)
    settings.context = c
    if not NO_DATA_NODE_TEST_CASE:
        # We cannot get the network parameters from the data-node API
        # when there is no data-node
        network.Network.context_setup(c)
    yield c
    # No matter what, mark the context to be cached at the end of the test.
    request.config.cache.set("context", c)
    logging.info(f"Cache saving {c}")


def get_cached_context(request):
    """Returns the context object cached by previous tests, if it still applies."""
    c = {}
    if USE_CACHE:
        c = request.config.cache.get("context", c)
        # Check if old context is still valid: i.e: Did we restart the network, but still using USE_CACHE? If so, reset.
        if "AssetID" in c:
            if astsMod.get_asset_by_id(asset=c["AssetID"], timeout=1) is None:
                logging.info(f"Resetting context because it isn't valid for this network")
                c.clear()
    return c


@pytest.fixture
def order_param(request):
    return request.param


@pytest.fixture()
def fix_bridge_instance(context):
    return network.ERC20Bridge()


@pytest.fixture()
def fix_staking_bridge_instance(context):
    return network.StakingBridge()


@pytest.fixture()
def fix_token_instance(context):
    return network.Token()


##############################################################################
# Handy helper fixtures for modules.
# Tests can utilise these fixtures
# to conveniently grab the current trader/market etc...
# If a module wishes to override the default number or behaviour of these,
# it can override the behaviour by redefining the same fixture in that module.


@pytest.fixture(scope="function")
def check_epoch_30s(context):
    logging.info(f"Test requirment - check epoch is 30s if not set it")
    utils.reset_epoch(context, "30s")


@pytest.fixture(scope="function")
def traders(
    context,
):
    return marketsTrading.traders(context, count=5)


@pytest.fixture(scope="function")
def spot_traders(context):
    return marketsTrading.traders(
        context,
        count=2,
        asset_to_deposit=["base_asset", "quote_asset"],
        new_trader_set=True,
        trader_type="spot_traders",
    )


@pytest.fixture(scope="function")
def referees_with_deposit(context):
    referree_type = f"referee_apply_code_twice_" + utils.stringRand(10)
    referees = marketsTrading.traders(settings.context, count=5, trader_type=referree_type, deposit=True)
    teamsMod.wait_for_referral_balance_snapshot()
    return referees


def lp_trader(
    context,
):
    return marketsTrading.traders(context, count=1, trader_type="lp_trader")


@pytest.fixture(scope="function")
def new_traders(
    context,
):
    return marketsTrading.traders(context, count=5, new_trader_set=True, deposit=True)


@pytest.fixture(scope="function")
def trader(traders):
    return traders[0]


@pytest.fixture(scope="module")
def asset(context):
    new_asset = astsMod.create_asset(context)
    return new_asset


@pytest.fixture(scope="module")
def spot_assets(context):
    base_asset = (astsMod.create_asset(context=context, asset_name="base_asset"),)
    quote_asset = (astsMod.create_asset(context=context, asset_name="quote_asset"),)
    return [base_asset, quote_asset]


@pytest.fixture(scope="function")
def spot_market(context, proposer):
    spot_proposal = spotMod.SpotMarketProposal()
    spot_proposal.propose(proposer)
    spot_market = spotMod.SpotMarket.from_proposal(spot_proposal)
    spot_market.reset_market()
    return spot_market.id  # returns market id


@pytest.fixture(scope="function")
def market(context):
    try:
        return governMod.market(context, reset=True)
    except Exception:
        if "MarketID" in context:
            logging.error(
                f"Cleaning market from context in the hope one polluted market doesn't bring down a whole test run"
            )
            logging.error(f"Removed market from context: {context.pop('MarketID')}")
        # Still raise the error. We were only hoping to clean up test state for future tests. We should still raise it.
        raise


@pytest.fixture(scope="function")
def market_future(context):
    _proposal = governMod.market(
        context,
        reset=True,
        return_proposal_object=True,
    )
    return FuturesMarket(_proposal)


@pytest.fixture(scope="function")
def new_market_future(context):
    _proposal = governMod.market(
        context,
        create_new=True,
        return_proposal_object=True,
    )
    return FuturesMarket(_proposal)


@pytest.fixture(scope="function")
def auction_market(context):
    return governMod.market(context, prefix="MarketAuction", continuous=False, reset=True)


@pytest.fixture(scope="function")
def opening_auction_future_market(proposer):
    logging.info(f"Create new market in opening auction")
    _market_proposal = governMod.Market(settings.context, proposer, sla_submit=False)
    _market_proposal.propose(proposer=proposer, state="Enacted", proposal_exception_expected=False)
    assert (
        _market_proposal.success is True
    ), "Market proposal fails to reach state required Enacted - check logs for event found"

    _market = FuturesMarket(_market_proposal)

    open_auction = settings.tradingModeDict.get("OpenAuction")["Name"]
    marketsTrading.market_check(_market.id, reqd_state=open_auction)

    logging.info(f"Market in opening auction created {_market.id}")
    return _market


@pytest.fixture(scope="module")
def available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope="module")
def proposer(
    context,
    available_stakeholders,
    asset,
):
    prop = available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(asset)]
    networkMod.top_up_asset_balance(stakeholders=[prop], asset=a)
    return prop


@pytest.fixture(scope="module")
def voter(context, asset):
    stakeholder_type = "valid_voter"
    return networkMod.stakeholders(context, stakeholder_type, force_new=False)[0][0]


@pytest.fixture
def with_delegation_restore(context):
    """
    Start a test with all node with 0 delegations, and afterwards restore the delegations to the
    default amount
    """
    # refresh the delegations
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    yield
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context)


@pytest.fixture
def roll_epoch(context):
    utils.pause_until_new_epoch()


def ensure_node_is_validator(network_node):
    """
    Given a network node and a map from node_ids -> node_details will ensure that the node
    is a stable validator and will appear in get_node_details()
    """
    details = None
    node_id = network_node.get_node_id()
    for n in networkMod.get_node_details():
        if n["id"] == node_id:
            details = n
            break
    tokens = networkMod.return_network_param("spam.protection.delegation.min.tokens")
    logging.info(f"considering: {node_id} {details}")
    if details is not None:
        # the node is currently a validator, check their delegations. If they have some
        # there is nothing to do the node is stable
        if details["stakedTotal"] != "0":
            logging.info(f"{node_id} has delegations, nothing to do")
            return

        # if it is a tendermint validator node we can just self-delegate because it isn't going
        # anywhere
        if details["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT":
            logging.info(f"{node_id} is tendermint node with no delegations")
            networkMod.self_delegate(settings.get_context(), node_id, tokens, already_scaled=True)
            return

        # if it is an ersatz or a pending node without any delegations it could be kicked out
        # at any moment, notably *while* trying to delegate to it. So the only safe thing we can do
        # is wait for it to be removed and reannounce it
        logging.info(f"{node_id}is non-tendermint without delegations, wait for removal and reannounce")
        utils.wait_for_node_removal(node_id)

    # node exists but is not a validator, reannounce it
    utils.announce_node_to_pending(network_node, network_node.get_vega_pub_key(), network_node.get_index())
    networkMod.self_delegate(settings.get_context(), node_id, tokens, already_scaled=True)
    networkMod.get_node_details(node=node_id)


@pytest.fixture
def reset_network(request):
    """
    Reset the network at the end of the test
    """
    yield
    network.Network.reset_network(
        config=f"{RESET_NETWORK_CONFIG_FILENAME}",
        reason=f"Resetting network as part of teardown for {request.node.name}",
    )
    networkMod.all_nodes_self_delegate(settings.context)


@pytest.fixture
def require_five_nodes(context):
    nodes = networkMod.get_node_details()
    assert (
        len(nodes) == 5
    ), f"cannot run the test, requires 5 nodes -- it is either running with the wrong tag or a previous test has no restored state"

    logging.info("waiting for 5 Tendermint nodes to return in the network before we can start the test....")
    n_tendermint, _, _ = utils.wait_for_node_types(n_tendermint=5, n_ersatz=0, n_pending=0, do_assert=False)
    if len(n_tendermint) != 5:
        utils.pause_until_new_epoch(no_epochs=2)
        utils.wait_for_node_types(n_tendermint=5, n_ersatz=0, n_pending=0)

    logging.info("network has required 5 nodes all with status VALIDATOR_NODE_STATUS_TENDERMINT")

    yield

    # make sure 5 nodes exist and are started
    # we currently can't restore the case where a node has been removed from the vega network AND remove entirely
    # from vegacapsule. This bug stops us:
    # https://github.com/vegaprotocol/vegacapsule/issues/382
    network_nodes = Network.list_nodes("validator")
    assert len(network_nodes) == 5, f"network has not been cleaned up, a node has been completely removed"

    for node in network_nodes:
        ensure_node_is_validator(node)

    # Make sure all nodes are started
    for node in Network.list_nodes():
        # TODO make it start from a snapshot
        node.start()

    for node in Network.list_nodes():
        node.wait_until_ready()

    assert (
        len(networkMod.get_node_details()) == 5
    ), f"test did not restore network to 5 validators, have {len(networkMod.get_node_details())}"

    # now make sure everyone is still on the multisig contract
    for n in networkMod.get_node_details():
        eth_address = n["ethereumAddress"]
        if network.MultiSigControlContract.is_valid_signer(eth_address):
            continue

        network_node = Network.get_node(n["id"])
        logging.info(f"node {network_node.get_name()} left off the multisig contract -- try to recover")
        # the test left an original node off the multisig contract, try to add it back in
        networkMod.add_node_to_multisig_contract(network_node, alt_address=eth_address)

    # now check we have exactly 5 on the contract (if there are more there is no way to know who get left on!)
    assert (
        network.MultiSigControlContract.get_valid_signer_count() == 5
    ), f"could not restore signers on the multisig contract!!!!"


def drop_node(context):
    node_detail = networkMod.get_node_details()[-1]
    dropped_node = Network.get_node(node_detail["id"])
    logging.info(f"dropping node {node_detail['id']}: {dropped_node.get_ethereum_clef_address()}")
    n_staked_total = int(node_detail["stakedTotal"])
    if n_staked_total > 0:
        networkMod.self_undelegate(context, node_detail["id"], n_staked_total, already_scaled=True)
        networkMod.remove_self_stake(context, node_detail)

    utils.wait_for_node_removal(node_detail["id"])
    return dropped_node, node_detail["pubKey"]


@pytest.fixture
def with_dropped_node(context, require_five_nodes):
    """
    Take a node from the assumed 5 node network and drop a node so that it becomes
    a 4 node network
    """

    # change tendermint.number to 4, and forcibly drop a node, then restore to 5 so a slot is available for it to come back
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="4")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="4")
    dropped_node, dropped_node_pk = drop_node(context)
    networkMod.remove_node_from_multisig_contract(dropped_node)
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="5")
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="5")

    yield dropped_node, dropped_node_pk

    # restore network to how it was by adding it to the contract again
    networkMod.add_node_to_multisig_contract(dropped_node)

    # delegate again so we've back to before
    networkMod.self_delegate(context, dropped_node.get_node_id(), 2)


@pytest.fixture
def with_dropped_nodes(context, require_five_nodes):
    """
    Returns a node dropper that can be used to drop as many nodes as needed
    """

    node_dropper = NodeDropper(context=context)
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="5")

    yield node_dropper

    node_dropper.restore_all_nodes()


@pytest.fixture
def new_node_generator(available_stakeholders):
    """
    Fixture which returns a function that a test can use to spin up a new node in the network where, regardless
    of the number of nodes create, the fixture will cleanup and remove all nodes at the end of the test
    """
    # available_stakeholders fixture ensures that props which can be used for network params in yield step are available

    context = settings.get_context()

    new_nodes = []

    def _add_new_node():
        new_node = Network.add_node()
        logging.info(f"new node {new_node.get_name()} added but not started")

        # we need to remove the RPC address of any nodes we've already added as there is no guarentee
        # that they have state-synced in yet
        config = new_node.read_tm_config()
        rpc_servers = config["statesync"]["rpc_servers"].split(",")
        rpc_ports = [p.split(":")[-1] for p in rpc_servers]

        for n in new_nodes:
            rpc_port = n["network_node"].read_tm_config()["rpc"]["laddr"].split(":")[-1]
            if rpc_port in rpc_ports:
                logging.info(f"removing node with rpc port {rpc_port} from state-sync rpc_servers")
                idx = rpc_ports.index(rpc_port)
                rpc_servers.pop(idx)
                rpc_ports.pop(idx)

        # now we have the filtered rpc_servers we can write to the config file and start the node
        config["statesync"]["rpc_servers"] = ",".join(rpc_servers)
        new_node.write_tm_config(config)

        new_node.start(snapshot="statesync")

        validator_index = new_node.get_index() - 1
        ruser, node_wallet_pk = networkMod.wallet_return_token(new_node.get_node_id())
        context["pubkeys"][ruser] = node_wallet_pk

        new_node_details = {
            "network_node": new_node,
            "pubKey": node_wallet_pk,
            "index": validator_index,
        }
        new_nodes.append(new_node_details)

        return {"network_node": new_node, "pubKey": node_wallet_pk, "index": validator_index}

    yield _add_new_node

    try:
        all_nodes = networkMod.get_node_details()
        for node in new_nodes:
            network_node = node["network_node"]
            node_detail = next((item for item in all_nodes if item["id"] == network_node.get_node_id()), None)
            node["details"] = node_detail

        # remove the nodes and remove them from the multisig contract if there were on it
        for node in new_nodes:
            networkMod.remove_node_from_multisig_contract(node["network_node"])

        # if none of the nodes even made it to the network we have nothing to do (network restart may have occurred earlier)
        if not any(n["details"] for n in new_nodes):
            return

        # shorten the epoch length to speed up cleanup and set minimumValidatorStake to 0 so that all
        # original nodes can recover and get promoted again
        utils.reset_epoch(context, epoch_len="5s")

        # for some reason these proposals take a log time to appear in a block so we need to extend the closetime and enacttime offset to
        # avoid close time too soon error
        proposal_dict = [
            {
                "keyChange": "reward.staking.delegation.minimumValidatorStake",
                "valChange": "0",
                "closeTimeOffset": 18,
                "enactTimeOffset": 18,
            },
            {
                "keyChange": "network.validators.tendermint.number",
                "valChange": "5",
                "closeTimeOffset": 18,
                "enactTimeOffset": 18,
            },
        ]
        utils.submit_to_pool(context, governMod.param_change, proposal_dict)

        for node in new_nodes:
            node_details = node["details"]

            if node_details is None:
                continue

            networkMod.undelegate_all_existing_parties(context, node_details["id"])

            n_staked_total = int(node_details["stakedByOperator"])
            if n_staked_total > 0:
                logging.info(f"undelegating stake from {node['network_node'].get_name()}")

                # we can't use `self_undelegate()` because in the case where the node we are removing has
                # already been inactive for a while, the moment we undelegate it will get removed completely.
                # this can result in the post-undelegate checks in `self_undelegate()` failing because when it
                # tries to check that `stakedByOperator` is not zero it asserts because it can't find the node
                # to check it
                ruser = utils.inverse_trader_lookup(context, pubkey=node_details["pubKey"])
                networkMod.submit_undelegation_trx(
                    context, node_id=node_details["id"], trader=ruser, amount=str(n_staked_total)
                )

        for node in new_nodes:
            node_detail = node["details"]
            if node_detail is None:
                continue
            utils.wait_for_node_removal(node_detail["id"])
    finally:
        # Do this even in the case of error, to try to leave the network in a clean state.
        # we have to do this after everything since if the node we added has ALL OF THE STAKE
        # then when it stops there isn't enough tm voting power between the rest of the nodes for the network
        # to continue, so we make sure it is no more before removing it from vegacapsule
        all_node_names = [n.get_name() for n in Network.list_nodes()]
        for node in new_nodes:
            n = node["network_node"]
            if n.get_name() in all_node_names:
                n.stop()
                Network.remove_node(n)
            else:
                logging.info(f"{n.get_name()} already removed")
        logging.info("_add_new_node teardown not required completed")


@pytest.fixture(scope="session")
def pull_selectors():
    yaml_file = settings.rest_bindings_file
    req = requests.get(bindings_url)
    if req.status_code == 200:
        with open(f"{settings.yaml_loc}{yaml_file}", "w") as bindings_to_write:
            bindings_to_write.write(req.text)
        logging.info(f"Written new {bindings_url} locally for tests")
    else:
        raise AssertionError(f"Failed to pull github file {bindings_url}")

    with open(settings.yaml_loc + yaml_file) as file:
        rest_bindings = yaml.load(file, Loader=yaml.FullLoader)
        logging.info(f"{rest_bindings=}")
    selectors = {}
    assert "rules" in rest_bindings.get("http"), "bindings do not contain rules"
    for item in rest_bindings.get("http").get("rules"):
        selectors[item.get("selector")] = item.get("get")
    return selectors


@pytest.fixture()
def clean_up_restored_datanodes(context):
    yield
    # Remove the nodes after each test
    for node in Network.list_nodes("full"):
        if node.get_name() in context["restored_datanodes"]:
            Network.remove_node(node=node)
            logging.info(f"Full node removed {node.get_name()}")


@pytest.fixture()
def reset_stake_delegations(context):
    yield
    governMod.param_change(settings.context, keyChange="spam.protection.max.delegations", valChange=100)
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context)
    governMod.param_change(settings.context, keyChange="spam.protection.max.delegations", valChange=3)

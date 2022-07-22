import time
import modules.smartContractsMod.contractMod
from modules.marketTrad import marketsTrading
import pytest
import modules.smartContractsMod.contractMod
from modules.smartContractsMod import contractMod
from modules.apiMod import apiMod
from managers import layer
from modules.utils import utils
from modules.vegacapsule.network import Network
from settings import *
from modules.govMod import governMod


prep_data = layer.Prep_data()


# def pytest_runtest_setup(item):
#     """ called before ``pytest_runtest_call(item). """
#     # do some stuff`
#     pass


def setup_module(module):
    logging.info("\n%s" % module.__name__)


@pytest.fixture(scope='session', autouse=True)
def test_run_setup(request, context):
    session_start_time = time.time()
    st = f"Setup Test Level Session {request.node.name}"
    logging.info("*"*len(st))
    logging.info(st)
    logging.info("*"*len(st))
    # Store the current context on the class object, so that anything can grab the current context without necessarily
    # having to pass it around
    # TODO: If we stop creating brand new objects in each module, we can store it on the object instead.
    layer.Prep_data.context = context
    # Do self-delegation (if not testing mainnet) so that performance scores, rewards, etc... work.
    if not MAINNET_TEST_CASE:
        modules.smartContractsMod.contractMod.all_nodes_self_delegate(context, initial_only=True)

    if not (os.getenv("DISABLE_EPOCH_OVERRIDE") or MAINNET_TEST_CASE):
        # Mainnet test cases don't allow modifying things.
        # LNL (possibly others) doesn't want it
        utils.reset_epoch(context)
    yield
    session_finish_time = time.time()
    st_end = f"Teardown Test Levek Session {request.node.name} {round(session_finish_time - session_start_time, 2)}s"
    logging.info("*"*len(st_end))
    logging.info(st_end)
    logging.info("*"*len(st_end))


def pytest_bdd_before_scenario(request, feature, scenario):
    report = request.node.__scenario_report__
    line = 'Scenario: {scenario.name}'.format(scenario=report.scenario)


def pytest_bdd_after_scenario(request, feature, scenario):
    report = request.node.__scenario_report__
    line = 'Scenario: {scenario.name} PASSED'.format(scenario=report.scenario)
    write_line("=" * 120)
    write_line(line)
    write_line("=" * 120)


def pytest_bdd_step_error(request, feature, scenario, step, step_func, step_func_args, exception):
    report = request.node.__scenario_report__.current_step_report
    line = 'Step: {step.name} FAILED'.format(step=report.step)
    write_line("Err/" * 120)
    write_line(line)
    write_line("Err/" * 120)


def pytest_bdd_before_step(request, feature, scenario, step, step_func):
    report = request.node.__scenario_report__.current_step_report
    line = 'Step: {step.name}'.format(step=report.step)
    write_line("-" * 120)
    write_line(line)
    write_line("-" * 120)


def pytest_bdd_after_step(request, feature, scenario, step, step_func, step_func_args):
    report = request.node.__scenario_report__.current_step_report
    line = 'Step: {step.name} PASSED'.format(step=report.step)
    write_line("-" * 120)
    write_line(line)
    write_line("-" * 120)


def write_line(line):
    logging.info(line)


@pytest.fixture(scope='session')
def context(request):
    logging.info(f"use_cache is set to: {USE_CACHE}")
    c = {"pubkeys": {}}
    if USE_CACHE:
        c = request.config.cache.get("context", c)
    yield c
    # No matter what, mark the context to be cached at the end of the test.
    request.config.cache.set("context", c)


@pytest.fixture
def order_param(request):
    return request.param


@pytest.fixture()
def fix_bridge_instance(context):
    return modules.smartContractsMod.contractMod.ERC20Bridge()

@pytest.fixture()
def fix_staking_bridge_instance(context):
    return modules.smartContractsMod.contractMod.StakingBridge()

@pytest.fixture()
def fix_token_instance(context):
    return modules.smartContractsMod.contractMod.Token()


##############################################################################
# Handy helper fixtures for modules.
# Tests can utilise these fixtures
# to conveniently grab the current trader/market etc...
# If a module wishes to override the default number or behaviour of these,
# it can override the behaviour by redefining the same fixture in that module.


@pytest.fixture(scope='function')
def traders(context,
            ):
    return prep_data.traders(context, count=5)


@pytest.fixture(scope='function')
def new_traders(context,
                ):
    return prep_data.traders(context, count=5, new_trader_set=True, deposit=True)


@pytest.fixture(scope='function')
def trader(traders):
    return traders[0]


@pytest.fixture(scope='module')
def asset(context):
    new_asset = prep_data.create_asset(context)
    return new_asset


@pytest.fixture(scope='function')
def market(context):
    logging.info('Called prep market fixture...')
    return prep_data.market(context, reset=True)

@pytest.fixture(scope='function')
def auction_market(context):
    return prep_data.market(context, prefix="MarketAuction", continuous=False, reset=True)


@pytest.fixture(scope='module')
def available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return prep_data.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope='module')
def proposer(context,
             available_stakeholders,
             asset,
             ):
    prop = available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(asset)]
    prep_data.top_up_stakeholders_if_needed(stakeholders=[prop], asset=a)
    return prop


@pytest.fixture(scope='module')
def liq_prov(proposer):
    return marketsTrading.default_liq_profile()


@pytest.fixture(scope='module')
def voter(available_stakeholders):
    return available_stakeholders[1][0]


@pytest.fixture
def with_delegation_restore(context):
    """
    Start a test with all node with 0 delegations, and afterwards restore the delegations to the
    default amount
    """
    modules.smartContractsMod.contractMod.all_nodes_undelegate()
    modules.smartContractsMod.contractMod.undelegate_all_existing_parties(context)
    yield
    modules.smartContractsMod.contractMod.all_nodes_undelegate()
    modules.smartContractsMod.contractMod.all_nodes_self_delegate(context)



# TODO move this to a general validator package conftest
@pytest.fixture
def with_new_node(context, require_five_nodes):
    """
    Add and then remove a new node for the duration of the dependent test
    """

    if not USE_VEGACAPSULE:
        pytest.skip("skipping test, requires vegacapsule")

    new_node = Network.add_node(start_node=True, from_snapshot=True)
    logging.info(f"new node {new_node.get_name()} started from snapshot")

    validator_index = new_node.get_index() - 1 
    ruser, node_wallet_pk = modules.smartContractsMod.contractMod.wallet_return_token(validator_index)
    context['pubkeys'][ruser] = node_wallet_pk

    yield new_node, node_wallet_pk

    logging.info("removing node")
    Network.remove_node(new_node)



@pytest.fixture
def with_new_node_cleanup(context, with_new_node):
    """
    With a new node, clean-up all traces if it may have been added as a tendermint validator during a test
    """
    

    new_node, node_wallet_pk = with_new_node
    validator_index = new_node.get_index() - 1 
    
    yield new_node, node_wallet_pk

    # stop the node, then clean up all traces
    new_node.stop()
    all_nodes = apiMod.get_node_details()
    node_detail = next((item for item in all_nodes if item["pubKey"] == node_wallet_pk), None)
    if node_detail is None:
        logging.info("node was never added, no further cleanup necessary")
        return


    # undelegate anything delegated
    n_staked_total = int(node_detail["stakedTotal"])
    if n_staked_total > 0:
        logging.info("undelegating before node removal")
        modules.smartContractsMod.contractMod.self_undelegate(context, validator_index, n_staked_total, already_scaled=True)

    utils.wait_for_node_removal(node_detail["id"])


@pytest.fixture
def require_five_nodes(context):

    nodes = apiMod.get_node_details()
    assert len(nodes) == 5, f"cannot run the test, requires 5 nodes -- it is either running with the wrong tag or a previous test has no restored state"

    logging.info("waiting for 5 Tendermint nodes to return in the network before we can start the test....")
    n_tendermint, _, _ = utils.wait_for_node_types(n_tendermint=5, n_ersatz=0, n_pending=0, do_assert=False)
    if len(n_tendermint) != 5:
        utils.pause_until_new_epoch(no_epochs=2)
        utils.wait_for_node_types(n_tendermint=5, n_ersatz=0, n_pending=0)

    logging.info("network has required 5 nodes all with status VALIDATOR_NODE_STATUS_TENDERMINT")

    yield

    # make sure 5 nodes exist and are started
    network_nodes = Network.list_nodes("validator")
    assert len(network_nodes) == 5, f"network has not been cleaned up, a node has been completely removed"


    # make sure everyone has at least some self-delegations
    modules.smartContractsMod.contractMod.all_nodes_self_delegate(context, True)

    # Make sure all nodes are started
    for node in Network.list_nodes():
        # TODO make it start from a snapshot
        node.start()

    for node in Network.list_nodes():
        node.wait_until_ready()
        

    assert len(apiMod.get_node_details()) == 5, f"test did not restore network to 5 validators, have {len(apiMod.get_node_details())}"

    # now make sure everyone is still on the multisig contract
    node = Network.get_node(nodes[0]['pubKey'])
    submitter = node.get_ethereum_address()
    multisig = modules.smartContractsMod.contractMod.MultiSigControlContract(node.get_ethereum_private_key(), submitter)
    network_nodes =  Network.list_nodes(mode='validator')
    for n in network_nodes:

        if multisig.is_valid_signer(n.get_ethereum_address()):
            continue
        
        logging.info(f"node {n.get_name()} left off the mutlisig contract -- try to recover")
        # the test left an original node off the multisig contract, try to add it back in
        modules.smartContractsMod.contractMod.add_node_to_multisig_contract(n)

    # now check we have exactly 5 on the contract (if there are more there is no way to know who get left on!)
    assert multisig.get_valid_signer_count() == 5, f"could not restore signers on the multisig contract!!!!"



def drop_node(context):

    node_detail = apiMod.get_node_details()[-1]
    dropped_node = Network.get_node(node_detail['pubKey'])

    n_staked_total = int(node_detail["stakedTotal"])
    if n_staked_total > 0:
        node_idx = contractMod.get_node_idx_for_node(node_detail['pubKey'])
        contractMod.self_undelegate(context, node_idx, n_staked_total, already_scaled=True)

    utils.wait_for_node_removal(node_detail['id'])
    return dropped_node, node_detail['pubKey']


@pytest.fixture
def with_dropped_node(context, require_five_nodes):
    """
    Take a node from the assumed 5 node network and drop a node so that it becomes
    a 4 node network
    """

    # change tendermint.number to 4, and forcibly drop a node, then restore to 5 so a slot is available for it to come back
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="4")
    dropped_node, dropped_node_pk = drop_node(context)
    contractMod.remove_node_from_multisig_contract(dropped_node)
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="5")

    yield dropped_node, dropped_node_pk

    # restore network to how it was by adding it to the contract again
    contractMod.add_node_to_multisig_contract(dropped_node)

    # delegate again so we've back to before
    contractMod.self_delegate(context, contractMod.get_node_idx_for_node(dropped_node_pk), 2)


@pytest.fixture
def new_node_generator():
    """
    Fixture which returns a function that a test can use to spin up a new node in the network where, regardless
    of the number of nodes create, the fixture will cleanup and remove all nodes at the end of the test
    """

    context = prep_data.context
    new_nodes = []
    def _add_new_node():
        new_node = Network.add_node(start_node=True)
        logging.info(f"new node {new_node.get_name()} started from snapshot")

        validator_index = new_node.get_index() - 1 
        ruser, node_wallet_pk = modules.smartContractsMod.contractMod.wallet_return_token(validator_index)
        context['pubkeys'][ruser] = node_wallet_pk

        new_node_details = {
            "network_node": new_node,
            "pubKey": node_wallet_pk,
            "index": validator_index,
        }
        new_nodes.append(new_node_details)

        return {"network_node": new_node, "pubKey": node_wallet_pk, "index": validator_index}

    yield _add_new_node

    for node in new_nodes:
        node["network_node"].stop()

    all_nodes = apiMod.get_node_details()    
    for node in new_nodes:
        node_detail = next((item for item in all_nodes if item["pubKey"] == node["pubKey"]), None)
        node["details"] = node_detail

    # shorten the epoch length to speed up cleanup
    utils.reset_epoch(context, epoch_len="5s")
    for node in new_nodes:
        node_details = node["details"]

        if node_details is None:
            continue

        n_staked_total = int(node_details["stakedTotal"])
        if n_staked_total > 0:
            logging.info(f"undelegating stake from {node['network_node'].get_name()}")
            modules.smartContractsMod.contractMod.self_undelegate(context, node["index"], n_staked_total, already_scaled=True)

    for node in new_nodes:
        if node_details is None:
            continue

        utils.wait_for_node_removal(node_detail["id"])

    for node in new_nodes:
        Network.remove_node(node['network_node'])


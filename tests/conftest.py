import modules.smartContractsMod.contractMod
from modules.marketTrad import marketsTrading
import logging

import pytest

import modules.smartContractsMod.contractMod
from managers import layer
from modules.utils import utils
from settings import *

prep_data = layer.Prep_data()


# def pytest_runtest_setup(item):
#     """ called before ``pytest_runtest_call(item). """
#     # do some stuff`
#     pass


def setup_module(module):
    logging.info("\n%s" % module.__name__)


@pytest.fixture(scope='session', autouse=True)
def test_run_setup(request, context):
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
    logging.info('******************TEST STARTUP COMPLETE******************')
    yield
    logging.info('******************TEST TEARDOWN COMPLETE******************')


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

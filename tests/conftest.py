import json
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from modules.orderMod import ordersMod
from modules.utils import utils
from modules import grpc_stub_trd_data
from settings import *
import logging
import pytest
from managers import layer

prep_data = layer.Prep_data()


def setup_module(module):
    logging.info("\n%s" % (module.__name__))


@pytest.fixture(scope='session', autouse=True)
def setup(request, context):
    # Store the current context on the class object, so that anything can grab the current context without necessarily
    # having to pass it around
    # TODO: If we stop creating brand new objects in each module, we can store it on the object instead.
    layer.Prep_data.context = context
    if not (os.getenv("DISABLE_EPOCH_OVERRIDE") or MAINNET_TEST_CASE):
        # Mainnet test cases don't allow modifying things.
        # LNL (possibly others) doesn't want it
        utils.reset_epoch(context)
    logging.info('**TEST STARTUP COMPLETE**')
    yield
    logging.info("teardown")


def param_req(request):
    return request.param


def Get_Party_OpenVolume(context, trader):
    req = trd.PositionsByPartyRequest(party_id=context["walletsPubKeys"][trader])
    response = grpc_stub_trd_data().PositionsByParty(req)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    # print(jsons)
    return abs(int(jsons["positions"][0]["openVolume"]))


def party_proposals_sub(pubKey):
    pprop_sub_req = trd.ObservePartyProposalsRequest(party_id=pubKey)
    return grpc_stub_trd_data().ObservePartyProposals(pprop_sub_req, timeout=300)


def mdata_sub(marketId):
    mdata_sub_req = trd.MarketsDataSubscribeRequest(market_id=marketId)
    return grpc_stub_trd_data().MarketsDataSubscribe(mdata_sub_req, timeout=300)


def acct_sub(market, pubKey, asset, accttype, grpc_stub_trd_data):
    accounts_sub_req = trd.AccountsSubscribeRequest(
        market_id=market, party_id=pubKey, asset=asset
    )
    accounts_sub_req.type = accTypeDict.get(accttype)["Val"]
    return grpc_stub_trd_data().AccountsSubscribe(accounts_sub_req, timeout=20)


def marginlevs_sub(market, pubKey):
    margins_sub_req = trd.MarginLevelsSubscribeRequest(
        market_id=market, party_id=pubKey
    )

    return grpc_stub_trd_data().MarginLevelsSubscribe(margins_sub_req, timeout=15)


def acc_sub(market, pubKey, asset, accttype):
    accounts_sub_req = trd.AccountsSubscribeRequest(
        market_id=market, party_id=pubKey, asset=asset
    )
    accounts_sub_req.type = accTypeDict.get(accttype)["Val"]
    return grpc_stub_trd_data().AccountsSubscribe(accounts_sub_req, timeout=40)


def trades_subscribe_req(marketId, pubKey):
    trd_sub_req = trd.TradesSubscribeRequest(market_id=marketId, party_id=pubKey)
    return grpc_stub_trd_data().TradesSubscribe(trd_sub_req, timeout=40)


def party_votes_sub(pubKey):
    votes_sub_req = trd.ObservePartyVotesRequest(party_id=pubKey)
    return grpc_stub_trd_data().ObservePartyVotes(votes_sub_req, timeout=10)


def party_positions_sub(pubKey):
    ppos_req = trd.PositionsSubscribeRequest(party_id=pubKey)
    return grpc_stub_trd_data().PositionsSubscribe(ppos_req, timeout=20)


def mdepth_sub(marketId):
    mdepth_sub_req = trd.MarketDepthSubscribeRequest(market_id=marketId)
    return grpc_stub_trd_data().MarketDepthSubscribe(mdepth_sub_req, timeout=15)



def transfers_subscribe_req():
    return grpc_stub_trd_data().TransferResponsesSubscribe(Empty(), timeout=90)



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
    c = {"walletsPubKeys": {}, "spam_protection_proposal_min_tokens": utils.get_spam_protection_proposal_min_tokens()}
    if USE_CACHE:
        c = request.config.cache.get("context", None)
    # No matter what, mark the context to be cached at the end of the test.
    request.config.cache.set("context", c)
    return c


@pytest.fixture
def order_param(request):
    return request.param


@pytest.fixture(scope='function')
def market_reset(context):
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])





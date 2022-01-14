import random
import grpc
import json
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
from concurrent.futures import ThreadPoolExecutor
import sys
import time
import asyncio
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from CoreTesting.modules.smartContractsMod import stakingMod
from CoreTesting.modules.apiMod import apiMod
from CoreTesting.modules.walletMod import walletsMod
from CoreTesting.modules.govMod import governMod
from CoreTesting.modules.assetsMod import astsMod
from CoreTesting.modules.acctsMod import accountsMod
from CoreTesting.modules.orderMod import ordersMod
from CoreTesting.modules.utils import utils
from CoreTesting.modules import grpc_stub_trd_data
from CoreTesting.modules.marketTrad import marketsTrading
from settings import *
import logging



use_cache_toggle = os.getenv("use_cache", None) == 'True'


_executor = ThreadPoolExecutor(20)


import pytest


@pytest.fixture(scope='module')
def context():
    return {}


def setup_module(module):
    logging.info("\n%s" % (module.__name__))


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()




@pytest.fixture(scope="module", autouse=True)
def setUp(request, context):
    sh_cache = request.config.cache.get("stakeholder_data", None)

    if not use_cache_toggle or sh_cache == None:

        walletsPubKeys = {}
        stake_holders = []
        stake_holder_keys = {}
        main_eth_account = stakingMod.get_eth_accounts()[0]
        test_eth_account = stakingMod.get_eth_accounts()[random.randrange(10)]
        no_of_stakeholders = 3
        logging.info("%" * 70)
        logging.info('\n**Setup VEGA Staked Accounts**')
        logging.info("%" * 70)

        params = apiMod.GetNetworkParams()
        nps = params["networkParameters"]
        spam_protection_proposal_min_tokens = \
            [x["value"] for x in nps if
             x["key"] == "spam.protection.proposal.min.tokens"][0]
        context["spam_protection_proposal_min_tokens"] = spam_protection_proposal_min_tokens

        for tr in range(no_of_stakeholders):
            stake_holder = utils.stringRand(10)
            pubKey = walletsMod.wallet_create_auth(stake_holder, good_pass)
            stake_holders.append(stake_holder)
            stake_holder_keys[stake_holder] = pubKey
            walletsPubKeys[stake_holder] = pubKey

        context["stake_holders"] = stake_holders
        context["stake_holder_keys"] = stake_holder_keys
        context["walletsPubKeys"] = walletsPubKeys
        context["no_of_stakeholders"] = no_of_stakeholders

        web3_instances = {
            'token': stakingMod.web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
            'bridge': stakingMod.web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
        }

        for tr in range(no_of_stakeholders):

            stake_holder = context["stake_holders"][tr]
            tokens_to_mint = int(spam_protection_proposal_min_tokens)

            logging.info('%s Issue VEGA to main eth account' % tr)
            stakingMod.issueToken(tokens_to_mint, web3_instances['token'][0], test_eth_account, main_eth_account)

            logging.info('%s Approve transfer of VEGA to staking bridge' % tr)
            receipt = stakingMod.approveTransaction(web3_instances['token'][0],
                                                    web3_instances['bridge'][1],
                                                    tokens_to_mint, test_eth_account)
            assert receipt.status == 1

            bridge_instance = web3_instances['bridge'][0]
            pubKey = walletsPubKeys[stake_holder]

            stake_receipt = stakingMod.stakeAssetToStakingBridge(bridge_instance,
                                                                 tokens_to_mint,
                                                                 pubKey,
                                                                 test_eth_account)
            assert stake_receipt.status == 1

            logging.info('%s Check VEGA balance on staking bridge' % tr)
            new_balance = stakingMod.stakingBridgeBalance(web3_instances['bridge'][0], test_eth_account,
                                                          vega_pub_key=walletsPubKeys[stake_holder])
            assert new_balance == tokens_to_mint, "Staking asset VEGA failure"
            req = trd.PartyStakeRequest(party=walletsPubKeys[stake_holder])

            logging.info('%s Check VEGA staked balance party=%s' % (tr, walletsPubKeys[stake_holder]))
            c = 0
            now = time.time()
            found_accepted = False
            logging.info("Waiting for linkings STATUS_ACCEPTED")
            while time.time() < now + 120:
                response = apiMod.grpc_stub_trd_data().PartyStake(req)
                logging.debug("stake linkings %s" % response)
                if int(response.current_stake_available) > 0 and len(response.stake_linkings) >= 1 and \
                        response.stake_linkings[0].status == events.events.StakeLinking.STATUS_ACCEPTED:
                    found_accepted = True
                    break
                time.sleep(1)
            if not found_accepted:
                sys.exit('Unable to confirm party stake for %s' % walletsPubKeys[stake_holder])

            request.config.cache.set("stakeholder_data", [context["stake_holders"], context["stake_holder_keys"]])

    else:

        logging.info("**Loading stakeholder_data from cache**")

        sh_cache = request.config.cache.get("stakeholder_data", None)
        walletsPubKeys = {}
        logging.info("Found cached stakeholders %s" % sh_cache[0])
        stake_holders = sh_cache[0]
        stake_holder_keys = sh_cache[1]

        for sh in range(len(stake_holders)):
            walletsPubKeys[stake_holders[sh]] = stake_holder_keys[stake_holders[sh]]

    context["walletsPubKeys"] = walletsPubKeys
    context["governanceAsset"] = 'VEGA'
    logging.info("Stakeholders now have VEGA token balances")
    context["stake_holders"] = stake_holders
    logging.debug("stakeholders %s keys %s" % (stake_holders, walletsPubKeys))

    utils.pause_until_new_epoch()

    # Setup traders/markets/assets for all tests

    tr_cache = request.config.cache.get("trader_data", None)

    if tr_cache is None or not use_cache_toggle:

        traders = []
        tradersDict = {}
        for n in range(10):
            trader = utils.stringRand(10)
            traders.append(trader)
            pubKey = walletsMod.wallet_create_auth(trader, good_pass)
            tradersDict[trader] = pubKey
            walletsPubKeys[trader] = pubKey

        context["walletsPubKeys"] = walletsPubKeys
        context["traders"] = traders
        context["tradersDict"] = tradersDict

        logging.info('**Enacting Asset using VEGA staked wallets**')
        context["AssetID_Enacted"] = governMod.NewAsset(context,
                                                        proposer=context["stake_holders"][0],
                                                        voter=context["stake_holders"][1])
        assert context["AssetID_Enacted"] is not None

        logging.info('Generate Decline Asset using VEGA staked wallets')
        context["AssetID_Declined"] = governMod.NewAsset(context,
                                                         proposer=context["stake_holders"][0],
                                                         voter=context["stake_holders"][1],
                                                         voteVal="N",
                                                         state="Declined")
        logging.info('Declined Asset %s' % context["AssetID_Declined"])

        logging.info('Generate Passed Asset using VEGA staked wallets')
        context["AssetID_Passed"] = governMod.NewAsset(context,
                                                       proposer=context["stake_holders"][0],
                                                       voter=context["stake_holders"][1],
                                                       voteVal="Y",
                                                       state="Passed")
        assert context["AssetID_Passed"] is not None

        logging.info('Generate Open Asset using VEGA staked wallets')
        context["AssetID_Open"] = governMod.NewAsset(context,
                                                     proposer=context["stake_holders"][0],
                                                     voter=context["stake_holders"][1],
                                                     voteVal="Y",
                                                     closeTimeOffset=35000,
                                                     enactTimeOffset=36000,
                                                     state="Open")
        assert context["AssetID_Open"] is not None

        request.config.cache.set("asset_data", {"enacted": context["AssetID_Enacted"],
                                                "declined": context["AssetID_Declined"],
                                                "passed": context["AssetID_Passed"],
                                                "open": context["AssetID_Open"]})
        # request.config.cache.set("asset_data", {"enacted": context["AssetID_Enacted"]})

        logging.info('**Deposit Asset balances for all know traders**')

        for t in walletsPubKeys:
            astsMod.DepositAsset(context,
                                 partyId=t,
                                 pubKey=walletsPubKeys[t],
                                 assetId=context["AssetID_Enacted"],
                                 amount=100000000)

        logging.info('Deposited Asset balances %s' % walletsPubKeys)

        bal0 = accountsMod.GetPartyAccountBal(context, context["stake_holders"][0], "General",
                                              context["AssetID_Enacted"])
        bal1 = accountsMod.GetPartyAccountBal(context, context["stake_holders"][1], "General",
                                              context["AssetID_Enacted"])
        logging.info("Stake_holder asset balances %s %s" % (bal0, bal1))

        liqProvDict = dict()
        liqProvDict["provider"] = context["stake_holders"][0]
        liqProvDict["commitment"] = 390500
        liqProvDict["fee"] = "0.3"
        liqProvDict["bshape"] = [
            [2, "bestBidPrice", "1"],
        ]
        liqProvDict["shape"] = [
            [13, "bestOfferPrice", "1"],
        ]

        logging.info('**Enact Market using stakeholders**')
        context["MarketID_Enacted"] = governMod.NewMarket(context,
                                                          proposer=context["stake_holders"][0],
                                                          voter=context["stake_holders"][1],
                                                          assetId=context["AssetID_Enacted"], liqProv=liqProvDict)
        assert context["MarketID_Enacted"] is not None
        logging.info('Enacted Market %s' % context["MarketID_Enacted"])

        astsMod.DepositAsset(context, partyId=context["traders"][0],
                             pubKey=walletsPubKeys[context["traders"][0]],
                             assetId=context["AssetID_Enacted"],
                             amount=100000000)
        astsMod.DepositAsset(context, partyId=context["traders"][1],
                             pubKey=walletsPubKeys[context["traders"][1]],
                             assetId=context["AssetID_Enacted"],
                             amount=100000000)

        logging.info('EndOpenAuction')
        ordersMod.EndOpenAuction(context, context["MarketID_Enacted"], traders, openBook=True)
        logging.info('EndAuction')
        ordersMod.EndAuction(context, context["MarketID_Enacted"], traders, bestBid=50000, bestAsk=100100)

        market_status = ''
        count = 0
        while market_status != 'TRADING_MODE_CONTINUOUS' and count < 50:
            market_status = marketsTrading.GetMarketData(marketId=context["MarketID_Enacted"],
                                                         marketData='marketTradMode')
            logging.info("Market is now %s" % market_status)
            time.sleep(1)
            count += 1
        marketData = marketsTrading.GetMarketData(marketId=context["MarketID_Enacted"])
        logging.info(f"Market Data {marketData}")
        assert marketData['marketTradingMode'] == 'TRADING_MODE_CONTINUOUS'

        logging.info('Check Market has been created and is continuous')
        request.config.cache.set("trader_data", {"traders_keys": walletsPubKeys,
                                                 "tradersDict": tradersDict})
        request.config.cache.set("market_data", {"enacted": context["MarketID_Enacted"]})

    else:
        logging.info("**Loading Traders ,Wallet Keys, Asset and Markets from cache**")
        context["walletsPubKeys"] = tr_cache["traders_keys"]
        context["traders"] = list(tr_cache["traders_keys"].keys())
        context["tradersDict"] = list(tr_cache["tradersDict"].keys())

        try:
            context["AssetID_Enacted"] = request.config.cache.get("asset_data", None)["enacted"]
            req = trd.AssetByIDRequest(id=context["AssetID_Enacted"])
            resp = grpc_stub_trd_data().AssetByID(req)
        except grpc.RpcError as err:
            raise Exception(f"Cached Asset Data missing in network {err.args[0].details}- may need to clear cache?")

        # context["AssetID_Passed"] = request.config.cache.get("asset_data", None)["passed"]
        # context["AssetID_Declined"] = request.config.cache.get("asset_data", None)["declined"]
        # context["AssetID_Open"] = request.config.cache.get("asset_data", None)["open"]
        context["MarketID_Enacted"] = request.config.cache.get("market_data", None)["enacted"]

        logging.info('**Topping up Asset balances for all know traders**')
        astsMod.DepositAsset(context, tDict=walletsPubKeys, assetId=context["AssetID_Enacted"], amount=100000000)
        logging.info('Topped up Asset balances %s' % context["AssetID_Enacted"], )

    logging.info('**TEST STARTUP COMPLETE**')
    yield
    logging.info("teardown")



def param_req(request):
    return request.param


@pytest.fixture
def order_param(request):
    return request.param


@pytest.fixture(scope="module")
def AddSubVegaTime(grpc_stub_trd_data):
    def _AddSubNanoSeconds(secs):
        if secs > 0:
            return (
                    int(grpc_stub_trd_data().GetVegaTime(Empty()).timestamp)
                    + int(secs) * 1000000000
            )
        elif secs < 0:
            newTime = (
                    int(grpc_stub_trd_data().GetVegaTime(Empty()).timestamp)
                    - abs(int(secs)) * 1000000000
            )
            # print(newTime)
            return newTime
        else:
            return None

    return _AddSubNanoSeconds


@pytest.fixture(scope="module")
def Get_Party_OpenVolume(grpc_stub_trd_data, context):
    def _Get_Party_OpenVolume(trader):
        req = trd.PositionsByPartyRequest(party_id=context["walletsPubKeys"][trader])
        response = grpc_stub_trd_data().PositionsByParty(req)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        # print(jsons)
        return abs(int(jsons["positions"][0]["openVolume"]))

    return _Get_Party_OpenVolume


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(party_id=pubKey)
    return grpc_stub_trd_data().ObservePartyProposals(pprop_sub_req, timeout=300)


def mdata_sub(marketId, grpc_stub_trd_data):
    mdata_sub_req = trd.MarketsDataSubscribeRequest(market_id=marketId)
    return grpc_stub_trd_data().MarketsDataSubscribe(mdata_sub_req, timeout=300)


def acct_sub(market, pubKey, asset, accttype, grpc_stub_trd_data):
    accounts_sub_req = trd.AccountsSubscribeRequest(
        market_id=market, party_id=pubKey, asset=asset
    )
    accounts_sub_req.type = accTypeDict.get(accttype)["Val"]
    return grpc_stub_trd_data().AccountsSubscribe(accounts_sub_req, timeout=20)


def marginlevs_sub(market, pubKey, grpc_stub_trd_data):
    margins_sub_req = trd.MarginLevelsSubscribeRequest(
        market_id=market, party_id=pubKey
    )

    return grpc_stub_trd_data().MarginLevelsSubscribe(margins_sub_req, timeout=15)


def acc_sub(market, pubKey, asset, accttype, grpc_stub_trd_data):
    accounts_sub_req = trd.AccountsSubscribeRequest(
        market_id=market, party_id=pubKey, asset=asset
    )
    accounts_sub_req.type = accTypeDict.get(accttype)["Val"]
    return grpc_stub_trd_data().AccountsSubscribe(accounts_sub_req, timeout=40)


def trades_subscribe_req(marketId, pubKey, grpc_stub_trd_data):
    trd_sub_req = trd.TradesSubscribeRequest(market_id=marketId, party_id=pubKey)
    return grpc_stub_trd_data().TradesSubscribe(trd_sub_req, timeout=40)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(party_id=pubKey)
    return grpc_stub_trd_data().ObservePartyVotes(votes_sub_req, timeout=10)


def party_positions_sub(pubKey, grpc_stub_trd_data):
    ppos_req = trd.PositionsSubscribeRequest(party_id=pubKey)
    return grpc_stub_trd_data().PositionsSubscribe(ppos_req, timeout=20)


def mdepth_sub(marketId, grpc_stub_trd_data):
    mdepth_sub_req = trd.MarketDepthSubscribeRequest(market_id=marketId)
    return grpc_stub_trd_data().MarketDepthSubscribe(mdepth_sub_req, timeout=15)


def events_bus_sub(
        evts,
        marketId=None,
        trader=None,
        tmout=time.time() + 10,
        pubkey=None,
        ref=None,
        prop=None,
        state=None,
        context=None,
        OnlyFirstOrder=None,
        extra=None,
        node_id=None,
        epoch_seq=None,
        rows_reqd=None
):
    # collect events from txt and filter if provided
    events_selected = []
    eventscanner_path = f"{ROOT_DIR}/eventscanner/"

    # cap timeout if needed for open proposals
    if state == 'STATE_OPEN' and (tmout - time.time()) > 30:
        logging.info("Event bus search timeout capped")
        tmout = time.time() + 30

    evts = [evts] if isinstance(evts, str) else evts
    for event_type in evts:
        logging.info(
            f"Event scanning {event_type} tmout {tmout} marketId {marketId} trader {trader} pubkey {pubkey} ref {ref} prop {prop} state {state} OnlyFirstOrder {OnlyFirstOrder}")
        if type(event_type) is str:
            try:
                logfilepath = eventscanner_path + event_type + '.txt'
                logfile = open(logfilepath, "r")
            except FileNotFoundError:
                logging.info(f"Didn't find log file for {event_type}. Scanner may not have created file yet. Waiting patiently until {tmout}...")
                while not pathlib.Path(logfilepath).exists() and time.time() < tmout:
                    time.sleep(1)
                logfile = open(logfilepath, "r")
            rows_collected = 0
            while time.time() <= tmout:
                for row in logfile:
                    if not is_json(row):
                        continue
                    lets_return = False
                    add_row = False
                    # if row not already added to list
                    if row not in events_selected:
                        add_row = False

                        # votes - collect single matching proposal vote event
                        if "VOTE" in event_type:
                            if prop is not None and prop in row:
                                add_row = True
                                lets_return = True

                        if "PROPOSAL" in event_type:
                            # proposals with known ID, ref and known State reqd - single record event
                            if state is not None and state in row and ref in row:
                                add_row = True
                                lets_return = True

                        # return specific order events if ref supplied
                        if "ORDER" in event_type:
                            if ref is not None and ref in row:
                                add_row = True
                                if OnlyFirstOrder is True:  # only interested in one order to lets return
                                    lets_return = True
                                else:
                                    # interested in two orders if we already collected the first order then
                                    # return
                                    if len(events_selected) == 1:
                                        lets_return = True

                            if marketId is not None and marketId in row:
                                add_row = True

                        if "TRADE" in event_type:
                            if marketId is not None and marketId in row:
                                add_row = True

                        if any(substring in event_type for substring in ["DEPOSIT", "WITHDRAWAL"]):
                            if pubkey is not None and pubkey in row:
                                if state is not None:
                                    if state in row:
                                        add_row = True
                                        lets_return = True
                                else:
                                    add_row = True

                        if "STAKE" in event_type:
                            if extra is not None and extra in row:
                                if state is not None and state in row:
                                    add_row = True
                                    lets_return = True
                            else:
                                if pubkey is not None and pubkey in row:
                                    add_row = True

                            # No filters provided? collect event row
                            if not add_row and prop is None and pubkey is None and trader is None and marketId is None and ref is None and state is None:
                                add_row = True

                        if event_type == "BUS_EVENT_TYPE_MARKET_DATA":
                            if marketId is not None and marketId in row:
                                if len(context) > 0:
                                    if not any([search_string in row for search_string in context]):
                                        continue
                                    else:
                                        add_row = True
                                else:
                                    add_row = True

                        if event_type == "BUS_EVENT_TYPE_RISK_FACTOR":
                            if marketId is not None and marketId in row:
                                add_row = True

                        if "VALIDATOR_SCORE" in event_type:
                            if epoch_seq is not None and epoch_seq in row:
                                if node_id is not None and node_id in row:
                                    add_row = True
                                    lets_return = True

                    if add_row:
                        events_selected.append(row)
                        rows_collected += 1
                        if rows_reqd is not None and rows_collected == rows_reqd:
                            logging.info(f"Reached maximum required event rows {rows_reqd}")
                            lets_return = True
                        if lets_return:
                            logging.info(f"Found event - short circuit event scanner")
                            tmout = 0
                            break

            logging.info(f"Event scan is over...events collected {len(events_selected)}")
            logging.info("Events collected %s" % [event for event in events_selected])
    if len(events_selected) == 0:
        logging.info(f"No event data found for event type")
    stream = events_selected
    return stream


def transfers_subscribe_req(grpc_stub_trd_data):
    return grpc_stub_trd_data().TransferResponsesSubscribe(Empty(), timeout=90)






@pytest.fixture(scope="module")
def CancelAllOrders(GetOrdersByParty, Cancel_Order, context):
    def _cancelAllOrders(traders, trader_id=None):
        for t in range(9):
            if trader_id is not None and traders[t] != trader_id:
                continue
            t_orders = GetOrdersByParty(traders[t])
            for i in range(0, len(t_orders["orders"])):
                id = t_orders["orders"][i]["id"]
                Cancel_Order(market=context["MarketID_Enacted"], orderId=id, trader=traders[t])

    return _cancelAllOrders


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


@pytest.fixture(scope='module')
def event_listener(grpc_stub_trd_data):
    return


def is_json(myjson):
    try:
        json.loads(myjson)
    except ValueError as e:
        return False
    return True
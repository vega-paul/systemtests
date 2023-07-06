import logging
import time
from concurrent.futures import thread
import pytest
import json
import requests
import yaml
import urllib.parse
import string
import random
import base64
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import Asset
from modules.networkMod import networkMod
from modules.utils import utils
from modules.apiMod import apiMod
from modules.utils import tendermint
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson, MessageToDict
from settings import *
from modules.govMod.governMod import NetworkParam, Market, wait_for_proposal_votes, wait_for_proposal_state
from modules.marketTrad import marketsTrading
import vega.api.v1.core_pb2 as core_proto
import vega.commands.v1.commands_pb2 as commands_protos
import vega.commands.v1.transaction_pb2 as transaction_proto
from modules.walletMod import walletsMod as Wallet
import vega.commands.v1.signature_pb2 as signature_proto


api = apiMod.get_api()


rest_base_url = None
core_rest_base_url = None


@pytest.fixture(scope="session", autouse=True)
def core_api_test_session_setup():
    # This fixture can only run after the URLs are available. Many tests use the module-level-defined param.
    # TODO: Rework so that they grab it a more sensible way.
    global rest_base_url
    global core_rest_base_url
    rest_base_url = get_base_url()["data_rest_url"]
    core_rest_base_url = get_base_url()["core_rest_url"]


def get_new_test_asset_symbol():
    return "tUSDC"


def append_line_to_file(line):
    with open("grpc_test_logs.txt", "a") as f:
        f.write("{}".format(line) + "\n")


def get_yaml(yaml_file):
    with open(yaml_file) as file:
        rest_bindings = yaml.load(file, Loader=yaml.FullLoader)
    selectors = {}
    for item in rest_bindings.get("http").get("rules"):
        selectors[item.get("selector")] = item.get("get")

    return selectors


def get_random_asset_name():
    # return random string of characters consisting of a-z and 0-9
    return "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(10))


def get_url_selector(selector, selector_parameters):
    final_selector = selector + "/" + urllib.parse.urlencode(selector_parameters)
    return final_selector


def call_rest_blockheight():
    res = api.get_rest(get_base_url()["core_rest_url"], ["blockchain/height"])
    return res.json()["height"]


def call_grpc_blockheight():
    res = api.grpc_stub_trd_core.LastBlockHeight(Empty())
    return MessageToDict(res, including_default_value_fields=True)["height"]


def get_key_node_details():
    # Retrieve and store key data that's required for the proof of work calculation
    node_statistics = networkMod.get_api_statistics()

    # Store the values to be used in proof of work calculations
    block_height = node_statistics.statistics.block_height
    block_hash = node_statistics.statistics.block_hash
    chain_id = node_statistics.statistics.chain_id
    return block_height, block_hash, chain_id


selectors = api.get_yaml(f"{ROOT_DIR}/tests/API/", "grpc-rest-bindings.yml")

# TODO: change grpc to grpc


@pytest.mark.full
@pytest.mark.grpc
def test_List_Governance_Proposals(context, traders, proposer):
    """
    0020-APIS-001 - List all governance proposals via REST & GRPC
    """
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)

    proposal_ids = []

    # generate proposals
    for proposal_idx in range(5):
        erc20_asset = governMod.ERC20Asset(
            name="Test Asset",
            sym="SYM",
            contract_address=None,
            withdraw_threshold=as_withdraw_thresh,
            lifetime_limit=as_life_limit,
            decimals=18,
        )
        erc20_asset.deploy_contract()
        erc20_asset.propose(proposer, state="Open")  # submit_only=True)
        proposal_ids.append(erc20_asset.id)

    # List all proposals via REST
    proposals_url = urllib.parse.urljoin(api_v2_url, selectors["datanode.api.v2.TradingDataService.ListGovernanceData"])
    response = api.get_rest(rest_base_url=rest_base_url, urls=[proposals_url])
    proposals = response.json()["connection"]["edges"]

    # get proposals from the GRPC endpoint
    grpc_response = api.grpc_stub_trd_data_v2.ListGovernanceData(Empty())
    grpc_proposals = MessageToDict(grpc_response, including_default_value_fields=True)

    # core grpc
    core_grpc_response = api.grpc_stub_trd_corestate.ListProposals(Empty())
    core_grpc_proposals = MessageToDict(core_grpc_response, including_default_value_fields=True)

    # core rest
    core_rest_response = api.get_rest(rest_base_url=core_rest_base_url, urls=["proposals"])
    core_rest_proposals = core_rest_response.json()["proposals"]

    for id in proposal_ids:
        # id matches only one proposal where proposal.proposal.id == id
        proposal = list(filter(lambda proposal: proposal["node"]["proposal"]["id"] == id, proposals))
        assert len(proposal) == 1

        # id matches only one proposal from grpc_response where proposal.proposal.id == id
        grpc_proposal = list(
            filter(lambda proposal: proposal["node"]["proposal"]["id"] == id, grpc_proposals["connection"]["edges"])
        )
        assert len(grpc_proposal) == 1

        core_grpc_proposal = list(filter(lambda proposal: proposal["id"] == id, core_grpc_proposals["proposals"]))
        assert len(core_grpc_proposal) == 1

        core_rest_proposal = list(filter(lambda proposal: proposal["id"] == id, core_rest_proposals))
        assert len(core_rest_proposal) == 1


@pytest.mark.full
@pytest.mark.grpc
def test_List_Governance_Proposals_By_Party(context, traders, proposer):
    """
    0020-APIS-002 - List all governance proposals by a specified party via REST & GRPC
    """

    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)

    proposal_ids = []

    # generate proposals
    for proposal_idx in range(5):
        erc20_asset = governMod.ERC20Asset(
            name="Test Asset",
            sym="SYM",
            contract_address=None,
            withdraw_threshold=as_withdraw_thresh,
            lifetime_limit=as_life_limit,
            decimals=18,
        )
        erc20_asset.deploy_contract()
        erc20_asset.propose(proposer, state="Open")  # submit_only=True)
        proposal_ids.append(erc20_asset.id)

    proposer_pubkey = context["pubkeys"][proposer]

    # List all proposals via REST
    selector = selectors["datanode.api.v2.TradingDataService.ListGovernanceData"]
    selector_parameters = {"proposer_party_id": proposer_pubkey}
    proposals_url = urllib.parse.urljoin(api_v2_url, selector)
    response = api.get_rest(rest_base_url=rest_base_url, urls=[proposals_url], params=selector_parameters)
    proposals = response.json()["connection"]["edges"]

    # get proposals from the GRPC endpoint
    request = api.trd_v2.ListGovernanceDataRequest(proposer_party_id=proposer_pubkey)
    grpc_response = api.grpc_stub_trd_data_v2.ListGovernanceData(request)
    grpc_proposals = MessageToDict(grpc_response, including_default_value_fields=True)

    # core grpc
    core_grpc_request = api.crs.ListProposalsRequest(proposer=proposer_pubkey)
    core_grpc_response = api.grpc_stub_trd_corestate.ListProposals(core_grpc_request)
    core_grpc_proposals = MessageToDict(core_grpc_response, including_default_value_fields=True)

    # core rest
    core_rest_response = api.get_rest(
        rest_base_url=core_rest_base_url, urls=["proposals?proposer={}".format(proposer_pubkey)]
    )
    core_rest_proposals = core_rest_response.json()["proposals"]

    for id in proposal_ids:
        # id matches only one proposal where proposal.proposal.id == id
        proposal = list(filter(lambda proposal: proposal["node"]["proposal"]["id"] == id, proposals))
        assert len(proposal) == 1
        # id matches only one proposal from grpc_response where proposal.proposal.id == id
        grpc_proposal = list(
            filter(lambda proposal: proposal["node"]["proposal"]["id"] == id, grpc_proposals["connection"]["edges"])
        )
        assert len(grpc_proposal) == 1

        core_grpc_proposal = list(filter(lambda proposal: proposal["id"] == id, core_grpc_proposals["proposals"]))
        assert len(core_grpc_proposal) == 1

        core_rest_proposal = list(filter(lambda proposal: proposal["id"] == id, core_rest_proposals))
        assert len(core_rest_proposal) == 1


@pytest.mark.full
@pytest.mark.grpc
def test_List_Governance_Proposal_By_ID(context, traders, proposer):
    """
    0020-APIS-003 - Retrieve a specific governance proposals by id via REST & GRPC
    """
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)

    proposer_pubkey = context["pubkeys"][proposer]
    # generate proposals
    for proposal_idx in range(5):
        erc20_asset = governMod.ERC20Asset(
            name="Test Asset",
            sym="SYM",
            contract_address=None,
            withdraw_threshold=as_withdraw_thresh,
            lifetime_limit=as_life_limit,
            decimals=18,
        )
        erc20_asset.deploy_contract()
        erc20_asset.propose(proposer, state="Open")  # submit_only=True)
        id = erc20_asset.id

        selector = selector = selectors["datanode.api.v2.TradingDataService.GetGovernanceData"]
        selector_parameters = {"proposal_id": id}
        proposal_url = urllib.parse.urljoin(api_v2_url, selector)
        response = api.get_rest(rest_base_url=rest_base_url, urls=[proposal_url], params=selector_parameters)
        proposal = response.json()["data"]

        request = api.trd_v2.GetGovernanceDataRequest(proposal_id=id)
        grpc_response = api.grpc_stub_trd_data_v2.GetGovernanceData(request)
        grpc_proposal = MessageToDict(grpc_response, including_default_value_fields=True)

        # core grpc
        core_grpc_request = api.crs.ListProposalsRequest(proposal=id)
        core_grpc_response = api.grpc_stub_trd_corestate.ListProposals(core_grpc_request)
        core_grpc_proposals = MessageToDict(core_grpc_response, including_default_value_fields=True)

        # core rest
        core_rest_response = api.get_rest(rest_base_url=core_rest_base_url, urls=["proposals?proposal={}".format(id)])
        core_rest_proposals = core_rest_response.json()["proposals"]

        core_grpc_proposal = list(filter(lambda proposal: proposal["id"] == id, core_grpc_proposals["proposals"]))
        assert len(core_grpc_proposal) == 1

        core_rest_proposal = list(filter(lambda proposal: proposal["id"] == id, core_rest_proposals))
        assert len(core_rest_proposal) == 1

        assert proposal["proposal"]["id"] == id
        assert grpc_proposal["data"]["proposal"]["id"] == id


@pytest.mark.full
@pytest.mark.grpc
def test_List_Votes(context, traders, proposer):
    """
    0020-APIS-004 - Retrieve a list of votes via REST & GRPC
    """
    marketsTrading.traders(context, 3, trader_type="no_tokens")
    min_proposal_token = governMod.token_threshold(type="NetworkParam")
    min_proposer = governMod.minimum_proposer_stake(type="NetworkParam")
    stake_holder_profiles = [
        ("threshold_proposer", 4, min_proposal_token),
        ("threshold_voter", 3, min_proposal_token),
        ("less_threshold_voter", 2, min_proposal_token - (1 * (10**18))),
        ("less_stake_proposer", 1, min_proposer - (1 * (10**18))),
    ]
    logs = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context["threshold_proposer_traders"] = [x[0] for x in context["threshold_proposer"]]
    context["threshold_voter_traders"] = [x[0] for x in context["threshold_voter"]]
    context["less_threshold_voter_traders"] = [x[0] for x in context["less_threshold_voter"]]
    context["less_stake_proposer_traders"] = [x[0] for x in context["less_stake_proposer"]]
    context["np_min_proposal_token"] = min_proposal_token
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)

    local_proposer = context["threshold_proposer_traders"][0]
    voter = context["threshold_proposer_traders"][1]
    proposal = NetworkParam(
        context,
        keyChange="spam.protection.max.votes",
        valChange="4",
        closeTimeOffset=24 * 60 * 60,
        enactTimeOffset=3 * 24 * 60 * 60,
    )
    proposal.propose(local_proposer, state="Open")
    proposal.vote(
        voter_profile=[local_proposer, voter], vote_profile=["Y", "N"], vote_closure_time=proposal.closeTimeOffset
    )

    wait_for_proposal_votes(proposal.id, 1, 1)

    # get votes by proposal id
    # core rest
    core_rest_response = api.get_rest(rest_base_url=core_rest_base_url, urls=["votes?proposal={}".format(proposal.id)])
    core_rest_votes = core_rest_response.json()["votes"]
    # get vote where value is "VALUE_YES", there should be only 1
    core_rest_votes_yes = list(filter(lambda vote: vote["value"] == "VALUE_YES", core_rest_votes))
    assert len(core_rest_votes_yes) == 1

    # core grpc
    core_grpc_request = api.crs.ListVotesRequest(proposal=proposal.id)
    core_grpc_response = api.grpc_stub_trd_corestate.ListVotes(core_grpc_request)
    core_grpc_votes = MessageToDict(core_grpc_response, including_default_value_fields=True)
    # get vote where value is "VALUE_YES", there should be only 1
    core_grpc_votes_yes = list(filter(lambda vote: vote["value"] == "VALUE_YES", core_grpc_votes["votes"]))
    assert len(core_grpc_votes_yes) == 1

    proposer_pubkey = context["pubkeys"][proposer]

    # get votes by party public key
    # core rest
    core_rest_response = api.get_rest(
        rest_base_url=core_rest_base_url, urls=["votes?party={}".format(context["pubkeys"][voter])]
    )
    core_rest_votes = core_rest_response.json()["votes"]
    # get vote where value is "VALUE_YES", there should be only 1 and the proposal id should match
    core_rest_votes_yes = list(
        filter(lambda vote: vote["value"] == "VALUE_NO" and vote["proposalId"] == proposal.id, core_rest_votes)
    )
    assert len(core_rest_votes_yes) == 1

    # core grpc
    core_grpc_request = api.crs.ListVotesRequest(party=context["pubkeys"][voter])
    core_grpc_response = api.grpc_stub_trd_corestate.ListVotes(core_grpc_request)
    core_grpc_votes = MessageToDict(core_grpc_response, including_default_value_fields=True)
    # get vote where value is "VALUE_YES", there should be only 1 and the proposal id should match
    core_grpc_votes_yes = list(
        filter(lambda vote: vote["value"] == "VALUE_NO" and vote["proposalId"] == proposal.id, core_grpc_votes["votes"])
    )
    assert len(core_grpc_votes_yes) == 1


@pytest.mark.full
@pytest.mark.grpc
def test_governance_stake(context, available_stakeholders):
    """
    0020-APIS-005 - Retrieve the governance stake for a specified party via REST & GRPC
    """
    stake_holder = context["valid_proposer"][0][0]

    # core rest after staking
    core_rest_response = api.get_rest(
        rest_base_url=core_rest_base_url,
        urls=["parties/stake?party={}".format(context["pubkeys"][stake_holder])],
    )
    core_rest = core_rest_response.json()
    stake_after = core_rest["partiesStake"][0]["currentStakeAvailable"]

    # core grpc after staking
    core_grpc_request = api.crs.ListPartiesStakeRequest(party=context["pubkeys"][stake_holder])
    core_grpc_response = api.grpc_stub_trd_corestate.ListPartiesStake(core_grpc_request)
    core_grpc = MessageToDict(core_grpc_response, including_default_value_fields=True)
    # assert stake_after equals the first element in the list of partiesStake.currentStakeAvailable
    assert stake_after == core_grpc["partiesStake"][0]["currentStakeAvailable"]


@pytest.mark.full
@pytest.mark.grpc
def test_List_Markets(context, traders, proposer):
    """
    0020-APIS-006 - List all markets via REST & GRPC
    """

    """SETUP"""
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
    """END SETUP"""

    # create new market
    proposer = context["valid_proposer_traders"][0]
    market = Market(context, proposer, dec=12, assetId=context["asset_precision_12"])
    market.propose(proposer)

    # get market list via rest
    core_rest_response = api.get_rest(rest_base_url=core_rest_base_url, urls=["markets"])
    core_rest_markets = core_rest_response.json()["markets"]
    # assert market.id is in the list of markets.id
    assert market.id in [x["id"] for x in core_rest_markets]

    # get market list via grpc
    core_grpc_request = api.crs.ListMarketsRequest()
    core_grpc_response = api.grpc_stub_trd_corestate.ListMarkets(core_grpc_request)
    core_grpc_markets = MessageToDict(core_grpc_response, including_default_value_fields=True)["markets"]
    # assert market.id is in the list of markets.id
    assert market.id in [x["id"] for x in core_grpc_markets]


@pytest.mark.full
@pytest.mark.grpc
def test_List_Market_by_id_specific(context, traders, proposer):
    """
    0020-APIS-007 - Retrive a specific market via REST & GRPC
    """

    """SETUP"""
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
    """END SETUP"""

    # create new market
    proposer = context["valid_proposer_traders"][0]
    market = Market(context, proposer, dec=12, assetId=context["asset_precision_12"])
    market.propose(proposer)

    # get market list via rest
    core_rest_response = api.get_rest(rest_base_url=core_rest_base_url, urls=["markets?market={}".format(market.id)])
    core_rest_markets = core_rest_response.json()["markets"]
    # assert market.id is in the list of markets.id once and only once
    assert core_rest_markets[0]["id"] == market.id
    assert len(core_rest_markets) == 1

    # get market list via grpc
    core_grpc_request = api.crs.ListMarketsRequest(market=market.id)
    core_grpc_response = api.grpc_stub_trd_corestate.ListMarkets(core_grpc_request)
    core_grpc_markets = MessageToDict(core_grpc_response, including_default_value_fields=True)["markets"]
    # assert market.id is in the list of markets.id once and only once
    assert core_grpc_markets[0]["id"] == market.id
    assert len(core_grpc_markets) == 1


@pytest.mark.full
@pytest.mark.grpc
def test_List_Market_by_id_all(context, traders, proposer):
    """
    0020-APIS-008 - Retrive all assets via REST & GRPC
    """
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)

    proposal_ids = []

    # generate proposals
    for proposal_idx in range(5):
        erc20_asset = governMod.ERC20Asset(
            name="Test Asset",
            sym="SYM",
            contract_address=None,
            withdraw_threshold=as_withdraw_thresh,
            lifetime_limit=as_life_limit,
            decimals=18,
        )
        erc20_asset.deploy_contract()
        erc20_asset.propose(proposer, state="Open")  # submit_only=True)
        proposal_ids.append(erc20_asset.id)

    # get asset list via rest
    core_rest_response = api.get_rest(rest_base_url=core_rest_base_url, urls=["assets"])
    core_rest_assets = core_rest_response.json()["assets"]
    for proposal_id in proposal_ids:
        assert proposal_id in [x["id"] for x in core_rest_assets]

    # get asset list via grpc
    core_grpc_request = api.crs.ListAssetsRequest()
    core_grpc_response = api.grpc_stub_trd_corestate.ListAssets(core_grpc_request)
    core_grpc_assets = MessageToDict(core_grpc_response, including_default_value_fields=True)["assets"]
    for proposal_id in proposal_ids:
        assert proposal_id in [x["id"] for x in core_grpc_assets]


@pytest.mark.full
@pytest.mark.grpc
def test_List_Parties(context, traders, proposer):
    """
    0020-APIS-009 - List all party IDs via REST & GRPC
    """

    trader = networkMod.stakeholders(
        context=context, stakeholder_type="test_stakeholder", force_new=True, top_up_stake=False, deposit=False
    )

    # get party list via rest
    core_rest_response = api.get_rest(rest_base_url=core_rest_base_url, urls=["parties"])
    core_rest_parties = core_rest_response.json()["parties"]

    # get party list via grpc
    core_grpc_request = api.crs.ListPartiesRequest()
    core_grpc_response = api.grpc_stub_trd_corestate.ListParties(core_grpc_request)
    core_grpc_parties = MessageToDict(core_grpc_response, including_default_value_fields=True)["parties"]

    # assert trader[0][1] is in the list of core_rest_parties.id once and only once
    assert trader[0][1] in [x["id"] for x in core_rest_parties]

    # assert trader[0][1] is in the list of core_grpc_parties.id once and only once
    assert trader[0][1] in [x["id"] for x in core_grpc_parties]


@pytest.mark.full
@pytest.mark.grpc
def test_List_Parties(context, traders, proposer):
    """
    0020-APIS-010 - List all network parameters & their current values via REST & GRPC
    """
    # get network parameters via rest
    core_rest_response = api.get_rest(rest_base_url=core_rest_base_url, urls=["network/parameters"])
    core_rest_network_parameters = core_rest_response.json()["networkParameters"]

    # get network parameters via grpc
    core_grpc_request = api.crs.ListNetworkParametersRequest()
    core_grpc_response = api.grpc_stub_trd_corestate.ListNetworkParameters(core_grpc_request)
    core_grpc_network_parameters = MessageToDict(core_grpc_response, including_default_value_fields=True)[
        "networkParameters"
    ]

    found_keys_rest = []
    found_keys_grpc = []
    # iterate over the core_rest_network_parameters each value should be the same as the core_grpc_network_parameters when the key is the same
    for key, value in core_rest_network_parameters:
        found_keys_rest.append(key)
        # find the key in the core_grpc_network_parameters array
        for key2, value2 in core_grpc_network_parameters:
            if key == key2:
                assert value == value2
                found_keys_grpc.append(key2)

    # assert all keys in found_keys_rest are in found_keys_grpc
    assert all(x in found_keys_grpc for x in found_keys_rest)


@pytest.mark.full
@pytest.mark.grpc
def test_get_block_height():
    """
    0020-APIS-011 - Retrieve the current block height REST & GRPC
    """

    grpc_rest_blocks_aligned = False
    retry = 0
    max_retry = 3
    while not grpc_rest_blocks_aligned:
        pool = utils.return_pool(workers=1)

        utils.pause_for_n_blocks(1)
        raw_results = [pool.apply_async(call_rest_blockheight, ()), pool.apply_async(call_grpc_blockheight, ())]

        results = [x.get() for x in raw_results]

        core_grpc_block_height = results[1]
        core_rest_block_height = results[0]

        assert core_grpc_block_height == core_rest_block_height

        pool = utils.return_pool(workers=2)

        # wait for 1 block
        utils.pause_for_n_blocks(1)

        raw_results = [pool.apply_async(call_rest_blockheight, ()), pool.apply_async(call_grpc_blockheight, ())]

        results_after = [x.get() for x in raw_results]
        core_grpc_block_height2 = results_after[1]
        core_rest_block_height2 = results_after[0]

        # assert that block height is greater than before the wait
        try:
            assert core_rest_block_height2 > core_rest_block_height
            assert core_grpc_block_height2 > core_grpc_block_height
            assert core_grpc_block_height2 == core_rest_block_height2
        except AssertionError:
            retry += 1
            if retry == max_retry:
                break
        else:
            grpc_rest_blocks_aligned = True
            break
    if not grpc_rest_blocks_aligned:
        raise AssertionError(f"Unable to align block heights from grpc and rest over {retry} iterations")


@pytest.mark.full
@pytest.mark.grpc
def test_get_vega_time(context, traders, proposer):
    """
    0020-APIS-012 - Retrieve the current vega time REST & GRPC
    """
    # get vega time via rest
    core_rest_response = api.get_rest(rest_base_url=core_rest_base_url, urls=["time"])
    core_rest_vega_time = core_rest_response.json()["timestamp"]

    # get vega time via grpc
    core_grpc_response = api.grpc_stub_trd_core.GetVegaTime(Empty())
    core_grpc_vega_time = MessageToDict(core_grpc_response, including_default_value_fields=True)["timestamp"]

    # assert the vega time is the same
    assert core_rest_vega_time == core_grpc_vega_time


@pytest.mark.full
@pytest.mark.grpc
def test_get_statistics(context, traders, proposer):
    """
    0020-APIS-013 - Retrieve statistics about the network via REST & GRPC
    """
    # Wait for new epoch and a couple of blocks before starting the test
    # Else the epoch start / expiry times will not align with the test start time
    utils.pause_until_new_epoch()
    utils.pause_for_n_blocks(n_blocks=2)

    curr_timestamp_before_test_start = time.time()
    # get network statistics via rest
    core_rest_response = api.get_rest(rest_base_url=core_rest_base_url, urls=["statistics"])
    core_rest_network_statistics = core_rest_response.json()["statistics"]

    # get network statistics via grpc
    core_grpc_response = api.grpc_stub_trd_core.Statistics(Empty())
    core_grpc_network_statistics = MessageToDict(core_grpc_response, including_default_value_fields=True)["statistics"]

    curr_timestamp = time.time()
    # Check and ensure some sensible values are returned for the various data elements
    for key in core_rest_network_statistics:
        if key == "currentTime":
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_rest_network_statistics[key]) < curr_timestamp
            ), f"{key} value greater than current time"
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_grpc_network_statistics[key]) < curr_timestamp
            ), f"{key} value greater than current time"
        elif key in ["blockHeight", "totalPeers"]:
            assert int(core_rest_network_statistics[key]) > 0, f"{key} value should be greater than 0"
            assert int(core_grpc_network_statistics[key]) > 0, f"{key} value should be greater than 0"
        elif key in ["backlogLength"]:
            assert int(core_rest_network_statistics[key]) >= 0, f"{key} can not be less than 0"
            assert int(core_grpc_network_statistics[key]) >= 0, f"{key} can not be less than 0"
        elif key == "genesisTime":
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_rest_network_statistics[key]) < curr_timestamp
            ), f"{key} can not be greater than {curr_timestamp}"
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_grpc_network_statistics[key]) < curr_timestamp
            ), f"{key} can not be greater than {curr_timestamp}"
        elif key == "currentTime":
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_rest_network_statistics[key])
                > curr_timestamp_before_test_start
            ), f"{key} can not be less than {curr_timestamp_before_test_start}"
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_grpc_network_statistics[key])
                > curr_timestamp_before_test_start
            ), f"{key} can not be less than {curr_timestamp_before_test_start}"
        elif key == "vegaTime":
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_rest_network_statistics[key]) < curr_timestamp
            ), f"{key} can not be greater than {curr_timestamp}"
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_grpc_network_statistics[key]) < curr_timestamp
            ), f"{key} can not be greater than {curr_timestamp}"
        elif key == "status":
            assert (
                core_rest_network_statistics[key] == "CHAIN_STATUS_CONNECTED"
            ), f"{key} does not match expected value of CHAIN_STATUS_CONNECTED"
            assert (
                core_grpc_network_statistics[key] == "CHAIN_STATUS_CONNECTED"
            ), f"{key} does not match expected value of CHAIN_STATUS_CONNECTED"
        elif key in ["txPerBlock", "averageTxBytes", "averageOrdersPerBlock", "tradesPerSecond", "ordersPerSecond"]:
            assert int(core_rest_network_statistics[key]) >= 0, f"{key} can not be less than 0"
            assert int(core_grpc_network_statistics[key]) >= 0, f"{key} can not be less than 0"
        elif key in [
            "totalMarkets",
            "totalAmendOrder",
            "totalCancelOrder",
            "totalCreateOrder",
            "totalOrders",
            "totalTrades",
        ]:
            assert int(core_rest_network_statistics[key]) >= 0, f"{key} can not be less than 0"
            assert int(core_grpc_network_statistics[key]) >= 0, f"{key} can not be less than 0"
        elif key in [
            "orderSubscriptions",
            "tradeSubscriptions",
            "candleSubscriptions",
            "marketDepthSubscriptions",
            "positionsSubscriptions",
            "accountSubscriptions",
            "marketDataSubscriptions",
            "marketDepthUpdatesSubscriptions",
        ]:
            assert int(core_rest_network_statistics[key]) >= 0, f"{key} can not be less than 0"
            assert int(core_grpc_network_statistics[key]) >= 0, f"{key} can not be less than 0"
        elif key in ["appVersionHash", "appVersion", "chainVersion", "chainId"]:
            assert core_rest_network_statistics[key] != "", f"{key} can not be empty"
            assert core_grpc_network_statistics[key] != "", f"{key} can not be empty"
        elif key in ["blockDuration"]:
            assert int(core_rest_network_statistics[key]) > 0, f"{key} can not be less than 0"
            assert int(core_grpc_network_statistics[key]) > 0, f"{key} can not be less than 0"
        elif key in ["uptime"]:
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_rest_network_statistics[key]) < curr_timestamp
            ), f"{key} can not be less than 0"
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_grpc_network_statistics[key]) < curr_timestamp
            ), f"{key} can not be less than 0"
        elif key in ["blockHash"]:
            # Retrieve the block hash from tendermint and compare
            _, block_hash = tendermint.trusted_block_hash(block_height=int(core_rest_network_statistics["blockHeight"]))
            assert core_rest_network_statistics[key] == block_hash.lower(), f"{key} value incorrect"
            _, block_hash = tendermint.trusted_block_hash(block_height=int(core_grpc_network_statistics["blockHeight"]))
            assert core_grpc_network_statistics[key] == block_hash.lower(), f"{key} value incorrect"
        elif key in ["epochStartTime"]:
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_rest_network_statistics[key]) < curr_timestamp
            ), f"{key} can not be greater than {curr_timestamp}"
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_grpc_network_statistics[key]) < curr_timestamp
            ), f"{key} can not be greater than {curr_timestamp}"
        elif key in ["epochExpiryTime"]:
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_rest_network_statistics[key])
                > curr_timestamp_before_test_start
            ), f"{key} can not be less than {curr_timestamp_before_test_start}"
            assert (
                utils.convert_normal_timestamp_to_unix_timestamp(core_grpc_network_statistics[key])
                > curr_timestamp_before_test_start
            ), f"{key} can not be less than {curr_timestamp_before_test_start}"
        elif key in ["epochSeq", "eventCount", "eventsPerSecond"]:
            assert int(core_rest_network_statistics[key]) > 0, f"{key} can not be less than 0"
            assert int(core_grpc_network_statistics[key]) > 0, f"{key} can not be less than 0"
        else:
            assert False, f"Unknown field {key}, maybe a new fields recently added - Please Check !!!"


@pytest.mark.full
@pytest.mark.grpc
def test_submit_transaction_grpc(context, traders, proposer):
    """
    0020-APIS-014 - Submit a valid transaction via GRPC
    """
    # create proposal
    marketsTrading.traders(context, 3, trader_type="no_tokens")
    min_proposal_token = governMod.token_threshold(type="NetworkParam")
    min_proposer = governMod.minimum_proposer_stake(type="NetworkParam")
    stake_holder_profiles = [
        ("threshold_proposer", 4, min_proposal_token),
        ("threshold_voter", 3, min_proposal_token),
        ("less_threshold_voter", 2, min_proposal_token - (1 * (10**18))),
        ("less_stake_proposer", 1, min_proposer - (1 * (10**18))),
    ]
    logs = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context["threshold_proposer_traders"] = [x[0] for x in context["threshold_proposer"]]
    context["threshold_voter_traders"] = [x[0] for x in context["threshold_voter"]]
    context["less_threshold_voter_traders"] = [x[0] for x in context["less_threshold_voter"]]
    context["less_stake_proposer_traders"] = [x[0] for x in context["less_stake_proposer"]]
    context["np_min_proposal_token"] = min_proposal_token
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)
    local_proposer = context["threshold_proposer_traders"][0]
    voter = context["threshold_proposer_traders"][1]
    proposal = NetworkParam(
        context,
        keyChange="spam.protection.max.votes",
        valChange="4",
        closeTimeOffset=24 * 60 * 60,
        enactTimeOffset=3 * 24 * 60 * 60,
    )
    proposal.propose(local_proposer, state="Open")

    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = get_key_node_details()
    # Create a simple transaction to be submitted to core
    # Creating a vote submission transaction for testing purposes
    # Providing a dummy / arbitrary value for the proposal ID
    transaction_type = "vote_submission"
    transaction = commands_protos.VoteSubmission(value=proposalVoteDict.get("Yes")["Val"], proposal_id=proposal.id)

    transaction_info = {transaction_type: transaction}

    # Create a random transaction ID
    tx_id = bytes(hex(random.getrandbits(256))[2:], "utf-8")
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty, hashFunction="sha3_24_rounds"
    )
    logging.info(f"pow input tid {tx_id}, {block_hash} {block_height} ")
    logging.info(f"PoW Data is nonce {nonce} and hash data is {hash_data.hex()}")

    # Create the input data
    input_data = transaction_proto.InputData(
        nonce=int(networkMod.make_nonce()) + 1,  # this is different from the pow nonce and must not be zero
        block_height=block_height,
        **transaction_info,
    )

    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()

    # Create the transaction to be submitted
    # Have provided an arbitrary value for the signature - ideally we should get back a rejection message from core
    # Also, have provided an arbitrary public key for the transaction

    # notes on signature generation: when we come to needing to submit a transaction like this with a valid signature
    # the steps to do this will be to:
    # - take the marshalled byte-string of input data input_data.SerializeToString()
    # - encode it into base64 base64_input_data=base64.b64encode(input_data_serialised).decode('ASCII')
    # - call `vegawallet message sign --message=base64_input_data --wallet=[wallet name] --pubkey=[pubkey for pair to sign with] --passphrase-file=[path to file with wallet pin] --output=json`
    # - parse the json result and decode from base64 signature = base64.b64decode(output_signature.encode())
    # - set value to the hex of the signature value=signature.hex()
    #
    # Alternatively you could generate keys outside of the wallet too using some ed25519 python crypto package, and copy what the wallet does into python

    # Generate a valid Signature from one of the wallets available
    wallet_name = context["valid_proposer"][0][0]
    pub_key = context["valid_proposer"][0][1]

    # Generate the signature for the input data
    base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200
    r = wcli.signtx(base64_input_data, pub_key)
    logging.info(f"Signature is {r.text}")
    base64_signature = json.loads(r.text)["base64Signature"]
    signature = base64.b64decode(json.loads(r.text)["base64Signature"].encode())
    signature = signature.hex()
    hex_signature = json.loads(r.text)["hexSignature"]

    # Use the hex signature
    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        signature=signature_proto.Signature(
            value=hex_signature,
            algo="vega/ed25519",
            version=1,
        ),
        pub_key=pub_key,
        version=3,
        pow=transaction_proto.ProofOfWork(tid=tx_id.decode(), nonce=nonce),
    )

    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(tx=trans, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC)

    # Then submit the request - currently causes an INTERNAL-ERROR which I suspect is because
    # the junk signature won't verify. This is a bug, it should return a valid SubmitTransactionReponse
    # with a reasonable error code and an error string saying what user input was wrong
    resp = api.grpc_stub_trd_core.SubmitTransaction(request)
    assert int(resp.code) == 0

    wait_for_proposal_votes(proposal.id, 0, 1)

    # check that the vote has been submitted
    core_rest_response = api.get_rest(rest_base_url=core_rest_base_url, urls=["votes?party={}".format(pub_key)])
    core_rest_votes = core_rest_response.json()["votes"]

    assert len([vote for vote in core_rest_votes if vote["proposalId"] == proposal.id]) == 1
    assert core_rest_votes[0]["value"] == "VALUE_YES"


@pytest.mark.full
@pytest.mark.grpc
def test_submit_transaction_rest(context, traders, proposer):
    """
    0020-APIS-014 - Submit a valid transaction via REST
    """
    # create proposal
    marketsTrading.traders(context, 3, trader_type="no_tokens")
    min_proposal_token = governMod.token_threshold(type="NetworkParam")
    min_proposer = governMod.minimum_proposer_stake(type="NetworkParam")
    stake_holder_profiles = [
        ("threshold_proposer", 4, min_proposal_token),
        ("threshold_voter", 3, min_proposal_token),
        ("less_threshold_voter", 2, min_proposal_token - (1 * (10**18))),
        ("less_stake_proposer", 1, min_proposer - (1 * (10**18))),
    ]
    logs = networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context["threshold_proposer_traders"] = [x[0] for x in context["threshold_proposer"]]
    context["threshold_voter_traders"] = [x[0] for x in context["threshold_voter"]]
    context["less_threshold_voter_traders"] = [x[0] for x in context["less_threshold_voter"]]
    context["less_stake_proposer_traders"] = [x[0] for x in context["less_stake_proposer"]]
    context["np_min_proposal_token"] = min_proposal_token
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)
    local_proposer = context["threshold_proposer_traders"][0]
    voter = context["threshold_proposer_traders"][1]
    proposal = NetworkParam(
        context,
        keyChange="spam.protection.max.votes",
        valChange="4",
        closeTimeOffset=24 * 60 * 60,
        enactTimeOffset=3 * 24 * 60 * 60,
    )
    proposal.propose(local_proposer, state="Open")

    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = get_key_node_details()
    # Create a simple transaction to be submitted to core
    # Creating a vote submission transaction for testing purposes
    # Providing a dummy / arbitrary value for the proposal ID
    transaction_type = "vote_submission"
    transaction = commands_protos.VoteSubmission(value=proposalVoteDict.get("Yes")["Val"], proposal_id=proposal.id)

    transaction_info = {transaction_type: transaction}

    # Create a random transaction ID
    tx_id = bytes(hex(random.getrandbits(256))[2:], "utf-8")
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty, hashFunction="sha3_24_rounds"
    )
    logging.info(f"pow input tid {tx_id}, {block_hash} {block_height} ")
    logging.info(f"PoW Data is nonce {nonce} and hash data is {hash_data.hex()}")

    # Create the input data
    input_data = transaction_proto.InputData(
        nonce=int(networkMod.make_nonce()) + 1,  # this is different from the pow nonce and must not be zero
        block_height=block_height,
        **transaction_info,
    )

    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()

    # Create the transaction to be submitted
    # Have provided an arbitrary value for the signature - ideally we should get back a rejection message from core
    # Also, have provided an arbitrary public key for the transaction

    # notes on signature generation: when we come to needing to submit a transaction like this with a valid signature
    # the steps to do this will be to:
    # - take the marshalled byte-string of input data input_data.SerializeToString()
    # - encode it into base64 base64_input_data=base64.b64encode(input_data_serialised).decode('ASCII')
    # - call `vegawallet message sign --message=base64_input_data --wallet=[wallet name] --pubkey=[pubkey for pair to sign with] --passphrase-file=[path to file with wallet pin] --output=json`
    # - parse the json result and decode from base64 signature = base64.b64decode(output_signature.encode())
    # - set value to the hex of the signature value=signature.hex()
    #
    # Alternatively you could generate keys outside of the wallet too using some ed25519 python crypto package, and copy what the wallet does into python

    # Generate a valid Signature from one of the wallets available
    wallet_name = context["valid_proposer"][0][0]
    pub_key = context["valid_proposer"][0][1]

    # Generate the signature for the input data
    base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200
    r = wcli.signtx(base64_input_data, pub_key)
    logging.info(f"Signature is {r.text}")
    base64_signature = json.loads(r.text)["base64Signature"]
    signature = base64.b64decode(json.loads(r.text)["base64Signature"].encode())
    signature = signature.hex()
    hex_signature = json.loads(r.text)["hexSignature"]

    # Use the hex signature
    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        signature=signature_proto.Signature(
            value=hex_signature,
            algo="vega/ed25519",
            version=1,
        ),
        pub_key=pub_key,
        version=3,
        pow=transaction_proto.ProofOfWork(tid=tx_id.decode(), nonce=nonce),
    )

    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(tx=trans, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC)

    # Then submit the request to core
    url = urllib.parse.urljoin(core_rest_base_url, "transaction")
    jsons = json.loads(MessageToJson(request, including_default_value_fields=True))

    resp = requests.post(url=url, json=jsons)
    assert int(resp.json()["code"]) == 0

    wait_for_proposal_votes(proposal.id, 0, 1)

    # check that the vote has been submitted

    core_rest_response = api.get_rest(rest_base_url=core_rest_base_url, urls=["votes?party={}".format(pub_key)])
    core_rest_votes = core_rest_response.json()["votes"]
    logging.info(f"{core_rest_votes=}")
    # ensure one and only one of core_rest_votes["proposalId"] contains the proposal id
    assert len([vote for vote in core_rest_votes if vote["proposalId"] == proposal.id]) == 1

    assert core_rest_votes[0]["value"] == "VALUE_YES"

import json
import grpc
import logging
import sys
import time

from modules import grpc_stub_trd_data, exceptionHandler
from modules import grpc_stub_trd_core, grpc_stub_trd_corestate
from modules.smartContractsMod import contractMod
from requests import get
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from vegaapiclient.generated.vega.api.v1 import corestate as crs
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty

from modules import grpc_stub_trd_data_v2
from vegaapiclient.generated.data_node.api.v2 import trading_data as trd_v2

from settings import ENV, PORT_BASE, BASE_URL


def get_network_limits():
    try:
        request = crs.ListNetworkLimitsRequest()
        response = grpc_stub_trd_corestate().ListNetworkLimits(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None
    network_limits = json.loads(MessageToJson(response, including_default_value_fields=True))
    return network_limits


def get_api_validators(epoch_seq=None, node_id=None):
    try:
        if epoch_seq is not None or node_id is not None:
            request = crs.ListValidatorsRequest(epoch_seq=str(epoch_seq), node_id=node_id)
        else:
            request = crs.ListValidatorsRequest()
        response = grpc_stub_trd_corestate().ListValidators(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None
    validators = json.loads(MessageToJson(response, including_default_value_fields=True))
    return validators


def get_api_delegations(party=None, epoch_seq=None, node_id=None):
    if epoch_seq is not None:
        epoch_seq = str(epoch_seq)
    try:
        pagination = trd.Pagination(limit=0)
        if party is not None or epoch_seq is not None or node_id is not None:
            request = trd.DelegationsRequest(party=party, epoch_seq=epoch_seq, node_id=node_id, pagination=pagination)
        else:
            request = trd.DelegationsRequest(pagination=pagination)
        response = grpc_stub_trd_data().Delegations(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None
    delegations = json.loads(MessageToJson(response, including_default_value_fields=True))
    return delegations


def get_proposals():
    try:
       request = trd.GetProposalsRequest()
       response = grpc_stub_trd_data().GetProposals(request)
    except grpc.RpcError as e:
       if e.code() == grpc.StatusCode.INTERNAL:
           exceptionHandler.get_status_metadata(e)
       else:
           return {}
    except Exception as e:
       raise e
    assert response is not None
    return json.loads(MessageToJson(response, including_default_value_fields=True))


def get_parties_stake(partyId=None):
    try:
        if partyId is not None:
            request = trd.PartyStakeRequest(party=partyId)
        else:
            request = trd.PartyStakeRequest()
        response = grpc_stub_trd_data().PartyStake(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None
    parties_stake = json.loads(MessageToJson(response, including_default_value_fields=True))
    return parties_stake


def get_api_parties():
    try:
        request = trd.PartiesRequest()
        response = grpc_stub_trd_data().Parties(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None
    parties = json.loads(MessageToJson(response, including_default_value_fields=True))
    return parties


def get_parties_stake_linkings(partyId=None):
    try:
        if partyId is not None:
            request = trd.PartyStakeRequest(party=partyId)
        else:
            request = trd.PartyStakeRequest()
        response = grpc_stub_trd_data().PartyStake(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None
    return json.loads(MessageToJson(response, including_default_value_fields=True))


def get_api_rewards(partyId=None, asset_id=contractMod.return_VEGA_asset_id()):
    try:
        request = trd.GetRewardsRequest(party_id=partyId, asset_id=asset_id)
        response = grpc_stub_trd_data().GetRewards(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            return {}
    except Exception as e:
        raise e
    assert response is not None
    return json.loads(MessageToJson(response, including_default_value_fields=True))


def get_api_accounts(party_id, type=None, asset=None, market=None, epoch_safe=False):
    if epoch_safe:
        # If the calling code cares about rewards, we want to wait a couple blocks to give the network time to sort itself out.
        epoch_data = getEpochData()
        epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
        epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
        now = time.time()
        vegatime = get_vega_time() / 1000000000
        logging.info(vegatime)
        logging.info(epoch_start)
        logging.info(vegatime-epoch_start)
        # Account balances take some time (blocks) to update rewards after an epoch.
        while vegatime - epoch_start < 2 and time.time() - now < 5:
            assert epoch_expiry - epoch_start >= 2.5, "Danger of infinite loop."
            logging.info(f"Waiting until vega reports we're > 2 seconds into current epoch. Current time: {vegatime}")
            time.sleep(0.2)
            vegatime = get_vega_time() / 1000000000
        logging.info(f"Time since epoch start: {vegatime - epoch_start}")
        assert vegatime - epoch_start > 2, "Possibly not still making blocks?"
    try:
        request = trd.PartyAccountsRequest(party_id=party_id, type=type, asset=asset, market_id=market)
        response = grpc_stub_trd_data().PartyAccounts(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            return {}
    except Exception as e:
        raise e
    assert response is not None
    return json.loads(MessageToJson(response, including_default_value_fields=True))


def get_api_asset_reward_pool(asset=None, expected_value=None) -> int:
    """Returns reward account balance for specified asset.
    If asset not specified, returns the balance for ERC20 Vega governance asset"""
    now = time.time()
    bal = 0
    while time.time() < now + 10:
        assetPoolReq = trd.GlobalRewardPoolAccountsRequest()
        assetPoolResp = grpc_stub_trd_data().GlobalRewardPoolAccounts(assetPoolReq)
        if len(assetPoolResp.accounts) == 0:
            return 0
        if asset is None:
            # Assume caller wants the Vega reward pool if unspecified
            asset = contractMod.return_VEGA_asset_details()[1]
        accounts = [account for account in assetPoolResp.accounts if account.asset == asset]
        assert len(accounts) == 1
        reward_balance = accounts[0].balance
        bal = reward_balance
        if expected_value is None or expected_value == int(bal):
            return int(bal)
        else:
            time.sleep(0.2)
            continue
    raise AssertionError(f"Did not find expected value for Reward Pool balance: {expected_value} instead found {bal}")



def get_api_statistics(as_json=False):
    response = grpc_stub_trd_core().Statistics(Empty())
    if as_json:
        response = json.loads(MessageToJson(response))
    return response


def get_node_details(node=None):
    now = time.time()
    response = None
    while now + 10 > time.time():
        try:
            response = grpc_stub_trd_data().GetNodes(Empty())
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        else:
            break
    assert response is not None

    if node is not None:
        node_dict_list = json.loads(MessageToJson(response, including_default_value_fields=True))['nodes']
        node_details = next(item for item in node_dict_list if item["id"] == node)
    else:
        node_details = json.loads(MessageToJson(response, including_default_value_fields=True))['nodes']

    return node_details


def get_delegation_details(party=None):
    try:
        response = grpc_stub_trd_data().Delegations(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None
    delegation_details = json.loads(MessageToJson(response, including_default_value_fields=True))['delegations']
    if party:
        dele = [d for d in delegation_details if d["party"] == party]
    else:
        dele = delegation_details
    return dele


def GetNetworkParams():
    req = trd.NetworkParametersRequest()
    resp = grpc_stub_trd_data().NetworkParameters(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    return jsons


def return_network_param(key):
    resp = GetNetworkParams()
    paramVal = [x["value"] for x in resp["networkParameters"] if x["key"] == key]
    assert len(paramVal) > 0, f"Network param not found: {key}"
    return paramVal[0]


def return_network_limit(key):
    resp = get_network_limits()
    if key in resp['networkLimits']:
        return resp['networkLimits'][key]
    else:
        assert False, f"Network limit not found: {key}"


def getEpochData(id=0, return_json=False):
    req = trd.GetEpochRequest(id=id)
    response = grpc_stub_trd_data().GetEpoch(req)
    if return_json:
        if response:
            response = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
    return response

def get_api_epoch_data(id=0):
    """
    Is getEpochData but returns as a more useful dict. This is a newer and more useful version of the function
    that all new tests should use so that we have a standard that all API helper functions returns dictionaries.
    We should slowly migrate all code using the old function away to use this function.
    """
    req = trd.GetEpochRequest(id=id)
    response = grpc_stub_trd_data().GetEpoch(req)
    return json.loads(MessageToJson(response, including_default_value_fields=True))['epoch']

def get_api_voting_power(tm_pub_key=None, expected_value=None):
    """
    Identify validators by tendermint public key and get voting power.
    Get voting power for all validators if no tendermint public key passed.
    Returns dict.
    """
    url = f"{BASE_URL['tendermint_node']}/validators"
    now = time.time()
    while time.time() < now + 90:
        response = get(url)
        assert response.status_code == 200, f"{url} responded with status {response.status_code}"
        validators = response.json()['result']['validators']
        if not tm_pub_key:
            api_voting_power = {v['pub_key']['value']: v['voting_power'] for v in validators}
        else:
            api_voting_power = {v['pub_key']['value']: v['voting_power'] for v in validators if
                                v['pub_key']['value'] == tm_pub_key}
        if expected_value is None:
            return api_voting_power
        elif int(api_voting_power[tm_pub_key]) == int(expected_value):
            return api_voting_power
        else:
            time.sleep(0.2)
            continue
    raise AssertionError(f"Did not find expected value for {tm_pub_key} voting power: {expected_value}")

def get_rewards(party, asset=None):
    try:
        logging.debug(f"API request GetRewardDetails {party}")
        if not asset:
            reward_req = trd.GetRewardsRequest(party_id=party)
        else:
            reward_req = trd.GetRewardsRequest(
                party_id=party,
                asset_id=asset
            )
        response = grpc_stub_trd_data().GetRewards(reward_req)
    except grpc.RpcError as rpc_error:
        if rpc_error.code() == grpc.StatusCode.UNKNOWN:
            logging.info(rpc_error.args[0].details)
            return {}
        else:
            logging.info(f"grpc error reading GetRewardDetails {party}. Error {rpc_error}")
            sys.exit(1)
    rd = json.loads(MessageToJson(response, including_default_value_fields=True))["rewards"]
    return rd

def get_api_assets():
    request = trd.AssetsRequest()
    response = grpc_stub_trd_data().Assets(request)
    jsons = json.loads(
        MessageToJson(response, including_default_value_fields=True)
    )
    return jsons

def get_vega_time():
    return float(grpc_stub_trd_data().GetVegaTime(Empty()).timestamp)

def get_core_rest_api_markets():
    """
    Retrieve all markets from Core Rest API endpoint
    """
    url = BASE_URL["core_rest_url"]
    url = f"{url}/markets"
    response = get(url)
    assert response.status_code == 200, f"{url} responded with status {response.status_code}"
    markets = response.json()["markets"]
    return markets

def get_datanode_rest_api_markets():
    """
    Retrieve all markets from Datanode Rest API endpoint
    """
    url = BASE_URL["data_rest_url"]
    url = f"{url}/markets"
    response = get(url)
    assert response.status_code == 200, f"{url} responded with status {response.status_code}"
    markets = response.json()["markets"]
    return markets

def get_datanode_rest_api_market(market_id=None):
    """
    Retrieve market from Datanode Rest API endpoint
    """
    url = BASE_URL["data_rest_url"]
    url = f"{url}/markets/{market_id}"
    response = get(url)
    assert response.status_code == 200, f"{url} responded with status {response.status_code}"
    market = response.json()["market"]
    return market

def get_datanode_rest_api_market_data(market_id=None):
    """
    Retrieve market data from Datanode Rest API endpoint
    """
    url = BASE_URL["data_rest_url"]
    url = f"{url}/markets-data/{market_id}"
    response = get(url)
    assert response.status_code == 200, f"{url} responded with status {response.status_code}"
    market_data = response.json()
    return market_data


def get_api_key_rotations_for_node(node_id=None):
    now = time.time()
    while time.time() < now + 10:
        request = trd.GetKeyRotationsByNodeRequest(node_id=node_id)
        response = grpc_stub_trd_data().GetKeyRotationsByNode(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            return jsons
        else:
            time.sleep(0.2)
            continue
    raise AssertionError(f"Did not find key rotation transactions for node {node_id}")


def get_oracles_by_pubkey_set(search_pubkey_set):
    """
    Search an oracle by one pubkey or a list of pubkeys in its signature and return only exact matches
    """
    if isinstance(search_pubkey_set, str):
        search_pubkey_set = [search_pubkey_set]
    try:
       request = trd.OracleSpecsRequest()
       response = grpc_stub_trd_data().OracleSpecs(request)
    except grpc.RpcError as e:
       if e.code() == grpc.StatusCode.INTERNAL:
           exceptionHandler.get_status_metadata(e)
       else:
           return {}
    except Exception as e:
       raise e
    assert response is not None
    response_dict = json.loads(MessageToJson(response, including_default_value_fields=True))
    all_specs = response_dict["oracleSpecs"]
    assert isinstance(all_specs, list), f"\nAPI response: {response_dict}"
    matching_oracles = []
    for spec in all_specs:
        if sorted(spec["pubKeys"]) == sorted(search_pubkey_set):
            matching_oracles.append(spec)
    return matching_oracles


def get_erc20_multisig_signer_added_bundles(new_node_id):

    now = time.time()
    while time.time() < now + 10:
        request = trd_v2.GetERC20MultiSigSignerAddedBundlesRequest(node_id=new_node_id)
        response = grpc_stub_trd_data_v2().GetERC20MultiSigSignerAddedBundles(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )

            if len(jsons["bundles"]) > 0:
                return jsons

        time.sleep(0.2)
        continue
    raise AssertionError(f"Did not find signer add bundle for {new_node_id}")


def wait_for_validator_performance_score_update(node=None, expected_value=None):
    now = time.time()
    while time.time() < now + 60:
        node_details = apiMod.get_node_details(node=node["id"])
        n_performance_score = float(node_details["rankingScore"]["performanceScore"])
        if n_performance_score > float(expected_value):
            logging.info(f"Validator perf score is {n_performance_score} for node {node['id']}")
            assert True
            return
        time.sleep(0.2)
        continue
    assert False, f"Expected value not found, value found is {n_performance_score}"

def get_erc20_multisig_signer_removed_bundles(old_node_id, submitter):

    now = time.time()
    while time.time() < now + 10:
        request = trd_v2.GetERC20MultiSigSignerRemovedBundlesRequest(node_id=old_node_id, submitter=submitter)
        response = grpc_stub_trd_data_v2().GetERC20MultiSigSignerRemovedBundles(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )

            if len(jsons["bundles"]) > 0:
                return jsons

        time.sleep(0.2)
        continue
    raise AssertionError(f"Did not find signer remove bundle for {old_node_id}")

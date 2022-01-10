import grpc
import json
from CoreTesting import exceptionHandler
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd, trading_data_grpc
from vegaapiclient.generated.vega.api.v1 import core_grpc as trading_grpc
from google.protobuf.json_format import MessageToDict, MessageToJson
from google.protobuf.empty_pb2 import Empty
from CoreTesting.modules import grpc_stub_trd_data
from CoreTesting.modules import grpc_stub_trd_core
import logging



def get_api_delegations(party=None, epoch_seq=None, node_id=None):
    try:
        if party is not None or epoch_seq is not None or node_id is not None:
            request = trd.DelegationsRequest(party=party, epoch_seq=str(epoch_seq), node_id=node_id)
        else:
            request = trd.DelegationsRequest()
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


def get_api_rewards(partyId=None):
    try:
        request = trd.GetRewardsRequest(party_id=partyId)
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


def get_api_accounts(partyId):
    try:
        request = trd.PartyAccountsRequest(party_id=partyId)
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


def get_api_asset_reward_pool():
    assetPoolReq = trd.GlobalRewardPoolAccountsRequest()
    assetPoolResp = grpc_stub_trd_data().GlobalRewardPoolAccounts(assetPoolReq)
    reward_balance = assetPoolResp.accounts[0].balance
    return reward_balance


def get_api_statistics():
    response = grpc_stub_trd_core().Statistics(Empty())
    return response


def get_node_details(node=None):
    try:
        response = grpc_stub_trd_data().GetNodes(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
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



def getEpochData():
    response = grpc_stub_trd_data().GetEpoch(Empty())
    return response


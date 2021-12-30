import pytest
import grpc
import json
import requests
from CoreTesting import conftest, exceptionHandler
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from google.protobuf.json_format import MessageToDict, MessageToJson
from vegaapiclient.generated.vega.api.v1 import core as core_trd
from vegaapiclient.generated.vega.api.v1 import core_pb2_grpc as core_service
from google.protobuf.empty_pb2 import Empty


@pytest.fixture(scope='module')
def get_api_delegations(grpc_stub_trd_data):
    def _get_delegations(party=None, epoch_seq=None, node_id=None):
        try:
            if party is not None or epoch_seq is not None or node_id is not None:
                request = trd.DelegationsRequest(party=party, epoch_seq=str(epoch_seq), node_id=node_id)
            else:
                request = trd.DelegationsRequest()
            response = grpc_stub_trd_data.Delegations(request)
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

    return _get_delegations


@pytest.fixture(scope='module')
def get_parties_stake(grpc_stub_trd_data):
    def _get_parties_stake(partyId=None):
        try:
            if partyId is not None:
                request = trd.PartyStakeRequest(party=partyId)
            else:
                request = trd.PartyStakeRequest()
            response = grpc_stub_trd_data.PartyStake(request)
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

    return _get_parties_stake


@pytest.fixture(scope='module')
def get_api_parties(grpc_stub_trd_data):
    def _get_api_parties():
        try:
            request = trd.PartiesRequest()
            response = grpc_stub_trd_data.Parties(request)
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

    return _get_api_parties


@pytest.fixture(scope='module')
def get_parties_stake_linkings(grpc_stub_trd_data):
    def _get_parties_stake_linkings(partyId=None):
        try:
            if partyId is not None:
                request = trd.PartyStakeRequest(party=partyId)
            else:
                request = trd.PartyStakeRequest()
            response = grpc_stub_trd_data.PartyStake(request)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        assert response is not None
        return json.loads(MessageToJson(response, including_default_value_fields=True))

    return _get_parties_stake_linkings


@pytest.fixture(scope='module')
def get_api_rewards(grpc_stub_trd_data):
    def _get_api_rewards(partyId=None):
        try:
            request = trd.GetRewardDetailsRequest(party_id=partyId)
            response = grpc_stub_trd_data.GetRewardDetails(request)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                return {}
        except Exception as e:
            raise e
        assert response is not None
        return json.loads(MessageToJson(response, including_default_value_fields=True))

    return _get_api_rewards


@pytest.fixture(scope='module')
def get_api_accounts(grpc_stub_trd_data):
    def _get_api_accounts(partyId):
        try:
            request = trd.PartyAccountsRequest(party_id=partyId)
            response = grpc_stub_trd_data.PartyAccounts(request)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                return {}
        except Exception as e:
            raise e
        assert response is not None
        return json.loads(MessageToJson(response, including_default_value_fields=True))

    return _get_api_accounts


@pytest.fixture(scope="module")
def get_api_asset_reward_pool(grpc_stub_trd_data):
    def _get_api_asset_reward_pool():
        assetPoolReq = trd.GlobalRewardPoolAccountsRequest()
        assetPoolResp = grpc_stub_trd_data.GlobalRewardPoolAccounts(assetPoolReq)
        reward_balance = assetPoolResp.accounts[0].balance
        return reward_balance
    return _get_api_asset_reward_pool


@pytest.fixture(scope="module")
def get_api_statistics(grpc_stub_trd_core):
    def _get_api_statistics():
        response = grpc_stub_trd_core.Statistics(Empty())
        return response
    return _get_api_statistics
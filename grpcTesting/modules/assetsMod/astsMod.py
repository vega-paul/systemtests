import pytest
import requests
import json
from grpcTesting import conftest
from proto.api import (
    trading as trd
)
from google.protobuf.json_format import MessageToJson


class FaucetClient(object):

    def __init__(
            self
    ):
        self.token = ""
        self.url = conftest.ENVS[conftest.ENV]["faucetserver"]

        self._httpsession = requests.Session()

    def deposit(
            self,
            pubKey: str,
            asset: str,
            amount: str
    ) -> requests.Response:
        """
        Deposits an amount of asset for a pubKey
        """
        req = {
            "party": pubKey,
            "asset": asset,
            "amount": amount
        }
        url = "{}/api/v1/mint".format(self.url)
        r = self._httpsession.post(url, json=req)
        # if r.status_code != 200:
        # assert False, \
        #    "Unable to deposit asset: " \
        #    "{} for party: {}".format(asset, pubKey)
        return r.text


@pytest.fixture(scope='session')
def FindAssetId(grpc_stub_trd_data):
    def _FindAssetId(symbol=None):
        request = trd.AssetsRequest()
        response = grpc_stub_trd_data.Assets(request)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        print(jsons)
        if 'assets' in jsons:
            for i in range(0, len(jsons.get('assets'))):
                if symbol == jsons['assets'][i]['symbol']:
                    return jsons['assets'][i]['ID']
            return None
        else:
            assert False, 'Unable to get list of Vega Assets'

    return _FindAssetId


@pytest.fixture(scope='module')
def DepositAsset(grpc_stub_trd, GetAccBalance,
                 wallet_create_auth):
    def _DepositAsset(marketId=None,
                      partyId=None,
                      pubKey=None,
                      assetId=None,
                      amount=None,
                      invalidDeposit=None):
        response = FaucetClient().deposit(pubKey=pubKey,
                                          asset=assetId,
                                          amount=amount)
        if amount <= 0:
            return response
        print(partyId, " - ", pubKey, " - ", response)
        assert str(response).rstrip('\n') == '{"success":true}'
        conftest.walletsPubKeys[partyId] = pubKey
        if invalidDeposit:
            return False
        assert GetAccBalance(market='!',
                             trader=partyId,
                             asset=assetId) is not None

        # req = trd.NotifyTraderAccountRequest(
        #     notif=vega.NotifyTraderAccount(traderID=pubKey, amount=10000000)
        # )
        # response = grpc_stub_trd.NotifyTraderAccount(req)
        # assert (str(response).rstrip('\n') == "submitted: true")

    return _DepositAsset

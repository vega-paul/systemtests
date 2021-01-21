import pytest
import requests
import json
import grpc
import binascii
import time
import os
from CoreTesting import conftest

from proto.api import (
    trading as trd
)
from proto import (
    vega
)
from google.protobuf.json_format import MessageToJson
import random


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


@pytest.fixture(scope='module')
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
            assert False, "No Asset for symbol: {}".format(symbol)
        else:
            assert False, 'Unable to get list of Vega Assets'

    return _FindAssetId


@pytest.fixture(scope='module')
def GetDepositsForParty(grpc_stub_trd_data):
    def _GetDepositsForParty(partyId=None):
        request = trd.DepositsRequest(
            partyID=conftest.walletsPubKeys[partyId])
        response = grpc_stub_trd_data.Deposits(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            print(jsons)
            return jsons
        else:
            assert False, "Unable to submit Deposits request for the party"

    return _GetDepositsForParty


@pytest.fixture(scope='module')
def GetWithdrawalsForParty(grpc_stub_trd_data):
    def _GetWithdrawalsForParty(partyId=None):
        request = trd.WithdrawalsRequest(
            partyID=conftest.walletsPubKeys[partyId])
        response = grpc_stub_trd_data.Withdrawals(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True))
            print(jsons)
            return jsons
        else:
            assert False, "Unable to submit Withdrawals request for the party"

    return _GetWithdrawalsForParty


@pytest.fixture(scope='module')
def DepositAsset(grpc_stub_trd, GetPartyAccountBal,
                 wallet_create_auth):
    def _DepositAsset(partyId=None,
                      pubKey=None,
                      assetId=None,
                      amount=None,
                      invalidDeposit=None):
        start = time.time()
        depOk = False
        i = 0
        while time.time() - start < conftest.max_wait:
            response = FaucetClient().deposit(pubKey=pubKey,
                                              asset=assetId,
                                              amount=amount)
            if amount <= 0:
                return response
            if invalidDeposit:
                return str(response).rstrip('\n')
            if str(response).rstrip('\n') == '{"success":true}':
                depOk = True
                break
            else:
                print("Deposit Attempt: {}, Response: {}".format(
                    i, str(response).rstrip('\n')))
                i += 1
            time.sleep(2)
        if depOk:
            time.sleep(2)
            conftest.walletsPubKeys[partyId] = pubKey
            assert GetPartyAccountBal(
                partyId, 'General', assetId) is not None
        else:
            assert False, "Unable to deposit asset using faucet"

    return _DepositAsset


@pytest.fixture(scope='module')
def WithdrawAsset(grpc_stub_trd, GetPartyAccountBal,
                  wallet_sign_submit_tnx):
    def _WithdrawAsset(trader=None,
                       assetId=None,
                       amount=None,
                       invalidWithdraw=None):
        request = trd.PrepareWithdrawRequest(
            withdraw=vega.WithdrawSubmission())
        if trader:
            if trader in conftest.walletsPubKeys:
                request.withdraw.partyID = conftest.walletsPubKeys[trader]
            else:
                request.withdraw.partyID = \
                    binascii.b2a_hex(os.urandom(64)).decode('ascii')
        if assetId:
            request.withdraw.asset = assetId
        if amount:
            request.withdraw.amount = amount
        request.withdraw.ext.erc20.receiverAddress = \
            '0xb8e34B54399348ea8bA32016E2882BD1b2356C87'
        response = grpc_stub_trd.PrepareWithdraw(request)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert jsons['blob'] != '', 'gRPC call - PrepareWithdraw failed'
        wallet_sign_submit_tnx(trader, response)
        if invalidWithdraw:
            return
        time.sleep(2)
        assert GetPartyAccountBal(
            trader, 'General', assetId) is not None

    return _WithdrawAsset


@pytest.fixture(scope='module')
def ExceptionWithdrawAsset(grpc_stub_trd):
    def _ExceptionWithdrawAsset(trader=None,
                                assetId=None,
                                amount=None,
                                errMsg=None):
        request = trd.PrepareWithdrawRequest(
            withdraw=vega.WithdrawSubmission())
        if trader:
            if trader in conftest.walletsPubKeys:
                request.withdraw.partyID = conftest.walletsPubKeys[trader]
        if assetId:
            request.withdraw.asset = assetId
        if amount:
            try:
                request.withdraw.amount = amount
            except ValueError as e:
                return str(e)
        try:
            grpc_stub_trd.PrepareWithdraw(request)
        except grpc.RpcError as e:
            print(str(e))
            assert errMsg in str(e)

    return _ExceptionWithdrawAsset


@pytest.fixture(scope='module')
def GetRandomBuiltInAssetId(grpc_stub_trd_data):
    def _GetRandomBuiltInAssetId():
        request = trd.AssetsRequest()
        response = grpc_stub_trd_data.Assets(request)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        i = 0
        while i <= 10:
            ri = random.randint(0, len(jsons.get('assets')) - 1)
            if 'assets' in jsons:
                if 'builtinAsset' in jsons['assets'][ri]['source']:
                    return jsons['assets'][ri]['ID']
            else:
                assert False, 'Unable to get list of Vega Assets'
            i += 1
        return None

    return _GetRandomBuiltInAssetId


@pytest.fixture(scope='module')
def GetRandomERC20AssetId(grpc_stub_trd_data):
    def _GetRandomERC20AssetId():
        request = trd.AssetsRequest()
        response = grpc_stub_trd_data.Assets(request)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        erc20Assets = \
            [x for x in jsons.get('assets') if 'erc20' in x['source']]
        if len(erc20Assets) < 0:
            assert False, "No ERC20 assets"
        ri = random.randint(0, len(erc20Assets))
        if ri == 1 and len(erc20Assets) == 1:
            ri = 0
        return erc20Assets[ri]['ID']

    return _GetRandomERC20AssetId


@pytest.fixture(scope='module')
def GetERC20AssetId(grpc_stub_trd_data):
    def _GetERC20AssetId(symbol=None):
        request = trd.AssetsRequest()
        response = grpc_stub_trd_data.Assets(request)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        erc20Asset = \
            [x for x in jsons.get('assets') if 'erc20' in x['source']
             and x['symbol'] == symbol]
        if len(erc20Asset) < 0:
            assert False, f"No ERC20 asset with symbol: {symbol}"
        return erc20Asset[0]['ID']

    return _GetERC20AssetId

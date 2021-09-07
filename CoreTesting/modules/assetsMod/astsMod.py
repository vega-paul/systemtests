import sys

import pytest
import requests
import json
import grpc
import time
from CoreTesting import conftest
from concurrent.futures import ThreadPoolExecutor as ThreadPool

from proto.data_node.api import trading_data as trd
from proto.vega.commands import commands as cmd

from google.protobuf.json_format import MessageToJson
from google.protobuf.json_format import MessageToDict

import random

import logging

LOGGER = logging.getLogger(__name__)


class FaucetClient(object):
    def __init__(self):
        self.token = ""
        self.url = conftest.envs[conftest.env]["faucetserver"]

        self._httpsession = requests.Session()

    def mint(self, pubKey: str, asset: str, amount: str) -> requests.Response:
        """
        Mints an amount of asset for a pubKey
        """
        req = {"party": pubKey, "asset": asset, "amount": amount}
        url = "{}/api/v1/mint".format(self.url)
        r = self._httpsession.post(url, json=req)
        if r.status_code != 200:
            LOGGER.info("Mint u=%s r=%s s=%s rt=%s" % (url, req, r.status_code, r.text))
        #     return
            # assert False, \
            #    "Unable to deposit asset: " \
            #    "{} for party: {}".format(asset, pubKey)
        return r


@pytest.fixture(scope="module")
def GetDepositsForParty(grpc_stub_trd_data):
    def _GetDepositsForParty(partyId=None):
        request = trd.DepositsRequest(party_id=conftest.walletsPubKeys[partyId])
        response = grpc_stub_trd_data.Deposits(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            # print(jsons)
            return jsons
        else:
            assert False, "Unable to submit Deposits request for the party"

    return _GetDepositsForParty


@pytest.fixture(scope="module")
def GetWithdrawalsForParty(grpc_stub_trd_data):
    def _GetWithdrawalsForParty(partyId=None):
        request = trd.WithdrawalsRequest(party_id=conftest.walletsPubKeys[partyId])
        response = grpc_stub_trd_data.Withdrawals(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            # print(jsons)
            return jsons
        else:
            assert False, "Unable to submit Withdrawals request for the party"

    return _GetWithdrawalsForParty


@pytest.fixture(scope="module")
def DepositAsset(grpc_stub_trd, GetPartyAccountBal, wallet_create_auth):
    def _DepositAsset(
        tDict=None,
        partyId=None,
        pubKey=None,
        assetId=None,
        amount=None,
        invalidDeposit=None,
    ):

        start = time.time()
        if tDict:
            for trdr, pkey in tDict.items():
                LOGGER.info('Minting party=%s' % pkey)

                start_minting = time.time()
                while time.time() - start_minting < conftest.max_wait:
                    response = FaucetClient().mint(
                        pubKey=pkey, asset=assetId, amount=amount
                    )
                    LOGGER.info("Minting response.status_code %s" % response.status_code)
                    if response.status_code == 200:
                        break
                    else:
                        time.sleep(2)

                if str(response.text).rstrip("\n") != '{"success":true}':
                    assert False, f"Unable to deposit to faucet: {pkey}"
                conftest.walletsPubKeys[trdr] = pkey
            with ThreadPool(max_workers=len(tDict)) as executor:
                for trader in tDict.keys():
                    executor.submit(GetPartyAccountBal, trader, "General", assetId)
        else:
            while time.time() - start < conftest.max_wait:
                LOGGER.info('Minting party=%s' % pubKey)
                response = FaucetClient().mint(
                    pubKey=pubKey, asset=assetId, amount=amount
                )
                # print(response.text)
                LOGGER.info("Minting response.status_code %s" % response.status_code)
                if amount <= 0:
                    return response.text
                if invalidDeposit:
                    return str(response.text).rstrip("\n")
                if str(response.text).rstrip("\n") == '{"success":true}':
                    depOk = True
                    if depOk:
                        conftest.walletsPubKeys[partyId] = pubKey
                        i = 0
                        accBal = amount + 1
                        # accBal = int(GetPartyAccountBal(partyId, "General", assetId))
                        while accBal != amount:
                            accBal = int(GetPartyAccountBal(partyId, "General", assetId) or 0)
                            print(i, accBal)
                            if accBal >= int(amount):
                                break
                            i += 1
                            if i > 10:
                                assert False, (
                                    f"Gen Acc. bal for: {pubKey} = {accBal} "
                                    f"Expected: {amount}"
                                )
                            time.sleep(2)
                            LOGGER.info("Party %s balance %s" % (pubKey, accBal))
                        break
                    else:
                        assert False, f"Deposit asset: {assetId} failed {str(response.text)}"
                else:
                    print("Faucet deposit builtin asset failed...retrying")
                time.sleep(2)
        # depOk = False
        # i = 0
        # while time.time() - start < conftest.max_wait:
        #     response = FaucetClient().deposit(pubKey=pubKey,
        #                                       asset=assetId,
        #                                       amount=amount)
        #     if amount <= 0:
        #         return response
        #     if invalidDeposit:
        #         return str(response).rstrip('\n')
        #     if str(response).rstrip('\n') == '{"success":true}':
        #         depOk = True
        #         break
        #     else:
        #         print("Deposit Attempt: {}, Response: {}".format(
        #             i, str(response).rstrip('\n')))
        #         i += 1
        #     time.sleep(2)
        # if depOk:
        #     time.sleep(2)
        #     conftest.walletsPubKeys[partyId] = pubKey
        #     assert GetPartyAccountBal(
        #         partyId, 'General', assetId) is not None
        # else:
        #     assert False, "Unable to deposit asset using faucet"

    return _DepositAsset


@pytest.fixture(scope="module")
def WithdrawAsset(grpc_stub_trd, GetPartyAccountBal, wallet_sign_submit_txn_v2):
    def _WithdrawAsset(trader=None, assetId=None, amount=None, invalidWithdraw=None, erc20_address="0xb8e34B54399348ea8bA32016E2882BD1b2356C87"):
        withdraw = cmd.WithdrawSubmission()
        if assetId:
            withdraw.asset = assetId
        if amount:
            withdraw.amount = str(amount)
        withdraw.ext.erc20.receiver_address = (
            erc20_address
        )

        req = {
            'withdrawSubmission': MessageToDict(withdraw, including_default_value_fields=True)
        }
        wallet_sign_submit_txn_v2(trader, req)

        if invalidWithdraw:
            return
        time.sleep(2)
        assert GetPartyAccountBal(trader, "General", assetId) is not None

    return _WithdrawAsset


@pytest.fixture(scope="module")
def ExceptionWithdrawAsset(grpc_stub_trd, wallet_sign_submit_txn_v2):
    def _ExceptionWithdrawAsset(trader=None, assetId=None, amount=None, errMsg=None):

        request = cmd.WithdrawSubmission()

        # request = trd.PrepareWithdrawRequest(withdraw=cmd.WithdrawSubmission())
        if assetId:
            request.asset = assetId
        if amount:
            try:
                request.amount = str(amount)
            except ValueError as e:
                return str(e)
        req = {
            'withdrawSubmission': MessageToDict(request, including_default_value_fields=True)
        }
        resp = wallet_sign_submit_txn_v2(trader, req)
        try:
            return json.dumps(resp["errors"])
        except KeyError as e:
            return resp

    return _ExceptionWithdrawAsset


@pytest.fixture(scope="module")
def GetRandomBuiltInAssetId(grpc_stub_trd_data):
    def _GetRandomBuiltInAssetId():
        request = trd.AssetsRequest()
        response = grpc_stub_trd_data.Assets(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        i = 0
        while i <= 10:
            ri = random.randint(0, len(jsons.get("assets")) - 1)
            if "assets" in jsons:
                if "builtinAsset" in jsons["assets"][ri]["details"]:
                    return jsons["assets"][ri]["id"]
            else:
                assert False, "Unable to get list of Vega Assets"
            i += 1
        return None

    return _GetRandomBuiltInAssetId


@pytest.fixture(scope="module")
def GetRandomERC20AssetId(grpc_stub_trd_data):
    def _GetRandomERC20AssetId():
        request = trd.AssetsRequest()
        response = grpc_stub_trd_data.Assets(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        erc20Assets = [x for x in jsons.get("assets") if "erc20" in x["details"]]
        if len(erc20Assets) < 0:
            assert False, "No ERC20 assets"
        ri = random.randint(0, len(erc20Assets))
        if ri == 1 and len(erc20Assets) == 1:
            ri = 0
        return erc20Assets[ri]["id"]

    return _GetRandomERC20AssetId


@pytest.fixture(scope="module")
def GetERC20AssetId(grpc_stub_trd_data):
    def _GetERC20AssetId(symbol=None):
        request = trd.AssetsRequest()
        response = grpc_stub_trd_data.Assets(request)
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        erc20Asset = [
            x
            for x in jsons.get("assets")
            # if "erc20" in x["details"] and x["symbol"] == symbol
            if x['details']['symbol'] == symbol and "erc20" in x.get("details", {})
        ]
        if len(erc20Asset) < 0:
            assert False, f"No ERC20 asset with symbol: {symbol}"
        print(erc20Asset[0])
        return erc20Asset[0]["id"]

    return _GetERC20AssetId

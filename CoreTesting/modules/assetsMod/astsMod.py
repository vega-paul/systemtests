from concurrent.futures import ThreadPoolExecutor as ThreadPool
import json
import logging
import random
import time

from google.protobuf.json_format import MessageToDict, MessageToJson
import pytest
import requests

from CoreTesting import conftest
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from vegaapiclient.generated.vega.commands.v1 import commands as cmd
from settings import BASE_URL


LOGGER = logging.getLogger(__name__)


def faucet_mint(key: str, asset: str, amount: str) -> requests.Response:
    faucet_url = BASE_URL["faucetserver"]
    req = {"amount": str(amount), "asset": asset, "party": key}
    LOGGER.info(f"Minting asset request {req}")
    retries = 0
    while retries < conftest.max_mint_retry:
        response = requests.post(f"{faucet_url}/api/v1/mint", json=req)
        if response.status_code != 200:
            LOGGER.info(f"Minting unsuccessful {faucet_url} {req} {response.status_code} {response.text}")
            retries += 1
            time.sleep(3)
        else:
            return response




@pytest.fixture(scope="module")
def GetDepositsForParty(grpc_stub_trd_data, context):
    def _GetDepositsForParty(partyId=None):
        request = trd.DepositsRequest(
            party_id=context["walletsPubKeys"][partyId]
        )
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
def GetWithdrawalsForParty(grpc_stub_trd_data, context):
    def _GetWithdrawalsForParty(partyId=None):
        request = trd.WithdrawalsRequest(
            party_id=context["walletsPubKeys"][partyId]
        )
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


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def DepositAsset(grpc_stub_trd, GetPartyAccountBal, wallet_create_auth, context):
    async def _DepositAsset(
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
                LOGGER.info("Minting party=%s" % pkey)

                start_minting = time.time()
                while time.time() - start_minting < conftest.max_wait:
                    response = faucet_mint(pkey, assetId, amount)
                    LOGGER.info(f"Minting response {response.status_code} {response.content}")
                    if response.status_code == 200:
                        break
                    else:
                        time.sleep(2)
                try:
                    success = response.json()["success"]
                    assert (
                        success
                    ), f"Unable to mint from faucet: {pkey} {response.text}"
                    context["walletsPubKeys"][trdr] = pkey
                except KeyError:
                   assert False, f"Unable to get response success status from faucet: {pkey}"
            # with ThreadPool(max_workers=len(tDict)) as executor:
            #     for trader in tDict.keys():
            #         executor.submit(
            #             GetPartyAccountBal, trader, "General", assetId
            #         )
        else:
            while time.time() - start < conftest.max_wait:
                LOGGER.info("Minting party=%s" % pubKey)
                response = faucet_mint(pubKey, assetId, str(amount))
                try:
                    LOGGER.info(
                        "Minting response.status_code %s" % response.status_code
                    )
                except Exception:
                    return False

                if invalidDeposit:
                    return str(response.text).rstrip("\n")
                if str(response.text).rstrip("\n") == '{"success":true}':
                    depOk = True
                    if depOk:
                        context["walletsPubKeys"][partyId] = pubKey
                        i = 0
                        accBal = amount + 1
                        # accBal = int(
                        #     GetPartyAccountBal(partyId, "General", assetId)
                        # )
                        while accBal != amount:
                            accBal = int(
                                GetPartyAccountBal(partyId, "General", assetId)
                                or 0
                            )
                            LOGGER.debug(i, accBal)
                            if accBal >= int(amount):
                                break
                            i += 1
                            if i > 120:
                                assert False, (
                                    f"Gen Acc. bal for: {pubKey} = {accBal} "
                                    f"Expected: {amount}"
                                )
                            time.sleep(1)
                            LOGGER.info(
                                "Party %s balance %s" % (pubKey, accBal)
                            )
                        LOGGER.info(
                            "Party %s final checked balance %s" % (pubKey, accBal)
                        )
                        break
                    else:
                        assert (
                            False
                        ), f"Deposit asset: {assetId} failed {response.text}"
                else:
                    print("Faucet deposit builtin asset failed...retrying")

                time.sleep(1)


    return _DepositAsset


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def WithdrawAsset(
    grpc_stub_trd, GetPartyAccountBal, wallet_sign_submit_txn_v2
):
    async def _WithdrawAsset(
        trader=None,
        assetId=None,
        amount=None,
        invalidWithdraw=None,
        erc20_address="0xb8e34B54399348ea8bA32016E2882BD1b2356C87",
    ):
        withdraw = cmd.WithdrawSubmission()
        if assetId:
            withdraw.asset = assetId
        if amount:
            withdraw.amount = str(amount)
        withdraw.ext.erc20.receiver_address = erc20_address
        req = {
            "withdrawSubmission": MessageToDict(
                withdraw, including_default_value_fields=True
            )
        }
        err = wallet_sign_submit_txn_v2(trader, req)
        LOGGER.info("Submitted WithdrawAsset:%s amount:%s err:%s" % (assetId, amount, err))

        if invalidWithdraw:
            return
        assert GetPartyAccountBal(trader, "General", assetId) is not None

    return _WithdrawAsset


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def ExceptionWithdrawAsset(grpc_stub_trd, wallet_sign_submit_txn_v2):
    async def _ExceptionWithdrawAsset(
        trader=None, assetId=None, amount=None, errMsg=None
    ):

        request = cmd.WithdrawSubmission()

        # request = trd.PrepareWithdrawRequest(
        #     withdraw=cmd.WithdrawSubmission(),
        # )
        if assetId:
            request.asset = assetId
        if amount:
            try:
                request.amount = str(amount)
            except ValueError as e:
                return str(e)
        req = {
            "withdrawSubmission": MessageToDict(
                request, including_default_value_fields=True
            )
        }
        resp = wallet_sign_submit_txn_v2(trader, req)
        try:
            return json.dumps(resp["errors"])
        except KeyError:
            return resp

    return _ExceptionWithdrawAsset


@pytest.fixture(scope="module")
def GetRandomBuiltInAssetId(grpc_stub_trd_data):
    def _GetRandomBuiltInAssetId():
        request = trd.AssetsRequest()
        response = grpc_stub_trd_data.Assets(request)
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True)
        )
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
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True)
        )
        erc20Assets = [
            x for x in jsons.get("assets") if "erc20" in x["details"]
        ]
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
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True)
        )
        erc20Asset = [
            x
            for x in jsons.get("assets")
            # if "erc20" in x["details"] and x["symbol"] == symbol
            if x["details"]["symbol"] == symbol
            and "erc20" in x.get("details", {})
        ]
        if len(erc20Asset) < 0:
            assert False, f"No ERC20 asset with symbol: {symbol}"
        print(erc20Asset[0])
        return erc20Asset[0]["id"]

    return _GetERC20AssetId
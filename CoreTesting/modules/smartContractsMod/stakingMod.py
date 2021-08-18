import pytest
import requests
import json
import time
import os
import nest_asyncio
import asyncio
nest_asyncio.apply()

from CoreTesting import conftest
from web3 import Web3, HTTPProvider
w3 = Web3(HTTPProvider("http://localhost:1545"))


class ContractsClient(object):
    def __init__(self, url: str):
        self.url = url
        self._httpsession = requests.Session()

    def getAddresses(self, contract: str) -> str:
        """
        Retrieve contract addresses
        """
        url = "{}/data/files/addresses.json".format(self.url)
        r = self._httpsession.get(url)
        if r.status_code != 200:
            assert False, "Unable to retrieve contract addresses"
        return json.loads(r.text)[contract]

    def getContractABI(self, contract):
        """
        # Retrieve contract ABI
        # """
        root_dir = os.path.dirname(os.path.abspath(__file__))   # <-- absolute dir the script is in
        rel_path = contract
        abs_file_path = os.path.join(root_dir, rel_path)
        f = open(abs_file_path, )
        data = json.load(f)
        return data

        # url = "{}/data/files/addresses.json".format(self.url)
        # url = contract + ".json".format(self.url)
        # r = self._httpsession.get(url)
        # if r.status_code != 200:
        #     assert False, "Unable to retrieve contract ABI " + contract + ".json"
        # return r.text

# @pytest.fixture(scope="module")
# def staking_subscribe_req(grpc_stub_trd_data):
#     def _staking_subscribe_req(market, pubKey):
#         staking_sub_req = trd.StakingSubscribeRequest(party_id=pubKey)
#         stk_subs = grpc_stub_trd_data.OrdersSubscribe(staking_sub_req, timeout=100)
#         return stk_subs
#
#     return _staking_subscribe_req


def web3_instance(contract_address, contract_abi):
    client = ContractsClient(conftest.ENVS[conftest.ENV]["smartcontracts"])
    _address = client.getAddresses(contract=contract_address)
    _abi = client.getContractABI(contract=contract_abi)
    _address_checksum = Web3.toChecksumAddress(_address)
    instance = w3.eth.contract(_address_checksum, abi=_abi)
    return instance, _address_checksum


@pytest.fixture(scope="module")
def ECR20Deposit(mintToken, approveTransaction, depositAssetToWallet, getTokenWalletBalance):

    @pytest.mark.asyncio
    async def _ECR20Deposit(
            bridge_contract,
            token_contract,
            wallet_public_key
    ):

        token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])
        bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1] )

        accounts = w3.eth.get_accounts()

        # Get balance of account [0] wallet created by ganache
        token_balance = getTokenWalletBalance(token_instance, accounts)
        if token_balance == 0:
            #  minting tokens into local wallet
            mintToken(token_instance, accounts[0])
            updated_token_balance = getTokenWalletBalance(token_instance, accounts)
            assert updated_token_balance > token_balance, "Token balance has not been increased via mint"

        # get new balance of from on chain token wallet
        updated_token_balance = getTokenWalletBalance(token_instance, accounts)

        # use token contract to approve the bridge to spend
        approveTransaction(token_instance, bridge_contract_address, updated_token_balance, accounts)

        # use bridge contract instance to deposit tokens

        deposit_receipt = depositAssetToWallet(bridge_instance, token_address_checksum, updated_token_balance, wallet_public_key, accounts)

        # check final balance on token instance for from account
        final_token_balance = getTokenWalletBalance(token_instance, accounts)
        logs = bridge_instance.events.Asset_Deposited().processReceipt(deposit_receipt)
        logs_args = logs[0].get("args")
        asset_source = logs_args["asset_source"]
        from_user_address = logs_args["user_address"]
        to_vega_public_key = bytearray(logs[0].get("args")["vega_public_key"]).hex()

        assert final_token_balance == token_balance, "Account token balance has not been reduced"
        return asset_source, from_user_address, to_vega_public_key
    return _ECR20Deposit


@pytest.fixture(scope="module")
def mintToken():
    def _mintToken(token_instance, originator_wallet):
        balance = token_instance.functions.balanceOf(originator_wallet).call()
        if balance == 0:
            #  minting tokens into onchain wallet
            txn_hash = token_instance.functions.faucet().transact({'from': originator_wallet})
            txn_receipt = None
            count = 0
            while txn_receipt is None and (count < 30):
                try:
                    txn_receipt = w3.eth.getTransactionReceipt(txn_hash)
                except:
                    continue
                time.sleep(3)

    return _mintToken


@pytest.fixture(scope="module")
def approveTransaction():
    def _approveTransaction(token_instance, bridge_contract_address, new_balance, accounts):
        approve_hash = token_instance.functions.approve(bridge_contract_address, new_balance).transact(
            {'from': accounts[0]})
        approve_receipt = None
        count = 0
        while approve_receipt is None and (count < 30):
            try:
                approve_receipt = w3.eth.getTransactionReceipt(approve_hash)
            except:
                continue
            time.sleep(1)
    return _approveTransaction


@pytest.fixture(scope="module")
def depositAssetToWallet():
    def _depositAssetToWallet(bridge_instance, token_address_checksum, new_balance, wallet_public_key, accounts):
        txn_hash = bridge_instance.functions.deposit_asset(token_address_checksum, new_balance, wallet_public_key).transact(
            {'from': accounts[0]})
        deposit_receipt_status = 0
        count = 0
        while deposit_receipt_status is 0 and (count < 30):
            try:
                deposit_receipt = w3.eth.getTransactionReceipt(txn_hash)
                deposit_receipt_status = deposit_receipt.status
                print(deposit_receipt_status)
            except:
                continue
            time.sleep(3)
        return deposit_receipt
    return _depositAssetToWallet


@pytest.fixture(scope="module")
def getTokenWalletBalance():
    def _getTokenWalletBalance(token_instance, accounts):
        balance = token_instance.functions.balanceOf(accounts[0]).call()
        return balance
    return _getTokenWalletBalance


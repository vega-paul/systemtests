import pytest
import requests
import json
import grpc
import time
import os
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
def ECR20Deposit():
    def _ECR20Deposit(
            bridge_contract,
            token_contract,
            trader_public_key
    ):

        token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])
        bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1] )

        # Get balance of account [0] wallet created by ganache
        accounts = w3.eth.get_accounts()
        balance = token_instance.functions.balanceOf(accounts[0]).call()
        if balance > 0:
            #  minting tokens into local wallet
            r = token_instance.functions.faucet().transact({'from': accounts[0]})
            time.sleep(2)
            # replace sleep with loop/try catch on receitp content
            result = w3.eth.getTransactionReceipt(r)

        # get balance of from account
        new_balance = token_instance.functions.balanceOf(accounts[0]).call()

        # use token contract to approve the bridge to spend

        ar = token_instance.functions.approve(bridge_contract_address, new_balance).transact({'from': accounts[0]})
        time.sleep(2)

        # use bridge contract instance to deposit tokens
        dr = bridge_instance.functions.deposit_asset(token_address_checksum,new_balance, trader_public_key).transact({'from': accounts[0]})
        time.sleep(2)
        deposit_receipt = w3.eth.getTransactionReceipt(dr)

        # check final balance on token instance for from account
        final_balance = token_instance.functions.balanceOf(accounts[0]).call()
        logs = bridge_instance.events.Asset_Deposited().processReceipt(deposit_receipt)
        logs_args = logs[0].get("args")
        asset_source = logs_args["asset_source"]
        from_user_address = logs_args["user_address"]
        to_vega_public_key = bytearray(logs[0].get("args")["vega_public_key"]).hex()

    return _ECR20Deposit



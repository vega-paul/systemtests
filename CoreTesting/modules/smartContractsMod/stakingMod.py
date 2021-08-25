import pytest
import requests
import json
import time
import os
import nest_asyncio
import asyncio
import eth_abi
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
def ECR20Deposit(mintToken, approveTransaction, depositAssetToWallet, getTokenWalletBalance, getVegaAssetId):

    @pytest.mark.asyncio
    async def _ECR20Deposit(
            bridge_contract,
            token_contract,
            wallet_public_key
    ):

        token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])
        bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1] )

        asset_id = getVegaAssetId(bridge_instance, token_address_checksum)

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

        deposit_receipt, txn_hash = depositAssetToWallet(bridge_instance, token_address_checksum, updated_token_balance, wallet_public_key, accounts)

        # check final balance on token instance for from account
        final_token_balance = getTokenWalletBalance(token_instance, accounts)
        logs = bridge_instance.events.Asset_Deposited().processReceipt(deposit_receipt)
        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        log_dict['txn_hash'] = bytearray(txn_hash).hex()
        log_dict["asset_id"] = asset_id
        # asset_source = logs_args["asset_source"]
        # from_user_address = logs_args["user_address"]
        # to_vega_public_key = bytearray(logs[0].get("args")["vega_public_key"]).hex()

        assert final_token_balance == token_balance, "Account token balance has not been reduced"
        return log_dict
    return _ECR20Deposit


@pytest.fixture(scope="module")
def ECR20Withdrawal(approveTransaction,
                    withdrawAssetToBridge,
                    getTokenWalletBalance,
                    getVegaAssetId):

    @pytest.mark.asyncio
    async def _ECR20Withdrawal(
            bridge_contract,
            token_contract,
            wallet_public_key,
            response_ecr20_vega
    ):

        token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])
        bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1] )

        asset_id = getVegaAssetId(bridge_instance, token_address_checksum)

        accounts = w3.eth.get_accounts()

        # Get balance of account [0] wallet created by ganache
        token_balance = getTokenWalletBalance(token_instance, accounts)
             # get new balance of from on chain token wallet

        # use token contract to approve the bridge to spend
        approveTransaction(token_instance, bridge_contract_address, token_balance, accounts)

        # use bridge contract instance to deposit tokens

        # function
        # withdraw_asset(address
        # asset_source, uint256
        # amount, uint256
        # expiry, address
        # target, uint256
        # nonce, bytes
        # memory
        # signatures) public
        # override
        # {
        #     require(expiry > block.timestamp, "withdrawal has expired");
        # bytes
        # memory
        # message = abi.encode(asset_source, amount, expiry, target, nonce, 'withdraw_asset');
        # require(MultisigControl(multisig_control_address).verify_signatures(signatures, message, nonce),
        #         "bad signatures");
        # require(ERC20_Asset_Pool(erc20_asset_pool_address).withdraw(asset_source, target, amount),
        #         "token didn't transfer, rejected by asset pool.");

        # withdraw_receipt, txn_hash = withdrawAssetToBridge(bridge_instance, token_address_checksum, token_balance, wallet_public_key, accounts)

        withdraw_receipt, txn_hash = withdrawAssetToBridge(
            bridge_instance=bridge_instance,
            accounts=accounts,
            #     token_address_checksum,
            #     new_balance,
            #     wallet_public_key,
            #     accounts,
            address=token_address_checksum,
            asset_source=response_ecr20_vega.asset_source,
            amount=response_ecr20_vega.amount,
            expiry=response_ecr20_vega.expiry,
            target=accounts[0],
            nonce=response_ecr20_vega.nonce,
            signatures=response_ecr20_vega.signatures)


        # check final balance on token instance for from account
        final_token_balance = getTokenWalletBalance(token_instance, accounts)
        logs = bridge_instance.events.Asset_Withdrawn().processReceipt(withdraw_receipt)
        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        log_dict['txn_hash'] = bytearray(txn_hash).hex()
        log_dict["asset_id"] = asset_id
        # asset_source = logs_args["asset_source"]
        # from_user_address = logs_args["user_address"]
        # to_vega_public_key = bytearray(logs[0].get("args")["vega_public_key"]).hex()

        assert final_token_balance == token_balance, "Account token balance has not been reduced"
        return log_dict
    return _ECR20Withdrawal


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
            time.sleep(1)
        return deposit_receipt, txn_hash
    return _depositAssetToWallet


@pytest.fixture(scope="module")
def withdrawAssetToBridge():
    def _withdrawAssetToBridge(
            bridge_instance,
            # token_address_checksum,
            # new_balance,
            # wallet_public_key,
            accounts,
            address,
            asset_source,
            amount,
            expiry,
            target,
            nonce,
            signatures):
        # ['withdraw_asset(address,uint256,uint256,address,uint256,bytes)']
        u256_amount = '0x' + eth_abi.encode_single("uint256", int(amount)).hex()
        u256_expiry = '0x' + eth_abi.encode_single("uint256", int(expiry)).hex()
        u256_nonce = '0x' + eth_abi.encode_single("uint256", int(nonce)).hex()
        asset_source_address = Web3.toChecksumAddress(asset_source)
        eth_target_address = Web3.toChecksumAddress(target)
        bytes_signature = signatures
        txn_hash = bridge_instance.functions.withdraw_asset(
            address,
            int(amount),
            int(expiry),
            eth_target_address,
            int(nonce),
            bytes_signature).transact({'from': accounts[0]})

        withdrawal_receipt_status = 0
        count = 0
        while withdrawal_receipt_status is 0 and (count < 30):
            try:
                withdrawal_receipt = w3.eth.getTransactionReceipt(txn_hash)
                withdrawal_receipt_status = withdrawal_receipt.status
                print(withdrawal_receipt_status)
            except:
                continue
            time.sleep(1)
        return withdrawal_receipt, txn_hash
    return _withdrawAssetToBridge


@pytest.fixture(scope="module")
def getTokenWalletBalance():
    def _getTokenWalletBalance(token_instance, accounts):
        balance = token_instance.functions.balanceOf(accounts[0]).call()
        return balance
    return _getTokenWalletBalance


@pytest.fixture(scope="module")
def getVegaAssetId():
    def _getVegaAssetID(bridge_instance, asset_source):
        asset_id = bridge_instance.functions.get_vega_asset_id(asset_source).call()
        return asset_id
    return _getVegaAssetID


@pytest.fixture(scope="module")
def ContractEventStreamCheck():
    def _ContractEventStreamCheck( ebus_events, objectref, field_dict):

        found_event = False
        match_event = None
        print(field_dict)
        for event in ebus_events:
            event_property = getattr(event, objectref)

            field_mismatch = False
            for key, value in field_dict.items():
                if str(getattr(event_property, key)) != value:
                    field_mismatch = True
                    break
            if not field_mismatch:
                found_event = True
                match_event = event
                break

            print(event)
        return found_event, match_event


    return _ContractEventStreamCheck

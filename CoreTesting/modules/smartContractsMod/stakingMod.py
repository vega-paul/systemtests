import random

import pytest
import requests
import json
import time
import os
import nest_asyncio
import asyncio
import eth_abi
import pytest_bdd

nest_asyncio.apply()

from google.protobuf.empty_pb2 import Empty
from web3 import Web3, HTTPProvider
from google.protobuf.json_format import MessageToDict
from proto.vega.commands import commands as cmd
from CoreTesting import conftest, exceptionHandler
from google.protobuf.json_format import MessageToJson
import json
import grpc

w3 = Web3(HTTPProvider("http://localhost:1545"))


def web3_instance(contract_address, contract_abi):
    client = ContractsClient(conftest.ENVS[conftest.ENV]["smartcontracts"])
    _address = client.getAddresses(contract=contract_address)
    _abi = client.getContractABI(contract=contract_abi)
    _address_checksum = Web3.toChecksumAddress(_address)
    instance = w3.eth.contract(_address_checksum, abi=_abi)
    return instance, _address_checksum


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
        root_dir = os.path.dirname(os.path.abspath(__file__))  # <-- absolute dir the script is in
        rel_path = contract
        abs_file_path = os.path.join(root_dir, rel_path)
        f = open(abs_file_path, )
        data = json.load(f)
        return data

        # all_eth_accounts = w3.eth.get_accounts()


@pytest.fixture(scope="module")
def ERC20Deposit(mintToken, approveTransaction, depositAssetToWallet, getTokenWalletBalance, getVegaAssetId):
    @pytest.mark.asyncio
    async def _ERC20Deposit(
            w3,
            bridge_contract,
            token_contract,
            wallet_public_key,
            eth_account
    ):
        token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])
        bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])

        asset_id = getVegaAssetId(bridge_instance, token_address_checksum)

        # Get balance of account [0] wallet created by ganache
        original_token_balance = await getTokenWalletBalance(token_instance, eth_account)
        if original_token_balance == 0:
            #  minting tokens into local wallet
            mintToken(token_instance, eth_account)
            updated_token_balance = await getTokenWalletBalance(token_instance, eth_account)
            assert updated_token_balance > original_token_balance, "Token balance has not been increased via mint"

        # get new balance of from on chain token wallet
        updated_token_balance = await getTokenWalletBalance(token_instance, eth_account)

        # use token contract to approve the bridge to spend
        await approveTransaction(token_instance, bridge_contract_address, updated_token_balance, eth_account)

        # use bridge contract instance to deposit tokens

        deposit_receipt, txn_hash = depositAssetToWallet(bridge_instance, token_address_checksum, updated_token_balance,
                                                         wallet_public_key, eth_account)

        # check final balance on token instance for from account
        final_token_balance = await getTokenWalletBalance(token_instance, eth_account)
        logs = bridge_instance.events.Asset_Deposited().processReceipt(deposit_receipt)
        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        log_dict['txn_hash'] = bytearray(txn_hash).hex()
        log_dict["asset_id"] = asset_id

        assert final_token_balance < updated_token_balance, "Account token balance has not been reduced"
        return log_dict

    return _ERC20Deposit


# @pytest.fixture(scope="module")
# def ERC20TransferStake(mintToken, approveTransaction, stakingBridgeBalance, getTokenWalletBalance,
#                        ERC20Stake, transferStake):
#     @pytest.mark.asyncio
#     async def _ERC20TransferStake(
#             bridge_contract,
#             token_contract,
#             from_eth_address,
#             to_eth_address,
#             wallet_public_key,
#             w3=Web3(HTTPProvider("http://localhost:1545"))):
#         bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])
#         token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])
#
#         eth_accounts = w3.eth.get_accounts()
#
#         check_stakingBridge_from_balance = stakingBridgeBalance(bridge_instance, from_eth_address,
#                                                                 vega_pub_key=wallet_public_key)
#
#         if check_stakingBridge_from_balance == 0:
#             staked_logs = await ERC20Stake(bridge_contract,
#                                            token_contract,
#                                            wallet_public_key,
#                                            from_eth_address)
#
#         from_bridge_acccount_balance_pre_transfer = stakingBridgeBalance(bridge_instance, from_eth_address,
#                                                                          vega_pub_key=wallet_public_key)
#         assert from_bridge_acccount_balance_pre_transfer > 0, "We had to stake some tokens to transfer but the staking balance is still zero"
#
#         # approveTransaction(token_instance, bridge_contract_address, amount_to_stake, eth_accounts)
#
#         to_bridge_account_balance_pre_transfer = stakingBridgeBalance(bridge_instance, to_eth_address,
#                                                                       vega_pub_key=wallet_public_key)
#
#         stake_receipt, txn_hash = transferStake(bridge_instance,
#                                                 from_bridge_acccount_balance_pre_transfer,
#                                                 wallet_public_key,
#                                                 from_eth_address,
#                                                 to_eth_address)
#
#         from_bridge_account_post_balance = stakingBridgeBalance(bridge_instance, from_eth_address,
#                                                                 vega_pub_key=wallet_public_key)
#
#         to_bridge_account_post_balance = stakingBridgeBalance(bridge_instance, to_eth_address,
#                                                               vega_pub_key=wallet_public_key)
#
#         assert from_bridge_acccount_balance_pre_transfer > from_bridge_account_post_balance, "source balance not reduced after transfer"
#         assert to_bridge_account_post_balance > to_bridge_account_balance_pre_transfer, "target balance not increased after transfer"
#
#         logs = bridge_instance.events.Stake_Transferred().processReceipt(stake_receipt)
#         logs_args = logs[0].get("args")
#         log_dict = dict(logs_args)
#         log_dict['txn_hash'] = bytearray(txn_hash).hex()
#         log_dict["vega_public_key"] = bytearray(log_dict["vega_public_key"]).hex()
#
#         return log_dict
#
#     return _ERC20TransferStake

#
# @pytest.fixture(scope="module")
# def ERC20Stake(mintToken, getVegaAssetId, approveTransaction, stakingBridgeBalance, getTokenWalletBalance,
#                stakeAssetToStakingBridge):
#     @pytest.mark.asyncio
#     async def _ERC20Stake(
#             bridge_contract,
#             token_contract,
#             wallet_public_key,
#             target_account):
#         bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])
#         token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])
#
#         # asset_id = getVegaAssetId(bridge_instance, token_address_checksum)
#         # eth_accounts = w3.eth.get_accounts()
#
#         # Get balance of account [0] wallet created by ganache
#         old_staking_balance = await getTokenWalletBalance(token_instance, target_account)
#         mintToken(token_instance, target_account)
#
#         amount_to_stake = await getTokenWalletBalance(token_instance, target_account)
#         assert amount_to_stake > 0, "Pre Stake Minting did not provide a positive wallet balance"
#
#         approveTransaction(token_instance, bridge_contract_address, amount_to_stake, target_account)
#
#         prestake_stakingBridge_balance = stakingBridgeBalance(bridge_instance, target_account,
#                                                               vega_pub_key=wallet_public_key)
#
#         stake_receipt, txn_hash = stakeAssetToStakingBridge(bridge_instance,
#                                                             amount_to_stake,
#                                                             wallet_public_key,
#                                                             target_account)
#
#         final_wallet_token_balance = await getTokenWalletBalance(token_instance, target_account)
#         assert final_wallet_token_balance == 0, "Staking token did not reduce balance to zero"
#
#         poststake_bridge_balance = stakingBridgeBalance(bridge_instance, target_account,
#                                                         vega_pub_key=wallet_public_key)
#         assert poststake_bridge_balance == prestake_stakingBridge_balance + amount_to_stake, "Bridge balance mismatch"
#
#         logs = bridge_instance.events.Stake_Deposited().processReceipt(stake_receipt)
#         logs_args = logs[0].get("args")
#         log_dict = dict(logs_args)
#         log_dict['txn_hash'] = bytearray(txn_hash).hex()
#         log_dict["vega_public_key"] = bytearray(log_dict["vega_public_key"]).hex()
#
#         return log_dict, amount_to_stake
#
#     return _ERC20Stake


@pytest.fixture(scope="module")
def ERC20Withdrawal(approveTransaction,
                    withdrawAssetToBridge,
                    getTokenWalletBalance,
                    getVegaAssetId):
    @pytest.mark.asyncio
    async def _ERC20Withdrawal(
            bridge_contract,
            token_contract,
            wallet_public_key,
            response_ERC20_vega,
            eth_account,
            w3
    ):
        token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])
        bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])

        asset_id = getVegaAssetId(bridge_instance, token_address_checksum)

        # eth_accounts = w3.eth.get_accounts()

        # Get balance of account [0] wallet created by ganache
        token_balance = await getTokenWalletBalance(token_instance, eth_account)
        # get new balance of from on chain token wallet

        # use token contract to approve the bridge to spend
        await approveTransaction(token_instance, bridge_contract_address, token_balance, eth_account)

        withdraw_receipt, txn_hash = withdrawAssetToBridge(
            bridge_instance=bridge_instance,
            eth_accounts=eth_account,
            address=token_address_checksum,
            asset_source=response_ERC20_vega.asset_source,
            amount=response_ERC20_vega.amount,
            expiry=response_ERC20_vega.expiry,
            target=eth_accounts[0],
            nonce=response_ERC20_vega.nonce,
            signatures=response_ERC20_vega.signatures)

        # check final balance on token instance for from account

        final_token_balance = await getTokenWalletBalance(token_instance, eth_account)
        logs = bridge_instance.events.Asset_Withdrawn().processReceipt(withdraw_receipt)
        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        log_dict['txn_hash'] = bytearray(txn_hash).hex()
        log_dict["asset_id"] = asset_id

        assert final_token_balance > token_balance, "Account token balance has not been increased due to withdrawal"
        return log_dict

    return _ERC20Withdrawal


@pytest.fixture(scope="module")
def mintToken():
    def _mintToken(tokens,
                   token_instance,
                   eth_wallet):

        # balance = token_instance.functions.balanceOf(eth_wallet).call()

        w3 = Web3(HTTPProvider("http://localhost:1545"))

        txn_hash = token_instance.functions.issue(eth_wallet, tokens).transact({'from': eth_wallet})

        # txn_hash = token_instance.functions.faucet().transact({'from': originator_wallet})
        txn_receipt = None
        count = 0
        while txn_receipt is None and (count < 5):
            try:
                count += 1
                txn_receipt = w3.eth.getTransactionReceipt(txn_hash)
            except:
                pass
            time.sleep(2)
        # time.sleep(2)
        assert txn_receipt is not None

    return _mintToken


@pytest.fixture(scope="module")
def approveTransaction():
    async def _approveTransaction(token_instance, bridge_contract_address, new_balance, target_account):

        w3 = Web3(HTTPProvider("http://localhost:1545"))

        approve_hash = token_instance.functions.approve(bridge_contract_address, new_balance).transact(
            {'from': target_account})
        approve_receipt = None
        count = 0
        while approve_receipt is None and (count < 5):
            try:
                count += 1
                approve_receipt = w3.eth.getTransactionReceipt(approve_hash)
            except:
                pass
            time.sleep(3)
        return approve_receipt

    return _approveTransaction


@pytest.fixture(scope="module")
def stakeAssetToStakingBridge():
    def _stakeAssetToStakingBridge(bridge_instance,
                                   staking_amt,
                                   wallet_public_key,
                                   target_account,
                                   ):
        """
              function stake(uint256 amount, bytes32 vega_public_key) public {
            require(IERC20(_staking_token).transferFrom(msg.sender, address(this), amount));
            stakes[msg.sender][vega_public_key] += amount;
            emit Stake_Deposited(msg.sender, amount, vega_public_key);
          }
        """
        txn_hash = bridge_instance.functions.stake(staking_amt, wallet_public_key).transact(
            {'from': target_account})

        w3 = Web3(HTTPProvider("http://localhost:1545"))

        stake_receipt_status = 0
        stake_receipt = None
        count = 0
        while stake_receipt_status == 0 and (count < 5):
            try:
                count += 1
                stake_receipt = w3.eth.getTransactionReceipt(txn_hash)
                stake_receipt_status = stake_receipt.status
                print(stake_receipt_status)
            except:
                pass
            time.sleep(3)
        assert stake_receipt is not None
        return stake_receipt, txn_hash

    return _stakeAssetToStakingBridge


@pytest.fixture(scope="module")
def removeStakeFromStakingBridge():
    def _removeStakeFromStakingBridge(bridge_instance,
                                      staking_amt,
                                      wallet_public_key,
                                      eth_account):
        """
  /// @notice This removes specified amount of stake of available to user
  /// @dev Emits Stake_Removed event if successful
  /// @param amount Amount of tokens to remove from staking
  /// @param vega_public_key Target Vega public key from which to deduct stake
  function remove_stake(uint256 amount, bytes32 vega_public_key) public {
    stakes[msg.sender][vega_public_key] -= amount;
    require(IERC20(_staking_token).transfer(msg.sender, amount));
    emit Stake_Removed(msg.sender, amount, vega_public_key);
  }
        """
        w3 = Web3(HTTPProvider("http://localhost:1545"))

        txn_hash = bridge_instance.functions.remove_stake(staking_amt, wallet_public_key).transact(
            {'from': eth_account})
        stake_receipt_status = 0
        count = 0
        while stake_receipt_status == 0 and (count < 5):
            try:
                stake_receipt = w3.eth.getTransactionReceipt(txn_hash)
                stake_receipt_status = stake_receipt.status
                print(stake_receipt_status)
            except:
                pass
            time.sleep(3)
        return stake_receipt, txn_hash

    return _removeStakeFromStakingBridge


@pytest.fixture(scope="module")
def depositAssetToWallet():
    def _depositAssetToWallet(bridge_instance, token_address_checksum, new_balance, wallet_public_key, eth_account,
                              w3=Web3(HTTPProvider("http://localhost:1545"))):
        txn_hash = bridge_instance.functions.deposit_asset(token_address_checksum, new_balance,
                                                           wallet_public_key).transact(
            {'from': eth_account})
        deposit_receipt_status = 0
        count = 0
        while deposit_receipt_status is 0 and (count < 5):
            try:
                deposit_receipt = w3.eth.getTransactionReceipt(txn_hash)
                deposit_receipt_status = deposit_receipt.status
                print(deposit_receipt_status)
            except:
                pass
            time.sleep(3)
        return deposit_receipt, txn_hash

    return _depositAssetToWallet


@pytest.fixture(scope="module")
def withdrawAssetToBridge():
    def _withdrawAssetToBridge(
            bridge_instance,
            eth_account,
            address,
            asset_source,
            amount,
            expiry,
            target,
            nonce,
            signatures,
            w3=Web3(HTTPProvider("http://localhost:1545"))):

        eth_target_address = Web3.toChecksumAddress(target)
        bytes_signature = signatures
        txn_hash = bridge_instance.functions.withdraw_asset(
            address,
            int(amount),
            int(expiry),
            eth_target_address,
            int(nonce),
            bytes_signature).transact({'from': eth_account})

        withdrawal_receipt_status = 0
        count = 0
        while withdrawal_receipt_status is 0 and (count < 5):
            try:
                withdrawal_receipt = w3.eth.getTransactionReceipt(txn_hash)
                withdrawal_receipt_status = withdrawal_receipt.status
                print(withdrawal_receipt_status)
            except:
                pass
            time.sleep(3)
        return withdrawal_receipt, txn_hash

    return _withdrawAssetToBridge


@pytest.fixture(scope="module")
def getTokenWalletBalance():
    async def _getTokenWalletBalance(token_instance, eth_account):
        """
          /// @dev This is IStake.total_staked
          /// @return total tokens staked on contract
          function total_staked() external override view returns (uint256) {
            return IERC20(_staking_token).balanceOf(address(this));
          }

        """
        balance = token_instance.functions.balanceOf(eth_account).call()
        return balance

    return _getTokenWalletBalance


@pytest.fixture(scope="module")
def stakingBridgeBalance():
    def _stakingBridgeBalance(bridge_instance, target_address, vega_pub_key):
        """
          /// @dev This is IStake.stake_balance
          /// @param target Target address to check
          /// @param vega_public_key Target vega public key to check
          /// @return the number of tokens staked for that address->vega_public_key pair
          function stake_balance(address target, bytes32 vega_public_key) external override view returns (uint256) {
            return  stakes[target][vega_public_key];
          }
        """
        balance = bridge_instance.functions.stake_balance(target_address, vega_pub_key).call()
        return balance

    return _stakingBridgeBalance


@pytest.fixture(scope="module")
def get_contract_deposit_trx_receipt():
    def _get_contract_deposit_trx_receipt(bridge_instance, receipt):
        return bridge_instance.events.Stake_Deposited().processReceipt(receipt)

    return _get_contract_deposit_trx_receipt


@pytest.fixture(scope="module")
def get_contract_withdrawal_trx_receipt():
    def _get_contract_withdrawal_trx_receipt(bridge_instance, receipt):
        return bridge_instance.events.Stake_Removed().processReceipt(receipt)

    return _get_contract_withdrawal_trx_receipt


@pytest.fixture(scope="module")
def getVegaAssetId():
    def _getVegaAssetID(bridge_instance, asset_source):
        asset_id = bridge_instance.functions.get_vega_asset_id(asset_source).call()
        return asset_id

    return _getVegaAssetID


@pytest.fixture(scope="module")
def ContractEventStreamCheck():
    def _ContractEventStreamCheck(ebus_events, objectref, field_dict):

        found_event = False
        match_event = None
        print(field_dict)
        for event in ebus_events:
            event_property = getattr(event, objectref)

            field_mismatch = False
            for key, value in field_dict.items():
                if str(getattr(event_property, key)).replace("\n", "") != value:
                    field_mismatch = True
                    break
            if not field_mismatch:
                found_event = True
                match_event = event
                break

            print(event)
        return found_event, match_event

    return _ContractEventStreamCheck


@pytest.fixture(scope="module")
def transferStake():
    def _transferStake(bridge_instance,
                       staking_amt,
                       wallet_public_key,
                       from_address,
                       to_address,
                       w3=Web3(HTTPProvider("http://localhost:1545"))):

        """
          /// @notice This transfers all stake from the sender's address to the "new_address"
          /// @dev Emits Stake_Transfered event if successful
          /// @param amount Stake amount to transfer
          /// @param new_address Target ETH address to recieve the stake
          /// @param vega_public_key Target Vega public key to be credited with the transfer
          function transfer_stake(uint256 amount, address new_address, bytes32 vega_public_key) public {
            stakes[msg.sender][vega_public_key] -= amount;
            stakes[new_address][vega_public_key] += amount;
            emit Stake_Transferred(msg.sender, amount, new_address, vega_public_key);
            }
        """
        txn_hash = bridge_instance.functions.transfer_stake(staking_amt, to_address, wallet_public_key).transact(
            {'from': from_address})
        stake_receipt_status = 0
        count = 0
        stake_receipt = None
        while stake_receipt_status == 0 and (count < 30):
            try:
                stake_receipt = w3.eth.getTransactionReceipt(txn_hash)
                stake_receipt_status = stake_receipt.status
                print(stake_receipt_status)
            except:
                pass
            time.sleep(1)
        return stake_receipt, txn_hash

    return _transferStake


#
# @pytest.fixture(scope="module")
# def w3():
#     def _w3():
#         return Web3(HTTPProvider("http://localhost:1545"))
#     return _w3
#


@pytest.fixture(scope="module")
def fix_web3_instance():
    def _fix_web3_instance(w3, contract_address, contract_abi):
        client = ContractsClient(conftest.ENVS[conftest.ENV]["smartcontracts"])
        _address = client.getAddresses(contract=contract_address)
        _abi = client.getContractABI(contract=contract_abi)
        _address_checksum = Web3.toChecksumAddress(_address)
        instance = w3.eth.contract(_address_checksum, abi=_abi)
        return instance, _address_checksum

    return _fix_web3_instance


@pytest.fixture(scope="module")
def w3():
    return Web3(HTTPProvider("http://localhost:1545"))


@pytest.fixture(scope="module")
def Delegate_Submission(wallet_sign_submit_txn_v2):
    def _Delegate_Submission(node_id,
                             trader,
                             amount):
        submission = cmd.DelegateSubmission(node_id=node_id, amount=amount)
        req = {
            'delegateSubmission': MessageToDict(submission, including_default_value_fields=True)
        }
        wallet_sign_submit_txn_v2(trader, req)

    return _Delegate_Submission


@pytest.fixture(scope='module')
def get_node_details(grpc_stub_trd_data):
    def _get_node_details(node=0):
        try:
            response = grpc_stub_trd_data.GetNodes(Empty())
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        assert response is not None
        node_details = json.loads(MessageToJson(response, including_default_value_fields=True))['nodes'][node]
        return node_details
    return _get_node_details


@pytest.fixture(scope='function')
def context():
    return {}


@pytest.fixture()
def random_token_amount(token_instance, w3):
    dps = token_instance.functions.decimals().call()
    tokens = random.getrandbits(20)
    return tokens


@pytest.fixture()
def event_stream(context):
    return context.get('ebus_evnts')


@pytest.fixture()
def bridge_instance(context):
    return context.get('web3_instances')['bridge'][0]


@pytest.fixture()
def token_instance(context):
    return context.get('web3_instances')['token'][0]


@pytest.fixture()
def bridge_checksum(context):
    return context.get('web3_instances')['bridge'][1]


@pytest.fixture()
def token_checksum(context):
    return context.get('web3_instances')['token'][1]


@pytest.fixture()
def w3(context):
    return context.get('web3_instances')['w3']


@pytest.fixture()
def the_wallet_public_key(context):
    return context.get('wallet_public_key')


@pytest.fixture()
def staked_amount(context):
    return context.get('staked_amount')


@pytest.fixture()
def eth_beginning_balance(context):
    return context.get('eth_beginning_balance')


@pytest.fixture()
def to_eth_account(context):
    return context.get("to_eth_account")


@pytest.fixture()
def from_eth_account(context):
    return context.get("from_eth_account")


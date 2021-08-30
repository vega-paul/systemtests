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

from CoreTesting import conftest
from web3 import Web3, HTTPProvider


def web3_instance(contract_address, contract_abi):
    w3 = Web3(HTTPProvider("http://localhost:1545"))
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


@pytest.fixture(scope="module")
def ERC20Deposit(mintToken, approveTransaction, depositAssetToWallet, getTokenWalletBalance, getVegaAssetId):
    @pytest.mark.asyncio
    async def _ERC20Deposit(
            bridge_contract,
            token_contract,
            wallet_public_key
    ):
        token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])
        bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])

        asset_id = getVegaAssetId(bridge_instance, token_address_checksum)

        eth_accounts = w3.eth.get_accounts()

        # Get balance of account [0] wallet created by ganache
        original_token_balance = getTokenWalletBalance(token_instance, eth_accounts[0])
        if original_token_balance == 0:
            #  minting tokens into local wallet
            mintToken(token_instance, eth_accounts[0])
            updated_token_balance = getTokenWalletBalance(token_instance, eth_accounts[0])
            assert updated_token_balance > original_token_balance, "Token balance has not been increased via mint"

        # get new balance of from on chain token wallet
        updated_token_balance = getTokenWalletBalance(token_instance, eth_accounts[0])

        # use token contract to approve the bridge to spend
        approveTransaction(token_instance, bridge_contract_address, updated_token_balance, eth_accounts)

        # use bridge contract instance to deposit tokens

        deposit_receipt, txn_hash = depositAssetToWallet(bridge_instance, token_address_checksum, updated_token_balance,
                                                         wallet_public_key, eth_accounts)

        # check final balance on token instance for from account
        final_token_balance = getTokenWalletBalance(token_instance, eth_accounts[0])
        logs = bridge_instance.events.Asset_Deposited().processReceipt(deposit_receipt)
        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        log_dict['txn_hash'] = bytearray(txn_hash).hex()
        log_dict["asset_id"] = asset_id

        assert final_token_balance < updated_token_balance, "Account token balance has not been reduced"
        return log_dict

    return _ERC20Deposit


@pytest.fixture(scope="module")
def ERC20TransferStake(mintToken, approveTransaction, stakingBridgeBalance, getTokenWalletBalance,
                       ERC20Stake, transferStake):
    @pytest.mark.asyncio
    async def _ERC20TransferStake(
            bridge_contract,
            token_contract,
            from_eth_address,
            to_eth_address,
            wallet_public_key):
        bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])
        token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])

        eth_accounts = w3.eth.get_accounts()

        check_stakingBridge_from_balance = stakingBridgeBalance(bridge_instance, from_eth_address,
                                                                vega_pub_key=wallet_public_key)

        if check_stakingBridge_from_balance == 0:
            staked_logs = await ERC20Stake(bridge_contract,
                                           token_contract,
                                           wallet_public_key,
                                           from_eth_address)

        from_bridge_acccount_balance_pre_transfer = stakingBridgeBalance(bridge_instance, from_eth_address,
                                                                         vega_pub_key=wallet_public_key)
        assert from_bridge_acccount_balance_pre_transfer > 0, "We had to stake some tokens to transfer but the staking balance is still zero"

        # approveTransaction(token_instance, bridge_contract_address, amount_to_stake, eth_accounts)

        to_bridge_account_balance_pre_transfer = stakingBridgeBalance(bridge_instance, to_eth_address,
                                                                      vega_pub_key=wallet_public_key)

        stake_receipt, txn_hash = transferStake(bridge_instance,
                                                from_bridge_acccount_balance_pre_transfer,
                                                wallet_public_key,
                                                from_eth_address,
                                                to_eth_address)

        from_bridge_account_post_balance = stakingBridgeBalance(bridge_instance, from_eth_address,
                                                                vega_pub_key=wallet_public_key)

        to_bridge_account_post_balance = stakingBridgeBalance(bridge_instance, to_eth_address,
                                                              vega_pub_key=wallet_public_key)

        assert from_bridge_acccount_balance_pre_transfer > from_bridge_account_post_balance, "source balance not reduced after transfer"
        assert to_bridge_account_post_balance > to_bridge_account_balance_pre_transfer, "target balance not increased after transfer"

        logs = bridge_instance.events.Stake_Transferred().processReceipt(stake_receipt)
        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        log_dict['txn_hash'] = bytearray(txn_hash).hex()
        log_dict["vega_public_key"] = bytearray(log_dict["vega_public_key"]).hex()

        return log_dict

    return _ERC20TransferStake


@pytest.fixture(scope="module")
def ERC20Stake(mintToken, getVegaAssetId, approveTransaction, stakingBridgeBalance, getTokenWalletBalance,
               stakeAssetToStakingBridge):
    @pytest.mark.asyncio
    async def _ERC20Stake(
            bridge_contract,
            token_contract,
            wallet_public_key,
            target_account):
        bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])
        token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])

        # asset_id = getVegaAssetId(bridge_instance, token_address_checksum)
        # eth_accounts = w3.eth.get_accounts()

        # Get balance of account [0] wallet created by ganache
        old_staking_balance = getTokenWalletBalance(token_instance, target_account)
        mintToken(token_instance, target_account)

        amount_to_stake = getTokenWalletBalance(token_instance, target_account)
        assert amount_to_stake > 0, "Pre Stake Minting did not provide a positive wallet balance"

        approveTransaction(token_instance, bridge_contract_address, amount_to_stake, target_account)

        prestake_stakingBridge_balance = stakingBridgeBalance(bridge_instance, target_account,
                                                              vega_pub_key=wallet_public_key)

        stake_receipt, txn_hash = stakeAssetToStakingBridge(bridge_instance,
                                                            amount_to_stake,
                                                            wallet_public_key,
                                                            target_account)

        final_wallet_token_balance = getTokenWalletBalance(token_instance, target_account)
        assert final_wallet_token_balance == 0, "Staking token did not reduce balance to zero"

        poststake_bridge_balance = stakingBridgeBalance(bridge_instance, target_account,
                                                        vega_pub_key=wallet_public_key)
        assert poststake_bridge_balance == prestake_stakingBridge_balance + amount_to_stake, "Bridge balance mismatch"

        logs = bridge_instance.events.Stake_Deposited().processReceipt(stake_receipt)
        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        log_dict['txn_hash'] = bytearray(txn_hash).hex()
        log_dict["vega_public_key"] = bytearray(log_dict["vega_public_key"]).hex()

        return log_dict, amount_to_stake

    return _ERC20Stake


@pytest.fixture(scope="module")
def ERC20RemoveStake(mintToken, ERC20Stake, getVegaAssetId, approveTransaction, stakingBridgeBalance,
                     getTokenWalletBalance, removeStakeFromStakingBridge):
    @pytest.mark.asyncio
    async def _ERC20RemoveStake(
            bridge_contract,
            token_contract,
            wallet_public_key,
            from_account):
        bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])
        token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])

        eth_accounts = w3.eth.get_accounts()

        check_stakingBridge_balance = stakingBridgeBalance(bridge_instance, from_account,
                                                           vega_pub_key=wallet_public_key)

        if check_stakingBridge_balance == 0:
            staked_logs = await ERC20Stake(bridge_contract,
                                           token_contract,
                                           wallet_public_key,
                                           from_account)

        staked_balance = stakingBridgeBalance(bridge_instance, from_account, vega_pub_key=wallet_public_key)

        assert staked_balance > 0, "Can't un-stake what is not staked - Pre Remove Stake balance is zero?"

        stake_receipt, txn_hash = removeStakeFromStakingBridge(bridge_instance,
                                                               staked_balance,
                                                               wallet_public_key,
                                                               eth_accounts)

        final_token_balance = getTokenWalletBalance(token_instance, from_account)
        assert final_token_balance == staked_balance, "After remove stake the Eth account balance is not updated"
        logs = bridge_instance.events.Stake_Removed().processReceipt(stake_receipt)
        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        log_dict['txn_hash'] = bytearray(txn_hash).hex()
        log_dict["vega_public_key"] = bytearray(log_dict["vega_public_key"]).hex()

        return log_dict

    return _ERC20RemoveStake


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
            response_ERC20_vega
    ):
        token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])
        bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])

        asset_id = getVegaAssetId(bridge_instance, token_address_checksum)

        eth_accounts = w3.eth.get_accounts()

        # Get balance of account [0] wallet created by ganache
        token_balance = getTokenWalletBalance(token_instance, eth_accounts[0])
        # get new balance of from on chain token wallet

        # use token contract to approve the bridge to spend
        approveTransaction(token_instance, bridge_contract_address, token_balance, eth_accounts)

        withdraw_receipt, txn_hash = withdrawAssetToBridge(
            bridge_instance=bridge_instance,
            eth_accounts=eth_accounts,
            address=token_address_checksum,
            asset_source=response_ERC20_vega.asset_source,
            amount=response_ERC20_vega.amount,
            expiry=response_ERC20_vega.expiry,
            target=eth_accounts[0],
            nonce=response_ERC20_vega.nonce,
            signatures=response_ERC20_vega.signatures)

        # check final balance on token instance for from account

        final_token_balance = getTokenWalletBalance(token_instance, eth_accounts[0])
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
    def _mintToken(token_instance, originator_wallet, w3=Web3(HTTPProvider("http://localhost:1545"))):
        balance = token_instance.functions.balanceOf(originator_wallet).call()
        #  minting tokens into onchain wallet
        txn_hash = token_instance.functions.faucet().transact({'from': originator_wallet})
        txn_receipt = None
        count = 0
        while txn_receipt is None and (count < 5):
            try:
                count += 1
                txn_receipt = w3.eth.getTransactionReceipt(txn_hash)
            except:
                pass
            time.sleep(2)
        time.sleep(2)
        assert txn_receipt is not None
    return _mintToken


@pytest.fixture(scope="module")
def approveTransaction():
    async def _approveTransaction(token_instance, bridge_contract_address, new_balance, target_account,
                            w3=Web3(HTTPProvider("http://localhost:1545"))):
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
                                   w3=Web3(HTTPProvider("http://localhost:1545"))):
        """
              function stake(uint256 amount, bytes32 vega_public_key) public {
            require(IERC20(_staking_token).transferFrom(msg.sender, address(this), amount));
            stakes[msg.sender][vega_public_key] += amount;
            emit Stake_Deposited(msg.sender, amount, vega_public_key);
          }
        """
        txn_hash = bridge_instance.functions.stake(staking_amt, wallet_public_key).transact(
            {'from': target_account})
        stake_receipt_status = 0
        stake_receipt = None
        count = 0
        while stake_receipt_status is 0 and (count < 5):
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
                                      eth_accounts):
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
        txn_hash = bridge_instance.functions.remove_stake(staking_amt, wallet_public_key).transact(
            {'from': eth_accounts[0]})
        stake_receipt_status = 0
        count = 0
        while stake_receipt_status is 0 and (count < 5):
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
    def _depositAssetToWallet(bridge_instance, token_address_checksum, new_balance, wallet_public_key, eth_accounts):
        txn_hash = bridge_instance.functions.deposit_asset(token_address_checksum, new_balance,
                                                           wallet_public_key).transact(
            {'from': eth_accounts[0]})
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
            eth_accounts,
            address,
            asset_source,
            amount,
            expiry,
            target,
            nonce,
            signatures):

        eth_target_address = Web3.toChecksumAddress(target)
        bytes_signature = signatures
        txn_hash = bridge_instance.functions.withdraw_asset(
            address,
            int(amount),
            int(expiry),
            eth_target_address,
            int(nonce),
            bytes_signature).transact({'from': eth_accounts[0]})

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
def get_contract_trx_receipt():
    def _get_contract_trx_receipt(bridge_instance, receipt):
        return bridge_instance.events.Stake_Deposited().processReceipt(receipt)
    return _get_contract_trx_receipt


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
                       to_address):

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
        while stake_receipt_status is 0 and (count < 30):
            try:
                stake_receipt = w3.eth.getTransactionReceipt(txn_hash)
                stake_receipt_status = stake_receipt.status
                print(stake_receipt_status)
            except:
                continue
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
def eth_account(w3, account=0):
    accounts = w3.eth.get_accounts()
    return accounts[account]


@pytest.fixture(scope="module")
def w3():
    return Web3(HTTPProvider("http://localhost:1545"))

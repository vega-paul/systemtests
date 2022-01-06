import sys

import asyncio
import json
import logging
import os
import random
import time

import grpc
import nest_asyncio
import pytest
import requests
from CoreTesting import conftest, exceptionHandler
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToDict, MessageToJson
from vegaapiclient.generated.vega.commands.v1 import commands as cmd
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import vegaapiclient.generated.vega.events.v1 as events
from web3 import Web3, exceptions
from settings import BASE_URL

LOGGER = logging.getLogger(__name__)

nest_asyncio.apply()


class ContractsClient(object):
    def __init__(self, url: str):
        self.url = url
        self._httpsession = requests.Session()

    def getEthereumAddresses(self, contract: str) -> str:
        """
        Retrieve contract addresses
        """
        url = "{}/data/files/addresses.json".format(self.url)
        r = self._httpsession.get(url)
        if r.status_code != 200:
            assert False, "Unable to retrieve contract addresses"
        return json.loads(r.text)[contract]['Ethereum']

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


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def ERC20Deposit(fix_web3_instance, issueToken, approveTransaction, depositAssetToWallet, getTokenWalletBalance,
                 getVegaAssetId, random_token_amount, stakingBridgeBalance, balanceOfToken):
    @pytest.mark.asyncio
    async def _ERC20Deposit(
            bridge_contract,
            token_contract,
            wallet_public_key,
            test_eth_account,
            main_eth_account,
            no_of_tokens_to_mint_override=None
    ):
        token_instance, token_address_checksum = fix_web3_instance(token_contract[0], token_contract[1])
        bridge_instance, bridge_contract_address = fix_web3_instance(bridge_contract[0], bridge_contract[1])

        asset_id = getVegaAssetId(bridge_instance, token_address_checksum)

        # Get balance of account [0] wallet created by ganache
        original_token_balance = getTokenWalletBalance(token_instance, test_eth_account)
        if no_of_tokens_to_mint_override is not None:
            tokens = no_of_tokens_to_mint_override
        else:
            tokens = random_token_amount(token_instance)

        #  minting tokens into local wallet
        await issueToken(tokens, token_instance, test_eth_account, main_eth_account)
        updated_token_balance = getTokenWalletBalance(token_instance, test_eth_account)
        assert updated_token_balance > original_token_balance, "Token balance has not been increased via issue function"

        # get new balance of from on chain token wallet
        updated_token_balance = getTokenWalletBalance(token_instance, test_eth_account)

        # use token contract to approve the bridge to spend
        approval_receipt = await approveTransaction(token_instance, bridge_contract_address, updated_token_balance,
                                              test_eth_account)

        assert approval_receipt.status == 1
        # use bridge contract instance to deposit tokens


        deposit_receipt, txn_hash = await depositAssetToWallet(bridge_instance, token_address_checksum, updated_token_balance,
                                                         wallet_public_key, test_eth_account)

        assert deposit_receipt.status == 1, "unable to get receipt for erc20 token deposit"
        LOGGER.info(f"Pubkey {wallet_public_key} deposited {updated_token_balance} erc20 tokens")

        logs = bridge_instance.events.Asset_Deposited().processReceipt(deposit_receipt)
        eth_token_balance = getTokenWalletBalance(token_instance, test_eth_account)

        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        log_dict['txn_hash'] = bytearray(txn_hash).hex()
        log_dict["asset_id"] = asset_id
        log_dict["eth_token_balance"] = eth_token_balance
        # check final balance on token instance for from account

        assert eth_token_balance < updated_token_balance, "Account token balance has not been reduced"
        LOGGER.info(f"Deposit to Vega for pubkey {wallet_public_key} successful/Eth wallet balance is now {eth_token_balance}")
        return log_dict

    return _ERC20Deposit


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def processApprovalReceipt():
    async def _processApprovalReceipt(token_instance, receipt):
        LOGGER.info("Waiting for logs from approval receipt...")
        c = 0
        logs = None
        log_dict = {}
        while c < 10 and logs is None:
            logs = token_instance.events.Approval().processReceipt(receipt)
            logs_args = logs[0].get("args")
            log_dict = dict(logs_args)
            c += 1
            time.sleep(1)
        assert log_dict is not {}
        LOGGER.info(f"Received logs from approval receipt...took {c} attempt(s)")
        return log_dict

    return _processApprovalReceipt


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def ERC20Withdrawal(fix_web3_instance,
                    approveTransaction,
                    withdrawAssetToBridge,
                    getTokenWalletBalance,
                    getVegaAssetId
                    ):

    async def _ERC20Withdrawal(
            bridge_contract,
            token_contract,
            wallet_public_key,
            response_ERC20_vega,
            test_eth_account

    ):
        token_instance, token_address_checksum = fix_web3_instance(token_contract[0], token_contract[1])
        bridge_instance, bridge_contract_address = fix_web3_instance(bridge_contract[0], bridge_contract[1])

        asset_id = getVegaAssetId(bridge_instance, token_address_checksum)

        # Get balance of account [0] wallet created by ganache
        token_balance = getTokenWalletBalance(token_instance, test_eth_account)
        # get new balance of from on chain token wallet

        # use token contract to approve the bridge to spend
        await approveTransaction(token_instance, bridge_contract_address, token_balance, test_eth_account)

        withdraw_receipt, txn_hash = await withdrawAssetToBridge(
            bridge_instance=bridge_instance,
            test_eth_account=test_eth_account,
            address=token_address_checksum,
            amount=response_ERC20_vega.amount,
            nonce=response_ERC20_vega.nonce,
            signatures=response_ERC20_vega.signatures)

        # check final balance on token instance for from account

        LOGGER.info("Withdrew %s tokens from pubkey %s" % (response_ERC20_vega.amount, wallet_public_key))

        final_token_balance = getTokenWalletBalance(token_instance, test_eth_account)
        logs = bridge_instance.events.Asset_Withdrawn().processReceipt(withdraw_receipt)
        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        log_dict['txn_hash'] = bytearray(txn_hash).hex()
        log_dict["asset_id"] = asset_id

        assert final_token_balance > token_balance, "Account token balance has not been increased due to withdrawal"
        LOGGER.info("Withdrawal from pubkey %s successful" % wallet_public_key)
        return log_dict

    return _ERC20Withdrawal


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def balanceOfToken(fix_w3):
    def _balanceOfToken(
            token_instance,
            to_eth_account):
        balance = token_instance.functions.balanceOf(to_eth_account).call()
        return balance
    return _balanceOfToken


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def transferToken(fix_w3):
    def _transferToken(
            token_instance,
            to_eth_account,
            tokens):
        token_instance.functions.transfer(token_instance.address, tokens).transact({'from': to_eth_account})

    return _transferToken


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def issueToken(fix_w3):
    async def _issueToken(tokens,
                    token_instance,
                    to_eth_account,
                    main_eth_account):

        # balance = token_instance.functions.balanceOf(to_eth_account).call()

        LOGGER.info("Issuing %s tokens to eth_account %s", tokens, to_eth_account)
        try:
            txn_hash = token_instance.functions.issue(
                to_eth_account, tokens).transact({'from': main_eth_account})
        except exceptions.SolidityError as exc:
            raise Exception(
                f"failed to issue {tokens} [@{token_instance.address}] from "
                f"{main_eth_account} to {to_eth_account}"
            ) from exc

        # txn_hash = token_instance.functions.faucet().transact({'from': originator_wallet})
        txn_receipt = None
        count = 0
        while txn_receipt is None and (count < 10):
            LOGGER.info("No receipt")
            try:
                count += 1
                txn_receipt = fix_w3.eth.getTransactionReceipt(txn_hash)
            except:
                pass
            time.sleep(1)
        assert txn_receipt is not None
        LOGGER.info("Receipt received")

    return _issueToken


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def approveTransaction(fix_w3, processApprovalReceipt):
    async def _approveTransaction(token_instance, bridge_contract_address, new_balance, target_account):

        # time.sleep(5)
        try:
            approve_hash = token_instance.functions.approve(bridge_contract_address, new_balance).transact(
                {'from': target_account})
        except exceptions.SolidityError as error:
            print(error)

        approve_receipt = None
        count = 0
        while approve_receipt is None and (count < 10):
            LOGGER.info("No receipt")
            try:
                count += 1
                approve_receipt = fix_w3.eth.getTransactionReceipt(approve_hash)
            except:
                pass
            time.sleep(1)
        assert approve_receipt is not None

        LOGGER.info("Receipt received")
        LOGGER.info(f"Approving moving {new_balance} to bridge contract {bridge_contract_address} eth_account {target_account}")

        event = await processApprovalReceipt(token_instance, approve_receipt)
        assert event["value"] == new_balance

        return approve_receipt

    return _approveTransaction


@pytest.fixture(scope="module")
def stakeAssetToStakingBridge(fix_w3):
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

        LOGGER.info("Staking %s tokens using wallet pubkey %s from eth_account %s" % (
            staking_amt, wallet_public_key, target_account))
        txn_hash = None
        c = 0
        while True:
            c += 1
            if c > 100:
                break
            try:
                txn_hash = bridge_instance.functions.stake(staking_amt, wallet_public_key).transact(
                    {'from': target_account})
                # LOGGER.info("txn_hash %s" % txn_hash)
                if isinstance(txn_hash, bytes):
                    # LOGGER.info("bytes txn_hash %s" % txn_hash)
                    break
            except exceptions.SolidityError as error:
                LOGGER.info(error)
                sys.exit(1)
            time.sleep(1)
        stake_receipt_status = 0
        stake_receipt = None

        while c < 5:
            c += 1
            try:
                stake_receipt = fix_w3.eth.getTransactionReceipt(txn_hash)
                if stake_receipt.status == 1:
                    break
            except:
                pass
            LOGGER.debug(stake_receipt)
            time.sleep(1)

        assert stake_receipt is not None
        LOGGER.info("Receipt received")
        return stake_receipt

    return _stakeAssetToStakingBridge



@pytest.fixture(scope="module")
def removeStakeFromStakingBridge(fix_w3):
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
        LOGGER.info("Removing Stake %s tokens from eth_account %s" % (staking_amt, wallet_public_key))
        txn_hash = bridge_instance.functions.remove_stake(staking_amt, wallet_public_key).transact(
            {'from': eth_account})
        stake_receipt_status = 0
        count = 0
        while stake_receipt_status == 0 and (count < 10):
            LOGGER.info("No Receipt")
            try:
                stake_receipt = fix_w3.eth.getTransactionReceipt(txn_hash)
                stake_receipt_status = stake_receipt.status
                print(stake_receipt_status)
            except:
                pass
            time.sleep(1)
        assert stake_receipt is not None
        LOGGER.info("Receipt received")
        return stake_receipt, txn_hash

    return _removeStakeFromStakingBridge


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def depositAssetToWallet(fix_w3):
    async def _depositAssetToWallet(bridge_instance, token_address_checksum, new_balance, wallet_public_key, eth_account):
        txn_hash = bridge_instance.functions.deposit_asset(token_address_checksum, new_balance,
                                                           wallet_public_key).transact(
            {'from': eth_account})
        deposit_receipt_status = 0
        count = 0
        while deposit_receipt_status == 0 and (count < 15):
            try:
                deposit_receipt = fix_w3.eth.getTransactionReceipt(txn_hash)
                deposit_receipt_status = deposit_receipt.status
            except:
                pass
            time.sleep(1)
            count += 1

        return deposit_receipt, txn_hash

    return _depositAssetToWallet


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def withdrawAssetToBridge(fix_w3):
    """
    User withdraws VEGA tokens from the eth account back to the staking bridge address
    """

    async def _withdrawAssetToBridge(
            bridge_instance,
            test_eth_account,
            address,
            amount,
            nonce,
            signatures):

        LOGGER.info("WithdrawAssetToBridge signatures %s" % signatures)
        eth_target_address = Web3.toChecksumAddress(test_eth_account)
        bytes_signature = signatures
        txn_hash = bridge_instance.functions.withdraw_asset(
            address,
            int(amount),
            eth_target_address,
            int(nonce),
            bytes_signature).transact({'from': test_eth_account})

        withdrawal_receipt_status = 0
        count = 0
        while withdrawal_receipt_status == 0 and (count < 15):
            try:
                withdrawal_receipt = fix_w3.eth.getTransactionReceipt(txn_hash)
                withdrawal_receipt_status = withdrawal_receipt.status
                print(withdrawal_receipt_status)
            except:
                pass
            time.sleep(1)
            count += 1
        return withdrawal_receipt, txn_hash

    return _withdrawAssetToBridge


@pytest.fixture(scope="module")
def getTokenWalletBalance():
    def _getTokenWalletBalance(token_instance, eth_account):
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
        balance = 0
        try:
            balance = bridge_instance.functions.stake_balance(target_address, vega_pub_key).call()
        except:
            pass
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
        for event in ebus_events:

            LOGGER.debug(event)
            try:
                event_property = getattr(event, objectref)
            except:
                continue
            field_mismatch = False
            for key, value in field_dict.items():
                try:
                    # if key found found causes error then we picked up an unrelated event so get the next
                    if str(getattr(event_property, key)).replace("\n", "") != value:
                        field_mismatch = True
                        break
                except:
                    field_mismatch = True
                    break
            if not field_mismatch:
                found_event = True
                match_event = event
                break

        return found_event, match_event

    return _ContractEventStreamCheck


@pytest.fixture(scope="module")
def transferStake(fix_w3):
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
        stake_receipt = None
        while stake_receipt_status == 0 and (count < 30):
            try:
                stake_receipt = fix_w3.eth.getTransactionReceipt(txn_hash)
                stake_receipt_status = stake_receipt.status
                LOGGER.debug(stake_receipt_status)
            except:
                pass
            time.sleep(1)
        return stake_receipt, txn_hash

    return _transferStake


@pytest.fixture(scope="module")
def fix_web3_instance(fix_w3):
    def _fix_web3_instance(contract_address, contract_abi):
        client = ContractsClient(BASE_URL["smart_contracts"])
        _address = client.getEthereumAddresses(contract=contract_address)
        _abi = client.getContractABI(contract=contract_abi)
        _address_checksum = Web3.toChecksumAddress(_address)
        instance = fix_w3.eth.contract(_address_checksum, abi=_abi)
        LOGGER.info(f"Setting Up web3 instances for {contract_address} {contract_abi}")
        return instance, _address_checksum

    return _fix_web3_instance


@pytest.fixture(scope="module")
def Delegate_Submission(wallet_sign_submit_txn_v2):
    def _Delegate_Submission(node_id,
                             trader,
                             amount):
        submission = cmd.DelegateSubmission(node_id=node_id, amount=amount)
        req = {
            'delegateSubmission': MessageToDict(submission, including_default_value_fields=True)
        }
        LOGGER.info("Delegate Submission %s" % req)
        resp = wallet_sign_submit_txn_v2(trader, req)
        LOGGER.info("Wallet signing %s" % resp)
        LOGGER.info("Delegate Submission signed" % req)
        return resp

    return _Delegate_Submission


@pytest.fixture(scope="module")
def undelegate_Submission(wallet_sign_submit_txn_v2):
    def _Delegate_Submission(node_id,
                             trader,
                             amount):
        submission = cmd.UndelegateSubmission(node_id=node_id, amount=amount, method='METHOD_NOW')
        req = {
            'undelegateSubmission': MessageToDict(submission, including_default_value_fields=True)
        }
        LOGGER.info("UnDelegate Submission %s" % req)
        resp = wallet_sign_submit_txn_v2(trader, req)
        LOGGER.info("Wallet signing %s" % resp)
        LOGGER.info("UnDelegate Submission signed" % req)
        return resp

    return _Delegate_Submission


@pytest.fixture(scope='module')
def get_node_details(grpc_stub_trd_data):
    def _get_node_details(node=None):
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
        if node is not None:
            node_dict_list = json.loads(MessageToJson(response, including_default_value_fields=True))['nodes']
            node_details = next(item for item in node_dict_list if item["id"] == node)
        else:
            node_details = json.loads(MessageToJson(response, including_default_value_fields=True))['nodes']

        return node_details

    return _get_node_details


@pytest.fixture(scope='module')
def get_delegation_details(grpc_stub_trd_data):
    def _get_delegation_details(party=None):
        try:
            response = grpc_stub_trd_data.Delegations(Empty())
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        assert response is not None
        delegation_details = json.loads(MessageToJson(response, including_default_value_fields=True))['delegations']
        if party:
            dele = [d for d in delegation_details if d["party"] == party]
        else:
            dele = delegation_details
        return

    return _get_delegation_details


@pytest.fixture(scope='module')
def context():
    return {}


@pytest.fixture(scope='module')
def random_token_amount():
    def _random_token_amount(token_instance, fixed=None):
        dps = token_instance.functions.decimals().call()
        if fixed is None:
            tokens = int(str(random.randint(1, 9)) + ("0" * dps))
        else:
            tokens = int(str(fixed) + ("0" * dps))
        return tokens

    return _random_token_amount


@pytest.fixture()
def event_stream(context):
    return context.get('ebus_evnts')


@pytest.fixture()
def event_stream_linking(context):
    return context.get('ebus_evnts_linking')


@pytest.fixture()
def event_stream_delegation(context):
    return context.get('ebus_evnts_delegation')


@pytest.fixture(scope='module')
def fix_bridge_instance(context):
    return context.get('web3_instances')['bridge'][0]


@pytest.fixture(scope='module')
def fix_token_instance(context):
    return context.get('web3_instances')['token'][0]


@pytest.fixture(scope='module')
def fix_bridge_checksum(context):
    return context.get('web3_instances')['bridge'][1]


@pytest.fixture(scope='module')
def fix_token_checksum(context):
    return context.get('web3_instances')['token'][1]


@pytest.fixture()
def the_wallet_public_key(context):
    return context.get('wallet_public_key')


@pytest.fixture()
def staked_amount(context):
    return context.get('staked_amount')


@pytest.fixture()
def eth_beginning_balance(context):
    return context.get('eth_beginning_balance')


@pytest.fixture(scope='module')
def fix_all_eth_accounts(fix_w3):
    return fix_w3.eth.get_accounts()


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def set_stake_holder(wallet_create_auth,
                     fix_worker_id,
                     fix_all_eth_accounts,
                     fix_web3_instance,
                     issueToken,
                     approveTransaction,
                     stakeAssetToStakingBridge,
                     fix_contract_info,
                     context,
                     grpc_stub_trd_data):
    async def _set_stake_holder(no_tokens,
                                eth_account=None,
                                top_up_token=None,
                                top_up_eth=None,
                                pub_wallet=None,
                                stake_holder=None):

        main_eth_account = fix_all_eth_accounts[0]

        if pub_wallet is None:
            stake_holder = conftest.stringRand(10)
            pub_wallet = wallet_create_auth(stake_holder, conftest.good_pass)
            context["walletsPubKeys"][stake_holder] = pub_wallet
        else:
            context["walletsPubKeys"][stake_holder] = pub_wallet

        if top_up_token is None:

            if eth_account is not None:
                test_eth_account = fix_all_eth_accounts[eth_account]
            else:
                test_eth_account = fix_all_eth_accounts[fix_worker_id]

        else:
            test_eth_account = top_up_eth
            no_tokens = top_up_token

        await issueToken(no_tokens, fix_contract_info['token'][0], test_eth_account, main_eth_account)

        token_instance = fix_contract_info['token'][0]
        bridge_checksum = fix_contract_info['bridge'][1]

        approval_receipt = await approveTransaction(token_instance,
                           bridge_checksum,
                           no_tokens, test_eth_account)

        bridge_instance = fix_contract_info['bridge'][0]

        LOGGER.info('Stake VEGA %s tokens to staking bridge for wallet %s' % (no_tokens, pub_wallet))
        stake_receipt = stakeAssetToStakingBridge(bridge_instance,
                                                  no_tokens,
                                                  pub_wallet,
                                                  test_eth_account)
        assert stake_receipt.status == 1

        c = 0
        LOGGER.info("Waiting for linkings STATUS_ACCEPTED")
        req = trd.PartyStakeRequest(party=pub_wallet)
        while True:
            stake_object = grpc_stub_trd_data.PartyStake(req)
            LOGGER.info(f"stake linkings {stake_object.stake_linkings}")
            if int(stake_object.current_stake_available) > 0 and len(stake_object.stake_linkings) >= 1 and \
                    stake_object.stake_linkings[0].status == events.events.StakeLinking.STATUS_ACCEPTED:
                break
            time.sleep(1)
            c += 1
            if c == 45:
                sys.exit('Unable to confirm party stake for %s' % pub_wallet)

        if top_up_token is None:
            return stake_holder, test_eth_account, no_tokens, stake_object.stake_linkings[0].tx_hash
        else:
            return no_tokens

    return _set_stake_holder


@pytest.fixture(scope='module')
def fix_contract_info(fix_web3_instance):
    web3_instances = {
        'token': fix_web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': fix_web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    return web3_instances


@pytest.fixture(scope="module")
def fix_return_erc20_asset_id():
    return "VEGA", "b4f2726571fbe8e33b442dc92ed2d7f0d810e21835b7371a7915a365f07ccd9b"


@pytest.fixture(scope="module")
def get_normalised_score():
    def _get_normalised_score(node_details, node_id, totalStake, minVal, numVall, compLevel):
        valScore = {}
        totalValScore = 0
        for n in node_details:
            n_id = n["id"]
            if int(n["stakedTotal"]) == 0:
                valScore[n_id] = 0
            else:
                valScore[n_id] = min(int(n["stakedTotal"]) / totalStake, 1 / max(minVal, numVall / compLevel))
            totalValScore += valScore[n_id]

        if totalValScore != 0:
            normalisedScore = valScore[node_id] / totalValScore
        else:
            normalisedScore = 1.0
        LOGGER.info(f"normalisedScore is {normalisedScore}")
        return normalisedScore
    return _get_normalised_score
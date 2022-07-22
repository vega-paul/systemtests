import base64
import logging
import uuid
from math import floor

import grpc
import os
import sys
import random
import time
import requests
from solcx import install_solc, compile_source, set_solc_version
from google.protobuf.json_format import MessageToDict, MessageToJson
from modules.walletMod import walletsMod as Wallet
from modules.acctsMod import accountsMod
from modules.apiMod import apiMod
from vegaapiclient.generated.vega.commands.v1 import commands as cmd
from modules.walletMod import walletsMod
from modules import grpc_stub_trd_data
from modules.utils import utils
from modules.assetsMod import astsMod
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from settings import *
from timeit import default_timer as get_time
from modules.genMod import genesis
from modules.vegacapsule import vega_commands
from modules.vegacapsule.network import Network
from web3 import Web3
from decorators import timefunc
from google.protobuf.empty_pb2 import Empty
from managers import layer

prep_data = layer.Prep_data()


CURR_DIR = pathlib.Path(__file__).parent
BASE_TOKEN_SOL_SOURCE = pathlib.Path(CURR_DIR, "Base_Faucet_Token.sol")

def eth_create_account(token, tokens=0):
    """
    creates new eth account using raw trx
    trx signed by main eth account private key
    issues tokens to new acc
    """
    new_eth_acc = w3.eth.account.create()
    main_eth_acc = get_eth_accounts()[0]
    nonce = make_nonce()
    tx = {
        'from': main_eth_acc,
        'nonce': nonce,
        'to': new_eth_acc.address,
        'value': w3.toWei(100, 'ether'),
        'gas': 6721975,
        'gasPrice': w3.toWei('50', 'gwei')
    }
    signed_tx = w3.eth.account.signTransaction(tx,
                                               private_key='0xa37f4c2a678aefb5037bf415a826df1540b330b7e471aa54184877ba901b9ef0')
    eth_txn_hash = w3.eth.sendRawTransaction(signed_tx.rawTransaction)

    if tokens > 0:
        dps = token.instance.functions.decimals().call()
        amt = tokens * (10 ** dps)
        token.issue_token(amt, new_eth_acc.address, main_eth_acc)
    new_balance_new_acc = token.instance.functions.balanceOf(new_eth_acc.address).call()
    logging.info(
        f"Created eth account {new_eth_acc.address} hash {eth_txn_hash.hex()} and issued with {new_balance_new_acc} {token.token_name} tokens")
    return new_eth_acc.address


def get_ethereum_addresses(contract: str) -> str:
    """
    Retrieve contract addresses
    """
    if ERC20_CONTRACT_ADDRESS_FILE.is_file():
        data = ERC20_CONTRACT_ADDRESS_FILE.read_text()
    else:
        url = "{}/data/files/addresses.json".format(BASE_URL["smart_contracts"])
        r = requests.get(url)
        if r.status_code != 200:
            assert False, "Unable to retrieve contract addresses"
        data = r.text

    return json.loads(data)[contract]['Ethereum']


def get_contract_ABI(contract):
    """
    # Retrieve contract ABI
    # """
    root_dir = os.path.dirname(os.path.abspath(__file__))  # <-- absolute dir the script is in
    rel_path = contract
    abs_file_path = os.path.join(root_dir, rel_path)
    f = open(abs_file_path, )
    data = json.load(f)
    return data


def web3_instance(address, contract_abi):
    _abi = get_contract_ABI(contract=contract_abi)
    _address_checksum = Web3.toChecksumAddress(address)
    instance = w3.eth.contract(_address_checksum, abi=_abi)
    logging.info(f"Setting Up web3 instances for {address} {contract_abi}")
    return instance, _address_checksum


class Token:
    """
    Class that instantiates a token
    """

    def __init__(self, erc20_token='VEGA', contract_instance=None, contract_address=None):
        assert not (contract_instance and contract_address), "Please provide one of address/instance - or none for VEGA"
        if not contract_instance:
            if not contract_address:
                contract_address = get_ethereum_addresses(contract=erc20_token)
            self.instance = web3_instance(contract_address, 'Base_Faucet_Token_ABI')[0]
        else:
            self.instance = contract_instance
        self.address = self.instance.address
        self.token_name = erc20_token

    def transfer_eth_to_address(self, to_eth_account, tokens=0):
        """
           creates new eth account using raw trx
           trx signed by main eth account private key
           use faucet to generate tokens on main account (24hr max)
           transfer tokens from main account to new account
        """
        from_eth_acc = get_eth_accounts()[0]
        nonce = make_nonce()
        tx = {
            'from': from_eth_acc,
            'nonce': nonce,
            'to': to_eth_account,
            'value': w3.toWei(100, 'ether'),
            'gas': 6721975,
            'gasPrice': w3.toWei('50', 'gwei')
        }
        signed_tx = w3.eth.account.signTransaction(tx,
                                                   private_key='0xa37f4c2a678aefb5037bf415a826df1540b330b7e471aa54184877ba901b9ef0')
        txn_hash = w3.eth.sendRawTransaction(signed_tx.rawTransaction)
        if tokens > 0:
            balance_main_acc = self.instance.functions.balanceOf(get_eth_accounts()[0]).call()
            dps = self.instance.functions.decimals().call()
            amt = tokens * (10 ** dps)
            if balance_main_acc == 0:
                # faucet tokens in from account
                self.instance.functions.faucet().transact({'from': get_eth_accounts()[0]})
            self.instance.functions.transfer(to_eth_account, amt).transact({'from': get_eth_accounts()[0]})
            new_balance_main_acc = self.instance.functions.balanceOf(get_eth_accounts()[0]).call()
            new_balance_new_acc = self.instance.functions.balanceOf(to_eth_account).call()
        else:
            new_balance_main_acc = self.instance.functions.balanceOf(get_eth_accounts()[0]).call()
            new_balance_new_acc = self.instance.functions.balanceOf(to_eth_account).call()
        logging.info(
            f"Created eth account {to_eth_account} hash {txn_hash.hex()} has {new_balance_new_acc} {self.token_name} "
            f"tokens / from acc balance now {new_balance_main_acc}")
        return txn_hash.hex()

    def erc20_token_formatter(self, fixed=None):
        dps = self.instance.functions.decimals().call()
        if fixed is None:
            logging.info('Randomizing token amount')
            tokens = int(str(random.randint(1, 9)) + ("0" * dps))
        else:
            logging.info(f"Number of tokens passed in before Formatting is {fixed}")
            if str(fixed).find(".") > 0:
                dps = dps - (len(str(fixed)) - (str(fixed).find(".") + 1))
                fixed = int(str(fixed).replace(".", ""))
            tokens = int(str(fixed) + ("0" * dps))
            logging.info(f"Formatted tokens is {tokens}")
        return tokens

    def faucet_token(self,
                     tokens,
                     to_eth_account,
                     main_eth_account):
        logging.info("Faucet %s tokens to eth_account %s", tokens, to_eth_account)
        try:
            txn_hash = self.instance.functions.faucet(
                to_eth_account, tokens).transact({'from': main_eth_account})
        except exceptions.SolidityError as exc:
            raise Exception(
                f"failed to faucet {tokens} [@{self.address}] from "
                f"{main_eth_account} to {to_eth_account}"
            ) from exc
        return txn_hash

    def issue_token(self,
                    tokens,
                    to_eth_account,
                    main_eth_account):
        logging.info("Issuing %s tokens to eth_account %s", tokens, to_eth_account)

        try:
            txn_hash = self.instance.functions.issue(
                to_eth_account, tokens).transact({'from': main_eth_account})
        except exceptions.SolidityError as exc:
            raise Exception(
                f"failed to issue {tokens} [@{self.address}] from "
                f"{main_eth_account} to {to_eth_account} {exc}"
            ) from exc

        txn_receipt = None
        count = 0
        while txn_receipt is None and (count < 10):
            logging.debug("No receipt")
            try:
                count += 1
                txn_receipt = w3.eth.getTransactionReceipt(txn_hash)
                break
            except:
                pass
            time.sleep(0.2)
        assert txn_receipt is not None
        assert txn_receipt.status == 1
        logging.info(f"Contract receipt received")
        return txn_receipt

    def process_approval_receipt(self, receipt):
        logging.info("Waiting for logs from approval receipt...")
        c = 0
        logs = None
        log_dict = {}
        while c < 10 and logs is None:
            logs = self.instance.events.Approval().processReceipt(receipt)
            logs_args = logs[0].get("args")
            log_dict = dict(logs_args)
            c += 1
            time.sleep(0.2)
        assert log_dict is not {}
        logging.info(f"Received logs from approval receipt...took {c} attempt(s)")
        return log_dict

    def balanceOfToken(
            self,
            to_eth_account):
        balance = self.instance.functions.balanceOf(to_eth_account).call()
        return balance

    def totalSupply(self):
        balance = self.instance.functions.totalSupply().call()
        return balance

    def transferToken(
            self,
            to_eth_account,
            tokens):
        self.instance.functions.transfer(self.address, tokens).transact({'from': to_eth_account})

    def getTokenWalletBalance(self, eth_account):
        """
          /// @dev This is IStake.total_staked
          /// @return total tokens staked on contract
          function total_staked() external override view returns (uint256) {
            return Ierc20(_staking_token).balanceOf(address(this));
          }
        """
        balance = self.instance.functions.balanceOf(eth_account).call()
        return balance

    def approve_transaction(self,
                            contract_address,
                            new_balance,
                            target_account,
                            signer_key=None,
                            timeout=10):
        logging.info(
            f"Contract function to approve moving {new_balance} tokens to bridge {self.address} from eth_account {target_account}")
        txn_hash = None
        try:
            if signer_key is not None:  # Ganache, or hosted key case.
                txn = self.instance.functions.approve(contract_address, new_balance).buildTransaction(
                    {'from': target_account,
                     'nonce': w3.eth.get_transaction_count(target_account),
                     'gas': 75000,  # Apparently a reasonable upper limit for this transaction
                     })
                signed_txn = w3.eth.account.signTransaction(txn, signer_key)
                txn_hash = w3.eth.sendRawTransaction(signed_txn.rawTransaction)
            else:
                txn_hash = self.instance.functions.approve(contract_address, new_balance).transact(
                    {'from': target_account})
        except exceptions.SolidityError as exc:
            raise Exception(
                f"SolidityError / failed to approve {new_balance} contract {contract_address} using {target_account} {exc}"
            ) from exc
        except Exception as error:
            raise Exception(
                f"failed to approve {new_balance} contract {contract_address} using {target_account} {error}"
            ) from error

        approve_receipt = None
        count = 0
        while approve_receipt is None and (count < timeout):
            logging.debug("No receipt")
            try:
                count += 1
                approve_receipt = w3.eth.getTransactionReceipt(txn_hash)
                break
            except exceptions.SolidityError as error:
                logging.info(f"w3.eth.getTransactionReceipt {txn_hash.hex()} produces SolidityError {error}")
                pass
            except Exception as err:
                logging.info(f"w3.eth.getTransactionReceipt {txn_hash.hex()} produces error {err}")
                pass
            time.sleep(0.2)
        assert approve_receipt is not None, f"No contract receipt found for txn_hash {txn_hash.hex()}"
        logging.info(f"Contract receipt received")

        event = self.process_approval_receipt(approve_receipt)
        assert event["value"] == new_balance

        return approve_receipt


class StakingBridge:
    """
    Class that allows interactions with the Staking bridge contract
    """

    def __init__(self):
        """
        Instantiates an instance of the staking bridge contract
        """
        super().__init__()
        instance, address = web3_instance(get_ethereum_addresses('staking_bridge'), 'Vega_Staking_Bridge_ABI')
        self.instance = instance
        self.address = address

    def stakingBridgeBalance(self,
                             target_address,
                             vega_pub_key):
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
            balance = self.instance.functions.stake_balance(target_address, vega_pub_key).call()
        except exceptions.SolidityError as exc:
            raise Exception(
                f"SolidityError / revert error on stake_balance {exc}"
            ) from exc
        except Exception as error:
            raise Exception(
                f"revert error on stake_balance {error}"
            ) from error
        return balance

    def removeStakeFromStakingBridge(self,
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
        require(Ierc20(_staking_token).transfer(msg.sender, amount));
        emit Stake_Removed(msg.sender, amount, vega_public_key);
        }
        """
        logging.info(
            f"Contract function to remove {staking_amt} staked tokens from staking bridge for vega wallet {wallet_public_key}")
        txn_hash = self.instance.functions.remove_stake(staking_amt, wallet_public_key).transact(
            {'from': eth_account})
        stake_receipt_status = 0
        stake_receipt = None
        count = 0
        while stake_receipt_status == 0 and (count < 10):
            logging.debug("No Receipt")
            try:
                stake_receipt = w3.eth.getTransactionReceipt(txn_hash)
                stake_receipt_status = stake_receipt.status
            except:
                pass
            time.sleep(0.2)
        assert stake_receipt_status == 1, f"remove_stake failed!"
        logging.info(f"Contract receipt received")
        return stake_receipt, txn_hash

    def stakeAssetToStakingBridge(self,
                                  staking_amt,
                                  wallet_public_key,
                                  target_account,
                                  signer_key=None,
                                  timeout=100,
                                  ):
        """
              function stake(uint256 amount, bytes32 vega_public_key) public {
            require(Ierc20(_staking_token).transferFrom(msg.sender, address(this), amount));
            stakes[msg.sender][vega_public_key] += amount;
            emit Stake_Deposited(msg.sender, amount, vega_public_key);
          }

        """

        logging.info(
            f"Contract function to stake {staking_amt} via vega wallet {wallet_public_key} to the staking bridge")
        txn_hash = None
        c = 0
        while True:
            c += 1
            if c > timeout * 5:
                break
            try:
                fnc = self.instance.functions.stake(staking_amt, wallet_public_key)
                if signer_key is None:  # Ganache, or hosted key case.
                    txn_hash = fnc.transact(
                        {'from': target_account})
                else:
                    txn = fnc.buildTransaction({'from': target_account,
                                                'nonce': w3.eth.get_transaction_count(target_account),
                                                'gas': 75000,
                                                # Apparently a reasonable upper limit for this transaction
                                                })
                    signed_txn = w3.eth.account.signTransaction(txn, signer_key)
                    txn_hash = w3.eth.sendRawTransaction(signed_txn.rawTransaction)
                if isinstance(txn_hash, bytes):
                    # logging.info("bytes txn_hash %s" % txn_hash)
                    break
            except exceptions.SolidityError as error:
                logging.info(error)
                sys.exit(1)
            time.sleep(0.2)
        stake_receipt = None
        while c < timeout * 5:
            c += 1
            try:
                stake_receipt = w3.eth.getTransactionReceipt(txn_hash)
                if stake_receipt.status == 1:
                    break
            except:
                pass
            logging.debug(stake_receipt)
            time.sleep(0.2)
        assert stake_receipt is not None
        logging.info(f"Contract receipt received")
        return stake_receipt

    def transferStake(self,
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
        txn_hash = self.instance.functions.transfer_stake(staking_amt, to_address, wallet_public_key).transact(
            {'from': from_address})
        stake_receipt_status = 0
        count = 0
        stake_receipt = None
        while stake_receipt_status == 0 and (count < 30):
            try:
                stake_receipt = w3.eth.getTransactionReceipt(txn_hash)
                stake_receipt_status = stake_receipt.status
                logging.debug(stake_receipt_status)
            except:
                pass
            time.sleep(0.2)
            count += 1
        assert stake_receipt_status == 1, f"Failed to get a successful receipt status from transfer_stake"
        return stake_receipt, txn_hash


class ERC20Bridge:
    """
    Class that allows interactions with the erc20 bridge contract
    """

    def __init__(self):
        """
        Instantiates an instance of the erc20 bridge contract
        """
        super().__init__()
        instance, _ = web3_instance(get_ethereum_addresses('erc20_bridge_1'), 'ERC20_bridge_ABI')
        self.instance = instance
        self.address = instance.address
        self.main_eth_address = get_eth_accounts()[0]

    def build_list_asset_bundle(self,
                                asset_source,
                                lifetime_limit,
                                withdraw_threshold,
                                ):
        """Manually build the list asset bundle using local validator binaries. (By default, you should instead use
        the API to collect the automatically prepared bundle)"""
        nonce = make_nonce()
        nodes = Network.list_nodes(mode='validator')
        node_home = nodes[0]._payload['Vega']['HomeDir']
        signature_bundle = ''
        logging.info(f"Building signature bundle from validators")
        # build signature bundle using private node keys
        for n in nodes:
            private_key = (n.get_ethereum_private_key())[2:]  # remove 0x
            signature = vega_commands.vega_bridge_erc20_list_asset(
                node_home,
                asset_source,
                private_key,
                self.address,
                str(nonce),
                str(lifetime_limit),
                str(withdraw_threshold))
            signature_bundle += signature[2:].strip('\n')
        signature_bundle_bytes = '0x' + signature_bundle

    def list_asset(self,
                   asset_source,
                   vega_asset_id,
                   lifetime_limit,
                   withdraw_threshold,
                   signature_bundle,
                   nonce,
                   ):
        """
        List a new asset on the ERC20 bridge.
        Signature bundle and nonce are as supplied by Data node list_asset API (or manually generated via nodes).
        """
        logging.info(f"Listing new ERC20 asset on the bridge: {asset_source}")

        try:
            txn_hash = self.instance.functions.list_asset(
                asset_source,
                vega_asset_id,
                int(lifetime_limit),
                int(withdraw_threshold),
                int(nonce),
                signature_bundle).transact({'from': self.main_eth_address})
        except exceptions.SolidityError as exc:
            raise Exception(
                f"failed to list asset: {exc}"
            ) from exc
        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = w3.eth.getTransactionReceipt(txn_hash)
                receipt_status = receipt.status
            except:
                pass
            time.sleep(0.2)
            count += 1
        assert receipt_status == 1, f"Failed to get a successful receipt status for listing asset"
        logging.info(f"Receipt was {receipt}")
        return receipt, txn_hash

    def remove_asset(self, asset_source):
        """
        Remove an asset on the ERC20 bridge
        """
        logging.info(f"Removing ERC20 asset from the bridge: {asset_source}")
        nonce = make_nonce()
        # build signature bundle using private node keys
        nodes = Network.list_nodes(mode='validator')
        node_home = nodes[0]._payload['Vega']['HomeDir']
        signature_bundle = ''
        logging.info(f"Building signature bundle from validators")
        for n in nodes:
            private_key = (n.get_ethereum_private_key())[2:]  # remove 0x
            signature = vega_commands.vega_bridge_erc20_remove_asset(
                node_home,
                asset_source,
                nonce,
                self.address,
                private_key
            )
            signature_bundle += signature[2:].strip('\n')
        signature_bundle_bytes = '0x' + signature_bundle
        try:
            txn_hash = self.instance.functions.remove_asset(
                asset_source,
                int(nonce),
                signature_bundle_bytes).transact({'from': self.main_eth_address})
        except exceptions.SolidityError as exc:
            raise Exception(
                f"failed to list asset: {exc}"
            ) from exc
        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = w3.eth.getTransactionReceipt(txn_hash)
                receipt_status = receipt.status
            except:
                pass
            time.sleep(0.2)
            count += 1
        assert receipt_status == 1, f"Failed to get a successful receipt status for removing asset from bridge"
        return receipt, txn_hash

    def set_asset_limits(self,
                         asset_source,
                         threshold,
                         lifetime_limit):
        logging.info(f"Attempting to set asset limit on erc20 Bridge...")
        nonce = make_nonce()
        # build signature bundle using private node keys
        nodes = Network.list_nodes(mode='validator')
        node_home = nodes[0]._payload['Vega']['HomeDir']
        signature_bundle = ''
        logging.info(f"Building signature bundle from validators")
        for n in nodes:
            private_key = (n.get_ethereum_private_key())[2:]  # remove 0x
            signature = vega_commands.vega_bridge_erc20_set_asset_limits(
                node_home, asset_source, lifetime_limit, threshold, str(nonce), self.address, private_key
            )
            signature_bundle += signature[2:].strip('\n')
        signature_bundle_bytes = '0x' + signature_bundle
        try:
            txn_hash = self.instance.functions.set_asset_limits(
                asset_source,
                int(lifetime_limit),
                int(threshold),
                int(nonce),
                signature_bundle_bytes).transact({'from': self.main_eth_address})
        except exceptions.SolidityError as exc:
            raise Exception(
                f"failed to set_asset_limits {exc}"
            ) from exc
        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = w3.eth.getTransactionReceipt(txn_hash)
                receipt_status = receipt.status
            except:
                pass
            time.sleep(0.2)
            count += 1
        assert receipt_status == 1, f"Failed to get a successful receipt status from set_asset_limits"
        return receipt, txn_hash

    def set_global_resume(self):
        logging.info(f"Attempting to exec global resume on erc20 Bridge...")
        nonce = make_nonce()
        # build signature bundle using private node keys
        nodes = Network.list_nodes(mode='validator')
        node_home = nodes[0]._payload['Vega']['HomeDir']
        signature_bundle = ''
        logging.info(f"Building signature bundle from validators")
        for n in nodes:
            private_key = (n.get_ethereum_private_key())[2:]  # remove 0x
            signature = vega_commands.vega_bridge_erc20_set_global_resume(
                node_home, str(nonce), self.address, private_key
            )
            signature_bundle += signature[2:].strip('\n')
        signature_bundle_bytes = '0x' + signature_bundle
        try:
            txn_hash = self.instance.functions.global_resume(
                int(nonce),
                signature_bundle_bytes).transact({'from': self.main_eth_address})
        except exceptions.SolidityError as exc:
            if 'bridge not stopped' in str(exc):
                return str(exc), None
            raise Exception(
                f"failed to set_global_resume {exc}"
            ) from exc
        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = w3.eth.getTransactionReceipt(txn_hash)
                receipt_status = receipt.status

            except:
                pass
            time.sleep(0.2)
            count += 1
        assert receipt_status == 1, f"Failed to get a successful receipt status from global_resume"

        return receipt, txn_hash

    def erc20_deposits(self,
                       context,
                       token,
                       trader,
                       trader_eth,
                       amount,
                       confirm_event=True,
                       confirm_wallet=True,
                       already_scaled=False):
        logging.info("erc20 Token deposit - start")
        if 'str' in str(type(token)):
            token = Token(token)
        erc20_asset_id = self.get_vega_asset_id(token.address).strip('0x')
        pre_deposit_balance = accountsMod.GetPartyAccountBal(context, trader, "General", erc20_asset_id)
        pubkey = context["pubkeys"][trader]
        if not already_scaled:
            deposit_amt = token.erc20_token_formatter(fixed=amount)
        else:
            deposit_amt = amount
        logging.info(
            f"Running smart contract depositing {deposit_amt} from eth account {trader_eth} to vega wallet {pubkey}")

        start = get_time()
        deposit_logs = self.erc20_deposit_workflow(
            token,
            wallet_public_key=pubkey,
            test_eth_account=trader_eth,
            no_of_tokens_to_mint_override=deposit_amt
        )
        if 'execution reverted' in deposit_logs:  # handles reversions on contract
            return deposit_logs

        assert isinstance(deposit_logs['txn_hash'], str)
        if confirm_event:
            logging.info("Locating EEF deposit event in core events...")
            now = time.time()
            ebus_evnts = utils.scan_events(
                busEventTypeDict.get("Deposit")["Name"],
                state='STATUS_FINALIZED',
                search_list=[deposit_logs['txn_hash']],
                tmout=now + 120,
                rows_reqd=1,
                pubkey=pubkey
            )

            assert len(ebus_evnts) > 0, "unable to find deposit STATUS_FINALIZED event"

        if confirm_wallet:
            expected_wallet_balance = pre_deposit_balance + deposit_amt
            accountsMod.WaitUpdatePartyAccountBal(context, trader, 'General', erc20_asset_id, expected_wallet_balance)
            logging.info(f"Vega wallet deposit confirmed for party {pubkey} new balance is {expected_wallet_balance}")
        logging.info("ERC20 Token deposit - end %s secs" % (get_time() - start))
        return deposit_logs

    def erc20_deposit_workflow(
            self,
            token,
            wallet_public_key,
            test_eth_account,
            no_of_tokens_to_mint_override=None
    ):
        asset_id = self.get_vega_asset_id(token.address)

        # Get balance of account [0] wallet created by ganache
        original_token_balance = token.getTokenWalletBalance(test_eth_account)
        logging.info(f"Token balance before deposit is: {original_token_balance}")
        if no_of_tokens_to_mint_override is not None:
            tokens = no_of_tokens_to_mint_override
        else:
            tokens = token.erc20_token_formatter()  # generate random tokens#

        #  minting tokens into local wallet
        token.issue_token(tokens, test_eth_account, self.main_eth_address)

        # possible there may be already a balance at the eth address with want to issue to
        updated_token_balance = token.getTokenWalletBalance(test_eth_account)
        assert updated_token_balance > original_token_balance, "Token balance has not been increased via issue function"

        logging.info(f"erc20_deposit_workflow After issuing tokens the new updated balance is {updated_token_balance}")

        # use token contract to approve the bridge to spend
        approval_receipt = token.approve_transaction(self.address,
                                                     tokens,
                                                     test_eth_account)
        assert approval_receipt.status == 1, "unable to get receipt for erc20 token approval"

        # use bridge contract instance to deposit tokens
        deposit_receipt, txn_hash = self.depositTokentoVegaWallet(token.address,
                                                                  tokens,
                                                                  wallet_public_key,
                                                                  test_eth_account)
        assert txn_hash, f"Failed to deposit ERC20 token with error: {deposit_receipt}"

        assert deposit_receipt.status == 1, "unable to get receipt for erc20 token deposit"
        logging.info(f"Pubkey {wallet_public_key} deposited {tokens} erc20 tokens")

        event = self.instance.events.Asset_Deposited().processReceipt(deposit_receipt)
        eth_token_balance = token.getTokenWalletBalance(test_eth_account)

        logs_args = event[0].get("args")
        log_dict = dict(logs_args)
        log_dict['txn_hash'] = bytearray(txn_hash).hex()
        log_dict["asset_id"] = asset_id
        log_dict["eth_token_balance"] = eth_token_balance
        log_dict["vega_wallet_balance"] = tokens
        # check final balance on token instance for from account

        assert eth_token_balance < updated_token_balance, "Account token balance has not been reduced"
        logging.info(
            f"Deposit to Vega for pubkey {wallet_public_key} successful/Eth wallet balance is now {eth_token_balance}")
        return log_dict

    def erc20_withdrawals(self,
                          context,
                          token,
                          trader,
                          trader_eth,
                          amount,
                          confirm_withdrawal=True,
                          already_scaled=False,
                          expected_status='STATUS_FINALIZED'):

        logging.info("erc20 Token withdrawals for users - start")
        if 'str' in str(type(token)):
            token = Token(token)
        erc20_asset_id = self.get_vega_asset_id(token.address)
        if erc20_asset_id[0:2] == "0x":
            erc20_asset_id = erc20_asset_id[2:]
        pre_bal = accountsMod.GetPartyAccountBal(context, trader, "General", erc20_asset_id)
        logging.info(f"Pre withdraw vega wallet balance {pre_bal}")

        # sign/confirm withdraw submission
        wth_id = submit_vega_withdraw_asset(context,
                                            trader,
                                            erc20_asset_id,
                                            amount,
                                            trader_eth,
                                            already_scaled=already_scaled,
                                            expected_status=expected_status)

        if expected_status == 'STATUS_REJECTED' and expected_status in wth_id:
            return expected_status

        pubkey = context["pubkeys"][trader]
        response_erc20_vega = get_withdrawal_vega_approval(wth_id)
        logging.info(f"Running smart contract withdrawing {amount} from vega wallet {pubkey} to eth {trader_eth}")
        withdrawal_logs = self.erc20_withdrawal_workflow(
            token,
            wallet_public_key=pubkey,
            response_erc20_vega=response_erc20_vega,
            test_eth_account=trader_eth,
            amount=amount,
            already_scaled=already_scaled
        )

        scaled_withdrawal_amount = token.erc20_token_formatter(fixed=amount) if not already_scaled else amount
        assert confirm_withdraw_success(context, pre_bal, scaled_withdrawal_amount, trader, "General", erc20_asset_id)
        return withdrawal_logs

    def erc20_withdrawal_workflow(self,
                                  token,
                                  wallet_public_key,
                                  response_erc20_vega,
                                  test_eth_account,
                                  amount,
                                  already_scaled=False
                                  ):

        amount = token.erc20_token_formatter(fixed=amount) if not already_scaled else amount
        asset_id = self.get_vega_asset_id(token.address)

        # Get pre withdrawal balance of target eth wallet created by ganache
        token_balance = token.getTokenWalletBalance(test_eth_account)
        logging.info(f"erc20Withdrawal getTokenWalletBalance returns {amount}")

        # use token contract to approve the bridge to spend
        approval_receipt = token.approve_transaction(self.address,
                                                     amount,
                                                     test_eth_account)
        assert approval_receipt.status == 1

        # get default_withdraw_delay from asset to control delay before we
        # run the withdraw asset function

        threshold = self.get_withdraw_threshold(token.address)
        if amount > threshold:
            withdraw_delay = self.get_default_withdraw_delay()
            logging.info(f"Withdrawals - amount {amount} is > threshold {threshold} so "
                         f"there will be a delay {withdraw_delay}s....")
            time.sleep(withdraw_delay)

        withdraw_receipt, txn_hash = self.withdraw_asset_to_ethereum(
            test_eth_account=test_eth_account,
            address=token.address,
            amount=response_erc20_vega.amount,
            nonce=response_erc20_vega.nonce,
            creation=response_erc20_vega.creation,
            signatures=response_erc20_vega.signatures)
        assert withdraw_receipt.status == 1, f"Withdrawal failed: {withdraw_receipt}, {txn_hash}"

        # check final balance on token instance for from account

        logging.info(f"Contract withdrawal hash {txn_hash} receipt {withdraw_receipt}")

        final_token_balance = token.getTokenWalletBalance(test_eth_account)
        logs = self.instance.events.Asset_Withdrawn().processReceipt(withdraw_receipt)
        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        log_dict['txn_hash'] = bytearray(txn_hash).hex()
        log_dict["asset_id"] = asset_id

        assert final_token_balance > token_balance, "Eth account token balance has not been increased due to withdrawal"
        logging.info("Withdrawal from pubkey %s successful" % wallet_public_key)
        return log_dict

    def get_vega_asset_id(self, asset_source):
        asset_id = self.instance.functions.get_vega_asset_id(asset_source).call()
        hex_asset_id = asset_id.hex()
        return hex_asset_id

    def depositTokentoVegaWallet(self,
                                 asset_source,
                                 amount,
                                 wallet_public_key,
                                 eth_account):
        logging.info(f"Contract function to deposit {amount} tokens to vega wallet {wallet_public_key}")
        deposit_receipt = None
        try:
            txn_hash = self.instance.functions.deposit_asset(
                asset_source,
                amount,
                wallet_public_key).transact(
                {'from': eth_account})
        except exceptions.SolidityError as exc:
            logging.info(f"Contract error {exc}")
            return str(exc), None
        else:
            deposit_receipt_status = 0
            count = 0
            while deposit_receipt_status == 0 and (count < 15):
                try:
                    deposit_receipt = w3.eth.getTransactionReceipt(txn_hash)
                    deposit_receipt_status = deposit_receipt.status
                except:
                    pass
                time.sleep(0.2)
                count += 1
            assert deposit_receipt_status == 1, f"Failed to get a successful receipt status from deposit_asset: {deposit_receipt}"
        return deposit_receipt, txn_hash

    def withdraw_asset_to_ethereum(
            self,
            test_eth_account,
            address,
            amount,
            nonce,
            creation,
            signatures):
        logging.info("Withdraw Asset signatures %s" % signatures)
        logging.info("Withdraw Asset address %s" % address)
        logging.info("Withdraw Asset amount %s" % int(amount))
        logging.info("Withdraw Asset creation %s" % int(creation))
        logging.info("Withdraw Asset nonce %s" % int(nonce))
        eth_target_address = Web3.toChecksumAddress(test_eth_account)
        logging.info("Withdraw Asset eth_target_address %s" % eth_target_address)
        bytes_signature = signatures
        txn_hash = self.instance.functions.withdraw_asset(
            address,
            int(amount),
            eth_target_address,
            int(creation),
            int(nonce),
            bytes_signature).transact({'from': test_eth_account})

        withdrawal_receipt_status = 0
        withdrawal_receipt = None
        now = time.time()
        while time.time() < now + 15:
            try:
                withdrawal_receipt = w3.eth.getTransactionReceipt(txn_hash)
                withdrawal_receipt_status = withdrawal_receipt.status
            except:
                pass
            if withdrawal_receipt_status != 0:
                break
            time.sleep(0.2)
        assert withdrawal_receipt_status == 1, f"Failed to get a successful receipt status from withdraw_asset"
        return withdrawal_receipt, txn_hash

    def get_contract_deposit_trx_receipt(self, receipt):
        return self.instance.events.Stake_Deposited().processReceipt(receipt)

    def get_contract_withdrawal_trx_receipt(self, receipt):
        return self.instance.events.Stake_Removed().processReceipt(receipt)

    def get_default_withdraw_delay(self):
        default_withdraw_delay = self.instance.functions.default_withdraw_delay().call()
        return default_withdraw_delay

    def get_asset_source(self, asset_id):
        asset_source = self.instance.functions.get_asset_source(asset_id).call()
        return asset_source

    def is_asset_listed(self, asset_source):
        asset_source = self.instance.functions.is_asset_listed(asset_source).call()
        return asset_source

    def get_withdraw_threshold(self, asset_source):
        withdraw_threshold = self.instance.functions.get_withdraw_threshold(asset_source).call()
        return withdraw_threshold

    def get_asset_deposit_lifetime_limit(self, asset_source):
        limit = self.instance.functions.get_asset_deposit_lifetime_limit(asset_source).call()
        return limit

    def set_exempt_depositor(self, eth_account):
        try:
            txn_hash = self.instance.functions.exempt_depositor().transact({'from': eth_account})
        except exceptions.SolidityError as exc:
            if 'sender already exempt' in str(exc):
                return str(exc)
            raise Exception(
                f"failed to exempt etheremum address {exc}"
            ) from exc

        trx_receipt = 0
        count = 0
        while trx_receipt == 0 and (count < 15):
            try:
                trx_receipt = w3.eth.getTransactionReceipt(txn_hash)
            except:
                pass
            time.sleep(0.2)
            count += 1
        return trx_receipt, txn_hash

    def set_revoke_exempt_depositor(self, eth_account):
        try:
            txn_hash = self.instance.functions.revoke_exempt_depositor().transact({'from': eth_account})
        except exceptions.SolidityError as exc:
            raise Exception(
                f"failed to revoke exemption etheremum address {exc}"
            ) from exc

        trx_receipt = 0
        count = 0
        while trx_receipt == 0 and (count < 15):
            try:
                trx_receipt = w3.eth.getTransactionReceipt(txn_hash)
            except:
                pass
            time.sleep(0.2)
            count += 1
        return trx_receipt, txn_hash

    def get_is_exempt_depositor(self, eth_address):
        exempt = self.instance.functions.is_exempt_depositor(eth_address).call()
        return exempt

    def set_withdraw_delay(self,
                           withdrawal_delay,
                           withdrawal_uom):
        logging.info(f"Setting withdrawal delay on erc20 Bridge {withdrawal_delay}{withdrawal_uom}...")
        nonce = make_nonce()
        # build signature bundle using private node keys
        nodes = Network.list_nodes(mode='validator')
        node_home = nodes[0]._payload['Vega']['HomeDir']
        signature_bundle = ''
        logging.info(f"Building signature bundle from validators")
        for n in nodes:
            private_key = (n.get_ethereum_private_key())[2:]  # remove 0x
            signature = vega_commands.vega_bridge_erc20_set_withdraw_delay(
                node_home, str(withdrawal_delay) + withdrawal_uom, str(nonce), self.address, private_key
            )
            signature_bundle += signature[2:].strip('\n')
        signature_bundle_bytes = '0x' + signature_bundle
        try:
            txn_hash = self.instance.functions.set_withdraw_delay(
                withdrawal_delay,
                int(nonce),
                signature_bundle_bytes).transact({'from': self.main_eth_address})
        except exceptions.SolidityError as exc:
            raise Exception(
                f"failed to set_withdraw_delay {exc}"
            ) from exc

        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = w3.eth.getTransactionReceipt(txn_hash)
                receipt_status = receipt.status

            except:
                pass
            time.sleep(0.2)
            count += 1
        return receipt, txn_hash

    def set_global_stop(self):
        logging.info(f"Attempting to exec global stop on erc20 Bridge...")
        nonce = make_nonce()
        # build signature bundle using private node keys
        nodes = Network.list_nodes(mode='validator')
        node_home = nodes[0]._payload['Vega']['HomeDir']
        signature_bundle = ''
        logging.info(f"Building signature bundle from validators")
        for n in nodes:
            private_key = (n.get_ethereum_private_key())[2:]  # remove 0x
            signature = vega_commands.vega_bridge_erc20_set_global_stop(
                node_home, str(nonce), self.address, private_key
            )
            signature_bundle += signature[2:].strip('\n')
        signature_bundle_bytes = '0x' + signature_bundle
        try:
            txn_hash = self.instance.functions.global_stop(
                int(nonce),
                signature_bundle_bytes).transact({'from': self.main_eth_address})
        except exceptions.SolidityError as exc:
            raise Exception(
                f"failed to set_global_stop {exc}"
            ) from exc
        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = w3.eth.getTransactionReceipt(txn_hash)
                receipt_status = receipt.status

            except:
                pass
            time.sleep(0.2)
            count += 1
        assert receipt_status == 1, f"Failed to get a successful receipt status from global_stop"
        return receipt, txn_hash


def ContractEventStreamCheck(ebus_events, objectref, field_dict):
    found_event = False
    match_event = None
    for event in ebus_events:

        logging.debug(event)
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


def Delegate_Submission(context,
                        node_id,
                        trader,
                        amount,
                        wallet_err=None,
                        tx_err=None,
                        ):
    submission = cmd.DelegateSubmission(node_id=node_id, amount=str(int(amount)))
    req = {
        'delegateSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    logging.info(
        f"Delegate Submission {req} in block {apiMod.get_api_statistics().statistics.block_height} epoch {apiMod.getEpochData().epoch.seq}")
    resp = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info("Wallet signing %s" % resp)
    logging.info("Delegate Submission signed" % req)

    # check for tx_error
    txerr_event = None
    try:
        txHash = resp['txHash']
    except KeyError:
        pass
    except TypeError:
        pass
    else:
        txerr_event = utils.find_tx_error_event_by_hash(txHash, timeout=3)
        logging.info(f"Post TX found tx_error---->{txerr_event}")
    if (not wallet_err or tx_err):
        assert "txHash" in resp, f"Got error delegating submission. Wallet resp: {resp}, TXERROR: {txerr_event}"
    elif wallet_err:
        assert wallet_err in resp, f"Did not find expected wallet error {wallet_err} in {resp}"
    else:
        assert tx_err in txerr_event, f"Did not find expected tx error {tx_err} in {txerr_event}"
    return resp


def wait_for_delegation(context,
                        node_id,
                        trader,
                        amount,
                        timeout=10):
    found = False
    now = time.time()
    while not found and time.time() < now + timeout:
        deles = apiMod.get_api_delegations(trader, node_id=node_id, epoch_seq=apiMod.getEpochData().epoch.seq + 1)[
            "delegations"]
        if len(deles) > 0:
            for dele in deles:
                if dele['nodeId'] == node_id and dele["amount"] == str(amount):
                    logging.info(f"Found expected delegation for party: {trader} to {node_id}, amount: {amount}")
                    found = True
                    break
        logging.info("Waiting for delegation")
        time.sleep(0.2)

    assert found, f"Did not find expected delegation {node_id}, {amount} in: {deles}"


def undelegate_all_for_party(party):
    """Undelegates all stake for a party."""
    from managers.layer import Prep_data
    pubkey = Prep_data.context["pubkeys"][party]
    logging.info(f"Undelegating stake for party: {pubkey}")
    nodes = apiMod.get_node_details()
    for node in nodes:
        deles = apiMod.get_api_delegations(pubkey, node_id=node['id'],
                                           epoch_seq=apiMod.getEpochData().epoch.seq + 1)['delegations']
        if len(deles) > 0:
            dele = deles[0]
            undelegate_Submission(Prep_data.context, node['id'], party, dele['amount'])
        else:
            logging.info(f"Found no delegations for party: {pubkey}, node: {node['id']}")
    # Now wait for this to become true
    now = time.time()
    while time.time() <= now + 10:
        found = False
        for node in nodes:
            deles = apiMod.get_api_delegations(pubkey, node_id=node['id'],
                                               epoch_seq=apiMod.getEpochData().epoch.seq + 1)['delegations']
            if len(deles) != 0:
                for dele in deles:
                    if int(dele['amount']) > 0:
                        found = True
                        logging.info(f"Found delegation for node: {node['id']}, amount: {dele['amount']}")
            logging.info(f"No delegation found for node: {node['id']}")

        if not found:
            break
        logging.info("Waiting for party to undelegate.")
        time.sleep(0.2)
    assert not found, "Did not manage to undelegate in within timeout."


def undelegate_Submission(context,
                          node_id,
                          trader,
                          amount):
    submission = cmd.UndelegateSubmission(node_id=node_id, amount=amount, method='METHOD_NOW')
    req = {
        'undelegateSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    logging.info("UnDelegate Submission %s" % req)
    resp = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info("Wallet signing %s" % resp)
    logging.info("UnDelegate Submission signed" % req)

    # check for tx_error
    try:
        txHash = resp['txHash']
    except KeyError:
        pass
    except TypeError:
        pass
    else:
        txerr_event = utils.find_tx_error_event_by_hash(txHash, timeout=3)
        logging.info(f"Post TX found tx_error---->{txerr_event}")
    return resp


def get_eth_accounts():
    return w3.eth.accounts


def set_stake_holder(context,
                     no_tokens,
                     eth_account=None,
                     pub_wallet=None,
                     idx=None,
                     skip_vega_confirm=False,
                     already_scaled=False):
    staking_bridge = StakingBridge()
    erc20_bridge = ERC20Bridge()
    token = Token()  # default to VEGA

    if no_tokens is None:
        logging.info(f"Tokens not supplied - will default spam minimum for proposals")
        np = genesis.Genesis()
        no_tokens = int(np.spam_protection_proposal_min_tokens)
    else:
        if not already_scaled:
            no_tokens = token.erc20_token_formatter(no_tokens)
    if pub_wallet is None:
        stake_holder, pub_wallet = utils.setup_quick_user(context)
        top_up = False
    else:
        logging.info(f"Vega wallet supplied - will attempt top-up existing stake")
        stake_holder = utils.inverse_trader_lookup(context, pub_wallet)
        top_up = True

    # ensure eth_account is supplied if running worker pool
    if eth_account is None:
        if idx is None:
            idx = random.randint(0, 9)
        # resolve random eth account from unique sequencer to issue and stake from/to
        eth_account = get_eth_accounts()[idx]
    else:
        # eth account supplied as non-unique index for pool?
        if len(str(eth_account)) == 1:
            eth_account = get_eth_accounts()[eth_account]

    if top_up:
        cur_bal = staking_bridge.stakingBridgeBalance(eth_account, pub_wallet)
    else:
        cur_bal = 0

    token.issue_token(no_tokens,
                      eth_account,
                      erc20_bridge.main_eth_address)
    balanceOf = token.getTokenWalletBalance(eth_account)
    logging.info(f"erc20 bridge {token.address} token balance {balanceOf} for eth_account {eth_account}")

    approval_receipt = token.approve_transaction(staking_bridge.address,
                                                 no_tokens,
                                                 eth_account)
    assert approval_receipt.status == 1

    logging.info(f'Stake VEGA {no_tokens} tokens to staking bridge for wallet {pub_wallet} eth_account {eth_account}')
    stake_receipt = staking_bridge.stakeAssetToStakingBridge(no_tokens,
                                                             pub_wallet,
                                                             eth_account)

    assert stake_receipt.status == 1

    if not skip_vega_confirm:
        stake_linkings_confirmed = confirm_stake_linkings(pub_wallet, no_tokens)
        assert stake_linkings_confirmed
    return stake_holder, pub_wallet, eth_account, no_tokens


def return_VEGA_asset_details():
    return "VEGA", "b4f2726571fbe8e33b442dc92ed2d7f0d810e21835b7371a7915a365f07ccd9b"  # VEGA


def return_VEGA_asset_id():
    return "b4f2726571fbe8e33b442dc92ed2d7f0d810e21835b7371a7915a365f07ccd9b"


def get_normalised_score(node_details, node_id, totalStake, minVal, numVall, compLevel):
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
    logging.info(f"normalisedScore is {normalisedScore}")
    return normalisedScore


def setup_stakeholders(context, staking_profile):
    logging.info("Setup stakeholders - start")
    start = get_time()

    responses = []
    for sp in staking_profile:
        result = set_stake_holder(context, sp["stake"], sp["eth_account"])
        responses.append(result)

    evtBusTypeList = [busEventTypeDict.get("Staking")["Name"]]
    state = 'STATUS_ACCEPTED'
    for r in responses:
        pubKey = context["pubkeys"][r[0]]
        accepted_event = {
            'status': state,
            'party': pubKey,
            'amount': str(r[3]),
            'type': 'TYPE_LINK'
        }
        tx_hash = r[4]
        now = time.time()

        staking_events = utils.scan_events(
            evtBusTypeList, search_list=[], tmout=now + 60, pubkey=pubKey, extra=tx_hash, state=state
        )
        if len(staking_events) == 0:
            raise Exception(f"Cant find stake linking event {accepted_event}")

        if len(staking_events) > 1:
            raise Exception(f"Multiple stake linking events found {accepted_event}")
    logging.info("Setup stakeholders - end %s secs" % (get_time() - start))
    logging.info("\n" * 3)
    return responses


def delegate_stake_to_nodes(context, delegation_profile, proposers):
    logging.info("Delegate stake to nodes - start")
    start = get_time()
    all_nodes = apiMod.get_node_details()
    for delegate in delegation_profile:
        node_id = all_nodes[delegate['node']].get('id')
        trader = proposers[delegate['trader']]
        tokens = format(delegate["vega_tokens"], '.0f')
        resp = Delegate_Submission(context, node_id, trader, str(tokens).encode('utf-8'))
        assert "errors" not in resp, "Delegate_Submission returned an error %s" % resp
    logging.info("Delegate stake to nodes - end %s secs" % (get_time() - start))
    logging.info("\n" * 3)


def get_validator_details_from_nodewallet():
    # Try logging on to the wallet
    wcli = walletsMod.WalletClient(BASE_URL["walletserver"])
    r = wcli.login(VALIDATOR_CONSTANTS["validator_node0_wallet"],
                   VALIDATOR_CONSTANTS["validator_node0_nodewallet_pass"])
    keys = wcli.listkeys()
    j_keys = json.loads(keys.text)
    validator_pub_key = j_keys["keys"][0].get("pub")

    validator_node_id = None
    node_details = apiMod.get_node_details()
    for n in node_details:
        if validator_pub_key == n["pubKey"]:
            validator_node_id = n["id"]

    return validator_pub_key, validator_node_id


def get_wallet_token_dv(node_idx):
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    ruser = utils.stringRand(10)
    file_path = f"{NETWORK_HOME_PATH}/vega/node-eth-keys/wallet-mnemonics.json"
    with open(file_path, 'r') as mn_data:
        ganache_mnemonic = json.load(mn_data)[str(node_idx)]
        node_mnemonic = ganache_mnemonic['mnemonic']
        r = wcli.importMnemonic(ruser, good_pass, node_mnemonic)
        assert r.status_code == 200
        key_pairs = wcli.generatekey(good_pass, metadata=[]).text
        pubkey = json.loads(key_pairs)['key']['pub']
        return ruser, pubkey


def get_wallet_token_capsule(node_idx):
    wcli = Wallet.WalletClient(BASE_URL["walletserver"])
    ruser = utils.stringRand(10)
    nodes_data = Network.list_nodes(mode="validator")
    node_data = nodes_data[node_idx]
    node_mnemonic = node_data.get_vega_wallet_recovery_phrase()
    r = wcli.importMnemonic(ruser, good_pass, node_mnemonic)
    assert r.status_code == 200
    key_pairs = wcli.generatekey(good_pass, metadata=[]).text
    pubkey = json.loads(key_pairs)['key']['pub']
    return ruser, pubkey


def wallet_return_token(node_idx):
    if (USE_VEGACAPSULE):
        return get_wallet_token_capsule(node_idx)

    return get_wallet_token_dv(node_idx)


def all_nodes_self_delegate(context, initial_only=False, tokens=None, already_scaled=False):
    node_details = apiMod.get_node_details()
    if initial_only:
        total_stakedByOperator = sum(map(lambda dele: int(dele['stakedByOperator']), node_details))
        if total_stakedByOperator > 0:
            logging.info(
                f"Short circuit validator self-delegation - found total stakedByOperator {total_stakedByOperator}")
            return
    node_count = len(node_details)
    pool = utils.return_pool(workers=node_count)
    np = genesis.Genesis()
    
    if tokens is None:
        tokens = str(np.spam_protection_delegation_min_tokens)
    elif not already_scaled:
        token = Token()
        tokens = token.erc20_token_formatter(tokens)

    logging.info(f"Running staking/self-delegations for {node_count} nodes ({tokens} VEGA token)")
    func_calls = []
    for node_detail in node_details:
        node_idx = get_node_idx_for_node(node_detail['pubKey'])
        async_result = pool.apply_async(self_delegate, (context, node_idx, tokens, True))
        func_calls.append(async_result)
    results = []
    pool.close()
    pool.join()
    for r in func_calls:
        logging.info("Getting results")
        results.append(r.get())
    return results


def all_nodes_undelegate():
    """
    Undelegate all self delegations from all nodes
    Undelegate all delegator delegators from all nodes
    """

    profiles = []
    for node_detail in apiMod.get_node_details():
        n_staked_total = int(node_detail["stakedByOperator"])
        if n_staked_total > 0:
            node_idx = get_node_idx_for_node(node_detail['pubKey'])
            logging.info(f'Undelegating node: {node_idx=}')
            logging.info(f'Undelegating node: {node_detail["pubKey"]=}')
            profiles.append(
                {
                    "node_idx": node_idx,
                    "tokens": n_staked_total,
                    "already_scaled": True
                }
            )
    if len(profiles) == 0:
        logging.info(f"all stakedByOperator already 0, nothing to do")
        return

    prep_data.submit_to_pool(prep_data.context, self_undelegate, profiles)


def remove_self_stake(context, node_detail):

    staking_bridge = StakingBridge()
    node_wallet_pk = node_detail["pubKey"]
    node_idx = get_node_idx_for_node(node_detail['pubKey'])
    account = get_eth_accounts()[node_idx]

    current_balance = staking_bridge.stakingBridgeBalance(account, node_wallet_pk)
    if current_balance == 0:
        return
    logging.info(f"found postive balance {current_balance} eth {account} vegakey {node_wallet_pk} nodeid {node_detail['id']}")
    staking_bridge.removeStakeFromStakingBridge(current_balance, node_wallet_pk, account)
    balance = staking_bridge.stakingBridgeBalance(account, node_wallet_pk)
    assert balance == 0, f"expected 0 balance got {balance} for {account}"


def remove_stake_from_bridge(context, party_id=None, eth_account=None):

    staking_bridge = StakingBridge()
    if eth_account is None:
        eth_account = get_eth_accounts()[5]
    current_balance = staking_bridge.stakingBridgeBalance(eth_account, party_id)
    if current_balance == 0:
        return
    logging.info(f"found postive balance {current_balance} eth {eth_account} vegakey {party_id}")
    staking_bridge.removeStakeFromStakingBridge(current_balance, party_id, eth_account)
    balance = staking_bridge.stakingBridgeBalance(eth_account, party_id)
    assert balance == 0, f"expected 0 balance got {balance} for {eth_account}"


def transfer_stake_to_another_eth_account(context, party_id=None, amount=None, from_eth_account=None, to_eth_account=None, already_scaled=False):

    staking_bridge = StakingBridge()
    token = Token()

    if to_eth_account is None:
        to_eth_account = get_eth_accounts()[5]
    if not already_scaled:
        amount = token.erc20_token_formatter(amount)

    current_balance = staking_bridge.stakingBridgeBalance(from_eth_account, party_id)
    if current_balance == 0:
        return
    logging.info(f"found postive balance {current_balance} eth {from_eth_account} vegakey {party_id}")
    staking_bridge.transferStake(staking_amt=amount,wallet_public_key=party_id,from_address=from_eth_account,to_address=to_eth_account)
    balance = staking_bridge.stakingBridgeBalance(to_eth_account, party_id)
    assert balance == amount, f"expected {amount} balance got {balance} for {to_eth_account}"


def all_nodes_remove_self_stake():
    """
    Remove all stake from the bridge that was added during self-delegations
    """
    
    # generate input profile
    profiles = []
    for node in apiMod.get_node_details():
        profiles.append(
            {
                "node_detail": node,
            }
        )

    # pool it
    prep_data.submit_to_pool(prep_data.context, remove_self_stake, profiles)



def self_delegate(context, node_idx, tokens, already_scaled=False):
    logging.info(f"Self delegating for node: {node_idx} {tokens}")
    if not already_scaled:
        token = Token()
        scaled_tokens = token.erc20_token_formatter(tokens)
        already_scaled = True
    else:
        scaled_tokens = tokens
    node_details = apiMod.get_node_details()
    ruser, node_wallet_pk = wallet_return_token(node_idx)
    context['pubkeys'][ruser] = node_wallet_pk
    node_id = [n['id'] for n in node_details if n['pubKey'] == node_wallet_pk][0]
    assert node_id is not None
    start_stake = int(apiMod.get_node_details(node=node_id)['stakedByOperator'])
    logging.info(
        f"Running staking/self-delegations for {node_id} ({scaled_tokens} VEGA token), start stake {start_stake}")
    set_stake_holder(context,
                     int(scaled_tokens),
                     eth_account=node_idx,
                     pub_wallet=node_wallet_pk,
                     already_scaled=already_scaled)

    # utils.pause_until_new_epoch()
    delegate_resp = Delegate_Submission(context, node_id, ruser, str(scaled_tokens))
    assert 'txHash' in delegate_resp, f"{delegate_resp}"
    utils.pause_until_new_epoch()
    logging.info(f"Validator id {node_id} self-delegated {scaled_tokens} from vega wallet {node_wallet_pk}")
    now = time.time()
    updated_stakedByOperator = 0
    while now + 20 > time.time():
        updated_stakedByOperator = apiMod.get_node_details(node=node_id)['stakedByOperator']
        if int(updated_stakedByOperator) == start_stake + int(scaled_tokens):
            logging.info(f"updated_stakedByOperator {updated_stakedByOperator} == {start_stake} + {int(scaled_tokens)}")
            break
        time.sleep(0.1)
    assert int(updated_stakedByOperator) == start_stake + int(
        scaled_tokens), f"delegation not seen in data node expected {start_stake + int(scaled_tokens)} got {int(updated_stakedByOperator)}"
    return int(updated_stakedByOperator), start_stake, int(scaled_tokens)


def self_undelegate(context, node_idx, tokens, already_scaled=False):
    node_details = apiMod.get_node_details()
    if not already_scaled:
        str_tokens = str(Token().erc20_token_formatter(tokens))
    else:
        str_tokens = str(tokens)
    ruser, node_wallet_pk = wallet_return_token(node_idx)
    context['pubkeys'][ruser] = node_wallet_pk
    node_id = [n['id'] for n in node_details if n['pubKey'] == node_wallet_pk][0]
    assert node_id is not None
    start_stake = int(apiMod.get_node_details(node=node_id)['stakedByOperator'])
    logging.info(f"Running self-undelegations for {node_id} ({tokens} VEGA token) start_stake {start_stake}")
    undelegate_resp = undelegate_Submission(context,
                                            node_id,
                                            ruser,
                                            str_tokens)
    assert 'txHash' in undelegate_resp, f"{undelegate_resp}"
    utils.pause_until_new_epoch()
    logging.info(
        f"Validator id {node_id} self-undelegated {str_tokens} to staking bridge via vega wallet {node_wallet_pk}")
    now = time.time()
    updated_stakedByOperator = 0
    while now + 60 > time.time():
        updated_stakedByOperator = apiMod.get_node_details(node=node_id)['stakedByOperator']
        if int(updated_stakedByOperator) == start_stake - int(str_tokens):
            logging.info(f"updated_stakedByOperator {updated_stakedByOperator} == {start_stake} - {int(str_tokens)}")
            break
        time.sleep(0.1)
    remaining_node_stake = int(apiMod.get_node_details(node=node_id)['stakedByOperator'])
    assert int(updated_stakedByOperator) == start_stake - int(
        str_tokens), f"undelegation not seen in data node expected {start_stake - int(str_tokens)} got {int(updated_stakedByOperator)}"
    return int(updated_stakedByOperator), start_stake, str_tokens, remaining_node_stake


@timefunc
def confirm_stake_linkings(pubkey, staked_tokens, status='STATUS_ACCEPTED'):
    c = 0
    logging.info(f"Waiting for {staked_tokens} stake linkings confirmation for party {pubkey} at status {status}")
    req = trd.PartyStakeRequest(party=pubkey)
    confirmed_stake = False
    now = time.time()
    while now + 60 > time.time() and not confirmed_stake:
        c += 1
        try:
            stake_object = grpc_stub_trd_data().PartyStake(req)
            stake_linkings_list = stake_object.stake_linkings
            if c % 4 == 0:
                logging.info(f"Party Stake Linking response...{stake_linkings_list}")
        except grpc.RpcError:
            continue
        except Exception as err:
            logging.info(f"PartyStake error {err}")
        else:
            for sl in stake_linkings_list:
                sl_status = events.events._STAKELINKING_STATUS.values_by_number[sl.status].name
                sl_amount = int(sl.amount)
                if sl_amount == staked_tokens and sl_status == status:
                    confirmed_stake = True
        time.sleep(0.5)
    if not confirmed_stake:
        logging.info(f"Protocol fails to confirmed staking for {pubkey} {staked_tokens} tokens")
    else:
        logging.info(f"Protocol confirms staking for {pubkey} {staked_tokens} tokens")
    return confirmed_stake

@timefunc
def confirm_stake_available(pubkey, exp_bal):
    c = 0
    logging.info(f"Waiting for currentStakeAvailable {exp_bal} stake linkings confirmation for party {pubkey}")
    req = trd.PartyStakeRequest(party=pubkey)
    confirmed_stake = False
    now = time.time()
    while now + 60 > time.time() and not confirmed_stake:
        c += 1
        try:
            stake_object = grpc_stub_trd_data().PartyStake(req)
            stake_current_stake_available = stake_object.current_stake_available
            if c % 4 == 0:
                logging.info(f"Party Stake Linking stake_current_stake_available response...{stake_current_stake_available}")
        except grpc.RpcError:
            continue
        except Exception as err:
            logging.info(f"PartyStake error {err}")
        else:
            if int(stake_current_stake_available) == int(exp_bal):
                logging.info(f"{stake_object}")
                confirmed_stake = True
        time.sleep(0.5)
    if not confirmed_stake:
        logging.info(f"Protocol fails to confirmed currentStakeAvailable for {pubkey} {exp_bal} tokens")
    else:
        logging.info(f"Protocol confirms currentStakeAvailable for {pubkey} {exp_bal} tokens")
    return confirmed_stake


def setup_reward_pool(context, wait_for_balance=False):
    """Puts tokens in the global reward pool. Optionally waits for the balance to appear."""
    pool_start = get_time()
    epoch_data = apiMod.getEpochData()
    reward_epoch_expiry_time = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    logging.info(f"Current epoch expires at: {reward_epoch_expiry_time}. Current time is {time.time()}")
    assert not (wait_for_balance and (reward_epoch_expiry_time - time.time() < 30)), \
        "Probably not safe to call this function when epoch end is so close."
    logging.info("Deposit rewards pool- start")
    vega_pool = '0' * 64
    tokens = 100
    deposit_vega_in_pubkey(vega_pool, tokens=tokens, wait_for_balance=False)
    logging.info("Deposit rewards pool- end %s secs" % (get_time() - pool_start))
    if wait_for_balance:
        timeout = 60
        c = 0
        start = time.time()
        balance = int(apiMod.get_api_asset_reward_pool())
        expected_balance = tokens * 10 ** 18
        while (time.time() - start < timeout) and balance != expected_balance:
            time.sleep(0.2)
            balance = int(apiMod.get_api_asset_reward_pool())
            c += 1
            if c % 5 == 0:
                logging.info(f"Global reward balance is: {balance}")
        assert balance == expected_balance


def deposit_vega_in_pubkey(pubkey, tokens=100, wait_for_balance=False):
    """Handles depositing vega into a vegawallet, taking some default values for the source of that vega. Optionally
    waits for vega to be deposited."""

    token = Token()
    erc20_bridge = ERC20Bridge()
    main_eth_account = get_eth_accounts()[0]
    erc20_bridge.erc20_deposit_workflow(
        token,
        wallet_public_key=pubkey,
        test_eth_account=main_eth_account,
        no_of_tokens_to_mint_override=token.erc20_token_formatter(fixed=tokens)
    )
    if wait_for_balance:
        timeout = 60
        c = 0
        start = time.time()

        def get_vega_balance():
            accts = apiMod.get_api_accounts(pubkey, asset=return_VEGA_asset_details()[1])["accounts"]
            balance = 0 if len(accts) == 0 else int(accts[0]['balance'])
            if balance != 0:
                assert len(accts) == 1
            return balance

        balance = get_vega_balance()
        expected_balance = astsMod.scale_to_asset_decimal_places(return_VEGA_asset_details()[1], tokens)
        while (time.time() - start < timeout) and balance != expected_balance:
            time.sleep(0.2)
            balance = get_vega_balance()
            c += 1
            if c % 5 == 0:
                logging.info(f"{pubkey} VEGA balance is: {balance}")
        logging.info(f"{pubkey} VEGA balance is: {balance}")
        assert balance == expected_balance
        return balance


def ensure_eth_account_is_imported(eth_priv_key, eth_address):
    """
    Given a key-pair imports eth_priv_key into ganache so that an account exists on
    the blockchain. The account is also then given enough ether to perform at transactions
    Note: as far as I can see there is no way to check that an account exists, but there is
    also no harm in importing it twice
    """

    logging.info(f"adding account for eth-address: {eth_priv_key}")
    account = w3.eth.account.from_key(eth_priv_key)

    # sanity check: ganache will derive the public-key/address from the private-key
    # if it mismatches it means the underlying cryptography has changed in eth but not in
    # vega. Its unlikely to happen, but if it does it would be nice to know
    assert account.address == eth_address, f"address mismatch {account.address} {eth_address}"

    # check we have enough balance for at least one transaction (1000000 is the max block gas)
    if w3.eth.get_balance(eth_address) > 1000000:
        logging.info(f"account already exists with enough balance: {w3.eth.get_balance(eth_address)}")
        return account

    # find builtin account with the most balance to spare
    builtin_account = max(get_eth_accounts(), key=w3.eth.get_balance)
    value = w3.toWei(1, "ether")
    txn = {
        "from": builtin_account,
        "to": eth_address,
        "value": value,
        "gas": 21000,
        "gasPrice": 0
    }
    txn_hash = w3.eth.send_transaction(txn)
    receipt = w3.eth.wait_for_transaction_receipt(txn_hash)
    assert receipt['status'] == 1, f"failed to transfer ether to new account"

    logging.info(f"balance of newly imported address: {w3.eth.get_balance(eth_address)}")
    return account


class MultiSigControlContract:
    """
    Class that allows interactions with the multisig control contract
    """

    def __init__(self, eth_private_key, eth_address):
        """
        Instantiates an instance of the multisig control contract with the details of the
        of an ethereum account that will be the submitter for add/remove signer calls
        """
        instance, _ = web3_instance(get_ethereum_addresses('MultisigControl'), 'MultisigControl_ABI')
        self._multisig = instance

        self._priv_key = eth_private_key
        self._eth_address = self.sanitise_address(eth_address)

    def used_nonces(self):
        return self._multisig.used_nonces().call()

    def get_valid_signer_count(self):
        """
        Return the number of signers on the multsig control contract
        """
        return self._multisig.functions.get_valid_signer_count().call()

    def is_valid_signer(self, signer):
        """
        Return whether the given signer is on the multisig control contract
        """
        signer = self.sanitise_address(signer)
        return self._multisig.functions.is_valid_signer(signer).call()

    @staticmethod
    def sanitise_address(address):
        assert w3.isAddress(address), f"is not a valid eth address {address}"
        return w3.toChecksumAddress(address)

    @staticmethod
    def _send_raw_transaction(account, txn):
        """
        Sign and send the given transaction, waiting for it to be minted.
        """
        signed_txn = account.signTransaction(txn)
        w3.eth.sendRawTransaction(signed_txn.rawTransaction)
        txn_hash = w3.toHex(w3.keccak(signed_txn.rawTransaction))

        logging.info("waiting for eth-transaction receipt...")
        receipt = w3.eth.wait_for_transaction_receipt(txn_hash)

        assert receipt["status"] == 1, f"ethereum transaction failed {receipt}"

    def add_signer(self, new_signer, nonce, signatures):
        """
        Call add_signer on the contract to add new_signer using the given signature bundle
        """
        new_signer = self.sanitise_address(new_signer)
        assert not self._multisig.functions.is_valid_signer(
            new_signer).call(), f"trying to add signer that is already on the contract {new_signer}"
        if signatures.startswith("0x"):
            signatures = signatures[2:]

        # make sure the submitter's account exists and has some balance
        account = ensure_eth_account_is_imported(self._priv_key, self._eth_address)

        transaction = self._multisig.functions.add_signer(
            new_signer,
            int(nonce),
            bytes.fromhex(signatures)).buildTransaction({
            'gas': 1000000,
            'gasPrice': 0,
            'from': account.address,
            'nonce': w3.eth.getTransactionCount(account.address)
        })
        self._send_raw_transaction(account, transaction)

        assert self._multisig.functions.is_valid_signer(
            new_signer).call(), f"new_signer {new_signer} is not listed on multisig contract"

    def remove_signer(self, old_signer, nonce, signatures):
        """
        Call remove_signer on the contract to remove old_signer using the given signature bundle
        """

        # sanitise inputs
        old_signer = self.sanitise_address(old_signer)
        assert self._multisig.functions.is_valid_signer(
            old_signer).call(), f"trying to remove signer that is not on the contract {old_signer}"

        if signatures.startswith("0x"):
            signatures = signatures[2:]

        # make sure the submitter's account exists and has some balance
        account = ensure_eth_account_is_imported(self._priv_key, self._eth_address)

        transaction = self._multisig.functions.remove_signer(
            old_signer,
            int(nonce),
            bytes.fromhex(signatures)).buildTransaction({
            'gas': 1000000,
            'gasPrice': 0,
            'from': account.address,
            'nonce': w3.eth.getTransactionCount(account.address)
        })
        self._send_raw_transaction(account, transaction)

        assert not self._multisig.functions.is_valid_signer(
            old_signer).call(), f"old_signer {old_signer} is still listed on multisig contract"

    def burn_nonce(self, nonce, submitter):
        """
        Burn an nonce before it gets used by a user. Useful in case the validators needs to prevents a malicious user to do un-permitted action.
        """
        logging.info(f"Burning nonce {nonce} on multisig control...")
        nodes = Network.list_nodes(mode='validator')
        node_home = nodes[0]._payload['Vega']['HomeDir']
        signature_bundle = ''
        logging.info(f"Building signature bundle from validators")
        for n in nodes:
            private_key = (n.get_ethereum_private_key())[2:]  # remove 0x
            signature = vega_commands.vega_bridge_erc20_burn_nonce(
                node_home, str(nonce), submitter, private_key
            )
            signature_bundle += signature[2:].strip('\n')
        signature_bundle_bytes = '0x' + signature_bundle

        try:
            txn_hash = self._multisig.functions.burn_nonce(
                int(nonce),
                signature_bundle_bytes).transact({'from': submitter})
        except exceptions.SolidityError as exc:
            if 'nonce already used' in str(exc):
                return str(exc)
            raise Exception(
                f"failed to burn_nonce {exc}"
            ) from exc
        receipt_status = 0
        receipt = None
        count = 0
        while receipt_status == 0 and (count < 15):
            try:
                receipt = w3.eth.getTransactionReceipt(txn_hash)
                receipt_status = receipt.status
            except:
                pass
            time.sleep(0.2)
            count += 1

        event = self._multisig.events.NonceBurnt().processReceipt(receipt)
        logs_args = event[0].get("args")
        assert logs_args.nonce == int(nonce)
        logging.info(f"{nonce} burned on multisig contract receipt {receipt}")
        return receipt, txn_hash


def map_erc20_withdrawals(
        context,
        token,
        trader,
        trader_eth,
        amount,
        confirm_withdrawal=True,
        already_scaled=False,
        expected_status='STATUS_FINALIZED'):
    bridge = ERC20Bridge()
    logs = bridge.erc20_withdrawals(context,
                                    token,
                                    trader,
                                    trader_eth,
                                    amount,
                                    confirm_withdrawal=confirm_withdrawal,
                                    already_scaled=already_scaled,
                                    expected_status=expected_status)
    return logs


def map_erc20_deposits(context,
                       token,
                       trader,
                       trader_eth,
                       amount,
                       confirm_event=True,
                       confirm_wallet=True,
                       already_scaled=False):
    bridge = ERC20Bridge()
    logs = bridge.erc20_deposits(context,
                                 token,
                                 trader,
                                 trader_eth,
                                 amount,
                                 confirm_event=confirm_event,
                                 confirm_wallet=confirm_wallet,
                                 already_scaled=already_scaled)
    return logs


def submit_vega_withdraw_asset(context,
                               trader,
                               erc20_asset_id,
                               amount,
                               trader_eth,
                               already_scaled=False,
                               expected_status='STATUS_FINALIZED'):
    tx_hash = astsMod.WithdrawAsset(context,
                                    trader=trader,
                                    assetId=erc20_asset_id,
                                    amount=amount,
                                    erc20_address=trader_eth,
                                    already_scaled=already_scaled)

    pubkey = context["pubkeys"][trader]

    wth_id = ''
    # obtain withdrawal Id from event
    state = expected_status
    now = time.time()
    events = utils.scan_events(
        busEventTypeDict.get("Withdrawal")["Name"],
        search_list=[tx_hash],
        tmout=now + 30,
        pubkey=pubkey,
        state=state,
        rows_reqd=1
    )

    if len(events) == 0:
        logging.info(f"unable to locate {state} event in withdrawal event stream for pubkey {pubkey}")
        logging.info(f"Checking datanode for party withdrawal state {pubkey}")
        now = time.time()
        while time.time() <= now + 20:
            try:
                req = trd.WithdrawalsRequest(party_id=pubkey)
                resp = grpc_stub_trd_data().Withdrawals(req)
                wth_id = resp.withdrawals[0].id
            except grpc.RpcError:
                continue
            else:
                if resp.withdrawals[0].status == expected_status:
                    break
        assert len(wth_id) > 0, f"Unable to obtain withdrawal_id from event"
    else:
        wth_id = json.loads(events[0])['withdrawal']['id']

    if expected_status == 'STATUS_REJECTED':
        logging.info(f"{expected_status} found - returning to caller")
        return events[0]

    return wth_id


def get_withdrawal_vega_approval(withdrawal_id):
    response_erc20_vega = None
    assert len(withdrawal_id) > 0, f"withdrawal ID empty!"
    logging.info(f"Submitting core request to withdraw tokens using id {withdrawal_id}")
    request = trd.ERC20WithdrawalApprovalRequest(withdrawal_id=withdrawal_id)
    logging.info(f"Waiting for core response to withdraw tokens using id {withdrawal_id}")
    c = 0
    begin_time = time.time()
    erc20_signature_length = get_erc20_signature_length()
    while True:
        try:
            response_erc20_vega = grpc_stub_trd_data().ERC20WithdrawalApproval(request)
            if 2 <= len(
                    response_erc20_vega.signatures) < erc20_signature_length:  # some nice interval comparison to loop if partial signatures returned
                continue
            assert len(
                response_erc20_vega.signatures) == erc20_signature_length, f"Withdrawal Approval core response not reached signature expected length {erc20_signature_length}"
            break
        except grpc.RpcError as rpc_error:
            logging.info(f"GRPC error ERC20WithdrawalApproval->{rpc_error}")
            continue
        except Exception as err:
            if c % 5 == 0:
                logging.info(f"Datanode response from grpc ERC20WithdrawalApproval->{err}")
        finally:
            c += 1
            if c > 300:
                logging.info("Giving up")
                sys.exit(1)
            time.sleep(0.2)
    now = time.time()
    logging.info(f'Core approval check finished, took {now - begin_time}s')
    assert response_erc20_vega is not None, f"ERC20WithdrawalApproval is empty"
    logging.info(f"Received core response ERC20WithdrawalApproval {response_erc20_vega}")
    assert len(
        response_erc20_vega.signatures) == erc20_signature_length, f"Withdrawal Approval core response signature bad length"
    return response_erc20_vega


def confirm_withdraw_success(context, pre_bal, amount, trader, acc_type, erc20_asset_id):
    bal = accountsMod.GetPartyAccountBal(context, trader, acc_type, erc20_asset_id)
    logging.info(f"Vega Account Balance after withdrawal {bal}")
    if pre_bal - amount != bal:
        logging.info(f"Vega wallet balance {bal} incorrect after withdrawal - expected {pre_bal - amount}")
    return pre_bal - amount == bal


def make_nonce():
    """Generate pseudorandom number."""
    return str(random.randint(0, 100000000))


def get_erc20_signature_length():
    # First get Node details
    node_details = apiMod.get_node_details()
    node_count = len(node_details)
    # Each signature for a validator is 132 bytes, and we only need the leading 0x which is 2 bytes
    erc20_signature_length = ((132 * node_count) - (node_count * 2)) + 2
    return erc20_signature_length


def get_node_idx_for_node(node_pubkey=None):
    # Determine the correct Node ID
    node_details = apiMod.get_node_details()
    node_count = len(Network.list_nodes())
    for node_idx in range(0, node_count):
        wallet_user, node_pub_key = wallet_return_token(node_idx=node_idx)
        if node_pub_key == node_pubkey:
            return node_idx


def register_new_token_to_ethereum(name, symbol, decimals, total_supply, faucet_amount=None):
    """
    Deploys a new token contract to ethereum, according to specified params.
    """
    if not faucet_amount:
        faucet_amount = int(total_supply/10)
    # First install deps.
    logging.info("Deploying token contract")
    logging.info("Ensuring solenity compiler installed")
    install_solc(version='0.8.8')
    set_solc_version('0.8.8')
    # Need to be in current dir to do the compilation, since the contracts relatively reference each other for imports.
    cur_dir = os.getcwd()
    os.chdir(CURR_DIR)
    logging.info("Compiling token contract")
    try:
        # Compile source
        with open(BASE_TOKEN_SOL_SOURCE, 'r') as base_sol:
            base_token_compiled = compile_source(base_sol.read(), output_values=['abi', 'bin'])
    finally:
        os.chdir(cur_dir)

    # Returns contract info for the contract we asked and parents.
    contract_id, contract_interface = None, None
    for key, value in base_token_compiled.items():
        if "Base_Faucet_Token" in key:
            contract_id = key
            contract_interface = value
            break
    assert all([contract_id, contract_interface]), "Did not find expected compiled outputs."

    # Store the contract interface and abi
    bytecode = contract_interface['bin']
    abi = contract_interface['abi']
    TokenContract = w3.eth.contract(abi=abi, bytecode=bytecode)
    logging.info("Deploying token contract")
    tx_hash = TokenContract.constructor(
        name,
        symbol,
        decimals,
        total_supply,
        faucet_amount,
    ).transact({
        'from': w3.eth.accounts[0],
    })
    tx_receipt = w3.eth.waitForTransactionReceipt(tx_hash)
    logging.info(f"Receipt for deploying token contract: {tx_receipt}")
    assert "contractAddress" in tx_receipt
    token = w3.eth.contract(
        address=tx_receipt.contractAddress,
        abi=abi
    )
    return token, tx_receipt


def remove_node_from_multisig_contract(to_remove):
    """
    Given a Network node, forcible remove it from the multisig contract by signing it out by
    all available signers
    """

    # remove it from the multisig control contract
    logging.info(f"forcing removal of node {to_remove.get_name()} from multisig contract")
    node_home = to_remove.get_vega_home()
    submitter = to_remove.get_ethereum_address()
    priv_key = to_remove.get_ethereum_private_key()
    signer_to_remove = to_remove.get_ethereum_address()

    contract = MultiSigControlContract(priv_key, submitter)
    if not contract.is_valid_signer(signer_to_remove):
        logging.info("node is currently not on the contract, nothing to do")
        return  # never made to as a signer, nothing to do

    signature_bundle = '0x'
    logging.info(f"building signature bundle from all validators")
    nonce = make_nonce()
    for n in Network.list_nodes(mode='validator'):
        private_key = n.get_ethereum_private_key()[2:]  # remove 0x
        signature = vega_commands.vega_bridge_erc20_remove_signer(
            node_home, signer_to_remove, submitter, str(nonce), private_key
        )
        signature_bundle += signature[2:].strip('\n')

    contract.remove_signer(signer_to_remove, nonce, signature_bundle)
    logging.info(
        f"eth-address {signer_to_remove} successfully removed from the multisig control contract, nonce: {nonce}")


def add_node_to_multisig_contract(to_add):
    """
    Given a Network node, forcible add it to the multisig contract by signing it in by
    all available signers
    """

    # remove it from the multisig control contract
    logging.info(f"forcing addition of node {to_add.get_name()} to multisig contract")
    node_home = to_add.get_vega_home()
    submitter = to_add.get_ethereum_address()
    priv_key = to_add.get_ethereum_private_key()
    signer_to_add = to_add.get_ethereum_address()

    contract = MultiSigControlContract(priv_key, submitter)
    if contract.is_valid_signer(signer_to_add):
        logging.info("node is already on the contract, nothing to do")
        return  # never removed, nothing to do

    signature_bundle = '0x'
    logging.info(f"building signature bundle from all validators")
    nonce = make_nonce()
    for n in Network.list_nodes(mode='validator'):
        private_key = n.get_ethereum_private_key()[2:]  # remove 0x
        signature = vega_commands.vega_bridge_erc20_add_signer(
            node_home, signer_to_add, submitter, str(nonce), private_key
        )
        signature_bundle += signature[2:].strip('\n')

    contract.add_signer(signer_to_add, nonce, signature_bundle)
    logging.info(f"eth-address {signer_to_add} successfully added from the multisig control contract, nonce: {nonce}")


def undelegate_all_existing_parties(context, node_id=None):
    nodes = apiMod.get_node_details()
    epoch = grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq
    for node in nodes:
        if node_id is not None:
            if node['id'] != node_id:
                continue
        delegator_delegations = node['delegations']
        logging.info(f"Attempting to undelegate delegator stake from node {node['id']} epoch {epoch}")

        if len(delegator_delegations) > 0:
            for d in delegator_delegations:
                party = d['party']
                if party != node['pubKey']:
                    trader = utils.inverse_trader_lookup(context, party)
                    amount = d['amount']
                    undelegate_Submission(context, node['id'], trader, str(amount))

    # check if successful
    utils.pause_until_new_epoch()
    epoch = grpc_stub_trd_data().GetEpoch(Empty()).epoch.seq
    logging.info(f"Confirming no delegations for node {node['id']} epoch {epoch}")
    now = time.time()
    while now+20 > time.time():
        nodes = apiMod.get_node_details()
        stakedByDelegates = 0
        for node in nodes:
            if node_id is not None and node['id'] != node_id:
                continue
            logging.info(f"Delegtions found {node['delegations']}")
            stakedByDelegates += int(node['stakedByDelegates'])
        if stakedByDelegates == 0:
            logging.info("Successfully undelegated from all nodes")
            return
        time.sleep(1)
    raise AssertionError(f"Unsuccessfully undelegated from all nodes, still {stakedByDelegates} exists, nodes {nodes}")

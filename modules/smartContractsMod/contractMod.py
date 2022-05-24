import grpc
import sys
import random
import time
import requests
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

np = genesis.Genesis()


class ContractsClient(object):
    def __init__(self, url: str):
        self.url = url
        self._httpsession = requests.Session()

    def getEthereumAddresses(self, contract: str) -> str:
        """
        Retrieve contract addresses
        """

        # Newer versions of dockerised vega copy the addresses file out
        # of the smartcontract docker image instead of running a web server.
        # Support both methods for a short time while people upgrade.
        if ERC20_CONTRACT_ADDRESS_FILE.is_file():
            data = ERC20_CONTRACT_ADDRESS_FILE.read_text()
        else:
            url = "{}/data/files/addresses.json".format(self.url)
            r = self._httpsession.get(url)
            if r.status_code != 200:
                assert False, "Unable to retrieve contract addresses"
            data = r.text

        return json.loads(data)[contract]['Ethereum']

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


def erc20_withdrawals(context, trader, trader_eth, amount, confirm_event=True, confirm_withdrawal=True,
                      already_scaled=False, expected_status='STATUS_FINALIZED'):
    logging.info("ERC20 Token withdrawals for users - start")
    ERC20_asset, ERC20_asset_id = return_erc20_asset_id()
    pre_bal = accountsMod.GetPartyAccountBal(context, trader, "General", ERC20_asset_id)
    logging.info(f"Pre withdraw vega wallet balance {pre_bal}")

    # sign withdraw submission
    astsMod.WithdrawAsset(context,
                          trader=trader,
                          assetId=ERC20_asset_id,
                          amount=amount,
                          erc20_address=trader_eth,
                          already_scaled=already_scaled)
    pubkey = context["pubkeys"][trader]

    wth_id = ''
    if confirm_event:
        # obtain withdrawal Id from event
        state = expected_status
        now = time.time()
        events = utils.scan_events(
            busEventTypeDict.get("Withdrawal")["Name"],
            search_list=[trader_eth],
            tmout=now + 30,
            pubkey=pubkey,
            state=state,
            rows_reqd=1
        )

        if len(events) == 0:
            logging.info(f"unable to locate {state} event in withdrawal event stream for pubkey {pubkey}")
            logging.info(f"Checking datanode for party withdrawal state {pubkey}")
            now = time.time()
            while time.time() < now + 20:
                try:
                    req = trd.WithdrawalsRequest(party_id=pubkey)
                    resp = grpc_stub_trd_data().Withdrawals(req)
                    wth_id = resp.withdrawals[0].id
                except grpc.RpcError:
                    continue
                else:
                    if resp.withdrawals[0].status == expected_status:
                        break
        else:
            wth_id = json.loads(events[0])['withdrawal']['id']

        if expected_status == 'STATUS_REJECTED':
            logging.info(f"{expected_status} found - returning to caller")
            return events[0]

    response_ERC20_vega = None
    if confirm_withdrawal or confirm_event:
        assert len(wth_id) > 0, f"withdrawal ID empty!"
        logging.info(f"Submitting core request to withdraw tokens using id {wth_id}")
        request = trd.ERC20WithdrawalApprovalRequest(withdrawal_id=wth_id)
        logging.info(f"Waiting for core response to withdraw tokens using id {wth_id}")
        c = 0
        begin_time = time.time()
        while True:
            try:
                response_ERC20_vega = grpc_stub_trd_data().ERC20WithdrawalApproval(request)
                if 2 <= len(
                        response_ERC20_vega.signatures) < 262:  # some nice interval comparison to loop if partial signatures returned
                    continue
                assert len(
                    response_ERC20_vega.signatures) == 262, f"Withdrawal Approval core response not reached signature expected length 262"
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
    assert response_ERC20_vega is not None, f"ERC20WithdrawalApproval is empty"

    logging.info(f"Received core response ERC20WithdrawalApproval {response_ERC20_vega}")
    assert len(response_ERC20_vega.signatures) == 262, f"Withdrawal Approval core response signature bad length"
    logging.info(f"Running smart contract withdrawing {amount} from vega wallet {pubkey} to eth {trader_eth}")
    if not already_scaled:
        asset_amount = erc20_token_formatter(contract_info()["token"][0], fixed=amount)
    else:
        asset_amount = amount
    withdrawal_logs = ERC20Withdrawal(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=pubkey,
        response_ERC20_vega=response_ERC20_vega,
        test_eth_account=trader_eth,
        amount=asset_amount
    )

    bal = accountsMod.GetPartyAccountBal(context, trader, "General", ERC20_asset_id)
    logging.info(f"Vega Account Balance after withdrawal {bal}")
    assert pre_bal - asset_amount == bal, f"Vega wallet balance {bal} incorrect after withdrawal - expected {pre_bal - asset_amount}"
    return withdrawal_logs


def erc20_deposits(context, trader, trader_eth, amount, confirm_event=True, confirm_wallet=True, already_scaled=False):
    logging.info("ERC20 Token deposit - start")
    start = get_time()
    ERC20_asset, ERC20_asset_id = return_erc20_asset_id()

    pubkey = context["pubkeys"][trader]
    if not already_scaled:
        deposit_amt = erc20_token_formatter(contract_info()["token"][0], fixed=amount)
    else:
        deposit_amt = amount
    logging.info(
        f"Running smart contract depositing {deposit_amt} from eth account {trader_eth} to vega wallet {pubkey}")

    deposit_logs = ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=pubkey,
        test_eth_account=trader_eth,
        main_eth_account=get_eth_accounts()[0],
        no_of_tokens_to_mint_override=deposit_amt
    )
    if 'execution reverted' in deposit_logs:  # handles reversions on contract
        return deposit_logs

    wallet_balance = deposit_logs['vega_wallet_balance']
    assert isinstance(deposit_logs['txn_hash'], str)
    if confirm_event:
        logging.info("Locating EEF deposit event in core events...")
        now = time.time()
        ebus_evnts = utils.scan_events(
            busEventTypeDict.get("Deposit")["Name"],
            state='STATUS_FINALIZED',
            search_list=[deposit_logs['txn_hash']],
            tmout=now + 60,
            rows_reqd=1,
            pubkey=pubkey
        )

        assert len(ebus_evnts) > 0, "unable to find deposit STATUS_FINALIZED event"

    if confirm_wallet:
        wait_for_bal = True
        now = time.time()
        bal = 0
        while wait_for_bal and (time.time() < now + 60):
            bal = accountsMod.GetPartyAccountBal(context, trader, "General", ERC20_asset_id)
            if int(bal) > 0:
                wait_for_bal = False
            else:
                time.sleep(0.2)
                logging.info(f"vega wallet balance not yet updated for party {pubkey}")
        assert int(bal) == wallet_balance, f"Expecting wallet balance to be {wallet_balance} but its {bal}"
        logging.info(f"Vega wallet deposit confirmed for party {pubkey} new balance is {bal}")
    logging.info("ERC20 Token deposits for users - end %s secs" % (get_time() - start))
    return deposit_logs


def ERC20Deposit(
        bridge_contract,
        token_contract,
        wallet_public_key,
        test_eth_account,
        main_eth_account,
        no_of_tokens_to_mint_override=None
):
    token_instance, asset_source = web3_instance(token_contract[0], token_contract[1])
    bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])
    asset_id = getVegaAssetId(bridge_instance, asset_source)

    # Get balance of account [0] wallet created by ganache
    original_token_balance = getTokenWalletBalance(token_instance, test_eth_account)
    logging.info(f"Token balance before deposit is: {original_token_balance}")
    if no_of_tokens_to_mint_override is not None:
        tokens = no_of_tokens_to_mint_override
    else:
        tokens = erc20_token_formatter(token_instance)

    #  minting tokens into local wallet
    issueToken(tokens, token_instance, test_eth_account, main_eth_account)

    # possible there may be already a balance at the eth address with want to issue to
    updated_token_balance = getTokenWalletBalance(token_instance, test_eth_account)
    assert updated_token_balance > original_token_balance, "Token balance has not been increased via issue function"

    logging.info(f"ERC20Deposit After issuing tokens the new updated balance is {updated_token_balance}")

    # use token contract to approve the bridge to spend
    approval_receipt = approveTransaction(token_instance, bridge_contract_address, tokens,
                                          test_eth_account)

    assert approval_receipt.status == 1
    # use bridge contract instance to deposit tokens

    deposit_receipt, txn_hash = depositTokentoVegaWallet(bridge_instance, asset_source, tokens,
                                                         wallet_public_key, test_eth_account)
    if txn_hash is None:  # means we generated a solidity error
        return deposit_receipt

    assert deposit_receipt.status == 1, "unable to get receipt for erc20 token deposit"
    logging.info(f"Pubkey {wallet_public_key} deposited {tokens} erc20 tokens")

    logs = bridge_instance.events.Asset_Deposited().processReceipt(deposit_receipt)
    eth_token_balance = getTokenWalletBalance(token_instance, test_eth_account)

    logs_args = logs[0].get("args")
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


def processApprovalReceipt(token_instance, receipt):
    logging.info("Waiting for logs from approval receipt...")
    c = 0
    logs = None
    log_dict = {}
    while c < 10 and logs is None:
        logs = token_instance.events.Approval().processReceipt(receipt)
        logs_args = logs[0].get("args")
        log_dict = dict(logs_args)
        c += 1
        time.sleep(0.2)
    assert log_dict is not {}
    logging.info(f"Received logs from approval receipt...took {c} attempt(s)")
    return log_dict


def ERC20Withdrawal(
        bridge_contract,
        token_contract,
        wallet_public_key,
        response_ERC20_vega,
        test_eth_account,
        amount,

):
    token_instance, asset_source = web3_instance(token_contract[0], token_contract[1])
    bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])
    asset_id = getVegaAssetId(bridge_instance, asset_source)

    # Get pre withdrawal balance of target eth wallet created by ganache
    token_balance = getTokenWalletBalance(token_instance, test_eth_account)
    logging.info(f"ERC20Withdrawal getTokenWalletBalance returns {amount}")
    # use token contract to approve the bridge to spend
    approveTransaction(token_instance, bridge_contract_address, amount, test_eth_account)

    # get default_withdraw_delay from asset to control delay before we
    # run the withdraw asset function

    threshold = get_withdraw_threshold(bridge_instance, asset_source)
    if amount > threshold:
        withdrawal_delay = 1
        withdrawal_uom = 's'  # seconds
        set_withdraw_delay(bridge_instance,
                           get_eth_accounts()[0],
                           withdrawal_delay,
                           withdrawal_uom,
                           bridge_contract_address
                           )
        withdraw_delay = get_default_withdraw_delay(bridge_instance)
        time.sleep(withdraw_delay)

    withdraw_receipt, txn_hash = withdrawAssetToBridge(
        bridge_instance=bridge_instance,
        test_eth_account=test_eth_account,
        address=asset_source,
        amount=response_ERC20_vega.amount,
        nonce=response_ERC20_vega.nonce,
        creation=response_ERC20_vega.creation,
        signatures=response_ERC20_vega.signatures)

    # check final balance on token instance for from account

    logging.info(f"Contract withdrawal hash {txn_hash} receipt {withdraw_receipt}")

    final_token_balance = getTokenWalletBalance(token_instance, test_eth_account)
    logs = bridge_instance.events.Asset_Withdrawn().processReceipt(withdraw_receipt)
    logs_args = logs[0].get("args")
    log_dict = dict(logs_args)
    log_dict['txn_hash'] = bytearray(txn_hash).hex()
    log_dict["asset_id"] = asset_id

    assert final_token_balance > token_balance, "Eth account token balance has not been increased due to withdrawal"
    logging.info("Withdrawal from pubkey %s successful" % wallet_public_key)
    return log_dict


def balanceOfToken(
        token_instance,
        to_eth_account):
    balance = token_instance.functions.balanceOf(to_eth_account).call()
    return balance


def totalSupply(token_instance):
    balance = token_instance.functions.totalSupply().call()
    return balance


def transferToken(
        token_instance,
        to_eth_account,
        tokens):
    token_instance.functions.transfer(token_instance.address, tokens).transact({'from': to_eth_account})


def issueToken(tokens,
               token_instance,
               to_eth_account,
               main_eth_account):
    logging.info("Issuing %s tokens to eth_account %s", tokens, to_eth_account)
    try:
        txn_hash = token_instance.functions.issue(
            to_eth_account, tokens).transact({'from': main_eth_account})
    except exceptions.SolidityError as exc:
        raise Exception(
            f"failed to issue {tokens} [@{token_instance.address}] from "
            f"{main_eth_account} to {to_eth_account}"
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
    logging.info(f"Contract receipt received")


def approveTransaction(token_instance, bridge_contract_address, new_balance, target_account, signer_key=None,
                       timeout=10):
    logging.info(
        f"Contract function to approve moving {new_balance} tokens to bridge {bridge_contract_address} from eth_account {target_account}")
    txn_hash = None
    try:
        if signer_key is not None:  # Ganache, or hosted key case.
            txn = token_instance.functions.approve(bridge_contract_address, new_balance).buildTransaction(
                {'from': target_account,
                 'nonce': w3.eth.get_transaction_count(target_account),
                 'gas': 75000,  # Apparently a reasonable upper limit for this transaction
                 })
            signed_txn = w3.eth.account.signTransaction(txn, signer_key)
            txn_hash = w3.eth.sendRawTransaction(signed_txn.rawTransaction)
        else:
            txn_hash = token_instance.functions.approve(bridge_contract_address, new_balance).transact(
                {'from': target_account})
    except exceptions.SolidityError as error:
        print(error)

    approve_receipt = None
    count = 0
    while approve_receipt is None and (count < timeout):
        logging.debug("No receipt")
        try:
            count += 1
            approve_receipt = w3.eth.getTransactionReceipt(txn_hash)
            break
        except exceptions.SolidityError as error:
            logging.info(f"w3.eth.getTransactionReceipt {txn_hash} produces SolidityError {error}")
            pass
        except Exception as err:
            logging.info(f"w3.eth.getTransactionReceipt {txn_hash} produces error {err}")
            pass
        time.sleep(0.2)
    assert approve_receipt is not None, f"No contract receipt found for txn_hash {txn_hash}"
    logging.info(f"Contract receipt received")

    event = processApprovalReceipt(token_instance, approve_receipt)
    assert event["value"] == new_balance

    return approve_receipt


def stakeAssetToStakingBridge(bridge_instance,
                              staking_amt,
                              wallet_public_key,
                              target_account,
                              signer_key=None,
                              timeout=10,
                              ):
    """
          function stake(uint256 amount, bytes32 vega_public_key) public {
        require(IERC20(_staking_token).transferFrom(msg.sender, address(this), amount));
        stakes[msg.sender][vega_public_key] += amount;
        emit Stake_Deposited(msg.sender, amount, vega_public_key);
      }

    """

    logging.info(f"Contract function to stake {staking_amt} from vega wallet {wallet_public_key} to the staking bridge")
    txn_hash = None
    c = 0
    while True:
        c += 1
        if c > timeout * 5:
            break
        try:
            fnc = bridge_instance.functions.stake(staking_amt, wallet_public_key)
            if signer_key is None:  # Ganache, or hosted key case.
                txn_hash = fnc.transact(
                    {'from': target_account})
            else:
                txn = fnc.buildTransaction({'from': target_account,
                                            'nonce': w3.eth.get_transaction_count(target_account),
                                            'gas': 75000,  # Apparently a reasonable upper limit for this transaction
                                            })
                signed_txn = w3.eth.account.signTransaction(txn, signer_key)
                txn_hash = w3.eth.sendRawTransaction(signed_txn.rawTransaction)
            logging.info("txn_hash %s" % txn_hash)
            if isinstance(txn_hash, bytes):
                # logging.info("bytes txn_hash %s" % txn_hash)
                break
        except exceptions.SolidityError as error:
            logging.info(error)
            sys.exit(1)
        time.sleep(0.2)
    stake_receipt_status = 0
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


def removeStakeFromStakingBridge(bridge_instance,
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
    logging.info(
        f"Contract function to remove {staking_amt} staked tokens from staking bridge for vega wallet {wallet_public_key}")
    txn_hash = bridge_instance.functions.remove_stake(staking_amt, wallet_public_key).transact(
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


def depositTokentoVegaWallet(bridge_instance, asset_source, new_balance, wallet_public_key, eth_account):
    logging.info(f"Contract function to deposit {new_balance} tokens to vega wallet {wallet_public_key}")
    deposit_receipt = None
    try:
        txn_hash = bridge_instance.functions.deposit_asset(asset_source, new_balance,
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

    return deposit_receipt, txn_hash


def withdrawAssetToBridge(
        bridge_instance,
        test_eth_account,
        address,
        amount,
        nonce,
        creation,
        signatures):
    logging.info("WithdrawAssetToBridge signatures %s" % signatures)
    logging.info("WithdrawAssetToBridge address %s" % address)
    logging.info("WithdrawAssetToBridge amount %s" % int(amount))
    logging.info("WithdrawAssetToBridge creation %s" % int(creation))
    logging.info("WithdrawAssetToBridge nonce %s" % int(nonce))
    eth_target_address = Web3.toChecksumAddress(test_eth_account)
    logging.info("WithdrawAssetToBridge eth_target_address %s" % eth_target_address)
    bytes_signature = signatures
    txn_hash = bridge_instance.functions.withdraw_asset(
        address,
        int(amount),
        eth_target_address,
        int(creation),
        int(nonce),
        bytes_signature).transact({'from': test_eth_account})

    withdrawal_receipt_status = 0
    count = 0
    while withdrawal_receipt_status == 0 and (count < 15):
        try:
            withdrawal_receipt = w3.eth.getTransactionReceipt(txn_hash)
            withdrawal_receipt_status = withdrawal_receipt.status

        except:
            pass
        time.sleep(0.2)
        count += 1
    return withdrawal_receipt, txn_hash


def getTokenWalletBalance(token_instance, eth_account):
    """
      /// @dev This is IStake.total_staked
      /// @return total tokens staked on contract
      function total_staked() external override view returns (uint256) {
        return IERC20(_staking_token).balanceOf(address(this));
      }

    """
    balance = token_instance.functions.balanceOf(eth_account).call()
    return balance


def stakingBridgeBalance(bridge_instance, target_address, vega_pub_key):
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


def get_contract_deposit_trx_receipt(bridge_instance, receipt):
    return bridge_instance.events.Stake_Deposited().processReceipt(receipt)


def get_contract_withdrawal_trx_receipt(bridge_instance, receipt):
    return bridge_instance.events.Stake_Removed().processReceipt(receipt)


def getVegaAssetId(bridge_instance, asset_source):
    asset_id = bridge_instance.functions.get_vega_asset_id(asset_source).call()
    return asset_id


def get_default_withdraw_delay(bridge_instance):
    default_withdraw_delay = bridge_instance.functions.default_withdraw_delay().call()
    return default_withdraw_delay


def get_asset_source(bridge_instance, asset_id):
    asset_source = bridge_instance.functions.get_asset_source(asset_id).call()
    return asset_source


def is_asset_listed(bridge_instance, asset_source):
    asset_source = bridge_instance.functions.is_asset_listed(asset_source).call()
    return asset_source


def get_withdraw_threshold(bridge_instance, asset_source):
    withdraw_threshold = bridge_instance.functions.get_withdraw_threshold(asset_source).call()
    return withdraw_threshold


def get_asset_deposit_lifetime_limit(bridge_instance, asset_source):
    limit = bridge_instance.functions.get_asset_deposit_lifetime_limit(asset_source).call()
    return limit


def set_exempt_depositor(bridge_instance, eth_account):
    try:
        txn_hash = bridge_instance.functions.exempt_depositor().transact({'from': eth_account})
    except exceptions.SolidityError as exc:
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


def set_revoke_exempt_depositor(bridge_instance, eth_account):
    try:
        txn_hash = bridge_instance.functions.revoke_exempt_depositor().transact({'from': eth_account})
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


def get_is_exempt_depositor(bridge_instance, eth_address):
    exempt = bridge_instance.functions.is_exempt_depositor(eth_address).call()
    return exempt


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


def transferStake(bridge_instance,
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
            stake_receipt = w3.eth.getTransactionReceipt(txn_hash)
            stake_receipt_status = stake_receipt.status
            logging.debug(stake_receipt_status)
        except:
            pass
        time.sleep(0.2)
    return stake_receipt, txn_hash


def web3_instance(contract_address, contract_abi):
    client = ContractsClient(BASE_URL["smart_contracts"])
    _address = client.getEthereumAddresses(contract=contract_address)
    _abi = client.getContractABI(contract=contract_abi)
    _address_checksum = Web3.toChecksumAddress(_address)
    instance = w3.eth.contract(_address_checksum, abi=_abi)
    logging.info(f"Setting Up web3 instances for {contract_address} {contract_abi}")
    return instance, _address_checksum


def Delegate_Submission(context,
                        node_id,
                        trader,
                        amount):
    submission = cmd.DelegateSubmission(node_id=node_id, amount=amount)
    req = {
        'delegateSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    logging.info("Delegate Submission %s" % req)
    resp = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info("Wallet signing %s" % resp)
    logging.info("Delegate Submission signed" % req)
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
    while time.time() < now + 10:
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
    return resp


def erc20_token_formatter(token_instance, fixed=None):
    dps = token_instance.functions.decimals().call()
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


def get_eth_accounts():
    return w3.eth.accounts


def set_stake_holder(context,
                     no_tokens,
                     eth_account=None,
                     pub_wallet=None,
                     idx=None,
                     skip_vega_confirm=False):
    main_eth_account = get_eth_accounts()[0]
    if no_tokens is None:
        logging.info(f"Tokens not supplied - will default spam minimum for proposals")
        no_tokens = int(np.spam_protection_proposal_min_tokens)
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

    logging.info(f"Staking {no_tokens} VEGA tokens from {eth_account} to {pub_wallet}")

    if top_up:
        bridge = contract_info()['bridge'][0]
        cur_bal = stakingBridgeBalance(bridge, eth_account, pub_wallet)
    else:
        cur_bal = 0

    issueToken(no_tokens, contract_info()['token'][0], eth_account, main_eth_account)

    token_instance = contract_info()['token'][0]
    bridge_checksum = contract_info()['bridge'][1]

    approval_receipt = approveTransaction(token_instance,
                                          bridge_checksum,
                                          no_tokens, eth_account)

    assert approval_receipt.status == 1
    bridge_instance = contract_info()['bridge'][0]

    logging.info('Stake VEGA %s tokens to staking bridge for wallet %s' % (no_tokens, pub_wallet))
    stake_receipt = stakeAssetToStakingBridge(bridge_instance,
                                              no_tokens,
                                              pub_wallet,
                                              eth_account)

    # logging.info(stake_receipt)

    assert stake_receipt.status == 1
    expected_bal = cur_bal + no_tokens
    if not skip_vega_confirm:
        found = confirm_stake_balance(pub_wallet, expected_bal, status='STATUS_ACCEPTED')
        assert found
    return stake_holder, pub_wallet, eth_account, no_tokens


def contract_info():
    web3_instances = {
        'token': web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI'),
        'multisig': web3_instance('MultisigControl', 'MultisigControl_ABI')
    }
    return web3_instances


def return_erc20_asset_id():
    return "VEGA", "b4f2726571fbe8e33b442dc92ed2d7f0d810e21835b7371a7915a365f07ccd9b"


def get_vega_asset_id():
    return return_erc20_asset_id()[1]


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


def all_nodes_self_delegate(context, initial_only=False):
    node_details = apiMod.get_node_details()
    if initial_only:
        total_stakedByOperator = sum(map(lambda dele: int(dele['stakedByOperator']), node_details))
        if total_stakedByOperator > 0:
            logging.info(
                f"Short circuit validator self-delegation - found total stakedByOperator {total_stakedByOperator}")
            return
    node_count = int(os.getenv('VALIDATOR_NODE_COUNT', len(node_details)))
    pool = utils.return_pool()
    tokens = 2
    logging.info(f"Running staking/self-delegations for {node_count} nodes ({tokens} VEGA token)")
    func_calls = []
    for node_idx in range(node_count):
        async_result = pool.apply_async(self_delegate, (context, node_idx, tokens))
        func_calls.append(async_result)
    results = []
    for r in func_calls:
        results.append(r.get())
    pool.close()
    pool.join()
    return results


def self_delegate(context, node_idx, tokens):
    node_details = apiMod.get_node_details()
    str_tokens = str(erc20_token_formatter(contract_info()['token'][0], tokens))
    ruser, node_wallet_pk = wallet_return_token(node_idx)
    context['pubkeys'][ruser] = node_wallet_pk
    node_id = [n['id'] for n in node_details if n['pubKey'] == node_wallet_pk][0]
    logging.info(f"Running staking/self-delegations for {node_id} ({tokens} VEGA token)")
    assert node_id is not None
    start_stake = int(apiMod.get_node_details(node=node_id)['stakedByOperator'])
    set_stake_holder(context,
                     int(str_tokens),
                     eth_account=node_idx,
                     pub_wallet=node_wallet_pk)

    utils.pause_until_new_epoch()
    delegate_resp = Delegate_Submission(context, node_id, ruser, str_tokens)
    assert 'txHash' in delegate_resp, f"{delegate_resp}"
    utils.pause_until_new_epoch()
    logging.info(f"Validator id {node_id} self-delegated {str_tokens} from vega wallet {node_wallet_pk}")
    now = time.time()
    updated_stakedByOperator = 0
    while now + 20 > time.time():
        updated_stakedByOperator = apiMod.get_node_details(node=node_id)['stakedByOperator']
        if int(updated_stakedByOperator) == start_stake + int(str_tokens):
            logging.info(f"updated_stakedByOperator {updated_stakedByOperator} == {start_stake} + {int(str_tokens)}")
            break
    return int(updated_stakedByOperator), start_stake, int(str_tokens)


def self_undelegate(context, node_idx, tokens, format_tokens=True):
    node_details = apiMod.get_node_details()
    if format_tokens:
        str_tokens = str(erc20_token_formatter(contract_info()['token'][0], tokens))
    else:
        str_tokens = str(tokens)
    ruser, node_wallet_pk = wallet_return_token(node_idx)
    context['pubkeys'][ruser] = node_wallet_pk
    node_id = [n['id'] for n in node_details if n['pubKey'] == node_wallet_pk][0]
    logging.info(f"Running self-undelegations for {node_id} ({tokens} VEGA token)")
    assert node_id is not None
    start_stake = int(apiMod.get_node_details(node=node_id)['stakedByOperator'])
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
    while now + 20 > time.time():
        updated_stakedByOperator = apiMod.get_node_details(node=node_id)['stakedByOperator']
        if int(updated_stakedByOperator) == start_stake + int(str_tokens):
            logging.info(f"updated_stakedByOperator {updated_stakedByOperator} == {start_stake} + {int(str_tokens)}")
            break
    remaining_node_stake = int(apiMod.get_node_details(node=node_id)['stakedByOperator'])
    return int(updated_stakedByOperator), start_stake, str_tokens, remaining_node_stake


def confirm_stake_balance(pubkey, exp_bal, status='STATUS_ACCEPTED'):
    c = 0
    logging.info(f"Confirming {pubkey} network stake bal {exp_bal} at status {status}")
    req = trd.PartyStakeRequest(party=pubkey)
    old_stake_object = None
    while True:
        c += 1
        if c == 300:
            logging.info(f'Unable to confirm network stake bal {exp_bal} for {pubkey}')
            return False
        try:
            stake_object = grpc_stub_trd_data().PartyStake(req)
            if len(stake_object.stake_linkings) > 0:
                sl_state = stake_object.stake_linkings[0].status
                sl_status = events.events._STAKELINKING_STATUS.values_by_number[sl_state].name
                sl_amt = stake_object.stake_linkings[0].amount
            else:
                sl_status = None
                sl_amt = None
            if c % 20 == 0:
                if old_stake_object != stake_object.stake_linkings:
                    logging.info(f"Protocol Stake Linking {stake_object.stake_linkings}")
        except grpc.RpcError as grpc_err:
            logging.info(f"PartyStake grpc error {grpc_err}")
        except Exception as err:
            if c % 5 == 0:
                logging.info(f"PartyStake error {err}")
            pass
        else:
            old_stake_object = stake_object.stake_linkings
            if int(stake_object.current_stake_available) == exp_bal and \
                    sl_status == status:
                found = True
                logging.info(f"Confirmed stake balance {exp_bal} on datanode")
                break
        time.sleep(0.2)
    return found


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
    main_eth_account = get_eth_accounts()[0]
    token_instance = contract_info()['token'][0]
    deposit_logs = ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=pubkey,
        test_eth_account=main_eth_account,
        main_eth_account=main_eth_account,
        no_of_tokens_to_mint_override=erc20_token_formatter(token_instance, fixed=tokens)
    )
    if wait_for_balance:
        timeout = 60
        c = 0
        start = time.time()

        def get_vega_balance():
            accts = apiMod.get_api_accounts(pubkey, asset=return_erc20_asset_id()[1])["accounts"]
            balance = 0 if len(accts) == 0 else int(accts[0]['balance'])
            if balance != 0:
                assert len(accts) == 1
            return balance

        balance = get_vega_balance()
        expected_balance = tokens * 10 ** 18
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


def set_withdraw_delay(bridge_instance,
                       main_eth_account,
                       withdrawal_delay,
                       withdrawal_uom,
                       bridge_address):
    logging.info(f"Setting withdrawal delay on ERC20 Bridge {withdrawal_delay}{withdrawal_uom}...")
    nonce = random.randint(10000, 99999)
    # build signature bundle using private node keys
    nodes = Network.list_nodes(mode='validator')
    node_home = nodes[0]._payload['Vega']['HomeDir']
    signature_bundle = ''
    logging.info(f"Building signature bundle from validators")
    for n in nodes:
        private_key = (n.get_ethereum_private_key())[2:]  # remove 0x
        signature = vega_commands.vega_bridge_erc20_set_withdraw_delay(
            node_home, str(withdrawal_delay) + withdrawal_uom, str(nonce), bridge_address, private_key
        )
        signature_bundle += signature[2:].strip('\n')
    signature_bundle_bytes = '0x' + signature_bundle
    try:
        txn_hash = bridge_instance.functions.set_withdraw_delay(
            withdrawal_delay,
            int(nonce),
            signature_bundle_bytes).transact({'from': main_eth_account})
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


def set_global_stop(bridge_instance,
                    main_eth_account,
                    bridge_address):
    logging.info(f"Attempting to exec global stop on ERC20 Bridge...")
    nonce = random.randint(10000, 99999)
    # build signature bundle using private node keys
    nodes = Network.list_nodes(mode='validator')
    node_home = nodes[0]._payload['Vega']['HomeDir']
    signature_bundle = ''
    logging.info(f"Building signature bundle from validators")
    for n in nodes:
        private_key = (n.get_ethereum_private_key())[2:]  # remove 0x
        signature = vega_commands.vega_bridge_erc20_set_global_stop(
            node_home, str(nonce), bridge_address, private_key
        )
        signature_bundle += signature[2:].strip('\n')
    signature_bundle_bytes = '0x' + signature_bundle
    try:
        txn_hash = bridge_instance.functions.global_stop(
            int(nonce),
            signature_bundle_bytes).transact({'from': main_eth_account})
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
    return receipt, txn_hash


def set_global_resume(bridge_instance,
                      main_eth_account,
                      bridge_address):
    logging.info(f"Attempting to exec global resume on ERC20 Bridge...")
    nonce = random.randint(10000, 99999)
    # build signature bundle using private node keys
    nodes = Network.list_nodes(mode='validator')
    node_home = nodes[0]._payload['Vega']['HomeDir']
    signature_bundle = ''
    logging.info(f"Building signature bundle from validators")
    for n in nodes:
        private_key = (n.get_ethereum_private_key())[2:]  # remove 0x
        signature = vega_commands.vega_bridge_erc20_set_global_resume(
            node_home, str(nonce), bridge_address, private_key
        )
        signature_bundle += signature[2:].strip('\n')
    signature_bundle_bytes = '0x' + signature_bundle
    try:
        txn_hash = bridge_instance.functions.global_resume(
            int(nonce),
            signature_bundle_bytes).transact({'from': main_eth_account})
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
    return receipt, txn_hash


def set_asset_limits(bridge_instance,
                     main_eth_account,
                     asset_source,
                     bridge_address,
                     threshold,
                     lifetime_limit):
    logging.info(f"Attempting to set asset limit on ERC20 Bridge...")
    nonce = random.randint(10000, 99999)
    # build signature bundle using private node keys
    nodes = Network.list_nodes(mode='validator')
    node_home = nodes[0]._payload['Vega']['HomeDir']
    signature_bundle = ''
    logging.info(f"Building signature bundle from validators")
    for n in nodes:
        private_key = (n.get_ethereum_private_key())[2:]  # remove 0x
        signature = vega_commands.vega_bridge_erc20_set_asset_limits(
            node_home, asset_source, lifetime_limit, threshold, str(nonce), bridge_address, private_key
        )
        signature_bundle += signature[2:].strip('\n')
    signature_bundle_bytes = '0x' + signature_bundle
    try:
        txn_hash = bridge_instance.functions.set_asset_limits(
            asset_source,
            int(lifetime_limit),
            int(threshold),
            int(nonce),
            signature_bundle_bytes).transact({'from': main_eth_account})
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
    return receipt, txn_hash


class MultiSigControlContract:
    """
    Class that allows interactions with the multisig control contract
    """

    def __init__(self, eth_private_key, eth_address):
        """
        Instantiates an instance of the multisig control contract with the details of the
        of an ethereum account that will be the submitter for add/remove signer calls
        """
        instance, _ = web3_instance('MultisigControl', 'MultisigControl_ABI')
        self._multisig = instance

        self._priv_key = eth_private_key
        self._eth_address = self.sanitise_address(eth_address)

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

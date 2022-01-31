import grpc
import sys
import json
import random
import time
import pytest
import requests
from google.protobuf.json_format import MessageToDict

from modules.acctsMod import accountsMod
from modules.apiMod import apiMod
from vegaapiclient.generated.vega.commands.v1 import commands as cmd
from web3 import Web3, exceptions
from modules.walletMod import walletsMod
from modules import grpc_stub_trd_data
from modules.utils import utils
from modules.marketTrad import marketsTrading
from modules.assetsMod import astsMod
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from settings import *
from timeit import default_timer as get_time
import logging


w3 = Web3(Web3.HTTPProvider(BASE_URL["ganache_url"]))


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


def erc20_withdrawals(context, trader, trader_eth, amount, confirm_event=True, confirm_withdrawal=True):
    logging.info("ERC20 Token withdrawals for users - start")
    start = get_time()
    withdrawal_amt = random_token_amount(contract_info()["token"][0], fixed=amount)
    ERC20_asset, ERC20_asset_id = return_erc20_asset_id()
    # sign withdraw submission
    astsMod.WithdrawAsset(context,
                          trader=trader,
                          assetId=ERC20_asset_id,
                          amount=withdrawal_amt,
                          erc20_address=trader_eth)
    pubkey = context["walletsPubKeys"][trader]
    if confirm_event:
        # obtain withdrawal Id from event
        state = 'STATUS_FINALIZED'
        now = time.time()
        events = utils.events_bus_sub(
            busEventTypeDict.get("Withdrawal")["Name"],
            search_list=[trader_eth],
            tmout=now + 60,
            pubkey=pubkey,
            state=state,
            rows_reqd=1
        )

        assert len(events) > 0, f"unable to locate {state} event in withdrawal event stream for pubkey {pubkey}"

    if confirm_withdrawal or confirm_event:
        wth_id = json.loads(events[0])['withdrawal']['id']
        logging.info(f"Submitting core request to withdraw tokens using id {wth_id}")
        request = trd.ERC20WithdrawalApprovalRequest(withdrawal_id=wth_id)
        logging.info(f"Waiting for core response to withdraw tokens using id {wth_id}")
        c = 0
        while True:
            try:
                response_ERC20_vega = grpc_stub_trd_data().ERC20WithdrawalApproval(request)
                assert len(response_ERC20_vega.signatures) == 262, f"Withdrawal Approval core response signature bad length"
                break
            except grpc.RpcError:
                continue
            except Exception as err:
                logging.info("Error retrieving response from grpc %s" % err)
                c += 1
                if c > 20:
                    logging.info("Giving up")
                    sys.exit(1)
                time.sleep(0.2)
                continue

    logging.info(f"Received core response ERC20WithdrawalApproval {response_ERC20_vega}")
    assert len(response_ERC20_vega.signatures) == 262, f"Withdrawal Approval core response signature bad length"
    logging.info(f"Running smart contract withdrawing {amount} from vega wallet {pubkey} to eth {trader_eth}")
    withdrawal_logs = ERC20Withdrawal(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=pubkey,
        response_ERC20_vega=response_ERC20_vega,
        test_eth_account=trader_eth
    )

    bal = accountsMod.GetPartyAccountBal(context, trader, "General", ERC20_asset_id)
    logging.info(f"Vega Account Balance after withdrawal {bal}")
    return withdrawal_logs


def erc20_deposits(context, trader, trader_eth, amount, confirm_event=True, confirm_wallet=True):
    logging.info("ERC20 Token deposit - start")
    start = get_time()
    ERC20_asset, ERC20_asset_id = return_erc20_asset_id()

    pubkey = context["walletsPubKeys"][trader]
    deposit_amt = random_token_amount(contract_info()["token"][0], fixed=amount)
    logging.info(f"Running smart contract depositing {deposit_amt} from eth account {trader_eth} to vega wallet {pubkey}")

    deposit_logs = ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=pubkey,
        test_eth_account=trader_eth,
        main_eth_account=get_eth_accounts()[0],
        no_of_tokens_to_mint_override=deposit_amt
    )
    assert isinstance(deposit_logs['txn_hash'], str)
    if confirm_event:
        logging.info("Locating EEF deposit event in core events...")
        now = time.time()
        ebus_evnts = utils.events_bus_sub(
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
        assert int(bal) > 0, f"Unable to confirm deposit balance for party {pubkey}"
        logging.info(f"Vega wallet deposit confirmed for party {pubkey} for {deposit_amt}")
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
    token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])
    bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])

    asset_id = getVegaAssetId(bridge_instance, token_address_checksum)

    # Get balance of account [0] wallet created by ganache
    original_token_balance = getTokenWalletBalance(token_instance, test_eth_account)
    if no_of_tokens_to_mint_override is not None:
        tokens = no_of_tokens_to_mint_override
    else:
        tokens = random_token_amount(token_instance)

    #  minting tokens into local wallet
    issueToken(tokens, token_instance, test_eth_account, main_eth_account)
    updated_token_balance = getTokenWalletBalance(token_instance, test_eth_account)
    assert updated_token_balance > original_token_balance, "Token balance has not been increased via issue function"

    # get new balance of from on chain token wallet
    updated_token_balance = getTokenWalletBalance(token_instance, test_eth_account)

    # use token contract to approve the bridge to spend
    approval_receipt = approveTransaction(token_instance, bridge_contract_address, updated_token_balance,
                                          test_eth_account)

    assert approval_receipt.status == 1
    # use bridge contract instance to deposit tokens

    deposit_receipt, txn_hash = depositAssetToWallet(bridge_instance, token_address_checksum, updated_token_balance,
                                                     wallet_public_key, test_eth_account)

    assert deposit_receipt.status == 1, "unable to get receipt for erc20 token deposit"
    logging.info(f"Pubkey {wallet_public_key} deposited {updated_token_balance} erc20 tokens")

    logs = bridge_instance.events.Asset_Deposited().processReceipt(deposit_receipt)
    eth_token_balance = getTokenWalletBalance(token_instance, test_eth_account)

    logs_args = logs[0].get("args")
    log_dict = dict(logs_args)
    log_dict['txn_hash'] = bytearray(txn_hash).hex()
    log_dict["asset_id"] = asset_id
    log_dict["eth_token_balance"] = eth_token_balance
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
            test_eth_account

    ):
    token_instance, token_address_checksum = web3_instance(token_contract[0], token_contract[1])
    bridge_instance, bridge_contract_address = web3_instance(bridge_contract[0], bridge_contract[1])

    asset_id = getVegaAssetId(bridge_instance, token_address_checksum)

    # Get balance of account [0] wallet created by ganache
    token_balance = getTokenWalletBalance(token_instance, test_eth_account)
    # get new balance of from on chain token wallet

    # use token contract to approve the bridge to spend
    approveTransaction(token_instance, bridge_contract_address, token_balance, test_eth_account)

    withdraw_receipt, txn_hash = withdrawAssetToBridge(
        bridge_instance=bridge_instance,
        test_eth_account=test_eth_account,
        address=token_address_checksum,
        amount=response_ERC20_vega.amount,
        nonce=response_ERC20_vega.nonce,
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
        logging.info("No receipt")
        try:
            count += 1
            txn_receipt = w3.eth.getTransactionReceipt(txn_hash)
        except:
            pass
        time.sleep(0.2)
    assert txn_receipt is not None
    logging.info("Receipt received")


def approveTransaction(token_instance, bridge_contract_address, new_balance, target_account):
    try:
        approve_hash = token_instance.functions.approve(bridge_contract_address, new_balance).transact(
            {'from': target_account})
    except exceptions.SolidityError as error:
        print(error)

    approve_receipt = None
    count = 0
    while approve_receipt is None and (count < 10):
        logging.info("No receipt")
        try:
            count += 1
            approve_receipt = w3.eth.getTransactionReceipt(approve_hash)
        except:
            pass
        time.sleep(0.2)
    assert approve_receipt is not None

    logging.info("Receipt received")
    logging.info(
        f"Approving moving {new_balance} to bridge contract {bridge_contract_address} eth_account {target_account}")

    event = processApprovalReceipt(token_instance, approve_receipt)
    assert event["value"] == new_balance

    return approve_receipt


def stakeAssetToStakingBridge(bridge_instance,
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

    logging.info("Staking %s tokens using wallet pubkey %s from eth_account %s" % (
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
            # logging.info("txn_hash %s" % txn_hash)
            if isinstance(txn_hash, bytes):
                # logging.info("bytes txn_hash %s" % txn_hash)
                break
        except exceptions.SolidityError as error:
            logging.info(error)
            sys.exit(1)
        time.sleep(0.2)
    stake_receipt_status = 0
    stake_receipt = None

    while c < 10:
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
    logging.info("Receipt received")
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
    logging.info("Removing Stake %s tokens from eth_account %s" % (staking_amt, wallet_public_key))
    txn_hash = bridge_instance.functions.remove_stake(staking_amt, wallet_public_key).transact(
        {'from': eth_account})
    stake_receipt_status = 0
    count = 0
    while stake_receipt_status == 0 and (count < 10):
        logging.info("No Receipt")
        try:
            stake_receipt = w3.eth.getTransactionReceipt(txn_hash)
            stake_receipt_status = stake_receipt.status
            print(stake_receipt_status)
        except:
            pass
        time.sleep(0.2)
    assert stake_receipt is not None
    logging.info("Receipt received")
    return stake_receipt, txn_hash


def depositAssetToWallet(bridge_instance, token_address_checksum, new_balance, wallet_public_key, eth_account):
    txn_hash = bridge_instance.functions.deposit_asset(token_address_checksum, new_balance,
                                                       wallet_public_key).transact(
        {'from': eth_account})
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
        signatures):
    logging.info("WithdrawAssetToBridge signatures %s" % signatures)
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


def random_token_amount(token_instance, fixed=None):
    dps = token_instance.functions.decimals().call()
    if fixed is None:
        tokens = int(str(random.randint(1, 9)) + ("0" * dps))
    else:
        tokens = int(str(fixed) + ("0" * dps))
    return tokens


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

def get_eth_accounts():
    return w3.eth.accounts


def set_stake_holder(context,
                     no_tokens,
                     eth_account=None,
                     top_up_token=None,
                     top_up_eth=None,
                     pub_wallet=None,
                     stake_holder=None):
    if no_tokens is None:
        no_tokens = int(context["spam_protection_proposal_min_tokens"])

    main_eth_account = get_eth_accounts()[0]
    if pub_wallet is None:
        stake_holder, pub_wallet = utils.setup_quick_user(context)

    if eth_account is None:
        eth_account = random.randrange(10)
    if top_up_token is None:
        test_eth_account = get_eth_accounts()[eth_account]
    else:
        test_eth_account = top_up_eth
        no_tokens = top_up_token

    logging.info(f"Staking {no_tokens} VEGA tokens from {eth_account} to {pub_wallet}")

    issueToken(no_tokens, contract_info()['token'][0], test_eth_account, main_eth_account)

    token_instance = contract_info()['token'][0]
    bridge_checksum = contract_info()['bridge'][1]

    approval_receipt = approveTransaction(token_instance,
                                          bridge_checksum,
                                          no_tokens, test_eth_account)

    assert approval_receipt.status == 1
    bridge_instance = contract_info()['bridge'][0]

    logging.info('Stake VEGA %s tokens to staking bridge for wallet %s' % (no_tokens, pub_wallet))
    stake_receipt = stakeAssetToStakingBridge(bridge_instance,
                                              no_tokens,
                                              pub_wallet,
                                              test_eth_account)

    # logging.info(stake_receipt)

    assert stake_receipt.status == 1

    c = 0
    logging.info("Waiting for Protocol Stake linking STATUS_ACCEPTED")
    req = trd.PartyStakeRequest(party=pub_wallet)
    while True:
        stake_object = grpc_stub_trd_data().PartyStake(req)
        try:
            sl_state = stake_object.stake_linkings[0].status
            status = events.events._STAKELINKING_STATUS.values_by_number[sl_state].name
            logging.info(f"Protocol Stake Linking {status}")
        except Exception:
            continue
        if int(stake_object.current_stake_available) > 0 and len(stake_object.stake_linkings) >= 1 and \
                stake_object.stake_linkings[0].status == events.events.StakeLinking.STATUS_ACCEPTED:
            break
        time.sleep(0.2)
        c += 1
        if c == 45:
            sys.exit('Unable to confirm party stake for %s' % pub_wallet)

    if top_up_token is None:
        return stake_holder, pub_wallet, test_eth_account, no_tokens, stake_object.stake_linkings[0].tx_hash
    else:
        return no_tokens



def contract_info():
    web3_instances = {
        'token': web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    return web3_instances


def return_erc20_asset_id():
    return "VEGA", "b4f2726571fbe8e33b442dc92ed2d7f0d810e21835b7371a7915a365f07ccd9b"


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



def withdrawERC20tokens(context, amt, user, to_eth_idx):
    """
      Withdrawal
      """
    eths = w3.eth.get_accounts()
    ERC20_asset, ERC20_asset_id = return_erc20_asset_id()

    # snd withdrawSubmission for partyid/amount with ERC20Withdraw
    withdrawal_amt = amt
    client = ContractsClient(BASE_URL["smart_contracts"])
    ERC20_address = client.getEthereumAddresses(ERC20_asset)
    wallet_public_key = context["walletsPubKeys"][user]
    retry_withdraw = True
    retry_withdraw_count = 0
    Evts = []
    while retry_withdraw and retry_withdraw_count < 3:
        astsMod.WithdrawAsset(context, trader=user, assetId=ERC20_asset_id, amount=withdrawal_amt,
                              erc20_address=eths[to_eth_idx])
        ext_dict = {'erc20':
                        {'receiverAddress': eths[to_eth_idx]}}
        open_event = {
            'status': 'STATUS_OPEN',  # STATUS_OPEN
            'partyId': wallet_public_key,
            'asset': ERC20_asset_id,
            'amount': str(withdrawal_amt),
            'ext': ext_dict
        }
        logging.info("Searching for events matching %s" % open_event)
        now = time.time()
        ebus_evnts = utils.events_bus_sub(
            busEventTypeDict.get("Withdrawal")["Name"], search_list=[], tmout=now + 60, pubkey=wallet_public_key
        )
        Evts = marketsTrading.EBusGetMatchingEvents(ebus_evnts,
                                                    object='withdrawal',
                                                    values=open_event)
        if len(Evts) > 0:
            retry_withdraw = False
        else:
            retry_withdraw_count += 1
            logging.info(f"Failed to find STATUS_OPEN event so retrying WithdrawAsset submission")

    assert Evts != [], "unable to match withdrawal STATUS_OPEN event"

    # call API grpc ERC20WithdrawalApproval returns asset_source, etc, signature
    with_try_count = 0
    while with_try_count < 20:
        with_try_count += 1
        try:
            request = trd.ERC20WithdrawalApprovalRequest(withdrawal_id=json.loads(Evts[0])['withdrawal']['id'])
            response_ERC20_vega = grpc_stub_trd_data().ERC20WithdrawalApproval(request)

            # call ERC20 bridge withdraw_asset
            withdrawal_logs = ERC20Withdrawal(
                bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
                token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
                wallet_public_key=wallet_public_key,
                response_ERC20_vega=response_ERC20_vega,
                test_eth_account=eths[to_eth_idx]
            )
            assert withdrawal_logs.get("amount") == 1
            assert withdrawal_logs.get("user_address") == eths[to_eth_idx]
            assert withdrawal_logs.get("asset_source") == ERC20_address

            # chk events contain withdraw event STATUS_FINALISED
            ext_dict = {'erc20':
                            {'receiverAddress': eths[to_eth_idx]}}
            finalised_event = {
                'status': 'STATUS_FINALIZED',
                'partyId': wallet_public_key,
                'asset': ERC20_asset_id,
                'amount': str(withdrawal_amt),
                'ext': ext_dict
            }
            now = time.time()
            ebus_evnts = utils.events_bus_sub(
                busEventTypeDict.get("Withdrawal")["Name"], search_list=[], tmout=now + 10, pubkey=wallet_public_key
            )

            Evts = marketsTrading.EBusGetMatchingEvents(ebus_evnts,
                                                        object='withdrawal',
                                                        values=finalised_event)
            assert Evts != "", "unable to match withdrawal STATUS_FINALIZED event"
            return
        except grpc.RpcError:
            time.sleep(0.2)
            continue
        else:
            break
    assert with_try_count < 20, f"Was unable to get an ERC20WithdrawalApproval response for {Evts[0].withdrawal.id}"
    assert len(ebus_evnts) > 0, f"No withdrawal events to return"
    return ebus_evnts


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
        pubKey = context["walletsPubKeys"][r[0]]
        accepted_event = {
            'status': state,
            'party': pubKey,
            'amount': str(r[3]),
            'type': 'TYPE_LINK'
        }
        tx_hash = r[4]
        now = time.time()

        staking_events = utils.events_bus_sub(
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
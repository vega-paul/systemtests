from datetime import datetime
import logging
import os
import pathlib
import sys
import time
import random
from typing import Tuple

import grpc
import json
import hashlib

import pytest
from web3 import Web3

from solcx import install_solc, compile_source, set_solc_version

import settings
import conftest
from decorators import timefunc
from modules.acctsMod import accountsMod
from modules.apiMod.apiMod import get_api
from modules import exceptionHandler
from google.protobuf.json_format import MessageToJson, MessageToDict
from google.protobuf.empty_pb2 import Empty
from timeit import default_timer as get_time
from modules.assetsMod import astsMod
from modules.govMod.governMod import token_threshold
from modules.marketTrad import marketsTrading
from modules.utils import utils
from modules.vegacapsule import network, vega_commands
from modules.vegacapsule.network import Network
from modules.walletMod import walletsMod
from modules.govMod import governMod
from modules.nullchain import nullchain
from settings import (
    get_context,
    get_base_url,
    network_params,
    busEventTypeDict,
    VALIDATOR_CONSTANTS,
    USE_CACHE,
    get_w3,
    ERC20_CONTRACT_ADDRESS_FILE,
)

from vega.events.v1 import events_pb2
from vega.commands.v1 import commands_pb2 as cmd
from vega.commands.v1 import validator_commands_pb2 as validator_cmd
import vega.commands.v1.signature_pb2 as signature_proto
import vega.api.v1.core_pb2 as core_proto

import vega.api.v1.corestate_pb2 as corestate_proto

api = get_api()

CURR_DIR = pathlib.Path(__file__).parent
BASE_TOKEN_SOL_SOURCE = pathlib.Path(CURR_DIR, "Base_Faucet_Token.sol")


def core_network_parameters():
    """
    Return the network-parameters dictionary from the corestate GRPC endpoint.
    This API call does not require data-node and may be usefull for null-chain
    use-cases
    """
    client = api.grpc_stub_trd_corestate
    req = corestate_proto.ListNetworkParametersRequest()
    parameters = client.ListNetworkParameters(req)

    return {v.key: v.value for v in parameters.network_parameters}


def eth_create_account(token, tokens=0):
    """
    creates new eth account using raw trx
    trx signed by main eth account private key
    issues tokens to new acc
    """
    new_eth_acc = get_w3().eth.account.create()
    main_eth_acc = get_eth_accounts()[0]
    nonce = make_nonce()
    tx = {
        "from": main_eth_acc,
        "nonce": nonce,
        "to": new_eth_acc.address,
        "value": get_w3().to_wei(100, "ether"),
        "gas": 6721975,
        "gasPrice": get_w3().to_wei("50", "gwei"),
    }
    signed_tx = get_w3().eth.account.sign_transaction(
        tx, private_key="0xa37f4c2a678aefb5037bf415a826df1540b330b7e471aa54184877ba901b9ef0"
    )
    eth_txn_hash = get_w3().eth.send_raw_transaction(signed_tx.rawTransaction)

    if tokens > 0:
        dps = token.instance.functions.decimals().call()
        amt = tokens * (10**dps)
        token.issue_token(amt, new_eth_acc.address, main_eth_acc)
    new_balance_new_acc = token.instance.functions.balanceOf(new_eth_acc.address).call()
    logging.info(
        f"Created eth account {new_eth_acc.address} hash {eth_txn_hash.hex()} and issued with {new_balance_new_acc} {token.token_name} tokens"
    )
    return new_eth_acc.address


def eth_generate_keypair():
    """
    Return a newly generated ethereum address and private key
    """
    import secrets

    eth_priv_key = "0x" + secrets.token_hex(32)
    eth_account = get_w3().eth.account.from_key(eth_priv_key)
    logging.info(f"generated new ethereum keys, address: {eth_account.address}, private-key: {eth_priv_key}")
    return eth_priv_key, eth_account.address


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


def map_erc20_withdrawals(
    context,
    token,
    trader,
    trader_eth,
    amount,
    confirm_withdrawal=True,
    already_scaled=False,
    expected_status="STATUS_FINALIZED",
):
    bridge = network.ERC20Bridge()
    logs = bridge.erc20_withdrawals(
        context,
        token,
        trader,
        trader_eth,
        amount,
        confirm_withdrawal=confirm_withdrawal,
        already_scaled=already_scaled,
        expected_status=expected_status,
    )
    return logs


def map_erc20_deposits(
    context, token, trader, trader_eth, amount, confirm_event=True, confirm_wallet=True, already_scaled=False
):
    bridge = token.ERC20Bridge()
    logs = bridge.erc20_deposits(
        context,
        token,
        trader,
        trader_eth,
        amount,
        confirm_event=confirm_event,
        confirm_wallet=confirm_wallet,
        already_scaled=already_scaled,
    )
    return logs


def submit_vega_withdraw_asset(
    context,
    trader,
    erc20_asset_id,
    amount,
    trader_eth,
    already_scaled=False,
    expected_status="STATUS_FINALIZED",
    tx_err=None,
):
    tx_hash = astsMod.WithdrawAsset(
        context,
        trader=trader,
        assetId=erc20_asset_id,
        amount=amount,
        erc20_address=trader_eth,
        already_scaled=already_scaled,
    )

    # If we expected an error, find it.
    if tx_err is not None:
        assert not expected_status, "This function currently either expects a tx error, or a withdrawal event"
        events = utils.find_tx_errors(search_string=tx_hash)
        assert len(events) == 1
        assert tx_err in events[0]
        return None, events[0]

    # Otherwise, check for the withdrawal event.
    pubkey = context["pubkeys"][trader]

    wth_id = ""
    # obtain withdrawal Id from event
    state = expected_status
    now = time.time()

    if expected_status == "STATUS_FINALIZED":
        # Check we got transaction successful result
        events = utils.get_transaction_result_by_hash(txHash=tx_hash)
        assert "failure" not in json.loads(events[0])["transactionResult"], f"Withdrawal transaction failed: {events}"

    events = utils.scan_events(
        busEventTypeDict.get("Withdrawal")["Name"],
        search_list=[tx_hash],
        tmout=now + 30,
        pubkey=pubkey,
        state=state,
        rows_reqd=1,
    )

    if len(events) == 0:
        logging.info(f"unable to locate {state} event in withdrawal event stream for pubkey {pubkey}")
        logging.info(f"Checking datanode for party withdrawal state {pubkey}")
        now = time.time()
        while time.time() <= now + 20:
            try:
                req = api.trd_v2.ListWithdrawalsRequest(party_id=pubkey)
                resp = api.grpc_stub_trd_data_v2.ListWithdrawals(req)
                if len(resp.withdrawals.edges) == 0:
                    continue
                wth_id = resp.withdrawals.edges[0].node.id
            except grpc.RpcError:
                continue
            else:
                if resp.withdrawals[0].status == expected_status:
                    break
        assert len(wth_id) > 0, f"Unable to obtain withdrawal_id from event"
    else:
        wth_id = json.loads(events[0])["withdrawal"]["id"]

    if expected_status == "STATUS_REJECTED":
        logging.info(f"{expected_status} found - returning to caller")
        return wth_id, expected_status

    return wth_id, state


def get_withdrawal_vega_approval(withdrawal_id, timeout=60):
    response_erc20_vega = None
    assert len(withdrawal_id) > 0, f"withdrawal ID empty!"
    logging.info(f"Submitting core request to withdraw tokens using id {withdrawal_id}")
    request = api.trd_v2.GetERC20WithdrawalApprovalRequest(withdrawal_id=withdrawal_id)
    logging.info(f"Waiting for core response to withdraw tokens using id {withdrawal_id}")
    c = 0

    erc20_signature_length = get_erc20_signature_length()
    begin_time = time.time()
    while begin_time + timeout > time.time():
        try:
            response_erc20_vega = api.grpc_stub_trd_data_v2.GetERC20WithdrawalApproval(request)
            if len(response_erc20_vega.signatures) == erc20_signature_length:
                break
            if c % 5 == 0:
                logging.info(
                    f"Withdrawal Approval core response not reached signature expected length"
                    f" {erc20_signature_length}"
                )
        except grpc.RpcError as e:
            if "NotFound error" in str(e):
                if c % 5 == 0:
                    logging.info(f"No signature found for withdrawal id.")
                pass
            else:
                raise
        time.sleep(0.2)
        c += 1

    now = time.time()
    logging.info(f"Core approval check finished, took {now - begin_time}s")
    assert response_erc20_vega is not None, f"ERC20WithdrawalApproval is empty"
    logging.info(f"Received core response ERC20WithdrawalApproval {response_erc20_vega}")
    assert (
        len(response_erc20_vega.signatures) == erc20_signature_length
    ), f"Withdrawal Approval core response signature bad length"
    return response_erc20_vega


def confirm_withdraw_success(context, pre_bal, amount, trader, acc_type, erc20_asset_id):
    bal = accountsMod.GetPartyAccountBal(context, trader, acc_type, erc20_asset_id)
    logging.info(f"Vega Account Balance after withdrawal {bal}")
    if pre_bal - amount != bal:
        logging.info(f"Vega wallet balance {bal} incorrect after withdrawal - expected {pre_bal - amount}")
    return pre_bal - amount == bal


def get_erc20_signature_length():
    # First get Node details
    tendermint_nodes, _, _ = utils.get_node_types()
    node_count = len(tendermint_nodes)
    # Each signature for a validator is 132 bytes, and we only need the leading 0x which is 2 bytes
    erc20_signature_length = ((132 * node_count) - (node_count * 2)) + 2
    return erc20_signature_length


def build_contract(contract_name):
    """
    Compile local solidity contract and return instance back to caller
    """
    logging.info("Building ethereum contract - ensuring solenity compiler installed")
    install_solc(version="0.8.8")
    set_solc_version("0.8.8")
    # Need to be in current dir to do the compilation, since the contracts relatively reference each other for imports.
    cur_dir = os.getcwd()
    os.chdir(CURR_DIR)
    logging.info("Compiling contract...")
    try:
        # Compile source
        with open(f"{contract_name}.sol", "r") as base_sol:
            base_token_compiled = compile_source(base_sol.read(), output_values=["abi", "bin"])
    finally:
        os.chdir(cur_dir)

    # Returns contract info for the contract we asked and parents.
    contract_id, contract_interface = None, None
    for key, value in base_token_compiled.items():
        if contract_name in key:
            contract_id = key
            contract_interface = value
            break
    assert all([contract_id, contract_interface]), "Did not find expected compiled outputs."
    # Store the contract interface and abi
    bytecode = contract_interface["bin"]
    abi = contract_interface["abi"]
    contract_instance = get_w3().eth.contract(abi=abi, bytecode=bytecode)
    return contract_id, contract_interface, contract_instance, abi


def deploy_contract(contract_instance, *args):
    """
    Deploy contract instance (with supplied args) to ethereum and assert result
    """
    tx_hash = contract_instance.constructor(*args).transact(
        {
            "from": get_w3().eth.accounts[0],
        }
    )
    tx_receipt = get_w3().eth.wait_for_transaction_receipt(tx_hash)
    assert "contractAddress" in tx_receipt
    logging.info(f"Receipt for deploying contract: {tx_receipt}")
    return tx_receipt, tx_hash


def register_new_token_to_ethereum(name, symbol, decimals, total_supply, faucet_amount=None):
    """
    Deploys a new token contract to ethereum, according to specified params.
    """
    if not faucet_amount:
        faucet_amount = int(total_supply / 10)

    contract_id, contract_interface, contract_instance, abi = build_contract(contract_name="Base_Faucet_Token")
    tx_receipt, tx_hash = deploy_contract(contract_instance, name, symbol, decimals, total_supply, faucet_amount)
    token = get_w3().eth.contract(address=tx_receipt.contractAddress, abi=abi)
    return token, tx_receipt


def deploy_ethereum_oracle_test_contract(eth_contract_name, price=0):
    """
    Deploys a new test contract for ethereum oracles
    """

    contract_id, contract_interface, contract_instance, abi = build_contract(contract_name=eth_contract_name)
    tx_receipt, tx_hash = deploy_contract(contract_instance, price)
    contract = get_w3().eth.contract(address=tx_receipt.contractAddress, abi=abi)
    contract_address = tx_receipt.contractAddress
    transaction = get_w3().eth.get_transaction(tx_hash)
    block = get_w3().eth.get_block(transaction.blockNumber)
    return abi, contract, contract_address, block


def remove_node_from_multisig_contract(to_remove, alt_address=None):
    """
    Given a Network node, forcible remove it from the multisig contract by signing it out by
    all available signers

    `alt_address` is the ethereum address we actually want to remove if different from
    to_remove.get_ethereum_address(). This can happen during ethereum-key rotations where
    we may have a key that we've put on the contract, but not rotated so not on the datanode etc
    Especially during a failure, we need to be able to specify exactly which key to remove
    """

    # remove it from the multisig control contract
    logging.info(f"forcing removal of node {to_remove.get_name()} from multisig contract")
    signer_to_remove = to_remove.get_ethereum_address()
    if alt_address:
        logging.info(f"using alternative address: {alt_address}")
        signer_to_remove = alt_address

    # generate a key pair that can submit this transaction
    priv_key, submitter = eth_generate_keypair()

    contract = network.MultiSigControlContract(priv_key, submitter)
    if not contract.is_valid_signer(signer_to_remove):
        logging.info("node is currently not on the contract, nothing to do")
        return  # never made to as a signer, nothing to do

    signature_bundle = "0x"
    logging.info(f"building signature bundle from all validators")
    nonce = make_nonce()
    for n in Network.list_nodes(mode="validator"):
        node_home = n.get_vega_home()
        node_wallet_pass = n.get_vega_passphrase_file()
        signature = vega_commands.vega_bridge_erc20_remove_signer(
            node_home, signer_to_remove, submitter, str(nonce), node_wallet_pass
        )
        signature_bundle += signature[2:].strip("\n")

    contract.remove_signer(signer_to_remove, nonce, signature_bundle)
    logging.info(
        f"eth-address {signer_to_remove} successfully removed from the multisig control contract, submitter: {submitter}, nonce: {nonce}"
    )
    return nonce


def add_node_to_multisig_contract(to_add, alt_address=None):
    """
    Given a Network node, forcible add it to the multisig contract by signing it in by
    all available signers
    """
    # add it from the multisig control contract
    logging.info(f"forcing addition of node {to_add.get_name()} to multisig contract")
    signer_to_add = to_add.get_ethereum_address()
    if alt_address:
        logging.info(f"using alternative address: {alt_address}")
        signer_to_add = alt_address

    # generate a key pair that can submit this transaction
    priv_key, submitter = eth_generate_keypair()

    contract = network.MultiSigControlContract(priv_key, submitter)
    if contract.is_valid_signer(signer_to_add):
        logging.info("node is already on the contract, nothing to do")
        return  # never removed, nothing to do

    signature_bundle = "0x"
    logging.info(f"building signature bundle from all validators")
    nonce = make_nonce()
    for n in Network.list_nodes(mode="validator"):
        node_home = n.get_vega_home()
        node_wallet_pass = n.get_vega_passphrase_file()
        signature = vega_commands.vega_bridge_erc20_add_signer(
            node_home, signer_to_add, submitter, str(nonce), node_wallet_pass
        )
        signature_bundle += signature[2:].strip("\n")

    contract.add_signer(signer_to_add, nonce, signature_bundle)
    logging.info(f"eth-address {signer_to_add} successfully added to the multisig control contract, nonce: {nonce}")
    return nonce


def set_multisig_threshold(new_threshold):
    """
    Set bridge threshold to a new value
    """
    # generate a key pair that can submit this transaction
    priv_key, submitter = eth_generate_keypair()
    contract = network.MultiSigControlContract(priv_key, submitter)
    if contract.get_current_threshold() == new_threshold:
        logging.info("threshold value up to date, nothing to do")
        return

    signature_bundle = "0x"
    logging.info(f"building signature bundle from all validators")
    nonce = make_nonce()
    for n in Network.list_nodes(mode="validator"):
        node_home = n.get_vega_home()
        node_wallet_pass = n.get_vega_passphrase_file()
        signature = vega_commands.vega_bridge_set_threshold(
            node_home, new_threshold, submitter, str(nonce), node_wallet_pass
        )
        signature_bundle += signature[2:].strip("\n")
    contract.set_threshold(new_threshold, nonce, signature_bundle)
    return nonce


def pool_erc20_deposit_workflows(context, profile, traders, traders_eth, a_sync=False):
    logging.info(f"Depositing assets to vega - submitting - {profile}")
    _now = time.time()
    _pool_instance = utils.return_pool(workers=len(profile))
    if a_sync:
        _pool_call = _pool_instance.starmap_async
    else:
        _pool_call = _pool_instance.starmap

    contract_logs = _pool_call(
        map_erc20_deposits,
        [(context, param[0], traders[param[1]], traders_eth[param[1]], param[2]) for param in profile],
    )
    if not a_sync:
        _pool_instance.close()
        _pool_instance.join()
    else:
        return contract_logs
    logging.info(f"Depositing assets - submitted - {(time.time() - _now)}s")
    return contract_logs


def pool_erc20Withdrawals(self, context, profile, traders, traders_eth, a_sync=False):
    logging.info(f"Withdrawing assets from vega- submitting - {profile}")
    _now = time.time()
    _pool_instance = utils.return_pool(workers=len(profile))
    if a_sync:
        _pool_call = _pool_instance.starmap_async
    else:
        _pool_call = _pool_instance.starmap

    # there must be enough unique eth accounts to support running the contract withdrawals
    # concurrently using the eth account - hence we use a unique index for each worker
    contract_logs = _pool_call(
        map_erc20_withdrawals,
        [(context, param[0], traders[param[1]], traders_eth[param[1]], param[2]) for param in profile],
    )
    if not a_sync:
        _pool_instance.close()
        _pool_instance.join()
    else:
        return contract_logs
    logging.info(f"Withdrawing assets from vega - submitted - {(time.time() - _now)}s")
    return contract_logs


def get_ethereum_addresses(contract: str) -> str:
    """
    Retrieve contract addresses
    """
    if ERC20_CONTRACT_ADDRESS_FILE.is_file():
        data = ERC20_CONTRACT_ADDRESS_FILE.read_text()
    else:
        url = "{}/data/files/addresses.json".format(get_base_url()["smart_contracts"])
        r = api.geturl(url)
        if r.status_code != 200:
            assert False, "Unable to retrieve contract addresses"
        data = r.text

    return json.loads(data)[contract]["Ethereum"]


def get_contract_ABI(contract):
    """
    # Retrieve contract ABI
    #"""
    root_dir = os.path.dirname(os.path.abspath(__file__))
    abs_file_path = os.path.join(root_dir, contract)
    with open(abs_file_path) as f:
        data = json.load(f)
    return data


def web3_instance(address, contract_abi):
    _abi = get_contract_ABI(contract=contract_abi)
    _address_checksum = Web3.to_checksum_address(address)
    instance = get_w3().eth.contract(_address_checksum, abi=_abi)
    logging.info(f"Setting Up web3 instances for {address} {contract_abi}")
    return instance, _address_checksum


def make_nonce():
    """Generate pseudorandom number."""
    return str(random.randint(0, 100000000))


def get_eth_accounts():
    return get_w3().eth.accounts


def get_eth_account_for_node(node_id):
    """
    Return an eth account for the given node_id.

    There are only 10 default eth accounts when the network gets big some nodes will
    have to share.
    """
    idx = get_node_idx_for_node(node_id)
    accounts = get_eth_accounts()
    return accounts[idx % len(accounts)]


def GetNetworkParams():
    has_next_page = False
    end_cursor = None
    result = []

    while len(result) == 0 or has_next_page:
        pagination = None
        if end_cursor != None:
            pagination = {
                "after": end_cursor,
            }
        req = api.trd_v2.ListNetworkParametersRequest(pagination=pagination)
        resp = api.grpc_stub_trd_data_v2.ListNetworkParameters(req)

        parameters = [
            MessageToDict(edge.node, including_default_value_fields=True) for edge in resp.network_parameters.edges
        ]

        result.extend(parameters)

        if resp.network_parameters.page_info is not None:
            has_next_page = resp.network_parameters.page_info.has_next_page
            end_cursor = resp.network_parameters.page_info.end_cursor
        else:
            end_cursor = None
            has_next_page = False

    return {"networkParameters": result}


def get_network_param(key):
    req = api.trd_v2.GetNetworkParameterRequest(key=key)
    resp = api.grpc_stub_trd_data_v2.GetNetworkParameter(req)
    return resp


def get_network_limits():
    try:
        request = api.crs.ListNetworkLimitsRequest
        response = api.grpc_stub_trd_corestate.ListNetworkLimits(request)
    except grpc.RpcError as e:
        if e.code == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None
    network_limits = json.loads(MessageToJson(response, including_default_value_fields=True))
    return network_limits


def return_network_param(key):
    resp = GetNetworkParams()
    paramVal = [x["value"] for x in resp["networkParameters"] if x["key"] == key]
    assert len(paramVal) > 0, f"Network param not found: {key}"
    return paramVal[0]


def return_network_limit(key):
    resp = get_network_limits()
    if key in resp["networkLimits"]:
        return resp["networkLimits"][key]
    else:
        assert False, f"Network limit not found: {key}"


def get_api_validators(epoch_seq=None, node_id=None):
    try:
        if epoch_seq is not None or node_id is not None:
            request = api.crs.ListValidatorsRequest(epoch_seq=str(epoch_seq), node_id=node_id)
        else:
            request = api.crs.ListValidatorsRequest()
        response = api.grpc_stub_trd_corestate.ListValidators(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None
    validators = json.loads(MessageToJson(response, including_default_value_fields=True))
    return validators


def get_api_protocol_upgrade():
    try:
        request = api.trd_v2.ListProtocolUpgradeProposalsRequest()
        response = api.grpc_stub_trd_data_v2.ListProtocolUpgradeProposals(request)
    except grpc.RpcError as e:
        if e.code() == api.grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None
    logging.info(f"response: {response}")
    upgrade_proposals = [
        MessageToDict(edge.node, including_default_value_fields=True)
        for edge in response.protocol_upgrade_proposals.edges
    ]
    return upgrade_proposals


def get_api_delegations_with_pagination(party=None, epoch_seq=None, node_id=None):
    logging.info(f"{party=} {epoch_seq=} {node_id=}")
    if epoch_seq is not None:
        epoch_seq = str(epoch_seq)

    result = []
    has_next_page = False
    end_cursor = None
    try:
        while len(result) == 0 or has_next_page:
            pagination = None
            if end_cursor is not None and has_next_page:
                pagination = {
                    "after": end_cursor,
                }

            if party is not None or epoch_seq is not None or node_id is not None:
                request = api.trd_v2.ListDelegationsRequest(
                    party_id=party, epoch_id=epoch_seq, node_id=node_id, pagination=pagination
                )
            else:
                request = api.trd_v2.ListDelegationsRequest(pagination=pagination)
            response = api.grpc_stub_trd_data_v2.ListDelegations(request)

            assert response is not None
            if response.delegations.page_info is not None:
                has_next_page = response.delegations.page_info.has_next_page
                end_cursor = response.delegations.page_info.end_cursor
            else:
                end_cursor = None
                has_next_page = False

            delegations = [
                MessageToDict(edge.node, including_default_value_fields=True) for edge in response.delegations.edges
            ]

            if len(delegations) < 1:
                break

            result.extend(delegations)

    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e

    return {"delegations": result}


def get_api_delegations(party=None, epoch_seq=None, node_id=None, wait=5):
    logging.info(f"{party=} {epoch_seq=} {node_id=}")
    if epoch_seq is not None:
        epoch_seq = str(epoch_seq)

    result = []
    request = api.trd_v2.ListDelegationsRequest(party_id=party, epoch_id=epoch_seq, node_id=node_id)
    now = time.time()
    while now + wait >= time.time() and len(result) == 0:
        response = api.grpc_stub_trd_data_v2.ListDelegations(request)

        delegations = [
            MessageToDict(edge.node, including_default_value_fields=True) for edge in response.delegations.edges
        ]
        result.extend(delegations)
    return {"delegations": result}


def get_api_core_snapshots():
    try:
        request = api.trd_v2.ListCoreSnapshotsRequest()
        response = api.grpc_stub_trd_data_v2.ListCoreSnapshots(request)
    except grpc.RpcError as e:
        if e.code() == api.grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None

    snapshots = [
        MessageToDict(edge.node, including_default_value_fields=True) for edge in response.core_snapshots.edges
    ]
    return snapshots


def get_api_core_checkpoints():
    try:
        request = api.trd_v2.ListCheckpointsRequest()
        response = api.grpc_stub_trd_data_v2.ListCheckpoints(request)
    except grpc.RpcError as e:
        if e.code() == api.grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None

    checkpoints = [MessageToDict(edge.node, including_default_value_fields=True) for edge in response.checkpoints.edges]
    return checkpoints


def get_parties_stake(partyId=None):
    try:
        if partyId is not None:
            request = api.trd_v2.GetStakeRequest(party_id=partyId)
        else:
            request = api.trd_v2.GetStakeRequest()
        response = api.grpc_stub_trd_data_v2.GetStake(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None

    linkings = [MessageToDict(edge.node, including_default_value_fields=True) for edge in response.stake_linkings.edges]
    return {"currentStakeAvailable": response.current_stake_available, "stakeLinkings": linkings}


def get_all_stake_linkings_from_core():
    """Returns all stake linkings from the core state API."""
    request = api.crs.ListPartiesStakeRequest()
    response = api.grpc_stub_trd_corestate.ListPartiesStake(request)

    linkings = [MessageToDict(response)]
    return linkings


def get_api_parties():
    try:
        request = api.trd_v2.ListPartiesRequest()
        response = api.grpc_stub_trd_data_v2.ListParties(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None
    parties = [MessageToDict(edge.node, including_default_value_fields=True) for edge in response.parties.edges]
    return {"parties": parties}


def get_parties_stake_linkings(partyId=None):
    return get_parties_stake(partyId)


def get_api_statistics(as_json=False):
    response = api.grpc_stub_trd_core.Statistics(Empty())
    if as_json:
        response = json.loads(MessageToJson(response))
    return response


def get_api_spam_statistics(party_id: str, as_json=False):
    req = core_proto.GetSpamStatisticsRequest(party_id=party_id)
    response = api.grpc_stub_trd_core.GetSpamStatistics(req)
    if as_json:
        response = json.loads(MessageToJson(response))
    return response


def get_node(node_id):
    request = api.trd_v2.GetNodeRequest(id=node_id)
    response = api.grpc_stub_trd_data_v2.GetNode(request)
    response = json.loads(MessageToJson(response, including_default_value_fields=True))
    return response


def get_node_details(node=None, epoch=None, timeout=10):
    now = time.time()
    response = None
    while now + timeout > time.time():
        try:
            if not epoch:
                response = api.grpc_stub_trd_data_v2.ListNodes(Empty())
            else:
                request = api.trd_v2.ListNodesRequest(epoch_seq=epoch)
                response = api.grpc_stub_trd_data_v2.ListNodes(request)
            nodes = [MessageToDict(edge.node, including_default_value_fields=True) for edge in response.nodes.edges]
            if response is not None:
                if node is not None:
                    try:
                        return next(item for item in nodes if item["id"] == node)
                    except StopIteration as err:
                        logging.info(f"Cant find {node} in {nodes} - retrying")
                else:
                    return nodes
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        time.sleep(1)
    raise AssertionError(f"Unable to locate {node=} in ListNodes API - timeout 10s {response=}")

    nodes = [MessageToDict(edge.node, including_default_value_fields=True) for edge in response.nodes.edges]

    if node is not None:
        try:
            return next(item for item in nodes if item["id"] == node)
        except Exception as err:
            logging.info(f"Cant find {node} in {nodes}")
            raise err
    else:
        return nodes


def get_delegation_details(party=None):
    try:
        response = api.grpc_stub_trd_data_v2.ListDelegations(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    assert response is not None
    delegations = [MessageToDict(edge.node, including_default_value_fields=True) for edge in response.delegations.edges]
    if party:
        dele = [d for d in delegations if d["party"] == party]
    else:
        dele = delegations
    return dele


def getEpochData(id=0, return_json=False):
    req = api.trd_v2.GetEpochRequest(id=id)
    response = api.grpc_stub_trd_data_v2.GetEpoch(req)
    if return_json:
        if response:
            response = json.loads(MessageToJson(response, including_default_value_fields=True))
    return response


def get_api_epoch_data(id=0):
    """
    Is getEpochData but returns as a more useful dict. This is a newer and more useful version of the function
    that all new tests should use so that we have a standard that all API helper functions returns dictionaries.
    We should slowly migrate all code using the old function away to use this function.
    """
    req = api.trd_v2.GetEpochRequest(id=id)
    response = api.grpc_stub_trd_data_v2.GetEpoch(req)
    return MessageToDict(response.epoch, including_default_value_fields=True)


def get_api_proposals(proposer_pubkey=None):
    """
    Get the governance proposal from the GRPC core endpoint
    """
    request = api.crs.ListProposalsRequest(proposer=proposer_pubkey)
    grpc_response = api.grpc_stub_trd_corestate.ListProposals(request)

    return MessageToDict(grpc_response, including_default_value_fields=False)


def get_api_markets():
    """
    Get all markets from the GRPC core endpoint
    """
    core_grpc_request = api.crs.ListMarketsRequest()
    core_grpc_response = api.grpc_stub_trd_corestate.ListMarkets(core_grpc_request)

    return MessageToDict(core_grpc_response, including_default_value_fields=True)


def get_info():
    """
    Returns information about the data node.
    """
    req = api.trd_v2.InfoRequest()
    response = api.grpc_stub_trd_data_v2.Info(req)
    return MessageToDict(response.info, including_default_value_fields=True)


def get_api_voting_power(tm_pub_key=None, expected_value=None):
    """
    Identify validators by tendermint public key and get voting power.
    Get voting power for all validators if no tendermint public key passed.
    Returns dict.
    """
    url = f"{get_base_url()['tendermint_node']}/validators"
    now = time.time()
    while time.time() <= now + 90:
        response = api.geturl(url)
        assert response.status_code == 200, f"{url} responded with status {response.status_code}"
        validators = response.json()["result"]["validators"]
        if not tm_pub_key:
            api_voting_power = {v["pub_key"]["value"]: v["voting_power"] for v in validators}
        else:
            api_voting_power = {
                v["pub_key"]["value"]: v["voting_power"] for v in validators if v["pub_key"]["value"] == tm_pub_key
            }
        if expected_value is None:
            return api_voting_power
        elif int(api_voting_power[tm_pub_key]) == int(expected_value):
            return api_voting_power
        else:
            time.sleep(0.2)
            continue
    raise AssertionError(f"Did not find expected value for {tm_pub_key} voting power: {expected_value}")


def get_vega_time():
    return float(api.grpc_stub_trd_data_v2.GetVegaTime(Empty()).timestamp)


def get_grpc_response_headers(datanode=None):
    stub = datanode.datanode_connection()
    response, call = stub.grpc_stub_trd_data_v2.GetVegaTime.with_call(Empty())
    return call.initial_metadata()


def get_api_key_rotations_for_node(node_id=None):
    now = time.time()
    while time.time() <= now + 10:
        request = api.trd_v2.ListKeyRotationsRequest(node_id=node_id)
        response = api.grpc_stub_trd_data_v2.ListKeyRotations(request)
        if response:
            rotations = [
                MessageToDict(edge.node, including_default_value_fields=True) for edge in response.rotations.edges
            ]
            if len(rotations) == 0:
                continue
            return {"rotations": rotations}
        else:
            time.sleep(0.2)
            continue
    raise AssertionError(f"Did not find key rotation transactions for node {node_id}")


def get_erc20_multisig_signer_added_bundles(node_id, submitter, epoch_seq, confirm_sig_length=False):
    logging.info(f"looking for multisig add bundles for nodeid {node_id} submitter {submitter} epoch_seq {epoch_seq}")
    now = time.time()
    while time.time() <= now + 30:
        request = api.trd_v2.ListERC20MultiSigSignerAddedBundlesRequest(
            node_id=node_id, submitter=submitter, epoch_seq=epoch_seq
        )
        response = api.grpc_stub_trd_data_v2.ListERC20MultiSigSignerAddedBundles(request)
        if response:
            jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
            try:
                if len(jsons["bundles"]["edges"][0]["node"]["signatures"]) == get_erc20_signature_length():
                    return jsons
            except IndexError:
                continue
        time.sleep(0.2)
        continue

    if confirm_sig_length:
        logging.info(f"Retrieved signature bundle {jsons}")
        assert (
            len(jsons["bundles"]["edges"][0]["node"]["signatures"]) == get_erc20_signature_length()
        ), f"Signature length incorrect"

    logging.info(f"failed to find add bundles for {node_id} for submitter {submitter}")
    return None


def wait_for_validator_performance_score_update(node=None, expected_value=None):
    n_performance_score = None
    now = time.time()
    while time.time() <= now + 60:
        node_details = get_node_details(node=node["id"])
        n_performance_score = float(node_details["rankingScore"]["performanceScore"])
        if n_performance_score > float(expected_value):
            logging.info(f"Validator perf score is {n_performance_score} for node {node['id']}")
            assert True
            return
        time.sleep(0.2)
        continue
    assert False, f"Expected value not found, value found is {n_performance_score}"


def get_erc20_multisig_signer_removed_bundles(node_id, submitter, epoch_seq, confirm_sig_length=False):
    logging.info(
        f"looking for multisig remove bundles for nodeid {node_id} submitter {submitter} epoch_seq {epoch_seq}"
    )
    now = time.time()
    while time.time() <= now + 10:
        request = api.trd_v2.ListERC20MultiSigSignerRemovedBundlesRequest(
            node_id=node_id, submitter=submitter, epoch_seq=epoch_seq
        )
        response = api.grpc_stub_trd_data_v2.ListERC20MultiSigSignerRemovedBundles(request)
        if response:
            jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
            try:
                if len(jsons["bundles"]["edges"][0]["node"]["signatures"]) == get_erc20_signature_length():
                    return jsons
            except IndexError:
                continue
        time.sleep(0.2)
        continue

    if confirm_sig_length:
        logging.info(f"Retrieved signature bundle {jsons}")
        assert (
            len(jsons["bundles"]["edges"][0]["node"]["signatures"]) == get_erc20_signature_length()
        ), f"Signature length incorrect"

    logging.info(f"failed to find remove bundles for {node_id} for submitter {submitter}")
    return None


def get_data_sources(market_id: str) -> Tuple[dict, dict]:
    """Return both termination and settlement data source dictionaries for a given market"""
    # retrieve oracle IDs from market details
    market_details = marketsTrading.get_market(market_id)
    future = market_details["tradableInstrument"]["instrument"]["future"]
    termination_spec_id = future["dataSourceSpecForTradingTermination"]["id"]
    settlement_spec_id = future["dataSourceSpecForSettlementData"]["id"]

    assert termination_spec_id and settlement_spec_id, f"MARKET DETAILS:{market_details}"
    # retrieve full oracle spec data using above IDs
    termination = marketsTrading.get_oracle_spec(termination_spec_id)
    settlement = marketsTrading.get_oracle_spec(settlement_spec_id)

    termination_spec = json.loads(MessageToJson(termination, including_default_value_fields=True))["oracleSpec"][
        "externalDataSourceSpec"
    ]["spec"]
    settlement_spec = json.loads(MessageToJson(settlement, including_default_value_fields=True))["oracleSpec"][
        "externalDataSourceSpec"
    ]["spec"]

    return termination_spec, settlement_spec


def get_list_asset_bundle(proposal_id):
    """Returns the bundle for the given (enacted) proposal id for an ERC20 asset."""
    req = api.trd_v2.GetERC20ListAssetBundleRequest(asset_id=proposal_id)
    resp = api.grpc_stub_trd_data_v2.GetERC20ListAssetBundle(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    return jsons


def get_set_asset_limit_bundle(proposal_id):
    """Returns the bundle for the given (enacted) proposal id for updating an ERC20 asset."""
    req = api.trd_v2.GetERC20SetAssetLimitsBundleRequest(proposal_id=proposal_id)
    resp = api.grpc_stub_trd_data_v2.GetERC20SetAssetLimitsBundle(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    return jsons


def wallet_rpc_network_nodes():
    """
    Return a list of network-nodes which are registered as GRPC hosts with the vegawallet service
    """
    wallet_nodes = []

    ports = set([a.split(":")[1] for a in get_base_url()["wallet_service_grpc_hosts"]])
    all_nodes = Network.list_nodes()
    for n in all_nodes:
        port = n.read_vega_config()["API"]["Port"]
        if str(port) in ports:
            wallet_nodes.append(n)
    logging.info(f"found wallet service nodes {[n.get_name() for n in wallet_nodes]}")
    return wallet_nodes


def find_stake_linking_by_hash(stake_linkings, tx_hash):
    """
    Return a stake_link proto message as json from `stake_linkings` which has the given ethereum tx_hash.
    Returns None if one cannot be found
    """

    # find the one with our transaction hash
    for stake_link in stake_linkings:
        as_json = json.loads(MessageToJson(stake_link))
        if tx_hash == as_json["txHash"]:
            return as_json

    return None


def confirm_stake_linkings(
    pub_wallet,
    int_no_tokens,
    stake_transaction_hash,
    from_ethereum,
    block_number: int,
    type=events_pb2.StakeLinking.Type.TYPE_LINK,
):
    """
    Return whether or not the staking event on the Ethereum chain is confirmed by the datanode and also
    any nodes which may receive subsequent delegation transactions.
    """
    logging.info(
        f"Attempting to confirm stake trx {block_number=} {stake_transaction_hash} staked tokens={int_no_tokens} from party={pub_wallet} {type=}"
    )

    # Be careful - we make pick up a histoic stake linking for the same pubkey we are searching for so need to use trx block as a min
    confirmed_with_datanode = False
    req = api.trd_v2.GetStakeRequest(party_id=pub_wallet)
    now = time.time()
    s = 0
    found_status = ""
    # Make a note of the last exception. In the case where we fail, it's particularly useful to return in the assertion
    # why things failed here, since this is often the first code to run in a test run, and so will often reveal
    # broken or misconfigured tests/networks/environments
    while time.time() < now + 60:
        last_exception = None
        response = api.grpc_stub_trd_data_v2.GetStake(req)
        try:
            stake_linkings = [edge.node for edge in response.stake_linkings.edges]
            for stake_link in stake_linkings:
                # did stake_linking ethereum event occur in or after trx block?
                if stake_link.block_height >= block_number:
                    if stake_link.ethereum_address == from_ethereum:
                        if json.loads(MessageToJson(stake_link))["txHash"] == stake_transaction_hash:
                            found_status = events_pb2.StakeLinking.Status.Name(stake_link.status)
                            if events_pb2.StakeLinking.Status.STATUS_ACCEPTED == stake_link.status:
                                if type == stake_link.type:
                                    if stake_link.amount == str(int_no_tokens):
                                        confirmed_with_datanode = True
                                        break

            if confirmed_with_datanode:
                break
        except Exception as err:
            last_exception = err
            logging.info(f"PartyStake error {err}")
        s += 1
        time.sleep(0.1)
        if s % 5 == 0:
            if settings.NULL_BLOCK_CHAIN:
                nullchain.move_forward(2)
            logging.info(f"Found {found_status=}. Will log again in {0.5}s - retrying GetStake...")

    if not confirmed_with_datanode:
        # Collect a little more error info. Grab list of nodes first, this call to VC can be slow. Then grab block
        # heights of both a core node and data node so that we can compare.
        nodes = network.Network.list_nodes("validator")
        start = time.time()
        data_node_time = datetime.fromtimestamp(get_vega_time() / 1000000000)
        vega_node_time = utils.vega_time_to_timestamp(nodes[0].statistics().vega_time)
        lag = vega_node_time - data_node_time
        time_collecting = time.time() - start
        assert (
            confirmed_with_datanode
        ), f"datanode fails to confirmed staking for trx {block_number=} {stake_transaction_hash=} {pub_wallet=} {int_no_tokens=}. Last exception was: {last_exception}. Data node lag: {str(lag)}. Time calculating data node lag (might account for some lag): {time_collecting}"

    # now we check core nodes the wallet service is connected to
    for network_node in wallet_rpc_network_nodes():
        logging.info(f"confirming stake linkings with {network_node.get_name()}")

        confirmed_for_node = False
        now = time.time()
        while now + 2 > time.time():
            parties_stake = network_node.stake_linkings(party=pub_wallet)[0]
            stake_link = find_stake_linking_by_hash(parties_stake.stake_linkings, stake_transaction_hash)

            if stake_link is None:
                continue

            logging.info(
                f"found {stake_link['party']=} {stake_link['amount']=}, {stake_link['status']=} trx={stake_link['txHash']=}"
            )
            if stake_link["status"] == "STATUS_ACCEPTED":
                assert stake_link["amount"] == str(
                    int_no_tokens
                ), f"found stake linking but with the wrong token amount, want {int_no_tokens} got {stake_link['amount']}"
                logging.info(f"core node confirms trx with hash: {stake_transaction_hash}")
                confirmed_for_node = True
                break
            time.sleep(0.1)

        if not confirmed_for_node:
            logging.info(f"{network_node.get_name()} did not see stake linking, it may be dead or very far behind")
            return False

    logging.info(
        f"Stake linkings trx confirmed {found_status=} {block_number=} {stake_transaction_hash=} {pub_wallet=} {int_no_tokens=}"
    )


def confirm_stake_available(hash_to_confirm, pubkey, exp_bal):
    c = 0
    logging.info(f"Confirming currentStakeAvailable for trx {hash_to_confirm} expected={exp_bal} from party={pubkey}")
    req = api.trd_v2.GetStakeRequest(party_id=pubkey)
    confirmed_stake = False
    now = time.time()
    while now + 60 > time.time() and not confirmed_stake:
        c += 1
        try:
            response = api.grpc_stub_trd_data_v2.GetStake(req)
            stake_current_stake_available = response.current_stake_available
        except grpc.RpcError:
            continue
        except Exception as err:
            logging.info(f"PartyStake error {err}")
        else:
            if int(stake_current_stake_available) == int(exp_bal):
                js = json.loads(MessageToJson(response))
                logging.info(f"{js}")
                confirmed_stake = True
        time.sleep(0.2)
    if not confirmed_stake:
        logging.info(f"Protocol fails to confirmed currentStakeAvailable for {pubkey} {exp_bal} tokens")
    else:
        logging.info(f"Protocol confirms currentStakeAvailable for {pubkey} {exp_bal} tokens")
    return confirmed_stake


def deposit_vega_in_pubkey(pubkey, tokens=100, wait_for_balance=False):
    """Handles depositing vega into a vegawallet, taking some default values for the source of that vega. Optionally
    waits for vega to be deposited."""

    token = network.Token()
    erc20_bridge = network.ERC20Bridge()
    main_eth_account = get_eth_accounts()[0]
    erc20_bridge.erc20_deposit_workflow(
        token,
        wallet_public_key=pubkey,
        test_eth_account=main_eth_account,
        no_of_tokens_to_mint_override=token.erc20_token_formatter(fixed=tokens),
    )
    if wait_for_balance:
        timeout = 60
        c = 0
        start = time.time()

        def get_vega_balance():
            accts = accountsMod.get_api_accounts(pubkey, asset=return_VEGA_asset_details()[1])["accounts"]
            balance = 0 if len(accts) == 0 else int(accts[0]["balance"])
            if balance != 0:
                assert len(accts) == 1
            return balance

        balance = get_vega_balance()
        expected_balance = astsMod.scale_to_asset_decimal_places(return_VEGA_asset_details()[1], tokens) + balance
        while (time.time() - start < timeout) and balance != expected_balance:
            time.sleep(0.2)
            balance = get_vega_balance()
            c += 1
            if c % 5 == 0:
                logging.info(f"{pubkey} VEGA balance is: {balance}")
        logging.info(f"{pubkey} VEGA balance is: {balance}")
        assert balance == expected_balance
        return balance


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
        result = set_stake_holder(context, sp["stake"], sp["eth_account"], already_scaled=sp["already_scaled"])
        responses.append(result)

    evtBusTypeList = [busEventTypeDict.get("Staking")["Name"]]
    state = "STATUS_ACCEPTED"
    for r in responses:
        pubKey = context["pubkeys"][r[0]]
        accepted_event = {"status": state, "party": pubKey, "amount": str(r[3]), "type": "TYPE_LINK"}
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
    all_nodes = get_node_details()
    for delegate in delegation_profile:
        node_id = all_nodes[delegate["node"]].get("id")
        trader = proposers[delegate["trader"]]
        tokens = format(delegate["vega_tokens"], ".0f")
        resp, del_epoch = submit_delegation_trx(context, node_id, trader, str(tokens).encode("utf-8"))

    logging.info("Delegate stake to nodes - end %s secs" % (get_time() - start))
    logging.info("\n" * 3)


def get_validator_details_from_nodewallet():
    # Try logging on to the wallet
    wcli = walletsMod.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(
        VALIDATOR_CONSTANTS["validator_node0_wallet"], VALIDATOR_CONSTANTS["validator_node0_nodewallet_pass"]
    )
    keys = wcli.listkeys()
    j_keys = json.loads(keys.text)
    validator_pub_key = j_keys["keys"][0].get("pub")

    validator_node_id = None
    node_details = get_node_details()
    for n in node_details:
        if validator_pub_key == n["pubKey"]:
            validator_node_id = n["id"]

    return validator_pub_key, validator_node_id


def wallet_return_token(node_id):
    wcli = walletsMod.get_wallet_client(get_base_url()["walletserver"])
    ruser = utils.stringRand(10)
    network_node = Network.get_node(node_id)
    assert network_node is not None, f"could not find {node_id} in capsule network, cannot import wallet"

    node_mnemonic = network_node.get_vega_wallet_recovery_phrase()
    r = wcli.importMnemonic(ruser, get_base_url()["walletpass"], node_mnemonic)
    assert r.status_code == 200, f"Bad wallet response. Response was {r}"

    # the wallet V1 api will import the wallet and not generate the first key
    # the wallet V2 needs to use the CLI and does create the fist key so we
    # first check whether there is a key in the wallet before generating one
    wcli.login(ruser, get_base_url()["walletpass"])
    r = wcli.listkeys()
    assert r.status_code == 200, f"failed to list key after importing wallet"

    keys = r.json()["keys"]
    if len(keys) == 0:
        pubkey = wcli.generatekey(get_base_url()["walletpass"], metadata=[])
    else:
        pubkey = keys[0]["pub"]

    return ruser, pubkey


def all_nodes_self_delegate(context, initial_only=False, tokens=None, already_scaled=False):
    node_details = get_node_details()
    if initial_only:
        total_stakedByOperator = sum(map(lambda dele: int(dele["stakedByOperator"]), node_details))
        if total_stakedByOperator > 0:
            logging.info(
                f"Short circuit validator self-delegation - total across nodes stakedByOperator={total_stakedByOperator}"
            )
            return
    node_count = len(node_details)
    pool = utils.return_pool(workers=len(node_details))

    if tokens is None:
        tokens = str(context[network_params]["spam.protection.delegation.min.tokens"])
    elif not already_scaled:
        token = network.Token()
        tokens = token.erc20_token_formatter(tokens)

    logging.info(f"Running staking/self-delegations for {node_count} nodes ({tokens} VEGA token)")
    results = []
    already_scaled = True

    procs = []
    for node_detail in node_details:
        r = pool.apply_async(self_delegate, (context, node_detail["id"], tokens, True))
        procs.append(r)
    pool.close()
    pool.join()

    logging.info("Getting results from async self-delegations")
    for p in procs:
        results.append(p.get())
    return results


@timefunc
def all_nodes_undelegate():
    """
    Undelegate all operator self delegations from all nodes
    """

    profiles = []
    for node_detail in get_node_details():
        n_staked_total = int(node_detail["stakedByOperator"])
        if n_staked_total > 0:
            profiles.append(
                {
                    "node_id": node_detail["id"],
                    "tokens": n_staked_total,
                    "already_scaled": True,
                    "confirm_undelegation": False,
                }
            )
    if len(profiles) == 0:
        logging.info(f"All stakedByOperator already 0, nothing to do")
        return

    utils.submit_to_pool(get_context(), self_undelegate, profiles)


def remove_self_stake(context, node_detail):
    staking_bridge = network.StakingBridge()
    node_wallet_pk = node_detail["pubKey"]
    account = get_eth_account_for_node(node_detail["id"])

    current_balance = staking_bridge.stakingBridgeBalance(account, node_wallet_pk)
    if current_balance == 0:
        logging.info(f"No stake to remove from bridge for wallet {node_wallet_pk}")
        return
    logging.info(
        f"Found positive stake balance {current_balance} eth {account} vegakey {node_wallet_pk} nodeid {node_detail['id']}"
    )
    staking_bridge.removeStakeFromStakingBridge(current_balance, node_wallet_pk, account)
    balance = staking_bridge.stakingBridgeBalance(account, node_wallet_pk)
    assert balance == 0, f"expected 0 balance got {balance} for {account}"


def remove_stake_from_bridge(context, party_id=None, eth_account=None):
    staking_bridge = network.StakingBridge()
    if eth_account is None:
        eth_account = get_eth_accounts()[5]
    current_balance = staking_bridge.stakingBridgeBalance(eth_account, party_id)
    if current_balance == 0:
        return
    logging.info(f"Will now run contract remove stake {current_balance} eth {eth_account} vegakey {party_id}")
    stake_receipt, tx_hash = staking_bridge.removeStakeFromStakingBridge(current_balance, party_id, eth_account)
    balance = staking_bridge.stakingBridgeBalance(eth_account, party_id)
    assert balance == 0, f"expected 0 balance got {balance} for {eth_account}"

    # now we must confirm stake linkings has been received by datanode
    confirm_stake_linkings(
        pub_wallet=party_id,
        int_no_tokens=current_balance,
        from_ethereum=eth_account,
        block_number=stake_receipt.blockNumber,
        stake_transaction_hash=tx_hash.hex(),
        type=events_pb2.StakeLinking.Type.TYPE_UNLINK,
    )


def transfer_stake_to_another_eth_account(
    context, party_id=None, amount=None, from_eth_account=None, to_eth_account=None, already_scaled=False
):
    staking_bridge = network.StakingBridge()
    token = network.Token()

    if to_eth_account is None:
        to_eth_account = get_eth_accounts()[5]
    if not already_scaled:
        amount = token.erc20_token_formatter(amount)

    current_balance = staking_bridge.stakingBridgeBalance(from_eth_account, party_id)
    if current_balance == 0:
        return
    logging.info(f"found postive balance {current_balance} eth {from_eth_account} vegakey {party_id}")
    staking_bridge.transferStake(
        staking_amt=amount, wallet_public_key=party_id, from_address=from_eth_account, to_address=to_eth_account
    )
    balance = staking_bridge.stakingBridgeBalance(to_eth_account, party_id)
    assert balance == amount, f"expected {amount} balance got {balance} for {to_eth_account}"


def all_nodes_remove_self_stake():
    """
    Remove all stake from the bridge that was added during self-delegations
    """

    # generate input profile
    profiles = []
    for node in get_node_details():
        profiles.append(
            {
                "node_detail": node,
            }
        )
    utils.submit_to_pool(get_context(), remove_self_stake, profiles) if len(profiles) > 0 else logging.info(
        f"All stakedTotal already 0, nothing to do"
    )


@timefunc
def self_delegate(
    context,
    node_id,
    tokens_to_stake,
    already_scaled=False,
    tokens_to_delegate=None,
):
    if not already_scaled:
        token = network.Token()
        scaled_staking_tokens = token.erc20_token_formatter(tokens_to_stake)
        scaled_delegation_tokens = (
            token.erc20_token_formatter(tokens_to_delegate) if tokens_to_delegate is not None else scaled_staking_tokens
        )
        already_scaled = True
    else:
        scaled_staking_tokens = tokens_to_stake
        scaled_delegation_tokens = tokens_to_delegate if tokens_to_delegate is not None else tokens_to_stake

    node_id_to_delegate_to = node_id
    node = get_node_details(node=node_id_to_delegate_to)
    node_pk = node["pubKey"]

    # now node associates stake from a random eth index = node index
    from_eth_account = get_eth_account_for_node(node_id_to_delegate_to)
    stakedBy = "stakedByOperator"
    node_operator_nominated = int(node[stakedBy])
    node_current_association = network.StakingBridge().stakingBridgeBalance(from_eth_account, node_pk)

    """
        A party become eligible to participate in auto delegation once they have manually 
        delegated (nominated) over x% of the association. In theory this should be 100% 
        but in practice due to rounding issues we can make this closer to 100%. It is 
        currently defined as 95% of the association.
        Once entering auto delegation mode, any un-nominated associated tokens will be 
        automatically distributed according to the current validator nomination of the 
        party maintaining the same proportion.
        """

    pre_stake = network.StakingBridge().stakingBridgeBalance(from_eth_account, node_pk)
    pre_nominated = int(node[stakedBy])

    if int(pre_stake) > 0:
        percent_already_delegated = (int(pre_nominated) / int(pre_stake)) * 100
        if percent_already_delegated > 95:
            auto_delegation = True
        else:
            auto_delegation = False
    else:
        percent_already_delegated = 0
        auto_delegation = False

    logging.info(f"Pre Stake Node % self nominated {percent_already_delegated}% {auto_delegation=}")

    # perform staking

    from_wallet_id, from_pub_wallet, delegator_node_eth_address, tokens_staked = set_stake_holder(
        context,
        int(scaled_staking_tokens),
        eth_account=from_eth_account,
        pub_wallet=node_pk,
        already_scaled=already_scaled,
    )

    post_stake = network.StakingBridge().stakingBridgeBalance(delegator_node_eth_address, node_pk)
    logging.info(f"Post Stake Node associated balance now {post_stake}")

    delegate_amount = scaled_delegation_tokens if scaled_delegation_tokens is not None else scaled_staking_tokens
    logging.info(
        f"{delegator_node_eth_address=} delegates {delegate_amount=} from vega wallet {node_pk=} to {node_id_to_delegate_to=}"
    )

    pre_delegate_operator_self_nominated = int(node[stakedBy])
    logging.info(f"Pre nomination Node {stakedBy} {pre_delegate_operator_self_nominated}")

    if not auto_delegation:
        submit_delegation_trx(
            context,
            node_id_to_delegate_to,
            from_wallet_id,
            delegate_amount,
            confirm_delegation=False,
        )
    else:
        logging.info(f"Core will auto delegate as we reached auto-delegation% - wait for confirmation anyway")

    # submit_delegation_trx waits until the pending delegation is seen by the data-node but does not wait for the epoch in
    # which is is active (the next epoch) a timeout of 30 seconds is fine when the epoch length is small, but in tests
    # with epoch lengths bigger than that it won't be long enough because we have to wait at least until the next epoch.
    # So we add the epoch length to the timeout time.
    epoch_data = getEpochData()
    epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
    epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    epoch_length = epoch_expiry - epoch_start
    timeout = epoch_length + 30

    reconciled_nomination = False
    now = time.time()
    while now + timeout > time.time():
        updated_node = get_node_details(node=node_id_to_delegate_to)
        updated_nominated = updated_node[stakedBy]
        if int(updated_nominated) == int(pre_delegate_operator_self_nominated) + int(delegate_amount):
            logging.info(
                f"Node {node_id_to_delegate_to=} {stakedBy=} {updated_nominated=} == {pre_delegate_operator_self_nominated=} + {int(delegate_amount)=} {timeout=}s"
            )
            reconciled_nomination = True
            break
        time.sleep(0.1)
    assert (
        reconciled_nomination
    ), f"Delegation not reconciled node={node_id_to_delegate_to} expected {pre_delegate_operator_self_nominated + int(delegate_amount)} got {int(updated_nominated)}"
    logging.info(f"Post nomimation Node operator {updated_nominated=}")
    percent_already_delegated = (int(updated_nominated) / int(post_stake)) * 100
    logging.info(f"Post nomimation Node nominated of associated {percent_already_delegated}%")

    assert int(updated_nominated) - int(pre_nominated) == int(delegate_amount)


def self_undelegate(context, node_id, tokens, already_scaled=False, confirm_undelegation=True):
    assert node_id is not None
    node = get_node_details(node=node_id)

    if not already_scaled:
        str_tokens = str(network.Token().erc20_token_formatter(tokens))
    else:
        str_tokens = str(tokens)
    node_pk = node["pubKey"]
    node_wallet_id = utils.inverse_trader_lookup(context, node_pk)
    assert node_wallet_id is not None

    logging.info(f"Node is undelegating {str_tokens} tokens {node_id=} {node_pk=} {node_wallet_id=}")
    start_stake = int(node["stakedByOperator"])
    logging.info(f"Running self-undelegations for {node_id} ({tokens} VEGA token) start_stake {start_stake}")
    undelegate_resp, undel_epoch = submit_undelegation_trx(
        context, node_id=node_id, amount=str_tokens, trader=node_wallet_id
    )
    assert "txHash" in undelegate_resp, f"{undelegate_resp}"
    logging.info(f"Validator id {node_id} self-undelegated {str_tokens} to staking bridge via vega wallet {node_pk}")
    if confirm_undelegation:
        now = time.time()
        updated_stakedByOperator = 0
        while now + 60 > time.time():
            updated_stakedByOperator = get_node_details(node=node_id)["stakedByOperator"]
            if int(updated_stakedByOperator) == start_stake - int(str_tokens):
                logging.info(
                    f"updated_stakedByOperator {updated_stakedByOperator} == {start_stake} - {int(str_tokens)}"
                )
                break
            time.sleep(0.1)
        assert int(updated_stakedByOperator) == start_stake - int(
            str_tokens
        ), f"undelegation not seen in data node expected {start_stake - int(str_tokens)} got {int(updated_stakedByOperator)}"


def ensure_eth_account_is_imported(eth_priv_key, eth_address):
    """
    Given a key-pair imports eth_priv_key into ganache so that an account exists on
    the blockchain. The account is also then given enough ether to perform at transactions
    Note: as far as I can see there is no way to check that an account exists, but there is
    also no harm in importing it twice
    """

    logging.info(f"adding account for eth-address: {eth_priv_key}")
    account = get_w3().eth.account.from_key(eth_priv_key)

    # sanity check: ganache will derive the public-key/address from the private-key
    # if it mismatches it means the underlying cryptography has changed in eth but not in
    # vega. Its unlikely to happen, but if it does it would be nice to know
    assert account.address == eth_address, f"address mismatch {account.address} {eth_address}"

    # check we have enough balance for at least one transaction (1000000 is the max block gas)
    if get_w3().eth.get_balance(eth_address) > 1000000:
        logging.info(f"account already exists with enough balance: {get_w3().eth.get_balance(eth_address)}")
        return account

    # find builtin account with the most balance to spare
    builtin_account = max(get_eth_accounts(), key=get_w3().eth.get_balance)
    value = get_w3().to_wei(1, "ether")
    txn = {"from": builtin_account, "to": eth_address, "value": value, "gas": 21000, "gasPrice": 0}
    txn_hash = get_w3().eth.send_transaction(txn)
    receipt = get_w3().eth.wait_for_transaction_receipt(txn_hash)
    assert receipt["status"] == 1, f"failed to transfer ether to new account"

    logging.info(f"balance of newly imported address: {get_w3().eth.get_balance(eth_address)}")
    return account


def get_node_idx_for_node(node_id):
    # Determine the correct Node ID
    logging.info(f"looking for {node_id}")
    for idx, n in enumerate(Network.list_nodes(mode="validator")):
        logging.info(f"found {n.get_node_id()}")
        if n.get_node_id() == node_id:
            return idx
    assert False, f"could not find not with id {node_id} in capsule list"


def stakeholders(
    context,
    stakeholder_type="valid_proposer",
    force_new=False,
    top_up_stake=False,
    asset_to_deposit="AssetID",
    deposit=None,
    deposit_amount=100000000,
    add_deposit_precision=True,
):
    """
    When deposit is None, will deposit for new stakeholders, or as needed for existing stakeholders.
    """
    # If using the cache, take (possibly dangerous) shortcuts and don't top up balances.
    force_new = force_new and not USE_CACHE
    deposit = deposit and not USE_CACHE
    logging.info(
        f"Process [Stakeholders] - type {stakeholder_type} top-up {top_up_stake} deposit {deposit} force new {force_new}"
    )
    if type(stakeholder_type) is not list:
        holder_list = get_default_stakeholder_build_list(stakeholder_type, deposit_amount)
    else:
        holder_list = stakeholder_type
    assert stakeholder_type[0], "Must provide stakeholder type."
    processing_list = []
    existing_stakeholders = []
    for stake_tuple in holder_list:
        stakeholder_type = stake_tuple[0]
        # if force new then empty existing array
        if force_new:
            context[stakeholder_type] = []
        number_stake_holder = int(stake_tuple[1])
        tokens_supplied = stake_tuple[2]
        if type(tokens_supplied) == float:
            tokens_normalised = tokens_supplied * (10**18)
        else:
            tokens_normalised = tokens_supplied
        tokens_str = int(tokens_normalised)

        # check if new stakeholder type or top-up existing
        # if deposit is not required then not necessary
        existing_stakeholders = context.get(stakeholder_type, [])
        if len(existing_stakeholders) < number_stake_holder and not top_up_stake:
            # Clear existing, so that we have exactly the right number stored at the end.
            context[stakeholder_type] = []
            logging.info(f"Process [Stakeholders] - Extending stakeholder set {stakeholder_type}")
            # Positive or None deposit means deposit.
            if deposit or deposit is None:
                try:
                    deposit_amount = int(stake_tuple[3])
                except IndexError:
                    # if profile does not contain deposit amount then we use default
                    deposit_amount = deposit_amount
            else:
                deposit_amount = None
            # type, tokens to issue/stake, eth_account, pubkey, bal deposit

            # we setup users before we hit concurrency to help with the fact the vegawallets CLI
            # isn't thread-safe
            for _ in range(number_stake_holder):
                _, pub_wallet = utils.setup_quick_user(context)
                processing_list.append((stakeholder_type, tokens_str, None, pub_wallet, deposit_amount))

        else:
            if (deposit or deposit is None) and existing_stakeholders and asset_to_deposit is not None:
                # For safety, make sure the stakeholders have some usable funds.
                top_up_asset_balance([e[0] for e in existing_stakeholders], asset_to_deposit)
            if top_up_stake:
                logging.info(f"Process [Stakeholders] - Top-up existing stakeholder set {stakeholder_type}")
                # type, tokens to issue/stake, pubkey, eth account, bal deposit,
                existing = context[stakeholder_type]
                processing_list.extend(
                    [
                        (
                            stakeholder_type,
                            tokens_str,
                            context[stakeholder_type][st][2],
                            context[stakeholder_type][st][1],
                            deposit_amount,
                        )
                        for st in range(number_stake_holder)
                    ]
                )

    process_count = len(processing_list)
    if process_count > 0:
        logging.info(f"Process [Stakeholders] - in progress - {processing_list}")
        pool_instance = utils.return_pool(workers=process_count)
        # context, no_tokens, eth_account, pub_wallet, idx ( unique seq to allow parallelism on eth contracts )

        stake_worker_tasks = pool_instance.starmap(
            set_stake_holder,
            [
                (context, sh_dets[1], sh_dets[2], sh_dets[3], idx, False, True)
                for idx, sh_dets in enumerate(processing_list)
            ],
        )
        pool_instance.close()
        pool_instance.join()
        _process_stake_worker_tasks(
            context, stake_worker_tasks, processing_list, asset_to_deposit, add_deposit_precision
        )
        logging.info(f"Process [Stakeholders] - completed - {processing_list}")
        return [(id[0], id[1], id[2], id[3]) for id in stake_worker_tasks]
    else:
        logging.info(f"Process [Stakeholders] - found existing / nothing to process")
    return (
        [existing_stakeholders] if type(existing_stakeholders) != list else existing_stakeholders
    )  # always returns a list (matches new type format)


def get_default_stakeholder_build_list(stakeholder_type, deposit_amount):
    holder_list = (
        [stakeholder_type]
        if type(stakeholder_type) is tuple
        else [
            (
                stakeholder_type,
                1,
                int(token_threshold()),
                deposit_amount,
            )
        ]
    )
    return holder_list


def _process_stake_worker_tasks(context, stake_worker_tasks, processing_list, asset_to_deposit, add_deposit_precision):
    parties_need_balances = []
    for idx, return_tuple in enumerate(stake_worker_tasks):
        processed = processing_list[idx]
        stakeholder_type = processed[0]
        stake_holder = return_tuple[0]
        pubKey = return_tuple[1]
        context["pubkeys"][stake_holder] = pubKey

        eth_account = return_tuple[2]
        deposit_amount = processed[4]
        stakeholder_details = (stake_holder, pubKey, eth_account)
        vals = context.setdefault(stakeholder_type, [])
        if stake_holder not in vals:
            context[stakeholder_type].append(stakeholder_details)
        if deposit_amount is not None:
            parties_need_balances.append((stake_holder, deposit_amount))
        context.setdefault("pubkey:eth_address", []).append({pubKey: eth_account})
    if len(parties_need_balances) > 0:
        logging.info(f"Process [Stakeholders] - deposit balances for asset - {parties_need_balances}")
        astsMod.deposit_assets(
            context, parties_need_balances, asset=asset_to_deposit, add_precision=add_deposit_precision
        )


def top_up_asset_balance(stakeholders, asset, min_required=None, top_up_amount=100000000):
    logging.info(
        f"Checking for top-up for parties={stakeholders} asset={asset} min_required={min_required} top_up_amount={top_up_amount}"
    )

    if not asset in settings.get_context():
        # asset doesn't even exist, of course they need topping up (which will also create the asset)
        logging.info(f"topping up stakeholder for an asset {asset} that doesn't exist yet")
        parties = [(s, top_up_amount) for s in stakeholders]
        astsMod.deposit_assets(settings.get_context(), parties, asset=asset)
        return

    if min_required is None:
        min_required = astsMod.scale_to_asset_decimal_places(asset=settings.get_context()[asset], amount=5000000)
    logging.info(f"Min asset balance required is now {min_required}")

    stakeholder_balances = accountsMod.get_balances(stakeholders, asset=settings.get_context()[asset])
    logging.info(f"Stakeholders balances found for asset={stakeholder_balances}")
    top_up = [(s, b) for s, b in zip(stakeholders, stakeholder_balances) if b < min_required]

    if top_up:
        parties = [(t[0], top_up_amount) for t in top_up]
        logging.info(f"Topping up stakeholders: {parties}. Balances were: {[t[1] for t in top_up]}")
        astsMod.deposit_assets(settings.get_context(), parties, asset=asset)
    else:
        logging.info(f"Determined stakeholders do not need topping up.")


@timefunc
def undelegate_all_existing_parties(context, node_id=None):
    nodes = get_node_details()

    delegations_still_active = True
    start_undelegating_time = time.time()

    while delegations_still_active and start_undelegating_time + 60 > time.time():
        cur_epoch = getEpochData().epoch.seq
        cur_delegations = get_api_delegations(epoch_seq=cur_epoch)["delegations"]
        operator_pks = [node_details["pubKey"] for node_details in nodes]
        filtered_delegations = [
            d for d in cur_delegations if any([node_id == d["nodeId"] and node_id is not None, node_id is None])
        ]
        profiles = []
        for d in filtered_delegations:
            # here we need to use wallet commands to find the old
            # wallet id (traderId) from the wallet list
            trader = utils.inverse_trader_lookup(context, d["party"])
            assert trader is not None
            profiles.append({"node_id": d["nodeId"], "trader": trader, "amount": d["amount"]})

        if len(profiles):
            # only send trx if datanode has active epoch delegations
            utils.submit_to_pool(get_context(), submit_undelegation_trx, profiles)

        # delegation parties may still be banned from sending trx (undelegations) so need to persevere until delegation balance is cleared

        delegator_stakes = 0
        start_confirming_time = time.time()
        while start_confirming_time + 10 > time.time():
            nodes = get_node_details()
            delegator_stakes = sum(
                [
                    int(node["stakedByDelegates"])
                    for node in nodes
                    if any([node_id == node["id"] and node_id is not None, node_id is None])
                ]
            )
            if delegator_stakes == 0:
                logging.info("Successfully undelegated from all nodes")
                delegations_still_active = False
                break

        if delegator_stakes:
            logging.info(f"stakedByDelegates not yet cleared")

    if delegations_still_active:
        raise AssertionError(f"Unsuccessfully undelegated from all nodes {nodes}")


def submit_undelegation_trx(
    context,
    node_id,
    amount,
    trader=None,
    pubKey=None,
    wallet_err=None,
    tx_err=None,
    confirm_undelegation=True,
    wait_data_node=True,
):
    """
    Send an undelegate submission into the network to remove `amount` from `node_id` sent in from `trader` which is the wallet-name
    Setting `pubKey` is a way to choose which pubkey in the wallet to use to perform the transaction (there could be multiple)
    """
    logging.info(f"Submit undelegation TRX {node_id=} {trader=} {amount=} {pubKey=}")
    submission = cmd.UndelegateSubmission(node_id=node_id, amount=amount, method="METHOD_NOW")
    req = {"undelegateSubmission": MessageToDict(submission, including_default_value_fields=True)}

    if pubKey is None:
        assert trader is not None, f"We need trader for pubKey for undelegation trx"
        pubKey = context["pubkeys"][trader]
    req["pubKey"] = pubKey

    resp = walletsMod.wallet_sign_submit_txn_v2(context, trader, req=req)
    if not confirm_undelegation and (tx_err is None and wallet_err is None):
        return resp
    if wallet_err:
        assert wallet_err in resp, f"Did not find expected wallet error {wallet_err} in {resp}"
    if confirm_undelegation:
        if "txHash" in resp:
            txHash = resp["txHash"]
            delegation_event = utils.scan_events(busEventTypeDict.get("Delegation")["Name"], tx_hash=txHash)
        else:
            raise AssertionError(f"Undelegation trx failed - no txHash {resp=}")
        if len(delegation_event) == 0:
            txerr_event = utils.find_failed_transaction_by_hash(txHash, timeout=5)
            logging.info(f"tx_error---->{txerr_event}")
            if tx_err:
                assert tx_err in txerr_event, f"Did not find expected tx error {tx_err} in {txerr_event}"
        else:
            json_del = json.loads(delegation_event[0])["delegationBalance"]
            # epoch determines when the core actually received the delegation and we use this for datanode request
            epoch_seq = json_del["epochSeq"]
            if wait_data_node:
                wait_for_delegation(context, node_id, pubKey, json_del["amount"], epoch_seq)
            return resp, epoch_seq
    else:
        return resp


def submit_delegation_trx(
    context,
    node_id,
    trader,
    amount,
    wallet_err=None,
    tx_err=None,
    confirm_delegation=True,
):
    logging.info(f"Submit delegation TRX {node_id=} {trader=} {amount=}")
    submission = cmd.DelegateSubmission(node_id=node_id, amount=str(amount))
    req = {"delegateSubmission": MessageToDict(submission, including_default_value_fields=True)}
    resp = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Submit delegation TRX {resp=}")
    if not confirm_delegation and (tx_err is None and wallet_err is None):
        return resp
    if wallet_err:
        assert wallet_err in resp, f"Did not find expected wallet error {wallet_err} in {resp}"
    if confirm_delegation:
        delegation_event = []
        if "txHash" in resp:
            txHash = resp["txHash"]
            delegation_event = utils.scan_events(busEventTypeDict.get("Delegation")["Name"], tx_hash=txHash)
        if len(delegation_event) == 0:
            txerr_event = utils.find_failed_transaction_by_hash(txHash, timeout=5)
            logging.info(f"tx_error---->{txerr_event}")
            if tx_err is not None:
                assert tx_err in txerr_event, f"Did not find expected tx error {tx_err} in {txerr_event}"
            else:
                assert len(txerr_event) == 0, f"Didn't expect a tx_err but we got {txerr_event=}"
        else:
            epoch_seq = json.loads(delegation_event[0])["delegationBalance"]["epochSeq"]
            pubkey = context["pubkeys"][trader]
            return resp, epoch_seq
    else:
        return resp


def wait_for_delegation(context, node_id, pubkey, amount, epoch_seq=None, timeout=60):
    found = False
    now = time.time()
    if type(amount) == bytes:
        amount = amount.decode("utf-8")
    logging.info(f"expecting delegation API response for party: {pubkey} to {node_id}, amount: {amount}")
    while not found and time.time() <= now + timeout:
        deles = get_api_delegations(pubkey, node_id=node_id, epoch_seq=epoch_seq)["delegations"]
        if len(deles) > 0:
            for dele in deles:
                if dele["amount"] == str(amount):
                    logging.info(
                        f"Found expected delegation API response for party: {pubkey} to {node_id}, amount: {amount}"
                    )
                    found = True
                    break
        time.sleep(0.2)
    assert found, f"Did not find expected delegation trx {pubkey=} {node_id=} {epoch_seq=} {amount=} in {timeout}s"


def undelegate_all_for_trader(trader):
    """Undelegates all stake for a party."""
    # from modules.data_generator import Prep_Data
    pubkey = get_context()["pubkeys"][trader]
    logging.info(f"Undelegating stake for party: {pubkey}")
    nodes = get_node_details()
    for node in nodes:
        deles = get_api_delegations(pubkey, node_id=node["id"], epoch_seq=getEpochData().epoch.seq + 1)["delegations"]
        if len(deles) > 0:
            dele = deles[0]
            submit_undelegation_trx(get_context(), node_id=node["id"], amount=dele["amount"], trader=trader)
        else:
            logging.info(f"Found no delegations for party: {pubkey}, node: {node['id']}")
    # Now wait for this to become true
    now = time.time()
    while time.time() <= now + 10:
        found = False
        for node in nodes:
            deles = get_api_delegations(pubkey, node_id=node["id"], epoch_seq=getEpochData().epoch.seq + 1)[
                "delegations"
            ]
            if len(deles) != 0:
                for dele in deles:
                    if int(dele["amount"]) > 0:
                        found = True
                        logging.info(f"Found delegation for node: {node['id']}, amount: {dele['amount']}")
            logging.info(f"No delegation found for node: {node['id']}")

        if not found:
            break
        logging.info("Waiting for party to undelegate.")
        time.sleep(0.2)
    assert not found, "Did not manage to undelegate in within timeout."


@timefunc
def set_stake_holder(
    context, no_tokens, eth_account=None, pub_wallet=None, idx=None, skip_vega_confirm=False, already_scaled=False
):
    staking_bridge = network.StakingBridge()
    erc20_bridge = network.ERC20Bridge()
    token = network.Token()
    if no_tokens is None or no_tokens == 0:
        logging.info(f"Tokens not supplied - will default spam minimum for proposals")
        np = context[network_params]
        no_tokens = int(np["spam.protection.proposal.min.tokens"])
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

    prev_bal = staking_bridge.stakingBridgeBalance(eth_account, pub_wallet)

    int_no_tokens = int(no_tokens)
    token.issue_token(int_no_tokens, eth_account, erc20_bridge.main_eth_address)
    balanceOf = token.getTokenWalletBalance(eth_account)

    approval_receipt = token.approve_transaction(staking_bridge.address, int_no_tokens, eth_account)
    assert approval_receipt.status == 1
    logging.info(f"Pre Staking {prev_bal=} {int_no_tokens=} {pub_wallet=}")

    stake_receipt = staking_bridge.stakeAssetToStakingBridge(int_no_tokens, pub_wallet, eth_account)
    assert stake_receipt.status == 1

    new_bal = staking_bridge.stakingBridgeBalance(eth_account, pub_wallet)
    logging.info(f"Post Staking {prev_bal=} {int_no_tokens=} {new_bal=} {pub_wallet=}")
    assert int(prev_bal) + int(int_no_tokens) == int(new_bal), f"Post staking trx balance mismatch!! staking trx failed"

    if not skip_vega_confirm:
        from_ethereum = stake_receipt["from"]
        stake_transaction_hash = stake_receipt["transactionHash"].hex()
        confirm_stake_linkings(
            pub_wallet,
            int_no_tokens,
            stake_transaction_hash,
            from_ethereum,
            block_number=stake_receipt.blockNumber,
        )

    context.setdefault("pubkey:eth_address", []).append({pub_wallet: eth_account})
    return stake_holder, pub_wallet, eth_account, int_no_tokens


def pool_delegations(context, profile, proposers, a_sync=False, pool=None):
    logging.info(f"Create stake delegation/nominations - submitting - {profile}")
    _now = time.time()
    if pool is not None:
        _pool_instance = pool
    else:
        _pool_instance = utils.return_pool(workers=len(profile))
    if a_sync:
        _pool_call = _pool_instance.starmap_async
    else:
        _pool_call = _pool_instance.starmap
    all_nodes = get_node_details()
    # node idx/node hash ID, proposer(traderID), no_tokens
    hash = _pool_call(
        submit_delegation_trx,
        [
            (
                context,
                all_nodes[param[0]].get("id") if isinstance(param[0], int) else param[0],
                proposers[param[1]],
                str(param[2]),
            )
            for param in profile
        ],
    )
    if not a_sync:
        _pool_instance.close()
        _pool_instance.join()
    else:
        return hash
    logging.info(f"Create stake delegation/nominations - submitted - {(time.time() - _now)}s")
    return hash


def issues_signatures_submission(context, node_id, kind, ethereum_address, node_wallet_pk, confirm=True):
    """
    Submit transaction to either add or remove a signature from the multisig contract
    """
    ruser = utils.inverse_trader_lookup(context, pubkey=node_wallet_pk)
    submission = cmd.IssueSignatures(validator_node_id=node_id, submitter=ethereum_address, kind=kind)
    req = {"issueSignatures": MessageToDict(submission, including_default_value_fields=True)}
    resp = walletsMod.wallet_sign_submit_txn_v2(context, ruser, req)

    try:
        txHash = resp["txHash"]
    except KeyError:
        raise AssertionError(f"No txHash in issueSignatures response {resp}")

    if confirm:
        txerr_event = utils.find_failed_transaction_by_hash(txHash, timeout=3)
        assert len(txerr_event) == 0, f"Post TX found tx_error---->{txerr_event}"
    return resp


def new_issues_signatures_submission(context, submitter, kind, node_id, node_pub_key):
    submission = cmd.IssueSignatures(submitter=submitter, kind=kind, validator_node_id=node_id)
    req = {"issueSignatures": MessageToDict(submission, including_default_value_fields=True)}
    ruser = utils.stringRand(10)
    context["pubkeys"][ruser] = node_pub_key
    resp = walletsMod.wallet_sign_submit_txn_v2(context, ruser, req)

    # check for tx_error
    try:
        txHash = resp["txHash"]
    except KeyError:
        pass
    except TypeError:
        pass
    else:
        txerr_event = utils.find_failed_transaction_by_hash(txHash, timeout=3)
        if len(txerr_event) > 0:
            logging.info(f"Post TX found tx_error---->{txerr_event}")
    return resp


def get_current_delegation_total(context, node_id, pubkey):
    node_details = get_node_details(node=node_id)
    total_delegation = 0
    for d in node_details["delegations"]:
        if d["party"] == pubkey:
            total_delegation += int(d["amount"])
    return total_delegation


def return_core_validators():
    url = f"{get_base_url()['core_rest_url']}/validators"
    response = api.geturl(url)
    assert response.status_code == 200, f"{url} responded with status {response.status_code}"
    validators = response.json()["validators"]
    logging.info(f"Core returns {validators} validator set from API")
    return validators


def return_clef_accounts():
    data = {"id": 1, "jsonrpc": "2.0", "method": "account_list"}
    url = get_base_url()["clef"]
    response = api.posturl(url, data)
    assert response.status_code == 200, f"{url} responded with status {response.status_code}"
    accounts = response.json()["result"]
    logging.info(f"Network returns clef account list {accounts}")
    return accounts


def submit_vega_key_rotation(
    current_pub_key,
    new_pub_key,
    target_block,
    new_pub_key_index,
    expected_error=None,
):
    context = get_context()

    m = hashlib.sha3_256()
    m.update(bytes.fromhex(current_pub_key))
    key_rotation_req = validator_cmd.KeyRotateSubmission(
        new_pub_key_index=new_pub_key_index,
        target_block=target_block,
        new_pub_key=new_pub_key,
        current_pub_key_hash=m.digest().hex(),
    )

    req = {"keyRotateSubmission": MessageToDict(key_rotation_req, including_default_value_fields=True)}

    ruser = utils.inverse_trader_lookup(context, current_pub_key)
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, ruser, req)
    if expected_error is not None:
        assert "error" in wallet_response
        assert expected_error in wallet_response
        return
    assert "txHash" in wallet_response, f"no hash in {wallet_response}"
    return wallet_response["txHash"]


def submit_ethereum_key_rotation(
    ethereum_original_key,
    ethereum_new_key,
    target_block,
    pubkey,
    submitter,
    signature,
    expected_error=None,
):
    context = get_context()

    ethereum_key_rotation_req = validator_cmd.EthereumKeyRotateSubmission(
        new_address=get_w3().to_checksum_address(ethereum_new_key),
        current_address=get_w3().to_checksum_address(ethereum_original_key),
        target_block=target_block,
        submitter_address=submitter,
        ethereum_signature=signature_proto.Signature(
            value=signature,
            algo="vega/ed25519",
            version=1,
        ),
    )

    req = {"ethereumKeyRotateSubmission": MessageToDict(ethereum_key_rotation_req, including_default_value_fields=True)}
    req["pubKey"] = pubkey
    ruser = utils.inverse_trader_lookup(context, pubkey)
    epoch_seq = getEpochData().epoch.seq
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, ruser, req)
    if expected_error is not None:
        assert "error" in wallet_response
        assert expected_error in wallet_response
        return
    assert "txHash" in wallet_response, f"no hash in {wallet_response}"
    return epoch_seq, wallet_response["txHash"]


def confirm_ethereum_key_rotation(node_idx, node_wallet_pk, ethereum_original_key, ethereum_new_key, target_block):
    # Now the key rotation should have been applied by core
    # Check for the ethereum key rotation event from events
    # TODO: Core bug - ERC20 Multi Sig Signature event - BUS_EVENT_TYPE_ERC20_MULTI_SIG_SIGNER_EVENT isn't emitted
    # Update defect reference here -
    # Once the above ticket is completed, check the event logs for the above event

    # Now import and reload the node wallet
    node = network.Network.list_nodes(mode="validator")[node_idx]
    max_wait = 30
    logging.info(f"Rotating key on validator - verifiying reloaded wallet (max {max_wait}s)")
    start = time.time()
    while start + max_wait >= time.time():
        reloaded_wallet = vega_commands.reload_node_wallet(node_details=node, chain="ethereum")
        if ethereum_new_key.upper() in reloaded_wallet["newWallet"]["publicKey"].upper():
            break
        time.sleep(1)
    assert (
        ethereum_new_key.upper() in reloaded_wallet["newWallet"]["publicKey"].upper()
    ), f"New ethereum key {ethereum_new_key} in the reloaded wallet {reloaded_wallet} not found"

    # Now that the node wallet has been imported and reloaded
    # First check in core using the core rest api validators

    logging.info(f"Rotating key on validator - verifiying core validators API shows correct new ethereum key")

    max_wait = 60
    start = time.time()
    node_id = None
    while start + max_wait >= time.time():
        validator_list = return_core_validators()
        for n in validator_list:
            if n["vegaPubKey"] == node_wallet_pk:
                logging.info("Actual Validators eth address %s" % n["ethereumAddress"])
                logging.info("Expected Validators eth address %s" % ethereum_new_key)
                if n["ethereumAddress"] == ethereum_new_key:
                    node_id = n["nodeId"]
                break
        if node_id is not None:
            break
        time.sleep(1)
    assert node_id is not None, f"Failed to confirm rotation on validators API"
    # Get the node details from data node and check if the ethereum key has been changed
    # verify data node has updated nodes data for API

    check_key_rotation_from_events(
        event_type="EthereumKeyRotation",
        node_id=node_id,
        old_pubkey=ethereum_original_key,
        new_pubkey=ethereum_new_key,
        block_height=target_block,
    )


def confirm_eth_key_rotation_addition(validatorId, newSigner, submitter, nonce, epochSeq):
    signature_add_event = utils.scan_events(
        busEventTypeDict.get("ERC20SignerAddEvent")["Name"],
        tmout=time.time() + 10,
        search_list=[validatorId, newSigner, submitter, nonce, epochSeq],
        rows_reqd=1,
    )
    assert len(signature_add_event) == 1, f"Missing BUS_EVENT_TYPE_ERC20_MULTI_SIG_SIGNER_ADDED"


def confirm_eth_key_rotation_removal(validatorId, submitter, oldSigner, nonce, epochSeq):
    signature_add_event = utils.scan_events(
        busEventTypeDict.get("ERC20SignerRemoveEvent")["Name"],
        tmout=time.time() + 10,
        search_list=[validatorId, submitter, oldSigner, nonce, epochSeq],
    )
    assert len(signature_add_event) == 1, f"Missing BUS_EVENT_TYPE_ERC20_MULTI_SIG_SIGNER_REMOVED"


def check_key_rotation_from_events(
    event_type=None, max_wait=20, node_id=None, old_pubkey=None, new_pubkey=None, block_height=None
):
    key_rotation_events = utils.scan_events(
        busEventTypeDict.get(event_type)["Name"],
        tmout=time.time() + max_wait,
        search_list=[
            node_id,
            old_pubkey,
            new_pubkey,
            str(block_height),
        ],
        rows_reqd=1,
    )

    # Assert the data
    assert (
        len(key_rotation_events) > 0
    ), f"No rotation event found containing {node_id} {old_pubkey} {new_pubkey} {block_height}"


def check_key_rotation_from_datanode(node_id=None, old_pubkey=None, new_pubkey=None, block_height=None):
    key_rotations = get_api_key_rotations_for_node(node_id=node_id)
    for rotation in key_rotations["rotations"]:
        if (
            rotation["oldPubKey"] == old_pubkey
            and rotation["newPubKey"] == new_pubkey
            and rotation["blockHeight"] == str(block_height)
        ):
            logging.info(
                f"Key Rotation match found Old pubkey {old_pubkey} New pubkey {new_pubkey} Block Height {block_height}"
            )
            return
    assert (
        False
    ), f"failed to find Vega key rotation on the datanode for nodeid {node_id} old_key {old_pubkey} new_pubkey{new_pubkey}"


def return_node_id(ethereumAddress):
    nodes = get_node_details()
    for node in nodes:
        if node["ethereumAddress"].upper() == ethereumAddress.upper():
            return node["id"]
    return None


def return_node_idx(ethereumAddress):
    nodes = get_node_details()
    idx = 0
    for node in nodes:
        if node["ethereumAddress"].upper() == ethereumAddress.upper():
            return idx
        idx += 1
    return None


def wait_for_voting_power_eq(n_tm_pub_key, expected_voting_power=None, timeout=20):
    assert expected_voting_power is not None, "expected_voting_power is required to be supplied"
    start = time.time()
    matched = False
    while start + timeout > time.time():
        tm_voting_power = get_api_voting_power(tm_pub_key=n_tm_pub_key)[n_tm_pub_key]
        logging.info(
            f"Voting power of Tendermint Key {n_tm_pub_key} in Tendermint - {tm_voting_power} API / Expected value (node voting power) {expected_voting_power}"
        )
        if int(tm_voting_power) == int(expected_voting_power):
            matched = True
            break
        time.sleep(0.2)
    if matched:
        return

    assert False, f"Tendermint node voting power never equalled expected value {expected_voting_power}"


def submit_upgrade_proposal_for_nodes(nodes=None, block_height=None, version=None, profile=None):
    """ """
    if profile:
        assert not (
            nodes or block_height or version
        ), "If you specify a profile, specify block_height and version args explicitly."
    else:
        profile = [
            {"pubkey": node.get_vega_pub_key(), "block_height": block_height, "version": version} for node in nodes
        ]
    return utils.submit_to_pool(
        settings.get_context(), submit_upgrade_proposal, profile_dict=profile, send_context=False
    )


def submit_upgrade_proposal(pubkey, block_height, version, confirm_proposal=True):
    """Submit a transaction proposing an upgrade to the given version, at the given block height."""
    logging.info(f"Submitting transaction for: {pubkey} to upgrade at block {block_height} to version {version}")
    submission = validator_cmd.ProtocolUpgradeProposal(upgrade_block_height=int(block_height), vega_release_tag=version)
    req = {"protocolUpgradeProposal": MessageToDict(submission, including_default_value_fields=True)}
    logging.info("ProtocolUpgradeProposal %s" % req)
    ruser = utils.inverse_trader_lookup(settings.get_context(), pubkey=pubkey)
    resp = walletsMod.wallet_sign_submit_txn_v2(settings.get_context(), ruser, req)
    logging.info("Wallet signing %s" % resp)
    logging.info("ProtocolUpgradeProposal transaction signed" % req)

    try:
        txHash = resp["txHash"]
        if confirm_proposal:
            evts = find_protocol_upgrade_events(resp["txHash"], block_height, version)
            assert len(evts) > 0
            assert pubkey in json.loads(evts[0])["protocolUpgradeEvent"]["approvers"]
    except (KeyError, TypeError):
        raise Exception(f"Error submitting upgrade proposal: {resp}")
    else:
        if confirm_proposal:
            txerr_event = utils.find_failed_transaction_by_hash(txHash, timeout=3)
            logging.info(f"Post TX found tx_error---->{txerr_event}")
            assert txerr_event == "", f"Error submitting upgrade proposal: {txerr_event}"
            # TODO: Check data node leaves proposal as pending.

    return resp


def find_protocol_upgrade_events(tx_hash, block_height, version, timeout=None):
    evts = utils.scan_events(
        "BUS_EVENT_TYPE_PROTOCOL_UPGRADE_PROPOSAL",
        tx_hash=tx_hash,
        search_list=f'upgradeBlockHeight":"{block_height}","vegaReleaseTag":"{version}"',
        tmout=None,
    )
    return evts


@timefunc
def wait_for_upgrade(upgrade_block_height, release_tag, timeout=90, nodes_to_check=None):
    """Waits until upgrade has taken places."""

    if nodes_to_check is None:
        nodes_to_check = Network.list_nodes(mode="validator")

    def upgrade_done():
        try:
            for node in nodes_to_check:
                stats = node.statistics()
                if stats.block_height <= upgrade_block_height:
                    logging.info(
                        f"Upgrade not complete. Node {node.get_name()} reports block height {stats.block_height} <= {upgrade_block_height}"
                    )
                    return False
                if stats.app_version != release_tag:
                    logging.info(
                        f"Upgrade not complete. Node {node.get_name()} reports version {stats.app_version} <= {release_tag}"
                    )
                    return False
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.UNAVAILABLE:
                logging.info(f"Node {node.get_name()} currently unavailable.")
                return False
            else:
                raise
        except grpc.FutureTimeoutError as e:
            logging.info(f"Node {node.get_name()} currently unavailable.")
            return False
        Network.wait_for_data_node_ready((now + timeout) - time.time())
        logging.info(f"All nodes report correct version and block height > upgrade block.")
        return True

    now = time.time()
    while time.time() < now + timeout:
        if upgrade_done():
            # we have to restart the scanners because they will have become disconnected when the nodes stopped and started
            conftest.restart_scanners(clean=False, reason="protocol upgrade")
            return
        time.sleep(0.2)
    raise AssertionError(f"Upgrade did not complete in {timeout} seconds.")


def get_key_node_details():
    # Retrieve and store key data that's required for the proof of work calculation
    node_statistics = get_api_statistics()

    # Store the values to be used in proof of work calculations
    block_height = node_statistics.statistics.block_height
    block_hash = node_statistics.statistics.block_hash
    chain_id = node_statistics.statistics.chain_id
    return block_height, block_hash, chain_id


def get_validator_score(node_details, node_id, totalStake, minVal, numVall, compLevel, optimal_stake_multiplier):
    """
    New Logic for calculate validator score
    Refer Specs for more details - https://github.com/vegaprotocol/specs-internal/blob/master/protocol/0061-simple-POS-rewards-SweetWater.md
    """
    valScore = {}
    totalValScore = 0
    linearScore = 0
    for n in node_details:
        n_id = n["id"]
        if int(n["stakedTotal"]) == 0:
            valScore[n_id] = 0
        else:
            a = max(minVal, (numVall / compLevel))
            logging.debug(f"Value of a is {a}")
            optStake = totalStake / a
            penaltyFlatAmt = max(0.0, int(n["stakedTotal"]) - optStake)
            penaltyDownAmt = max(0.0, int(n["stakedTotal"]) - optimal_stake_multiplier * optStake)
            valScore[n_id] = (int(n["stakedTotal"]) - penaltyFlatAmt - penaltyDownAmt) / totalStake
            valScore[n_id] = min(1.0, max(0.0, valScore[n_id]))
            if n_id == node_id:
                linearScore = valScore[n_id]
        totalValScore += valScore[n_id]

    logging.info(f"Linear Score is {linearScore}")
    logging.info(f"Total validator Score is {totalValScore}")
    return linearScore, totalValScore


class HistorySegments(object):
    def __init__(self, datanode_home, history_segments):
        self.datanode_home = datanode_home
        self.history_segments = history_segments


def get_history_segments_from_node(golden_node=False, datanode_home=None):
    # Retrieve the current block height to calculate expected number of history segments
    stats = get_api_statistics()
    curr_block_height = int(stats.statistics.block_height)

    # Retrieve the network param to calculate the expected number of history segments
    dehistory_snapshot_interval = int(return_network_param("snapshot.interval.length"))
    # Calculate expected number of history segments
    count_of_history_segments_expected = int(curr_block_height / dehistory_snapshot_interval) + 1

    # Retrieve all history segments for a node
    if golden_node:
        logging.info(f"Data Node Home path is {datanode_home}")
        # Retrieve active peers for the data node
        active_peers = get_active_peers_for_node(datanode_home=datanode_home)
        # Check and wait until all expected history segments are created
        now = time.time()
        while time.time() <= now + dehistory_snapshot_interval + 10:
            # Retrieve all history segments for the data node
            history_segments = network.vega_commands.datanode_decentralised_history_list_history_segments(
                node_home=datanode_home
            )
            # Check if all history segments are available without a break
            if count_of_history_segments_expected == history_segments.count("id:"):
                break
            else:
                time.sleep(0.2)

        assert count_of_history_segments_expected - history_segments.count("id:") <= 1
        assert count_of_history_segments_expected - history_segments.count("previous segment id:") <= 1
        logging.info(f"Found the golden data node with all history segments.")
    else:
        # Retrieve all history segments for the data node
        history_segments = network.vega_commands.datanode_decentralised_history_list_history_segments(
            node_home=datanode_home
        )

    history_segments = history_segments.replace("\n\n", "\n")
    history_segments = history_segments.split("\n")
    return HistorySegments(datanode_home, history_segments)


def compare_history_segments_across_nodes(source_hist_segments: HistorySegments, target_hist_segments: HistorySegments):
    logging.info(
        f"Comparing {target_hist_segments.datanode_home} against node " + f"{source_hist_segments.datanode_home}"
    )

    for hist_segment in target_hist_segments.history_segments:
        if " block " not in hist_segment and "Available" not in hist_segment:
            assert hist_segment in source_hist_segments.history_segments, (
                f"Target history segment {hist_segment} "
                f"from node {target_hist_segments.datanode_home}"
                f" not found in node {source_hist_segments.datanode_home}"
                f"\n\nSource node segments: {source_hist_segments.history_segments}" + "\n\nTarget node segments:"
                f"{target_hist_segments.history_segments}"
            )


def update_datanode_configs(
    datanode=None, to_segment=None, fetch_timeout=None, wipe_on_startup=True, enable_network_history=True
):
    dehistory_datanode_config = datanode.read_datanode_config()
    # Make the config changes to initialise datanode from dehistory
    dehistory_datanode_config["AutoInitialiseFromNetworkHistory"] = True
    dehistory_datanode_config["NetworkHistory"]["Enabled"] = enable_network_history
    if to_segment is not None:
        dehistory_datanode_config["NetworkHistory"]["Initialise"]["ToSegment"] = to_segment
    if fetch_timeout is not None:
        dehistory_datanode_config["NetworkHistory"]["Initialise"]["TimeOut"] = fetch_timeout
    if not wipe_on_startup:
        dehistory_datanode_config["SQLStore"]["WipeOnStartup"] = wipe_on_startup
    # Save the config change
    datanode.write_datanode_config(new_cfg=dehistory_datanode_config)


def update_datanode_data_retention_config_value(datanode=None, retention_period="standard"):
    datanode_config = datanode.read_datanode_config()
    datanode_config["SQLStore"]["DisableMinRetentionPolicyCheckForUseInSysTestsOnly"] = True
    datanode_config["SQLStore"]["RetentionPeriod"] = retention_period
    # Save the config change
    datanode.write_datanode_config(new_cfg=datanode_config)


def update_datanode_rate_limiting_config_value(datanode=None):
    datanode_config = datanode.read_datanode_config()
    datanode_config["API"]["RateLimit"]["BanFor"] = "45s"
    datanode_config["API"]["RateLimit"]["Burst"] = 20
    datanode_config["API"]["RateLimit"]["Enabled"] = True
    datanode_config["API"]["RateLimit"]["Rate"] = 15.0
    datanode_config["API"]["RateLimit"]["TTL"] = "1h0m0s"

    datanode_config["Gateway"]["RateLimit"]["BanFor"] = "60s"
    datanode_config["Gateway"]["RateLimit"]["Burst"] = 21
    datanode_config["Gateway"]["RateLimit"]["Enabled"] = True
    datanode_config["Gateway"]["RateLimit"]["Rate"] = 16.0
    datanode_config["Gateway"]["RateLimit"]["TTL"] = "1h0m0s"

    # Save the config change
    datanode.write_datanode_config(new_cfg=datanode_config)


def wait_for_datanode_to_start(datanode_home=None, wait=60, expect_failure=False, failure_message=None):
    now = time.time()
    while time.time() <= now + wait:
        try:
            history_segments = network.vega_commands.datanode_decentralised_history_list_history_segments(
                node_home=datanode_home
            )
            if (
                "datanode must be running for this command to work" in history_segments
                or history_segments == ""
                or "Datanode contains no data" in history_segments
            ):
                logging.info("Still waiting for datanode to come up")
            else:
                return history_segments
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.UNAVAILABLE:
                logging.info(f"Waiting for network ready. Currently: Data node RPC 'UNAVAILABLE' error.")
            else:
                logging.exception(f"Datanode not yet ready - Data node RPC error.")
        time.sleep(0.2)

    if expect_failure:
        assert failure_message in history_segments, f"Failure message {failure_message} not found in {history_segments}"
    else:
        # raise AssertionError(f"Timeout reached when waiting for new datanode to start")
        logging.info(f"Datanode {datanode_home} hasn't produced any history segments {history_segments}")
        return history_segments


def get_active_peers_for_node(datanode_home=None):
    # Retrieve active peers for the data node
    active_peers = network.vega_commands.datanode_decentralised_history_list_active_peers(node_home=datanode_home)

    active_peers = active_peers.replace("\n\n", "\n")
    active_peers = active_peers.split("\n")
    return active_peers


def get_latest_history_segment_from_peers(datanode_home=None):
    # Retrieve active peers for the data node
    latest_hist_segment = network.vega_commands.datanode_decentralised_history_latest_history_segment_from_peers(
        node_home=datanode_home
    )

    latest_hist_segment = latest_hist_segment.replace("\n\n", "\n")
    latest_hist_segment = latest_hist_segment.split("\n")
    latest_hist_segment = json.loads(latest_hist_segment[1])
    latest_hist_segment = latest_hist_segment["Segments"][0]["Segment"]["previous_history_segment_id"]
    return latest_hist_segment


def wait_for_restored_datanode_to_catchup(datanode_home=None, wait=120):
    now = time.time()
    while time.time() <= now + wait:
        # Retrieve the current block height to calculate expected number of history segments
        stats = get_api_statistics()
        curr_block_height = int(stats.statistics.block_height)

        hist_segments = get_history_segments_from_node(datanode_home=datanode_home)
        hist_segment_result = hist_segments[len(hist_segments) - 2]
        hist_segment_block_reached = int(hist_segment_result.split(" to ")[1])
        logging.info(f"Current block is {curr_block_height}, restored data node block {hist_segment_block_reached}")
        if curr_block_height - hist_segment_block_reached < 2:
            return
        else:
            time.sleep(0.2)
    raise AssertionError(f"Restored datanode {datanode_home} hasn't caught up after {wait} seconds, failing test")


def get_source_datanode_details():
    for n in Network.list_nodes(mode="full"):
        if n.get_mode() == "full" and n.get_relative_index() == 0:
            return n.get_index(), n.get_datanode_home()

    raise AssertionError(f"Source datanode not found!!!")


def compare_block_heights_across_datanodes(restored_datanode=None, block_height_tolerance=3, wait=30):
    now = time.time()
    while time.time() <= now + wait:
        # Check that the block height of the restored node is close to the block height of golden node
        golden_node_block_height = int(get_api_statistics().statistics.block_height)
        restored_node_block_height = int(restored_datanode.statistics(as_json=True).get("blockHeight"))
        logging.info(
            f"Source block height {golden_node_block_height}, restored node block height {restored_node_block_height}"
        )
        if abs(golden_node_block_height - restored_node_block_height) < block_height_tolerance:
            return
        else:
            time.sleep(1)
    raise AssertionError(
        f"Source and restored block heights are far apart after {wait} seconds, {golden_node_block_height} vs {restored_node_block_height}"
    )


def wait_for_restored_datanode_block_height_to_catchup(datanode_home=None, wait=120):
    now = time.time()
    while time.time() <= now + wait:
        golden_node_block_height = int(get_api_statistics().statistics.block_height)
        restored_node_block_height = int(datanode_home.statistics(as_json=True).get("blockHeight"))

        if abs(golden_node_block_height - restored_node_block_height) < 2:
            return
        else:
            time.sleep(0.2)
    raise AssertionError(f"Restored datanode {datanode_home} hasn't caught up after {wait} seconds, failing test")


def restart_and_wait_for_datanode(datanode=None):
    for i in range(5):
        datanode.start(snapshot="local")
        # Wait for the datanode to start up properly
        status = wait_for_datanode(datanode=datanode)
        if status:
            return
        else:
            datanode.stop()
            # The datanode fails to start due to some obscure IPFS issues where it isn't able to fetch network segments
            # So wait for the next network segment to be produced and we may have a good chance of success
            utils.wait_for_new_snapshot()
    raise AssertionError(f"Unable to restart the datanode from local snapshot after 5 retries, failing test")


def wait_for_datanode(datanode=None):
    # Wait for the datanode to start properly before proceeding with the test
    result_hist_segments = wait_for_datanode_to_start(datanode_home=datanode.get_datanode_home())
    # If the datanode doesn't come up then return the status, so we can retry
    if "couldn't connect to datanode" in result_hist_segments:
        return False
    # If the datanode has started , then wait for it to catch up to the latest block height
    datanode.wait_until_ready()
    return True


def list_protocol_upgrade_proposals():
    req = api.trd_v2.ListProtocolUpgradeProposalsRequest()
    resp = api.grpc_stub_trd_data_v2.ListProtocolUpgradeProposals(req)
    proposals = [
        MessageToDict(edge.node, including_default_value_fields=True) for edge in resp.protocol_upgrade_proposals.edges
    ]

    return proposals


def check_protocol_upgrade_proposal_in_data_node(block_height, tag, approvers=None, status=None):
    proposals = list_protocol_upgrade_proposals()
    found_proposals = [
        p for p in proposals if p["upgradeBlockHeight"] == str(block_height) and p["vegaReleaseTag"] == tag
    ]
    assert len(found_proposals) > 0, (
        f"Did not find proposal with block height {block_height} and tag {tag} in " f"{proposals}"
    )
    assert len(found_proposals) == 1, (
        f"Found too many proposals with block height {block_height} and tag {tag}."
        f"Found {found_proposals} in {proposals}."
    )
    proposal = found_proposals[0]
    if approvers:
        approvers = [a if not isinstance(a, network.Node) else a.get_vega_pub_key() for a in approvers]
        assert sorted(approvers) == sorted(proposal["approvers"])


def ensure_available_stake_and_undelegated(proposers):
    context = settings.get_context()
    amounts = []
    for proposer in proposers:
        undelegate_all_for_trader(proposer)
        pub_key = context["pubkeys"][proposer]
        amount = int(get_parties_stake_linkings(pub_key)["currentStakeAvailable"])
        assert amount > 0, f"Party reports no stake available for delegation."
        amounts.append(amount)
    return amounts


def delegate_stake_for_default_proposers():
    context = settings.get_context()
    stakeholder_profile = ("valid_proposer", 2, int(token_threshold()))
    proposers = [r[0] for r in stakeholders(context, stakeholder_type=stakeholder_profile)]
    ensure_available_stake_and_undelegated(proposers)
    min_stake_for_proposals = int(context[network_params]["spam.protection.delegation.min.tokens"])
    delegation_profile = [(0, 0, min_stake_for_proposals), (1, 1, min_stake_for_proposals)]
    pool_delegations(context, delegation_profile, proposers)
    return proposers


def get_history_segments_of_all_datanodes():
    for n in Network.list_nodes(mode="full"):
        datanode_home = n.get_datanode_home()
        history_segments = network.vega_commands.datanode_decentralised_history_list_history_segments(
            node_home=datanode_home
        )
        logging.info(f"DeHistory Segments of datanode {n.get_name()} are {history_segments}")


def add_datanode(
    context,
    datanode_start_block=None,
    core_node_start_block=None,
    datanode_type=None,
    retention_period="1 day",
    enable_rate_limiting=False,
    enable_network_history=True,
):
    if "restored_datanodes" not in context:
        context["restored_datanodes"] = []
    if "failed_datanodes" not in context:
        context["failed_datanodes"] = []

    datanode = add_and_wait_for_datanode(
        context=context,
        datanode_start_block=datanode_start_block,
        core_node_start_block=core_node_start_block,
        datanode_type=datanode_type,
        retention_period=retention_period,
        enable_rate_limiting=enable_rate_limiting,
        enable_network_history=enable_network_history,
    )
    return datanode


def add_and_wait_for_datanode(
    context,
    datanode_start_block=None,
    core_node_start_block=None,
    datanode_type=None,
    retention_period="1 day",
    enable_rate_limiting=False,
    enable_network_history=True,
):
    for i in range(10):
        logging.info(f"Attempting adding and starting datanode - {i}")
        datanode = Network.add_node(mode="full")
        if datanode_type is not None:
            update_datanode_data_retention_config_value(datanode=datanode, retention_period=retention_period)

        if enable_rate_limiting:
            update_datanode_rate_limiting_config_value(datanode=datanode)

        assert datanode_start_block in [
            "FROM_LATEST",
            "FROM_INVALID_SEGMENT",
            None,
        ], f"Invalid datanode_start_block specified."

        # Set the dehistory configs
        if datanode_start_block == "FROM_LATEST":
            update_datanode_configs(datanode=datanode)
        elif datanode_start_block == "FROM_INVALID_SEGMENT":
            invalid_history_segment = "QmdyEP2Jk5DJRyQDJfsGQ3tLuBiTLnUKToR4UxKwJXg6b7"
            update_datanode_configs(datanode=datanode, to_segment=invalid_history_segment, fetch_timeout="1m0s")
        else:
            # Do nothing. Data node starts from block 0.
            logging.info(f"Data node will replay from block 0")

        if not enable_network_history:
            update_datanode_configs(datanode=datanode, enable_network_history=enable_network_history)

        # Start the datanode based on the required core node config
        if core_node_start_block == "FROM_LATEST":
            datanode.start(snapshot="statesync")
        elif core_node_start_block == "FROM_OLD_SNAPSHOT":
            stats = get_api_statistics()
            block_height = int(stats.statistics.block_height)

            # Retrieve the network param to calculate the expected number of history segments
            dehistory_snapshot_interval = int(return_network_param("snapshot.interval.length"))
            # Calculate the block height of a snapshot thats 3 behind
            snapshot_block_height = (
                int(block_height / dehistory_snapshot_interval) * dehistory_snapshot_interval
                - 2 * dehistory_snapshot_interval
            )
            datanode.start(snapshot="statesync", height=snapshot_block_height)
        else:
            datanode.start()

        # Add the new datanode to context to be removed from the network at the end of the test
        if "restored_datanodes" not in context:
            context["restored_datanodes"] = []
        context["restored_datanodes"].append(datanode.get_name())

        # Wait for the datanode to start successfully
        datanode_start_status = wait_for_datanode(datanode=datanode)
        if datanode_start_status:
            # Once we have a successful datanode started , remove the ones that have failed previously
            # TODO: Enable the below code when this issue is resolved
            #  https://github.com/vegaprotocol/vegacapsule/issues/382
            # remove_failed_datanodes()
            return datanode
        else:
            # New datanode hasn't started, so wait for the golden node to produce a new history segment
            context["failed_datanodes"].append(datanode.get_name())
            utils.wait_for_new_snapshot()

    # Fail the test if the datanode doesn't start successfully after 10 attempts
    assert False, "Unable to start datanode after 10 attempts"


def remove_failed_datanodes(datanode_backup_dir=""):
    for node in Network.list_nodes("full"):
        if node.get_name() in settings.context["failed_datanodes"]:
            Network.remove_node(node, datanode_backup_dir)
            settings.context["restored_datanodes"].remove(node.get_name())
            logging.info(f"Full node removed {node.get_name()}")


def get_datanode_most_recent_history_segment():
    """
    Return most recent history segment
    """
    response = api.grpc_stub_trd_data_v2.GetMostRecentNetworkHistorySegment(Empty())
    return json.loads(MessageToJson(response, including_default_value_fields=True))


def get_datanode_list_of_all_history_segments():
    """
    Return list of all history segments
    """
    response = api.grpc_stub_trd_data_v2.ListAllNetworkHistorySegments(Empty())
    return json.loads(MessageToJson(response, including_default_value_fields=True))


def wait_for_datanode_history_to_sync(datanode=None, wait=60):
    now = time.time()
    while time.time() <= now + wait:
        golden_node_list_of_hist_segments = get_datanode_list_of_all_history_segments()
        restored_node_list_of_hist_segments = datanode.get_list_of_all_history_segments()

        if golden_node_list_of_hist_segments == restored_node_list_of_hist_segments:
            return
        else:
            time.sleep(1)
    logging.info(f"Comparing {golden_node_list_of_hist_segments} vs {restored_node_list_of_hist_segments}")
    raise AssertionError(f"Network history NOT in sync - hasn't caught up after {wait} seconds, failing test")


def log_nodes_scores(label):
    node_details = get_node_details()
    [
        logging.info(
            f"{label}: node={idx} - id={node.get('id')} stakeScore={node['rankingScore'].get('stakeScore')}, rankingScore={node['rankingScore'].get('rankingScore')}, performanceScore={node['rankingScore'].get('performanceScore')}, status={node['rankingScore'].get('status')}"
        )
        for idx, node in enumerate(node_details)
    ]


def wait_for_node_status(node_id, status, timeout=30):
    now = time.time()
    while time.time() <= now + timeout:
        all_nodes = get_node_details()
        node_details = next((item for item in all_nodes if item["id"] == node_id), None)

        if node_details is not None and node_details["rankingScore"]["status"] == status:
            return

        time.sleep(1)

    assert node_details, f"failed to find node with id {node_id} in the datanode"
    assert (
        node_details["rankingScore"]["status"] == status
    ), f"expected status of {status} got {node_details['rankingScore']['status']}"


def wait_until_performance_score_non_zero(chosen_node, custom_value=None):
    now = time.time()
    while time.time() <= now + 30:
        node_detail = get_node_details(node=chosen_node["id"])
        logging.info(f"ranking {node_detail['rankingScore']}")
        ranking_score = node_detail["rankingScore"]["rankingScore"]
        stake_score = node_detail["rankingScore"]["stakeScore"]
        performance_score = node_detail["rankingScore"]["performanceScore"]

        if performance_score != "0":
            logging.info(f'{performance_score=} for node={chosen_node["id"]}')
            break
        time.sleep(1)

    assert (
        performance_score != "0"
    ), f"restarted node {chosen_node['id']} should have a positive performance score by now"
    if custom_value:
        assert float(ranking_score) == custom_value


def submit_multiple_vote_transactions_to_pool(number_of_txns=None, proposal_id=None, voter=None, vote_yn="Yes"):
    pool = utils.return_pool(workers=number_of_txns)
    retry_count = 10
    for i in range(retry_count):
        results = [
            pool.apply_async(
                governMod.just_submit_vote,
                (settings.context, proposal_id, voter, vote_yn),
            )
            for v in range(number_of_txns)
        ]
        vote_results = [p.get() for p in results]
        exception_count = sum("a request is already being processed" in v for v in vote_results)
        if exception_count == 0:
            pool.close()
            pool.join()
            return vote_results

    pool.close()
    pool.join()
    raise AssertionError(
        f"Unable to submit {number_of_txns} without wallet exception - a request is already being processed"
    )


def submit_multiple_vote_transactions(number_of_txns=None, proposal_id=None, voter=None, vote_yn="Yes"):
    vote_results = []
    for i in range(number_of_txns):
        vote_result = governMod.just_submit_vote(context=settings.context, id=proposal_id, voter=voter, vote_yn=vote_yn)
        vote_results.append(vote_result)
    return vote_results


def submit_multiple_proposal_transactions_to_pool(number_of_txns=None, proposer=None, state="Open"):
    pool = utils.return_pool(workers=number_of_txns)
    retry_count = 10
    for i in range(retry_count):
        results = [
            pool.apply_async(
                governMod.just_propose_market,
                (settings.context, proposer, state),
            )
            for v in range(number_of_txns)
        ]
        proposal_results = [p.get() for p in results]
        exception_count = sum("a request is already being processed" in p for p in proposal_results)
        if exception_count == 0:
            pool.close()
            pool.join()
            return proposal_results

    pool.close()
    pool.join()
    raise AssertionError(
        f"Unable to submit {number_of_txns} without wallet exception - a request is already being processed"
    )


def submit_multiple_proposal_transactions(number_of_txns=None, proposer=None, state="Open"):
    proposal_results = []
    for i in range(number_of_txns):
        proposal_result = governMod.just_propose_market(context=settings.context, proposer=proposer, state=state)
        proposal_results.append(proposal_result)
    return proposal_results


def submit_multiple_delegation_transactions_to_pool(
    number_of_txns=None, node_ids=None, delegator=None, tokens_to_delegate=None
):
    pool = utils.return_pool(workers=number_of_txns)
    retry_count = 10

    for i in range(retry_count):
        # alternate val nodes to attempt to reduce favouring one node
        results = [
            pool.apply_async(
                submit_delegation_trx,
                (settings.context, node_ids[(v + 1) % 2], delegator, tokens_to_delegate, None, None, False),
            )
            for v in range(number_of_txns)
        ]
        delegation_results = [p.get() for p in results]
        exception_count = sum("a request is already being processed" in d for d in delegation_results)
        if exception_count == 0:
            pool.close()
            pool.join()
            return delegation_results

    pool.close()
    pool.join()
    raise AssertionError(
        f"Unable to submit {number_of_txns} without wallet exception - a request is already being processed"
    )


def submit_multiple_delegation_transactions(
    number_of_txns=None, node_ids=None, delegator=None, tokens_to_delegate=None
):
    delegation_results = []
    for i in range(number_of_txns):
        # alternate val nodes to attempt to reduce favouring one node
        delegation_result = submit_delegation_trx(
            context=settings.context,
            node_id=node_ids[(i + 1) % 2],
            trader=delegator,
            amount=tokens_to_delegate,
            confirm_delegation=False,
        )
        delegation_results.append(delegation_result)
    return delegation_results


def set_self_delegation(context, node_details, target):
    # scale it
    target = target * 1000000000000000000
    logging.info(f"aiming for {target}")
    for node_detail in node_details:
        to_stake = target - int(node_detail["stakedByOperator"])
        logging.info(f"aiming for {target} {node_detail['id']} has {node_detail['stakedTotal']}")
        if to_stake == 0:
            continue

        if to_stake > 0:
            self_delegate(context, node_detail["id"], to_stake, already_scaled=True)
            continue

        if to_stake < 0:
            self_undelegate(context, node_detail["id"], abs(to_stake), already_scaled=True)
            continue


def check_norm_score_perf_score(scores):
    """
    if performance score are both 1 and the normalisedScore split still isn’t 50/50 thats a bug
    """
    er_perf_scores = [
        val_score[1]["performanceScore"]
        for val_score in scores.items()
        if val_score[1]["validatorStatus"] == "VALIDATOR_NODE_STATUS_ERSATZ"
    ]
    tm_perf_scores = [
        val_score[1]["performanceScore"]
        for val_score in scores.items()
        if val_score[1]["validatorStatus"] == "VALIDATOR_NODE_STATUS_TENDERMINT"
    ]

    er_norm_scores = [
        val_score[1]["normalisedScore"]
        for val_score in scores.items()
        if val_score[1]["validatorStatus"] == "VALIDATOR_NODE_STATUS_ERSATZ"
    ]

    tm_norm_scores = [
        val_score[1]["normalisedScore"]
        for val_score in scores.items()
        if val_score[1]["validatorStatus"] == "VALIDATOR_NODE_STATUS_TENDERMINT"
    ]

    # if tm perf scores are elements identical - expect norm scores same
    if tm_perf_scores.count(tm_perf_scores[0]) == len(tm_perf_scores):
        assert tm_norm_scores.count(tm_norm_scores[0]) == len(tm_norm_scores)

    # if ersatz perf scores are elements identical - expect norm scores same
    if er_perf_scores.count(er_perf_scores[0]) == len(er_perf_scores):
        assert er_norm_scores.count(er_norm_scores[0]) == len(er_norm_scores)


def check_datanode_rate_limiting_config(datanode=None):
    datanode_config = datanode.read_datanode_config()

    assert datanode_config["API"]["RateLimit"]["BanFor"] is not None
    assert datanode_config["API"]["RateLimit"]["Burst"] > 0
    assert datanode_config["API"]["RateLimit"]["Enabled"] is True
    assert datanode_config["API"]["RateLimit"]["Rate"] > 0
    assert datanode_config["API"]["RateLimit"]["TTL"] is not None

    assert datanode_config["Gateway"]["RateLimit"]["BanFor"] is not None
    assert datanode_config["Gateway"]["RateLimit"]["Burst"] > 0
    assert datanode_config["Gateway"]["RateLimit"]["Enabled"] is True
    assert datanode_config["Gateway"]["RateLimit"]["Rate"] > 0
    assert datanode_config["Gateway"]["RateLimit"]["TTL"] is not None


def wait_for_voting_ban_to_be_applied(trader_pub_key=None, wait_time=15, raise_error=True):
    start = time.time()
    while time.time() <= start + wait_time:
        spam_statistics = get_api_spam_statistics(party_id=trader_pub_key, as_json=True)
        logging.info(f"Spam stats are {spam_statistics}")
        if "bannedUntil" in spam_statistics["statistics"]["votes"]:
            assert (
                int(spam_statistics["statistics"]["votes"]["bannedUntil"]) > time.time()
            ), f"Ban expiry time is invalid"
            return True
        else:
            time.sleep(1)
    if raise_error:
        raise AssertionError(f"Voting ban not applied - investigate")
    else:
        return False


def wait_for_voting_ban_to_be_lifted(trader_pub_key=None, wait_time=15, raise_error=True):
    start = time.time()
    while time.time() <= start + wait_time:
        spam_statistics = get_api_spam_statistics(party_id=trader_pub_key, as_json=True)
        logging.info(f"Spam stats are {spam_statistics}")
        if "bannedUntil" not in spam_statistics["statistics"]["votes"]:
            return True
        else:
            time.sleep(1)
    if raise_error:
        raise AssertionError(f"Voting ban not lifted - investigate")
    else:
        return False

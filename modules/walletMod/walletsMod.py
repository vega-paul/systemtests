import time

import requests
import string
from typing import Any, Dict, List

from modules.utils import utils
from modules.utils import tendermint
from modules.vegacapsule import vega_commands
from modules.networkMod import networkMod
from modules.vegacapsule import network
from modules.marketTrad import marketsTrading
import settings
from settings import *
import logging
import hashlib
import vega.api.v1.core_pb2 as core_proto
from modules.apiMod.apiMod import get_api

import vega.commands.v1.transaction_pb2 as transaction_proto
import vega.commands.v1.signature_pb2 as signature_proto
import vega.commands.v1.commands_pb2 as commands_protos
import random
import base64
import json

from .clientv2 import WalletClientV2

api = get_api()


def get_wallet_client(url):
    context = settings.get_context()
    if context.get("use_wallet_v1", False):
        return WalletClient(url)
    return WalletClientV2(
        url, os.path.normpath(str(API_TOKEN_PASSPHRASE_FILE)), os.path.normpath(str(WALLET_SERVICE_HOME))
    )


def random_metadata() -> List[Dict[str, str]]:
    return [
        {
            "key": "".join(random.choice(string.ascii_uppercase) for i in range(10)),
            "value": "".join(random.choice(string.ascii_lowercase) for i in range(10)),
        }
    ]


class WalletClient(object):
    def __init__(self, url: str):
        self.token = ""
        self.url = url

        self._httpsession = requests.Session()

    def _header(self) -> Dict[str, Any]:
        if self.token == "":
            raise Exception("not logged in")
        return {"Authorization": "Bearer " + self.token}

    def ensure_wallet_with_first_key(self, wname, wpass):
        """
        Given the wallet name and password, ensures that the wallet exists
        and has a single key generated, if not the wallet is created and a
        key is generated
        """
        r = self.login(wname, wpass)
        if r.status_code != 200:
            # failed. try creating a wallet
            r = self.create(wname, wpass)
            if r.status_code != 200:
                sys.exit(f"Failed to login or create a wallet: {r}")

        # get list of keypairs
        r = self.listkeys()
        if r.status_code != 200:
            sys.exit("Failed to list wallet keypairs")

        keypairs = r.json()["keys"]
        if len(keypairs) == 0:
            # zero keypairs. create one.
            pubKey = self.generatekey(wpass, [])
            # print(r.json())
        else:
            # one or more keypairs. use the zeroth one.
            pubKey = keypairs[0]["pub"]
        return pubKey

    def create(self, walletname: str, passphrase: str) -> requests.Response:
        """
        Create a wallet using a wallet name and a passphrase. If a wallet
        already exists, the action fails. Otherwise, a JWT (json web token) is
        returned.
        """
        req = {"wallet": walletname, "passphrase": passphrase}
        url = "{}/api/v1/wallets".format(self.url)
        r = self._httpsession.post(url, json=req)
        if r.status_code != 200:
            self.token = ""
        else:
            self.token = r.json()["token"]
        return r

    def login(self, walletname: str, passphrase: str) -> requests.Response:
        """
        Log in to an existing wallet. If the wallet does not exist, or if the
        passphrase is incorrect, the action fails. Otherwise, a JWN (json web
        token) is returned.
        """
        req = {"wallet": walletname, "passphrase": passphrase}
        url = "{}/api/v1/auth/token".format(self.url)
        r = self._httpsession.post(url, json=req)
        if r.status_code == 200:
            self.token = r.json()["token"]
        else:
            self.token = ""
        return r

    def logout(self) -> requests.Response:
        """
        Log out from a wallet. The token is deleted from the WalletClient
        object.
        """
        url = "{}/api/v1/auth/token".format(self.url)
        r = self._httpsession.delete(url, headers=self._header())
        if r.status_code == 200:
            self.token = ""
        return r

    def getkey(self, pubKey: str) -> requests.Response:
        """
        Get keypair information (excluding private key).

        pubKey must be a hex-encoded string.
        """
        url = "{}/api/v1/keys/{}".format(self.url, pubKey)
        return self._httpsession.get(url, headers=self._header())

    def taintkey(self, pubKey: str, passphrase: str) -> requests.Response:
        """
        Label a keypair as tainted.

        pubKey must be a hex-encoded string.
        """
        req = {"passphrase": passphrase}
        url = "{}/api/v1/keys/{}/taint".format(self.url, pubKey)
        return self._httpsession.put(url, headers=self._header(), json=req)

    def listkeys(self) -> requests.Response:
        """
        List information (excluding private keys) on all keypairs.
        """
        url = "{}/api/v1/keys".format(self.url)
        return self._httpsession.get(url, headers=self._header())

    def generatekey(self, passphrase: str, metadata: List[Dict[str, str]]) -> string:
        """
        Generate a new keypair with the given metadata.
        """
        req = {"passphrase": passphrase, "meta": metadata}
        url = "{}/api/v1/keys".format(self.url)
        r = self._httpsession.post(url, headers=self._header(), json=req)
        assert r.status_code == 200
        return r.json()["key"]["pub"]

    def signtx(self, tx, pubKey) -> requests.Response:
        """
        Sign a transaction.

        tx must be a base64-encoded string, e.g.
        tx = base64.b64encode(b"someblob").decode("ascii")

        pubKey must be a hex-encoded string.
        """
        req = {"inputData": tx, "pubKey": pubKey, "propagate": False}
        url = "{}/api/v1/sign".format(self.url)
        return self._httpsession.post(url, headers=self._header(), json=req)

    def signtx_v2(self, req, pubKey) -> requests.Response:
        """
        Sign and submit a transaction.

        pubKey must be a hex-encoded string.
        """
        url = "{}/api/v1/command".format(self.url)
        return self._httpsession.post(url, headers=self._header(), json=req)

    def checktx(self, req) -> requests.Response:
        """
        Send the transaction to the network to be checked only

        The transaction will not be included in any block
        """
        url = "{}/api/v1/command/check".format(self.url)
        return self._httpsession.post(url, headers=self._header(), json=req)

    def updatekeymetadata(self, pubKey: str, passphrase: str, metadata: List[Dict[str, str]]) -> requests.Response:
        """
        Update the metadata for a keypair. Any existing metadata is removed,
        and replaced with the supplied metadata.

        pubKey must be a hex-encoded string.
        """
        req = {"passphrase": passphrase, "meta": metadata}
        url = "{}/api/v1/keys/{}/metadata".format(self.url, pubKey)
        return self._httpsession.put(url, headers=self._header(), json=req)

    def importMnemonic(self, walletname: str, passphrase: str, recoveryPhrase: str) -> requests.Response:
        req = {"wallet": walletname, "passphrase": passphrase, "recoveryPhrase": recoveryPhrase}
        url = "{}/api/v1/wallets/import".format(self.url)
        # return self._httpsession.post(url, headers=self._header(), json=req)
        r = self._httpsession.post(url, json=req)
        if r.status_code == 200:
            self.token = r.json()["token"]
        else:
            self.token = ""
        return r

    def serviceStatus(self) -> requests.Response:
        """
        List information (excluding private keys) on all keypairs.
        """
        url = "{}/api/v1/status".format(self.url)
        return self._httpsession.get(url, headers=self._header())

    def walletVersion(self) -> requests.Response:
        """
        List information (excluding private keys) on all keypairs.
        """
        url = "{}/api/v1/version".format(self.url)
        return self._httpsession.get(url, headers=self._header())

    def networkDetails(self) -> requests.Response:
        """
        List information (excluding private keys) on all keypairs.
        """
        url = "{}/api/v1/network".format(self.url)
        return self._httpsession.get(url, headers=self._header())

    def verify_data(self, input_data: str, pubkey: str, signature: str) -> requests.Response:
        """
        Verify the signature for the given input data
        """
        req = {"inputData": input_data, "pubKey": pubkey, "signature": signature}
        url = "{}/api/v1/verify".format(self.url)
        return self._httpsession.post(url, json=req)


class VegaKeyRotator:
    """
    Class to help manage the workflow of key rotations
    """

    def __init__(self, network_node):
        # the node that will have its key rotated
        logging.info(
            f"vega key rotation setup for {network_node.get_name()} chosen for vega key rotation with nodeid {network_node.get_node_id()}"
        )
        self.network_node = network_node
        self.master_key = network_node.get_node_id()

        stats = networkMod.get_api_statistics()
        self.chain_id = stats.statistics.chain_id

    def _refresh(self):
        """
        Clear all the state from a previous rotation so we can easily do a second rotation
        """
        self.previous_node_details = None
        self.rotate_from = None
        self.rotate_to = None
        self.target_block = None

    def rotate_to_previous_key(self, previous_key, block_offset=5):
        # Get the block height to set the key rotation transaction target block height
        stats = networkMod.get_api_statistics()
        curr_block_height = int(stats.statistics.block_height)
        self.target_block = curr_block_height + block_offset
        chain_id = stats.statistics.chain_id

        self.rotate_to = previous_key
        self.rotate_from = networkMod.get_node_details(self.network_node.get_node_id())["pubKey"]

        logging.info(
            f"using wallet to send in rotate transaction to network: target-block {self.target_block}, chainid {chain_id} rotate_to {self.rotate_to} rotate_from {self.rotate_from}"
        )
        res = vega_commands.rotate_node_wallet_key(
            self.network_node,
            old_pubkey=self.rotate_from,
            new_pubkey=self.rotate_to,
            target_height=self.target_block,
            tx_height=curr_block_height,
            chain_id=self.chain_id,
        )

        tx_error = utils.find_failed_transaction_by_hash(res["transactionHash"])
        logging.info(f"txerror {tx_error}")
        assert tx_error

    def rotate_to_new_key(self, block_offset=5, target_block=None, wait_until_target=True, expected_error=None):
        """
        Perform the Vega-key rotation workflow asserting things along the way. `block_offset` is the number of blocks into the future
        where the rotation will take place
        """
        self._refresh()
        context = get_context()

        logging.info(f"starting key rotation for {self.network_node.get_name()}, nodeid: {self.master_key}")
        self.previous_node_details = networkMod.get_node_details(node=self.master_key)
        self.rotate_from = self.previous_node_details["pubKey"]

        # Next generate a new public key to replace i.e. a new key to rotate with the old key
        wallet_keys = vega_commands.generate_node_wallet_key(self.network_node)
        self.rotate_to = wallet_keys["publicKey"]
        logging.info(f"generated new vega key in wallet {self.rotate_to}")

        if expected_error:
            # because we expect and error we're not going to isolate/import the new key otherwise
            # the nodes key will be left out of sync, we just submit the txn and wait for
            # the error
            stats = networkMod.get_api_statistics()
            curr_block_height = int(stats.statistics.block_height)
            res = vega_commands.rotate_node_wallet_key(
                self.network_node,
                old_pubkey=self.rotate_from,
                new_pubkey=self.rotate_to,
                target_height=curr_block_height + block_offset,
                tx_height=curr_block_height,
                chain_id=self.chain_id,
            )
            tx_error = utils.find_failed_transaction_by_hash(res["transactionHash"])
            logging.info(f"txerror {tx_error}")
            assert tx_error
            assert expected_error in tx_error
            return

        # Next isolate the key to a separate wallet - standard security practice
        isolated_wallet, pp_file = vega_commands.isolate_node_wallet_key(self.network_node, self.rotate_to)

        # Then import the isolated wallet into the node
        logging.info(f"importing isolated wallet with new key into nodewallet: {isolated_wallet['filePath']}")
        vega_commands.import_node_wallet(self.network_node, isolated_wallet["filePath"], pp_file)

        # Get the block height to set the key rotation transaction target block height
        stats = networkMod.get_api_statistics()
        curr_block_height = int(stats.statistics.block_height)

        # use target block if supplied otherwise use offset
        self.target_block = target_block if target_block else curr_block_height + block_offset

        logging.info(
            f"using wallet to send in rotate transaction to network: target-block {self.target_block}, chainid {self.chain_id} rotate_to {self.rotate_to} rotate_from {self.rotate_from}"
        )
        res = vega_commands.rotate_node_wallet_key(
            self.network_node,
            old_pubkey=self.rotate_from,
            new_pubkey=self.rotate_to,
            target_height=self.target_block,
            tx_height=curr_block_height,
            chain_id=self.chain_id,
        )

        # update the wallet in the wallet-service too so that we can send transcations from this node
        wallet_name = utils.inverse_trader_lookup(context, self.rotate_from)
        next_pub_key = GenNewWalletKey(context, wallet_name)
        assert (
            next_pub_key == self.rotate_to
        ), f"pubkey generated by wallet service {next_pub_key} does not match pubkey generated by node {self.rotate_to}"
        context["pubkeys"][wallet_name] = self.rotate_to

        # import the old key into the wallet service under as a different wallet so we can still use it from the context
        # we may have rotated more than once so we keep generating (up to 10 times) to find key n-1
        wallet, node_wallet_pk = networkMod.wallet_return_token(self.master_key)
        logging.info(f"start {node_wallet_pk} looking for {self.rotate_from}")
        for _ in range(0, 10):
            context["pubkeys"][wallet] = node_wallet_pk
            if node_wallet_pk == self.rotate_from:
                break
            node_wallet_pk = GenNewWalletKey(context, wallet)
            logging.info(f"now have {node_wallet_pk}")
        assert (
            node_wallet_pk == self.rotate_from
        ), f"tried to create a wallet for the old key, but reached index 10, expected {self.rotate_from} got {node_wallet_pk}"

        if wait_until_target:
            self.wait_until_target_and_reload()

    def wait_until_target_and_reload(self):
        """
        After a call to `self.rotate_to_new_key()` use this function to wait until the target
        block has been reached and reload the wallet with the new key
        """
        assert self.target_block is not None, f"key-rotation command has not been send"
        logging.info(f"{self.network_node.get_name()} waiting until target block {self.target_block}...")
        utils.pause_for_n_blocks(n_blocks=None, target_block=self.target_block)
        vega_commands.reload_node_wallet(self.network_node, chain="vega")

    def confirm_rotation_events(self):
        """
        Check the events we expect to be sent were, and that the datanode has been updated accordingly
        """
        logging.info(f"{self.network_node.get_name()} confirming rotation events")
        networkMod.check_key_rotation_from_events(
            event_type="KeyRotation",
            node_id=self.master_key,
            old_pubkey=self.rotate_from,
            new_pubkey=self.rotate_from,
            block_height=self.target_block,
        )

        # Check the Key rotation transactions from the data node
        networkMod.check_key_rotation_from_datanode(
            node_id=self.master_key,
            old_pubkey=self.rotate_from,
            new_pubkey=self.rotate_to,
            block_height=self.target_block,
        )

        # Check the node details and ensure that the pubkey of the node has been changed to the new key
        node_detail = networkMod.get_node_details(node=self.master_key)
        assert (
            node_detail["id"] == self.master_key
        ), f"node's nodeID has changed, it should never change, was {self.master_key} now {node_detail['id']}"
        assert (
            node_detail["pubKey"] == self.rotate_to
        ), f"node's pubkey has not changed on the datanode, expected {self.rotate_to} got {node_detail['pubKey']}"

    def resolve_delegations(self):
        """
        After a key rotation a node's stake and delegations will be against the old key and it is their job to
        shuffle it across to the new key. We flex that process here.
        """
        context = get_context()
        logging.info(f"resolving delegations after key-rotation for {self.network_node.get_name()}")

        # we can't use self_undelegate since the key we're undelegating from is no longer self!
        undelegate = self.previous_node_details["stakedByOperator"]
        wallet_name = utils.inverse_trader_lookup(context, self.rotate_to)
        logging.info(f"undelegating {undelegate} from old public key {self.rotate_from}")
        networkMod.submit_undelegation_trx(
            context, node_id=self.master_key, amount=undelegate, trader=wallet_name, pubKey=self.rotate_from
        )

        eth_account = networkMod.get_eth_account_for_node(self.master_key)

        staking_bridge = network.StakingBridge()
        balance = staking_bridge.stakingBridgeBalance(eth_account, self.rotate_from)
        logging.info(f"removing {balance} from staking-bridge against vega-key {self.rotate_from}")
        staking_bridge.removeStakeFromStakingBridge(balance, self.rotate_from, eth_account)

        # now self delegate back exact amount we undelegated to keep nodes aligned
        networkMod.self_delegate(context, self.master_key, undelegate, already_scaled=True)


class EthereumKeyRotator:
    """
    Class to help manage the workflow of Ethereum key rotations
    """

    def __init__(self, network_node):
        # the node that will have its key rotated
        logging.info(
            f"vega key rotation setup for {network_node.get_name()} chosen for vega key rotation with nodeid {network_node.get_node_id()}"
        )
        self.network_node = network_node
        self.master_key = network_node.get_node_id()

    def _refresh(self):
        """
        Clear all the state from a previous rotation so we can easily do a second rotation
        """
        self.previous_node_details = None
        self.rotate_from = None  # this is get_w3() checksummed
        self.rotate_to = None  # this is get_w3()-checksummed
        self.target_block = None
        self.submitter = None
        self.submitter_priv = None

    def rotate_to_new_key(self, block_offset=30, expected_error=None, wait_until_target=True):
        """
        Perform the Ethereum rotation workflow asserting things along the way. `block_offset` is the number of blocks into the future
        where the rotation will take place
        `expected error` is the error string of a txn error that is we expect to see when trying to rotate.
        `block_offset` is how many blocks in the future the key-rotation will be staged for before the network swicthes the keys.
        Its default is driven by the `vega rotate_eth_key` command seen to take a variable amount of time which seems to depend on
        how happy Jenkins happens to be that day. There is a lot of filesystem decrypting/reading that happens which on average takes
        only a few seconds but on occassion can take much much more.
        """
        self._refresh()

        self.previous_node_details = networkMod.get_node_details(node=self.master_key)
        self.rotate_from = get_w3().to_checksum_address(self.previous_node_details["ethereumAddress"])
        self.submitter_priv, self.submitter = networkMod.eth_generate_keypair()

        # Generate a new ethereum wallet with a new key
        vega_commands.generate_ethereum_node_wallet(self.network_node)

        stats = networkMod.get_api_statistics()
        curr_block_height = int(stats.statistics.block_height)
        self.target_block = curr_block_height + block_offset
        logging.info(
            f"Sending in rotation submission: current-block {curr_block_height} target-block {self.target_block}"
        )

        # rotate_eth_key calls a vega CLI that has to do a lot of work on the filesystem decrypting and reading files
        # and has been seen to take a variable about of time depending on how happy Jenkins is that day
        output = vega_commands.rotate_eth_key(
            self.network_node, self.rotate_from, self.target_block, get_w3().to_checksum_address(self.submitter)
        )
        self.rotate_to = get_w3().to_checksum_address(output["rotateTo"])

        # check for tx-errors
        tx_error = utils.find_failed_transaction_by_hash(output["txHash"])

        if expected_error:
            logging.info(f"looking for tx error: {expected_error} in {tx_error}")
            assert len(tx_error) != 0
            assert expected_error in tx_error
            return

        assert len(tx_error) == 0, f"did not expect a transaction error, got {tx_error}"
        if wait_until_target:
            logging.info(f"waiting until target block {self.target_block}...")
            utils.pause_for_n_blocks(n_blocks=None, target_block=self.target_block)
            vega_commands.reload_node_wallet(self.network_node, chain="ethereum")

    def confirm_rotation_events(self):
        """
        Check the events we expect to be sent were, and that the datanode has been updated accordingly
        """
        networkMod.check_key_rotation_from_events(
            event_type="EthereumKeyRotation",
            node_id=self.previous_node_details["id"],
            old_pubkey=self.rotate_from,
            new_pubkey=self.rotate_to,
            block_height=self.target_block,
        )

        # Check the node details and ensure that the pubkey of the node has been changed to the new key
        node_detail = networkMod.get_node_details(node=self.master_key)
        assert (
            get_w3().to_checksum_address(node_detail["ethereumAddress"]) == self.rotate_to
        ), f"node's pubkey has not changed on the datanode, expected {self.rotate_to} got {node_detail['ethereumAddress']}"

    def resolve_signatures(self, expect_signatures=True):
        """
        After an Ethereum key rotation the node will have to remove their old key from the multisig control contract and add
        their new one. We do this here
        """

        logging.info(
            f"resolving multisig control contract for {self.network_node.get_name()}, expect_signatures {expect_signatures}"
        )
        node_id = self.previous_node_details["id"]
        remove_signature_response = networkMod.get_erc20_multisig_signer_removed_bundles(node_id, self.submitter, None)
        add_signature_response = networkMod.get_erc20_multisig_signer_added_bundles(node_id, self.submitter, None)

        if not expect_signatures:
            assert (
                remove_signature_response is None
            ), f"did not expect any remove signatures, got {remove_signature_response}"
            assert add_signature_response is None, f"did not expect any add signatures, got {add_signature_response}"
            return

        assert remove_signature_response is not None
        assert add_signature_response is not None
        remove_signatures = remove_signature_response["bundles"]["edges"][0]["node"]["signatures"]
        remove_nonce = remove_signature_response["bundles"]["edges"][0]["node"]["nonce"]
        logging.info(f"found remove bundle nonce {remove_nonce} signatures {remove_signatures}")

        add_signatures = add_signature_response["bundles"]["edges"][0]["node"]["signatures"]
        add_nonce = add_signature_response["bundles"]["edges"][0]["node"]["nonce"]
        logging.info(f"found add bundle nonce {add_nonce} signatures {add_signatures}")

        logging.info(f"removing old key and adding new to the multisig contract")
        contract = network.MultiSigControlContract(self.submitter_priv, self.submitter)
        contract.remove_signer(self.rotate_from, remove_nonce, remove_signatures)
        contract.add_signer(self.rotate_to, add_nonce, add_signatures)

        logging.info("waiting for events from core...")
        utils.wait_for_signer_event(self.rotate_from, "TYPE_REMOVED", remove_nonce)
        utils.wait_for_signer_event(self.rotate_to, "TYPE_ADDED", add_nonce)

        logging.info(f"signatures successfully resolved")


def wallet_sign_tx(wname, wpass, tnx, pubKey):
    wallet = get_wallet_client(get_base_url()["walletserver"])
    r = wallet.login(wname, wpass)
    if r.status_code != 200:
        # sys.exit("Failed to login")
        return r.text
    else:
        r = wallet.signtx(tnx, pubKey)
        if r.status_code != 200:
            # sys.exit("Failed to sign tx")
            return r.text
        return r.json()


def wallet_create_auth(wname, wpass):
    wallet = get_wallet_client(get_base_url()["walletserver"])
    # the flow for this is different between the V1 and V2 wallet API
    return wallet.ensure_wallet_with_first_key(wname, wpass)


def wallet_sign_submit_txn_v2(context, wallet_id, req, check_only=False):
    assert wallet_id is not None
    pubKey = context["pubkeys"][wallet_id]

    # insert pubkey into request unless already embedded
    if req.get("pubKey", None) is None:
        req["pubKey"] = pubKey
    else:
        logging.info(f"Request contains embedded pubkey {req['pubKey']}")

    if wallet_id == VALIDATOR_CONSTANTS["validator_node0_wallet"]:
        passw = VALIDATOR_CONSTANTS["validator_node0_nodewallet_pass"]
    else:
        passw = good_wallet_pass()
    wallet = get_wallet_client(get_base_url()["walletserver"])
    login = wallet.login(wallet_id, passw)
    if login.status_code != 200:
        logging.info(f"Failed to login to wallet {wallet_id=} {login.status_code} {login.text}")
        return login.text
    req["propagate"] = True

    # handle wallet Network error/the transaction failed: DeadlineExceeded - retry
    allow_retry = context.get("allow_trx_retries", False)

    network_sign_submit_try = 0
    while network_sign_submit_try < settings.max_network_error_reties:
        if check_only:
            r = wallet.checktx(req)
        else:
            r = wallet.signtx_v2(req, pubKey)

        if "DeadlineExceeded" in str(r.json()):
            network_sign_submit_try += 1
            logging.info(f"Submit try #{network_sign_submit_try} received {str(r.json())}")
        else:
            if r.status_code != 200:
                logging.info(f"<{r.status_code}> {r.reason} - failed to sign tx {r.text} request {req}")
                return str(r.json())  # typically the test will assert response
            else:
                return r.json()

        if not allow_retry:
            break

    raise AssertionError(f"{allow_retry=} Max retries reached when sending transaction, found 'DeadlineExceeded'")



def verify_wallet_response(wallet_response, error_msg=None):
    # if wallet response does not contain a hash then it must contain an error

    if "txHash" not in wallet_response:
        if error_msg is not None:
            if error_msg in wallet_response:
                logging.info(f"verified error msg in wallet response {wallet_response}")
                return wallet_response
        else:
            failed_tx = utils.find_failed_transaction_by_hash(wallet_response["txHash"].lower())
            raise AssertionError(f"Transaction failed with {str(failed_tx)} {error_msg=}")

    else:
        failed_tx = utils.find_failed_transaction_by_hash(wallet_response["txHash"].lower())
        if error_msg:
            if len(failed_tx) > 0:
                assert error_msg in failed_tx, f"Error msg mismatch with transaction result failed event"
                return wallet_response
            else:
                raise AssertionError(f"Transaction did not fail?")
        if len(failed_tx) > 0:
            json_failed_tx = json.loads(failed_tx)
            failure = json_failed_tx["transactionResult"]["failure"]
            raise AssertionError(f"Transaction failed with {str(failure)} - full result {str(json_failed_tx)}")
    return wallet_response


def GenNewWalletKey(context, trader):
    wcli = get_wallet_client(get_base_url()["walletserver"])
    wcli.login(trader, good_wallet_pass())
    meta = random_metadata()
    pubkey = wcli.generatekey(good_wallet_pass(), meta)
    context["pubkeys"][trader] = pubkey
    return context["pubkeys"][trader]


def AddWalletFunds(context, trader):
    pubKey = wallet_create_auth(trader, good_wallet_pass())
    context["pubkeys"][trader] = pubKey


def wallet_sign_submit_txn_v2_same_trader_different_pubkey(context, trader, req):
    req["propagate"] = True
    try:
        req["pubKey"] = context["pubkeys"][trader]
    except KeyError:
        logging.error("Pubkey not setup for trader %s" % trader)

    # Generate a new pubkey for the trader
    new_pubkey = GenNewWalletKey(context, trader)
    logging.info(f"New pubkey for the trader is {new_pubkey}")

    logging.debug("Signing transaction for trader:%s pk:%s" % (trader, new_pubkey))
    if trader == VALIDATOR_CONSTANTS["validator_node0_wallet"]:
        passw = VALIDATOR_CONSTANTS["validator_node0_nodewallet_pass"]
    else:
        passw = good_wallet_pass()
    wallet = get_wallet_client(get_base_url()["walletserver"])
    r = wallet.login(trader, passw)
    if r.status_code != 200:
        logging.error("Failed to login to wallet status code %s %s" % (r.status_code, r.text))
        return r.text
    else:
        stats = networkMod.get_api_statistics()
        logging.debug(f"Current block pre trx signing {stats.statistics.block_height}")
        # The pubkey passed in this function is NOT used , wallet retrieves the pubkey from the request
        # and validates if it belongs to the logged-in user and uses that key to sign the transaction
        r = wallet.signtx_v2(req, "ABCD")

        if r.status_code != 200:
            logging.info("Failed to sign tx because " + r.text)
            return r.text  # typically the test will assert response
        return r.json()


def wallet_sign_submit_txn_v2_different_trader_different_pubkey(context, trader, req):
    req["propagate"] = True
    try:
        req["pubKey"] = context["pubkeys"][trader]
    except KeyError:
        logging.error("Pubkey not setup for trader %s" % trader)

    if trader == VALIDATOR_CONSTANTS["validator_node0_wallet"]:
        passw = VALIDATOR_CONSTANTS["validator_node0_nodewallet_pass"]
    else:
        passw = good_wallet_pass()
    wallet = get_wallet_client(get_base_url()["walletserver"])
    # Deliberately change the trader
    trader = context["trader"][1][0]

    r = wallet.login(trader, passw)
    if r.status_code != 200:
        logging.error("Failed to login to wallet status code %s %s" % (r.status_code, r.text))
        return r.text
    else:
        stats = networkMod.get_api_statistics()
        logging.debug(f"Current block pre trx signing {stats.statistics.block_height}")
        # The pubkey passed in this function is NOT used , wallet retrieves the pubkey from the request
        # and validates if it belongs to the logged-in user and uses that key to sign the transaction
        r = wallet.signtx_v2(req, "ABCD")

        if r.status_code != 200:
            logging.info("Failed to sign tx because " + r.text)
            return r.text  # typically the test will assert response
        return r.json()


def proof_of_work(
    blockHash: str,
    txID: str,
    difficulty: int,
    hashFunction: str,
    return_invalid_nonce: bool = False,
    multiple_nonce: bool = False,
    exact_nonce: bool = False,
):
    # Function to calculate proof of work
    i = 0
    nonce_list = []
    match_found = False
    logging.info(f"Started calculating PoW nonce for transaction identifier {txID} with difficulty {difficulty}")
    for nonce in range(0, 10000000):
        nonce = nonce.to_bytes(8, byteorder="big")
        new_key = b"Vega_SPAM_PoW" + bytes(blockHash, "utf-8") + txID + nonce
        hashed = hashlib.sha3_256()
        hashed.update(new_key)
        hash_data = hashed.digest()
        if return_invalid_nonce:
            if count_zeros(hash_data) < difficulty:
                break
        else:
            if exact_nonce:
                if count_zeros(hash_data) == difficulty:
                    match_found = True
            else:
                if count_zeros(hash_data) >= difficulty:
                    match_found = True

            if match_found:
                if multiple_nonce:
                    if i == 10:
                        logging.info(
                            f"Finished calculating PoW nonce - {nonce_list} for transaction identifier {txID} with difficulty {difficulty}"
                        )
                        return nonce_list, hash_data
                    else:
                        i += 1
                        match_found = False
                        nonce_list.append(int.from_bytes(nonce, byteorder="big"))
                else:
                    break
    nonce = int.from_bytes(nonce, byteorder="big")
    logging.info(
        f"Finished calculating PoW nonce - {nonce_list} for transaction identifier {txID} with difficulty {difficulty}"
    )
    return nonce, hash_data


def count_zeros(b):
    ret = 0
    for x in b:
        if x == 0:
            ret += 8
        else:
            if x & 128 != 0:
                break
            elif x & 64 != 0:
                ret += 1
                break
            elif x & 32 != 0:
                ret += 2
                break
            elif x & 16 != 0:
                ret += 3
                break
            elif x & 8 != 0:
                ret += 4
                break
            elif x & 4 != 0:
                ret += 5
                break
            elif x & 2 != 0:
                ret += 6
                break
            elif x & 1 != 0:
                ret += 7
                break
            break
    return ret


def submit_transaction_to_vega_direct(transaction=None):
    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(
        tx=transaction, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC
    )

    # Submit the transaction with NO proof of work details
    resp = api.grpc_stub_trd_core.SubmitTransaction(request)
    logging.info(f"Resp is {resp}")
    return resp


def prepare_transaction_to_submit(
    context=None, proposal_id=None, block_height=None, chain_id=None, txn_type_to_prepare="VOTE", order_ref=None
):
    if txn_type_to_prepare == "VOTE":
        transaction_type, transaction = create_vote_submission_transaction(proposal_id=proposal_id)
    elif txn_type_to_prepare == "ORDER":
        transaction_type, transaction = create_order_submission_transaction(context=context, order_ref=order_ref)

    transaction_info = {transaction_type: transaction}

    # Create the input data
    input_data = create_transaction_input_data(block_height=block_height, transaction_info=transaction_info)
    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()
    return input_data, input_data_serialised


def create_vote_submission_transaction(proposal_id=None):
    # Create a simple transaction to be submitted to core
    # Creating a vote submission transaction for testing purposes
    transaction_type = "vote_submission"
    transaction = commands_protos.VoteSubmission(value=proposalVoteDict.get("Yes")["Val"], proposal_id=proposal_id)
    return transaction_type, transaction


def create_order_submission_transaction(context=None, order_ref=None):
    # Create a simple transaction to be submitted to core
    # Creating an order submission transaction for testing purposes
    market = context["MarketID"]
    precision_size = marketsTrading.apply_position_precision(market, 1)
    precision_price = marketsTrading.apply_market_precision(market, 995)

    transaction_type = "order_submission"
    transaction = {
        "market_id": market,
        "price": bytes(str(precision_price), "utf-8"),
        "size": precision_size,
        "side": sideDict.get("Sell")["Val"],
        "time_in_force": tifDict.get("GTC")["Val"],
        "expires_at": 0,
        "type": orderTypeDict.get("Limit")["Val"],
        "reference": order_ref,
    }

    return transaction_type, transaction


def submit_transaction(input_data=None, signature=None, pub_key=None, tx_id=None, nonce=None):
    trans = create_transaction(input_data=input_data, signature=signature, pub_key=pub_key, tx_id=tx_id, nonce=nonce)

    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(tx=trans, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC)
    resp = api.grpc_stub_trd_core.SubmitTransaction(request)
    return resp


def create_transaction_input_data(block_height=None, transaction_info=None):
    input_data = transaction_proto.InputData(
        nonce=int(networkMod.make_nonce()) + 1,  # this is different from the pow nonce and must not be zero
        block_height=block_height,
        **transaction_info,
    )
    return input_data


def get_transaction_signature(context=None, input_data_serialised=None):
    wallet_name = context["valid_proposer"][0][0]
    pub_key = context["valid_proposer"][0][1]

    # Generate the signature for the input data
    base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
    wcli = get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200
    r = wcli.signtx(base64_input_data, pub_key)
    logging.info(f"Signature is {r.text}")
    hex_signature = json.loads(r.text)["hexSignature"]
    return hex_signature


def create_transaction(input_data=None, signature=None, pub_key=None, tx_id=None, nonce=None):
    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        signature=signature_proto.Signature(
            value=signature,
            algo="vega/ed25519",
            version=1,
        ),
        pub_key=pub_key,
        version=3,
        pow=transaction_proto.ProofOfWork(tid=tx_id.decode(), nonce=nonce),
    )
    return trans


def get_difficulty_level_used_in_transaction(input_data=None, tx_ix=None, nonce=None):
    # First get the block height from the input data
    block_height = get_block_height_from_input_data(input_data=input_data)

    # Now from the block height , get the block hash by calling tendermint
    block_height, block_hash = tendermint.trusted_block_hash(block_height=block_height)
    block_hash = block_hash.lower()

    # Now perform the PoW calculations and return the leading zeros for this nonce
    # The number of leading zeros is the difficulty level used for this transaction
    leading_zeros = get_leading_zeros_for_nonce(block_hash=block_hash, tx_id=tx_ix, nonce=nonce)
    return block_height, leading_zeros


def get_block_height_from_input_data(input_data=None):
    input_data_bytes = base64.b64decode(input_data)
    logging.info(f"Input data Bytes is {input_data_bytes}")
    input_data_deserialised = transaction_proto.InputData()
    input_data_deserialised.ParseFromString(input_data_bytes)
    logging.info(
        f"Deserialised Result using transaction_proto.InputData().ParseFromString(input_data_bytes) is {input_data_deserialised}"
    )
    return input_data_deserialised.block_height


def get_leading_zeros_for_nonce(block_hash=None, tx_id=None, nonce=None):
    nonce = nonce.to_bytes(8, byteorder="big")
    new_key = b"Vega_SPAM_PoW" + bytes(block_hash, "utf-8") + bytes(tx_id, "utf-8") + nonce
    hashed = hashlib.sha3_256()
    hashed.update(new_key)
    hash_data = hashed.digest()
    leading_zeros = count_zeros(hash_data)
    return leading_zeros

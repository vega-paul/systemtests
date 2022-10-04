import requests
import sys
import random
import string
from typing import Any, Dict, List

from modules.networkMod import networkMod
from modules.networkMod.networkMod import get_api_statistics
from settings import *
import logging
import hashlib
import vega.api.v1.core_pb2 as core_proto
from modules.apiMod.apiMod import API

api = API()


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

    def generatekey(
            self, passphrase: str, metadata: List[Dict[str, str]]
    ) -> requests.Response:
        """
        Generate a new keypair with the given metadata.
        """
        req = {"passphrase": passphrase, "meta": metadata}
        url = "{}/api/v1/keys".format(self.url)
        return self._httpsession.post(url, headers=self._header(), json=req)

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

    def updatekeymetadata(
            self, pubKey: str, passphrase: str, metadata: List[Dict[str, str]]
    ) -> requests.Response:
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
        r = self._httpsession.post(url,  json=req)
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


def wallet_sign_tx(wname, wpass, tnx, pubKey):
    wallet = WalletClient(BASE_URL["walletserver"])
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
    wallet = WalletClient(BASE_URL["walletserver"])
    # attempt login
    r = wallet.login(wname, wpass)
    if r.status_code != 200:
        # failed. try creating a wallet
        r = wallet.create(wname, wpass)
        if r.status_code != 200:
            sys.exit(f"Failed to login or create a wallet: {r}")

    # get list of keypairs
    r = wallet.listkeys()
    if r.status_code != 200:
        sys.exit("Failed to list wallet keypairs")

    keypairs = r.json()["keys"]
    if len(keypairs) == 0:
        # zero keypairs. create one.
        r = wallet.generatekey(wpass, [])
        if r.status_code != 200:
            sys.exit("Failed to generate keypair")
        pubKey = r.json()["key"].get("pub")
        # print(r.json())
    else:
        # one or more keypairs. use the zeroth one.
        pubKey = keypairs[0]["pub"]
    return pubKey


def wallet_sign_submit_txn_v2(context, trader, req):
    req["propagate"] = True
    try:
        req["pubKey"] = context["pubkeys"][trader]
    except KeyError:
        logging.error(f"Pubkey not setup for trader '{trader}'")
    if trader == VALIDATOR_CONSTANTS["validator_node0_wallet"]:
        passw = VALIDATOR_CONSTANTS["validator_node0_nodewallet_pass"]
    else:
        passw = good_pass
    wallet = WalletClient(BASE_URL["walletserver"])
    r = wallet.login(trader, passw)
    if r.status_code != 200:
        logging.info("Failed to login to wallet status code %s %s" % (r.status_code, r.text))
        return r.text
    else:
        stats = get_api_statistics()
        logging.debug(f"Current block pre trx signing {stats.statistics.block_height}")
        trx_epoch = networkMod.getEpochData().epoch.seq
        r = wallet.signtx_v2(req, context["pubkeys"][trader])
        logging.info(f"TRX request {r.request.body}")
        logging.info(f"TRX submitted in epoch {trx_epoch} status {r.status_code} {r.reason} signed by trader/pubkey {trader}/{req['pubKey']}")
        logging.info(f"TRX response {r.text}")
        if r.status_code != 200:
            logging.info(f"<{r.status_code}> {r.reason} - failed to sign tx {r.text} request {req}")
            return r.text # typically the test will assert response
        return r.json()


def GenNewWalletKey(context, trader):
    wcli = WalletClient(BASE_URL["walletserver"])
    wcli.login(trader, good_pass)
    meta = random_metadata()
    r = wcli.generatekey(good_pass, meta)
    context["pubkeys"][trader] = r.json()["key"].get("pub")
    return context["pubkeys"][trader]


def AddWalletFunds(context, trader):
    pubKey  = wallet_create_auth(trader, good_pass)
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
        passw = good_pass
    wallet = WalletClient(BASE_URL["walletserver"])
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
            return r.text # typically the test will assert response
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
        passw = good_pass
    wallet = WalletClient(BASE_URL["walletserver"])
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
            return r.text # typically the test will assert response
        return r.json()


def proof_of_work(blockHash: str, txID: str, difficulty: int, hashFunction: str, return_invalid_nonce: bool = False):
    # Function to calculate proof of work
    for nonce in range(0, 10000000):
        nonce = nonce.to_bytes(8, byteorder='big')
        new_key = b"Vega_SPAM_PoW" + bytes(blockHash, "utf-8") + txID + nonce
        hashed = hashlib.sha3_256()
        hashed.update(new_key)
        hash_data = hashed.digest()
        if return_invalid_nonce:
            if count_zeros(hash_data) < difficulty:
                break
        else:
            if count_zeros(hash_data) >= difficulty:
                break
    nonce = int.from_bytes(nonce, byteorder="big")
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


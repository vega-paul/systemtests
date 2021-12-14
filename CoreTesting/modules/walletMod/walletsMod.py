import base64
import json
import pytest
import requests
import sys
import random
import string
import grpc
from CoreTesting import exceptionHandler

from typing import Any, Dict, List
from google.protobuf.json_format import MessageToJson
from CoreTesting import conftest

import logging

LOGGER = logging.getLogger(__name__)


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
        req = {"tx": tx, "pubKey": pubKey, "propagate": False}
        url = "{}/api/v1/messages".format(self.url)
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

    def importMnemonic(self, walletname: str, passphrase: str) -> requests.Response:
        req = {"wallet":walletname,"passphrase":passphrase,"mnemonic":"cherry manage trip absorb logic half "
                        "number test shed logic purpose rifle"}
        url = "{}/api/v1/wallets/import".format(self.url)
        return self._httpsession.post(url, headers=self._header(), json=req)



@pytest.mark.asyncio
@pytest.fixture(scope="module")
def wallet_sign_tx():
    async def _wallet_sign_tx(wname, wpass, tnx, pubKey):
        wallet = WalletClient(conftest.envs[conftest.env]["walletserver"])
        r = wallet.login(wname, wpass)
        if r.status_code != 200:
            # sys.exit("Failed to login")
            return r.text
        else:
            r = wallet.signtx(tnx, pubKey)
            if r.status_code != 200:
                # sys.exit("Failed to sign tx")
                return r.text
            return r.json()["signedTx"]

    return _wallet_sign_tx



@pytest.fixture(scope="module")
def wallet_create_auth():
    def _wallet_create_auth(wname, wpass):
        wallet = WalletClient(conftest.envs[conftest.env]["walletserver"])

        # attempt login
        r = wallet.login(wname, wpass)
        if r.status_code != 200:
            # failed. try creating a wallet
            r = wallet.create(wname, wpass)
            if r.status_code != 200:
                sys.exit("Failed to login or create a wallet")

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

    return _wallet_create_auth


@pytest.fixture(scope="module")
def wallet_sign_submit_txn_v2(get_api_statistics,
                              context):
    def _wallet_sign_submit_txn_v2(trader, req):
        req["propagate"] = True
        try:
            req["pubKey"] = context["walletsPubKeys"][trader]
        except KeyError:
            LOGGER.info("Pubkey not setup for trader %s" % trader)
        LOGGER.debug("Signing transaction for trader:%s pk:%s" % (trader, req["pubKey"]))
        passw = conftest.good_pass
        wallet = WalletClient(conftest.envs[conftest.env]["walletserver"])
        r = wallet.login(trader, passw)
        if r.status_code != 200:
            LOGGER.info("Failed to login to wallet status code %s %s" % (r.status_code, r.text))
            return r.text
        else:
            stats = get_api_statistics()
            LOGGER.info(f"Current block pre trx signing {stats.statistics.block_height}")
            r = wallet.signtx_v2(req, context["walletsPubKeys"][trader])

            if r.status_code != 200:
                LOGGER.info("Failed to sign tx because " + r.text)
                # raise Exception(r.text)
            return r.json()

    return _wallet_sign_submit_txn_v2


@pytest.fixture(scope="module")
def GenNewWalletKey(grpc_stub_trd, context):
    def _GenNewWalletKey(trader):
        wcli = WalletClient(conftest.envs[conftest.env]["walletserver"])
        wcli.login(trader, conftest.good_pass)
        meta = random_metadata()
        r = wcli.generatekey(conftest.good_pass, meta)
        context["walletsPubKeys"][trader] = r.json()["key"].get("pub")
        return context["walletsPubKeys"][trader]

    return _GenNewWalletKey


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def AddWalletFunds(grpc_stub_trd, wallet_create_auth, context):
    async def _AddWalletFunds(trader):
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        context["walletsPubKeys"][trader] = pubKey

    return _AddWalletFunds
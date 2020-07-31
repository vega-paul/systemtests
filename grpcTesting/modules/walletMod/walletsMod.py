import base64
import json
import pytest
import requests
import sys
import random
import string

from typing import Any, Dict, List
from google.protobuf.json_format import MessageToJson
from grpcTesting import conftest

from proto import (
    vega as vega_pb2
)
from proto.api import (
    trading as trd
)


def random_metadata() -> List[Dict[str, str]]:
    return [
        {
            "key": "".join(
                random.choice(string.ascii_uppercase)
                for i in range(10)),
            "value": "".join(
                random.choice(string.ascii_lowercase)
                for i in range(10))
        }
    ]


class WalletClient(object):

    def __init__(
            self,
            url: str
    ):
        self.token = ""
        self.url = url

        self._httpsession = requests.Session()

    def _header(self) -> Dict[str, Any]:
        if self.token == "":
            raise Exception("not logged in")
        return {"Authorization": "Bearer " + self.token}

    def create(
            self,
            walletname: str,
            passphrase: str
    ) -> requests.Response:
        """
        Create a wallet using a wallet name and a passphrase. If a wallet
        already exists, the action fails. Otherwise, a JWT (json web token) is
        returned.
        """
        req = {
            "wallet": walletname,
            "passphrase": passphrase
        }
        url = "{}/api/v1/wallets".format(self.url)
        r = self._httpsession.post(url, json=req)
        if r.status_code != 200:
            self.token = ""
        else:
            self.token = r.json()["token"]
        return r

    def login(
            self,
            walletname: str,
            passphrase: str
    ) -> requests.Response:
        """
        Log in to an existing wallet. If the wallet does not exist, or if the
        passphrase is incorrect, the action fails. Otherwise, a JWN (json web
        token) is returned.
        """
        req = {
            "wallet": walletname,
            "passphrase": passphrase
        }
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

    def getkey(
            self,
            pubKey: str
    ) -> requests.Response:
        """
        Get keypair information (excluding private key).

        pubKey must be a hex-encoded string.
        """
        url = "{}/api/v1/keys/{}".format(self.url, pubKey)
        return self._httpsession.get(url, headers=self._header())

    def taintkey(
            self,
            pubKey: str,
            passphrase: str
    ) -> requests.Response:
        """
        Label a keypair as tainted.

        pubKey must be a hex-encoded string.
        """
        req = {
            "passphrase": passphrase
        }
        url = "{}/api/v1/keys/{}/taint".format(self.url, pubKey)
        return self._httpsession.put(url, headers=self._header(), json=req)

    def listkeys(self) -> requests.Response:
        """
        List information (excluding private keys) on all keypairs.
        """
        url = "{}/api/v1/keys".format(self.url)
        return self._httpsession.get(url, headers=self._header())

    def generatekey(
            self,
            passphrase: str,
            metadata: List[Dict[str, str]]
    ) -> requests.Response:
        """
        Generate a new keypair with the given metadata.
        """
        req = {
            "passphrase": passphrase,
            "meta": metadata
        }
        url = "{}/api/v1/keys".format(self.url)
        return self._httpsession.post(url, headers=self._header(), json=req)

    def signtx(self, tx, pubKey) -> requests.Response:
        """
        Sign a transaction.

        tx must be a base64-encoded string, e.g.
        tx = base64.b64encode(b"someblob").decode("ascii")

        pubKey must be a hex-encoded string.
        """
        req = {
            "tx": tx,
            "pubKey": pubKey,
            "propagate": False
        }
        url = "{}/api/v1/messages".format(self.url)
        return self._httpsession.post(url, headers=self._header(), json=req)

    def updatekeymetadata(
            self,
            pubKey: str,
            passphrase: str,
            metadata: List[Dict[str, str]]
    ) -> requests.Response:
        """
        Update the metadata for a keypair. Any existing metadata is removed,
        and replaced with the supplied metadata.

        pubKey must be a hex-encoded string.
        """
        req = {
            "passphrase": passphrase,
            "meta": metadata
        }
        url = "{}/api/v1/keys/{}/metadata".format(self.url, pubKey)
        return self._httpsession.put(url, headers=self._header(), json=req)


@pytest.fixture(scope='module')
def wallet_sign_tx():
    def _wallet_sign_tx(wname, wpass, tnx, pubKey):
        wallet = WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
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


@pytest.fixture(scope='module')
def wallet_create_auth():
    def _wallet_create_auth(wname, wpass):
        wallet = WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])

        # attempt login
        r = wallet.login(wname, wpass)
        if r.status_code != 200:
            # failed. try creating a wallet
            r = wallet.create(wname, wpass)
            if r.status_code != 200:
                print(r.status_code)
                print(r.text)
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
            pubKey = r.json()["key"].get('pub')
        else:
            # one or more keypairs. use the zeroth one.
            pubKey = keypairs[0]['pub']
        return pubKey

    return _wallet_create_auth


@pytest.fixture(scope='module')
def wallet_sign_submit_tnx(grpc_stub_trd,
                           wallet_sign_tx):
    def _wallet_sign_submit_tnx(trader, prep_resp):
        # Sign the tx
        resp = wallet_sign_tx(trader, conftest.good_pass,
                              base64.b64encode(prep_resp.blob).decode("ascii"),
                              conftest.walletsPubKeys[trader])
        print(resp)
        if 'sig' in resp:
            # Submit the signed transaction
            req = trd.SubmitTransactionRequest(
                tx=vega_pb2.SignedBundle(
                    tx=base64.b64decode(resp["tx"]),
                    sig=vega_pb2.Signature(
                        sig=base64.b64decode(resp["sig"].get('sig')),
                        algo=resp["sig"].get('algo'),
                        version=resp["sig"].get('version'))
                    #  pubKey=binascii.unhexlify(resp["pubKey"])
                )
            )
        else:
            return "Missing signature arguments - unable to submit"
        response = grpc_stub_trd.SubmitTransaction(req)
        if not response.success:
            assert False
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True))
        assert jsons.get('success')

    return _wallet_sign_submit_tnx


@pytest.fixture(scope='module')
def wallet_new_token():
    def _wallet_new_token(wname, wpass):
        wallet = WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])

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

        r = wallet.generatekey(wpass, [])
        if r.status_code != 200:
            sys.exit("Failed to generate keypair")
        pubKey = r.json()["key"].get('pub')
        return pubKey

    return _wallet_new_token


@pytest.fixture(scope='module')
def GenNewKeyAddFunds(grpc_stub_trd):
    def _GenNewKeyAddFunds(trader, amount):
        wcli = WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
        wcli.login(trader, conftest.good_pass)
        meta = random_metadata()
        r = wcli.generatekey(conftest.good_pass, meta)
        conftest.walletsPubKeys[trader] = r.json()["key"].get('pub')
        # print(walletsPubKeys[trader])
        req = trd.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(
                traderID=conftest.walletsPubKeys[trader],
                amount=amount)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert str(response).rstrip('\n') == "submitted: true"

    return _GenNewKeyAddFunds


@pytest.fixture(scope='module')
def AddWalletFunds(grpc_stub_trd, wallet_create_auth):
    def _AddWalletFunds(trader, amount):
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(
                traderID=pubKey,
                amount=amount)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert str(response).rstrip('\n') == "submitted: true"
        conftest.walletsPubKeys[trader] = pubKey

    return _AddWalletFunds


class FaucetClient(object):

    def __init__(
            self
    ):
        self.token = ""
        self.url = conftest.ENVS[conftest.ENV]["faucetserver"]

        self._httpsession = requests.Session()

    def deposit(
            self,
            pubKey: str,
            asset: str,
            amount: str
    ) -> requests.Response:
        """
        Deposits an amount of asset for a pubKey
        """
        req = {
            "party": pubKey,
            "asset": asset,
            "amount": amount
        }
        url = "{}/api/v1/mint".format(self.url)
        r = self._httpsession.post(url, json=req)
        if r.status_code != 200:
            assert False, \
                "Unable to deposit asset: " \
                "{} for party: {}".format(asset, pubKey)
        return r.text


@pytest.fixture(scope='module')
def DepositAsset(grpc_stub_trd, wallet_create_auth):
    def _DepositAsset(partyId=None,
                      assetId=None,
                      amount=None):
        pubKey = wallet_create_auth(partyId, conftest.good_pass)
        response = FaucetClient().deposit(pubKey=pubKey,
                                          asset=assetId,
                                          amount=amount)
        assert str(response).rstrip('\n') == '{"success":true}'
        conftest.walletsPubKeys[partyId] = pubKey

    return _DepositAsset

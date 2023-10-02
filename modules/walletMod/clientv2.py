import os
import base64
import requests
import time
from google.protobuf.json_format import MessageToDict
from typing import Any, Dict, List
import logging
import subprocess
import json
from requests.models import Response

from modules.networkMod import networkMod
from settings import *
import copy


wallet_cli_lock = multiprocessing.Lock()


class WalletClientV2(object):
    # we always create new instances of the wallet class so we store all the generated
    # log lived tokens in this class variable so we can keep track and not have to call
    # the CLI all the time to find them
    _tokens = dict()

    def __call_cli(self, cmd):
        """
        Make a CLI call to the vegawallet. This must be done with a lock because any write process
        e.g api-token generation/wallet creation is not thread safe through the CLI
        """
        wallet_cli_lock.acquire()
        try:
            logging.info(f"wallet cli: {' '.join(cmd)}")
            output = subprocess.run(cmd, capture_output=True, universal_newlines=True, encoding="UTF-8")
        except Exception as err:
            pass
        finally:
            wallet_cli_lock.release()
        return output

    def __init__(self, url: str, passphrase_file: str, wallet_home: str):
        logging.info(f"instantiating WalletClientV2: {url}, {passphrase_file}, {wallet_home}")

        # token and name the wallet we are actively using via a login call
        # isn't strictly necessary with V2 but keeps in sync with the V1 flow
        self.token = ""
        self.wallet_name = ""

        self.url = url
        self.passphrase_file = passphrase_file
        self.wallet_home = wallet_home
        self._httpsession = requests.Session()

    def _header(self) -> Dict[str, Any]:
        if self.token == "":
            raise Exception("not logged in")
        logging.info(f"using token: {self.token}")
        return {"origin": "system-tests", "Authorization": "VWT " + self.token}

    def _request(self, payload):
        url = "{}/api/v2/requests".format(self.url)
        return self._httpsession.post(url, headers=self._header(), json=payload)

    def create(self, walletname: str, passphrase: str) -> requests.Response:
        """
        Create a wallet using the CLI which will be dynamically picked up by the running service
        """

        r = Response()
        r.status_code = 200

        # create a new wallet
        cmd = [
            VEGA_BIN,
            "wallet",
            "create",
            "--wallet",
            walletname,
            "--home",
            self.wallet_home,
            "--passphrase-file",
            self.passphrase_file,
            "--output",
            "json",
        ]

        output = self.__call_cli(cmd)

        if output.returncode == 0:
            # always create an API token so we can use it
            self._create_api_token(walletname)
            return r

        jout = json.loads(output.stderr)
        if jout["error"] == "a wallet with the same name already exists":
            return r

        logging.info(f"failed to create wallet {walletname} via CLI: {output.stderr}")
        r.status_code = 500
        return r

    def _find_api_token(self, wallet_name):
        """
        Find a long-lived api-token created earlier for the wallet wallet_name
        Returns None if one cannot be found
        """
        cmd = [VEGA_BIN, "wallet", "api-token", "list", "--home", self.wallet_home, "--output", "json"]
        cmd.extend(["--passphrase-file", self.passphrase_file])

        logging.info(f"finding long-lived api-token for: {wallet_name}")
        output = self.__call_cli(cmd)
        if output.returncode != 0:
            logging.info(f"failed to check if long-lived token exists: {output.stderr}")
            assert False, f"failed to list api tokens for {wallet_name} via CLI {output.stderr}"

        jout = json.loads(output.stdout)
        for data in jout["tokens"]:
            if data["description"] == wallet_name:
                logging.info(f"found: {data['token']} {wallet_name}")
                return data["token"]

        logging.info("did not find an api-token")
        return None

    def _wait_for_token_loaded(self, wallet_name, max_time=5):
        """
        The wallet service has a file-system watcher that checks for new API tokens being
        created and updates the service's view. Under lots of parallelisation it can take
        time for the wallet to have a chance to lock and update. So we gently try to list-keys
        using the new token until it lets us
        """
        self.login(wallet_name, "")  # passphrase doesn't matter, its a v1-ism
        now = time.time()
        while time.time() < now + max_time:
            r = self.listkeys()
            if r.status_code == 200:
                logging.info(f"api key {self.token} for wallet {wallet_name} loaded by service")
                return
            time.sleep(0.1)
        assert False, f"wallet service never loaded {self.token} for wallet {wallet_name}"

    def _create_api_token(self, wallet_name):
        logging.info(f"creating api-token for wallet: {wallet_name}")
        # if we've already created one in an earlier test, find it
        token = self._find_api_token(wallet_name)
        if token:
            logging.info(f"found pre-generated api-token: {token} {wallet_name}")
            WalletClientV2._tokens[wallet_name] = token
            return

        cmd = [VEGA_BIN, "wallet", "api-token", "generate", "--home", self.wallet_home, "--output", "json"]
        cmd.extend(
            [
                "--wallet-name",
                wallet_name,
                "--wallet-passphrase-file",
                self.passphrase_file,
                "--tokens-passphrase-file",
                self.passphrase_file,
            ]
        )

        # add the wallet name as the description so we can find the token of a wallet we already have
        cmd.extend(["--description", wallet_name])

        output = self.__call_cli(cmd)
        if output.returncode != 0:
            logging.info(f"error: {output.stderr}")
            assert False, f"failed to create api token for {wallet_name} via CLI: {output.stderr}"

        jout = json.loads(output.stdout)
        WalletClientV2._tokens[wallet_name] = jout["token"]
        logging.info(f"created api-token: {jout['token']} {wallet_name}")

        self._wait_for_token_loaded(wallet_name)

    def login(self, walletname: str, passphrase: str) -> requests.Response:
        logging.info(f"logging in to: {walletname}")
        # if we haven't already made a long-lived token for this wallet, create one
        if WalletClientV2._tokens.get(walletname, None) is None:
            self._create_api_token(walletname)

        # set as currently logged in wallet
        self.token = WalletClientV2._tokens[walletname]
        self.wallet_name = walletname

        r = Response()
        r.status_code = 200
        return r

    def logout(self) -> requests.Response:
        """
        Log out from a wallet. The token is deleted from the WalletClient
        object.
        """
        assert False, "not implemented, needs CLI call"

    def getkey(self, pubKey: str) -> requests.Response:
        """
        Get keypair information (excluding private key).

        pubKey must be a hex-encoded string.
        """
        # could call list keys endpoint, but its only currently used in a test specifically
        # checking a getkey endpoint
        assert False, "not implemeneted, needs CLI call"

    def taintkey(self, pubKey: str, passphrase: str) -> requests.Response:
        """
        Label a keypair as tainted.

        pubKey must be a hex-encoded string.
        """
        wallet_name = self.wallet_name
        logging.info(f"Tainting key for wallet: {wallet_name}")

        cmd = [
            VEGA_BIN,
            "wallet",
            "key",
            "taint",
            "--wallet",
            wallet_name,
            "--home",
            self.wallet_home,
            "--pubkey",
            pubKey,
            "--passphrase-file",
            self.passphrase_file,
            "--output",
            "json",
        ]
        r = Response()
        r.status_code = 200

        output = self.__call_cli(cmd)
        logging.info(f"\nSTDOUT after taintkey {output.stdout}\nSTDERR after taintkey{output.stderr}")
        if output.returncode != 0:
            r.status_code = 500
            logging.info(f"\nSTDOUT {output.stdout}\nSTDERR {output.stderr}")
            return r

    def listkeys(self) -> requests.Response:
        """
        List information (excluding private keys) on all keypairs.
        """

        logging.info(f"calling jsonrcp client.list_keys for wallet: {self.wallet_name}")
        data = {
            "jsonrpc": "2.0",
            "method": "client.list_keys",
            "id": "1",
        }
        r = self._request(data)

        if r.status_code != 200:
            logging.info(f"list keys failed: {r.json()}")
            return r

        # make it look like a V1 response while we're in the state where we are using both
        # V1 and V2 clients
        keys = []
        for k in r.json()["result"]["keys"]:
            keys.append({"pub": k["publicKey"], "name": k["name"]})

        r._content = str.encode(json.dumps({"keys": keys}))
        return r

    def generatekey(self, passphrase: str, metadata: List[Dict[str, str]]) -> str:
        """
        Generate a new keypair with the given metadata.
        """

        # get wallet name we've logged in as
        wallet_name = self.wallet_name
        logging.info(f"generating key for wallet: {wallet_name}")

        cmd = [
            VEGA_BIN,
            "wallet",
            "key",
            "generate",
            "--wallet",
            wallet_name,
            "--home",
            self.wallet_home,
            "--passphrase-file",
            self.passphrase_file,
            "--output",
            "json",
        ]
        parsed = []
        for md in metadata:
            print(md)
            for k in md:
                parsed.append('"' + k + ":" + md[k] + '"')

        if len(parsed) != 0:
            cmd.extend(["--meta", ",".join(parsed)])

        output = self.__call_cli(cmd)

        if output.returncode == 0:
            key = json.loads(output.stdout)["publicKey"]
            logging.info(f"generated: {key}")
            return key

        assert False, f"failed to create key for wallet {wallet_name} via CLI: {output.stderr} {output.stdout}"

    def signtx(self, req, pubKey) -> requests.Response:
        """
        Sign a transaction.

        tx must be a base64-encoded string, e.g.
        tx = base64.b64encode(b"someblob").decode("ascii")

        pubKey must be a hex-encoded string.
        """

        # this uses the SignAny endpoint of the V1 whereas the V2 client only has
        # client.sign_transaction which will add its own POW and whatnot
        # so we'll have to use the CLI vega wallet message sign

        wallet_name = self.wallet_name
        logging.info(f"signing message with wallet: {wallet_name} pubkey: {pubKey}")
        cmd = [
            VEGA_BIN,
            "wallet",
            "message",
            "sign",
            "--wallet",
            wallet_name,
            "--home",
            self.wallet_home,
            "--passphrase-file",
            self.passphrase_file,
            "--output",
            "json",
            "--pubkey",
            pubKey,
            "--message",
            req,
        ]

        r = Response()
        r.status_code = 200

        output = self.__call_cli(cmd)
        if output.returncode != 0:
            r.status_code = 500
            return r

        payload = json.loads(output.stdout)
        payload["base64Signature"] = payload["signature"]
        payload["hexSignature"] = base64.b64decode(payload["signature"]).hex()
        r._content = str.encode(json.dumps(payload))
        return r

    def signtx_v2(self, req, pubKey: str) -> requests.Response:
        """
        Sign and submit a transaction.

        pubKey must be a hex-encoded string.
        """
        # not all requests will have a "pubkey" field, so we do the check first
        if req.get("pubKey", False):
            pubKey = req["pubKey"]
        # the V2 api request input does not need the propagate or pubkey fields
        # so we copy the dict and remove them
        cpy = copy.deepcopy(req)
        cpy.pop("propagate", None)
        cpy.pop("pubKey", None)

        data = {
            "jsonrpc": "2.0",
            "method": "client.send_transaction",
            "params": {
                "publicKey": pubKey,
                "sendingMode": "TYPE_SYNC",
                "transaction": cpy,
            },
            "id": "request",
        }

        stats = networkMod.get_api_statistics()
        trx_epoch = networkMod.getEpochData().epoch.seq

        logging.info(
            f"Calling jsonrpc client.send_transaction for wallet: {self.wallet_name}, pubkey: {pubKey}: req: {req}, epoch: {trx_epoch}, block: {stats.statistics.block_height}"
        )

        # there is a limitation on the V2 API where only one send_transaction request can be made at a time
        # if we received this sort of error we try again in a very tight loop, but not for very long
        now = time.time()
        while time.time() < now + 1:
            r = self._request(data)
            if "is already in use, retry later" in r.text:
                time.sleep(0.05)
                logging.info("client.send_transaction locked, retrying...")
                continue

            if "DeadlineExceeded" in in r.text:
                time.sleep(0.05)
                logging.info("client.send_transaction deadline exceeded, retrying...")
                continue
            break

        logging.info(f"response: {r.json()}")

        if r.json().get("error"):
            return r

        # make it look like the old response
        payload = r.json()["result"]
        payload["txHash"] = payload["transactionHash"]
        payload["tx"] = payload["transaction"]
        r._content = str.encode(json.dumps(payload))
        return r

    def checktx(self, req) -> requests.Response:
        """
        Send the transaction to the network to be checked only

        The transaction will not be included in any block
        """
        assert False, "not implement in V2 wallet"

    def updatekeymetadata(self, pubKey: str, passphrase: str, metadata: List[Dict[str, str]]) -> requests.Response:
        """
        Update the metadata for a keypair. Any existing metadata is removed,
        and replaced with the supplied metadata.

        pubKey must be a hex-encoded string.
        """
        assert False, "not implemented, needs CLI call"

    def importMnemonic(self, walletname: str, passphrase: str, recoveryPhrase: str) -> requests.Response:
        logging.info(f"importing wallet: {walletname} with mnemonic: {recoveryPhrase}")

        # create recovery file
        recovery_file = os.path.join(self.wallet_home, walletname + "-recovery-file")
        with open(recovery_file, "w") as o:
            o.write(recoveryPhrase)

        # make a dummy repsonse so it looks like V1 for now
        r = Response()
        r.status_code = 200

        try:
            cmd = [VEGA_BIN, "wallet", "import", "--home", str(self.wallet_home), "--output", "json"]
            logging.info(f"cmd: {cmd}")
            cmd.extend(
                [
                    "--wallet",
                    walletname,
                    "--passphrase-file",
                    self.passphrase_file,
                    "--recovery-phrase-file",
                    recovery_file,
                ]
            )
            output = self.__call_cli(cmd)
            logging.info(f"output: {output.stdout}")
            if output.returncode != 0:
                logging.info(f"failed to import wallet with mnemonic for: {output.stderr}")
                r.status_code = 500
        finally:
            os.remove(recovery_file)
        return r

    def serviceStatus(self) -> requests.Response:
        """
        List information (excluding private keys) on all keypairs.
        """
        assert False, "not implemented in V2 API"

    def walletVersion(self) -> requests.Response:
        """
        List information (excluding private keys) on all keypairs.
        """
        assert False, "not implemented in V2 API"

    def networkDetails(self) -> requests.Response:
        """
        List information (excluding private keys) on all keypairs.
        """
        assert False, "not implemented, needs CLI call"

    def verify_data(self, input_data: str, pubkey: str, signature: str) -> requests.Response:
        """
        Verify the signature for the given input data
        """
        return "not implemented in the V2 API"

    def ensure_wallet_with_first_key(self, wname, wpass):
        """
        Given the wallet name and password, ensures that the wallet exists
        and has a single key generated, if not the wallet is created and a
        key is generated
        """
        logging.info("ensure_wallet_with_first_key")
        # if the wallet does not exist this will create it
        r = self.create(wname, wpass)
        assert r.status_code == 200, f"could not create wallet {wname}"

        r = self.login(wname, wpass)
        assert r.status_code == 200
        # get list of keypairs
        r = self.listkeys()
        assert r.status_code == 200

        keypairs = r.json()["keys"]
        if len(keypairs) == 0:
            # zero keypairs. create one.
            pubKey = self.generatekey(wpass, [])
            # print(r.json())
        else:
            # one or more keypairs. use the zeroth one.
            pubKey = keypairs[0]["pub"]
        return pubKey

import hashlib
import logging
import base64
import json
import time
import settings
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.utils import utils
from modules.walletMod import walletsMod
from modules.apiMod.apiMod import get_api
from settings import get_base_url, good_wallet_pass, proposalVoteDict, sideDict, tifDict, orderTypeDict
import vega.commands.v1.transaction_pb2 as transaction_proto
import vega.commands.v1.commands_pb2 as commands_protos
import vega.api.v1.core_pb2 as core_proto

api = get_api()


class Transaction:
    def __init__(self, wallet_name, txn_type_to_prepare="VOTE", id=None, ref=None, amount=None):
        self.pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
        # Retrieve and store key data that's required for the proof of work calculation
        self.block_height, self.block_hash, self.chain_id = networkMod.get_key_node_details()
        self.wallet_name = wallet_name
        self.public_key = utils.trader_lookup(self.wallet_name)
        self.id = id
        self.ref = ref
        self.amount = amount
        self.txn_type_to_prepare = txn_type_to_prepare

    def build_submit_to_core(self):
        self.prepare_trx()
        self.submit_transaction()
        return self.resp

    def get_nonce(self):
        # Perform proof of work calculations to get the nonce value
        self.tx_id = utils.get_new_transaction_identifier()
        logging.info(f"Transaction ID is {self.tx_id}")
        self.nonce, _ = walletsMod.proof_of_work(
            blockHash=self.block_hash,
            txID=self.tx_id,
            difficulty=self.pow_difficulty,
            hashFunction="sha3_24_rounds",
        )

    def create_vote_submission_transaction(self):
        # Create a simple transaction to be submitted to core
        # Creating a vote submission transaction for testing purposes
        self.transaction_type = "vote_submission"
        self.transaction = commands_protos.VoteSubmission(value=proposalVoteDict.get("Yes")["Val"], proposal_id=self.id)

    def create_order_submission_transaction(self):
        # Create a simple transaction to be submitted to core
        # Creating an order submission transaction for testing purposes
        market = settings.context["MarketID"]
        precision_size = marketsTrading.apply_position_precision(market, 1)
        precision_price = marketsTrading.apply_market_precision(market, 995)

        self.transaction_type = "order_submission"
        self.transaction = {
            "market_id": market,
            "price": bytes(str(precision_price), "utf-8"),
            "size": precision_size,
            "side": sideDict.get("Sell")["Val"],
            "time_in_force": tifDict.get("GTC")["Val"],
            "expires_at": 0,
            "type": orderTypeDict.get("Limit")["Val"],
            "reference": self.ref,
        }

    def create_referral_set_submission_transaction(self):
        self.transaction_type = "create_referral_set"
        self.transaction = {
            "is_team": False,
        }

    def update_referral_set_submission_transaction(self):
        self.transaction_type = "update_referral_set"
        self.transaction = {"id": self.id}

    def apply_referral_code_submission_transaction(self):
        self.transaction_type = "apply_referral_code"
        self.transaction = {"id": self.id}

    def delegation_submission_transaction(self):
        self.transaction_type = "delegate_submission"
        self.transaction = {"node_id": self.id, "amount": self.amount}

    def prepare_transaction_to_submit(self):
        if self.txn_type_to_prepare == "VOTE":
            self.create_vote_submission_transaction()
        elif self.txn_type_to_prepare == "ORDER":
            self.create_order_submission_transaction()
        elif self.txn_type_to_prepare == "CREATE_REFERRAL_SET":
            self.create_referral_set_submission_transaction()
        elif self.txn_type_to_prepare == "UPDATE_REFERRAL_SET":
            self.update_referral_set_submission_transaction()
        elif self.txn_type_to_prepare == "APPLY_REFERRAL_CODE":
            self.apply_referral_code_submission_transaction()
        elif self.txn_type_to_prepare == "DELEGATION":
            self.delegation_submission_transaction()

        self.transaction_info = {self.transaction_type: self.transaction}

        # Create the input data
        self.create_transaction_input_data()
        self.chain_id_bytes = bytes(self.chain_id, "utf-8") + b"\0"
        self.input_data_serialised = self.chain_id_bytes + self.input_data.SerializeToString()

    def create_transaction_input_data(self):
        self.input_data = transaction_proto.InputData(
            nonce=int(networkMod.make_nonce()) + 1,  # this is different from the pow nonce and must not be zero
            block_height=self.block_height,
            **self.transaction_info,
        )

    def prepare_trx(self):
        self.get_nonce()
        # Log in to wallet ready to sign transactions
        wallet_name = self.wallet_name
        pub_key = self.public_key
        wcli = walletsMod.get_wallet_client(get_base_url()["walletserver"])
        r = wcli.login(wallet_name, good_wallet_pass())
        assert r.status_code == 200

        self.prepare_transaction_to_submit()

        # Generate the signature for the input data
        base64_input_data = base64.b64encode(self.input_data_serialised).decode("ASCII")
        r = wcli.signtx(base64_input_data, pub_key)
        self.hex_signature = json.loads(r.text)["hexSignature"]

    def submit_transaction(self):
        self.resp = walletsMod.submit_transaction(
            input_data=self.input_data,
            signature=self.hex_signature,
            pub_key=self.public_key,
            tx_id=self.tx_id,
            nonce=self.nonce,
        )
        logging.info(f"Transaction submitted to core {self.resp=}")

    def deterministic_id(self):
        m = hashlib.sha3_256()
        m.update(bytes.fromhex(self.hex_signature))
        return m.digest().hex()


def get_transaction_event_blocks(txhash: list):
    blocks = []
    for hash in txhash:
        ev = utils.get_transaction_result(hash, timeout=3)
        if len(ev) > 0:
            block = int(json.loads(ev[0])["id"].split("-")[0])
            blocks.append(block)
    return blocks


def submit_transaction_to_vega_direct(transaction=None):
    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(
        tx=transaction, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC
    )

    # Submit the transaction with NO proof of work details
    resp = api.grpc_stub_trd_core.SubmitTransaction(request)
    logging.info(f"Resp is {resp}")
    return resp

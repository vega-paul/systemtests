import logging
import time
import base64
import json
from modules.networkMod import networkMod
from modules.utils import tendermint, utils
from modules.walletMod import walletsMod
from settings import get_base_url, good_wallet_pass


# def ban_party(wallet_name, id, trx_type, max_trxs):
#     retries = 10
#     try_count = 1
#     success = False
#     pool = utils.return_pool(workers=max_trxs)
#     transaction = Transaction(id=id, wallet_name=wallet_name, txn_type_to_prepare=trx_type)
#     while try_count <= retries and not success:
#         logging.info(f"Submitting trx for party {transaction.wallet_name} {try_count=}")
#         core_responses = [pool.apply_async(transaction.build_submit_to_core) for _ in range(max_trxs)]
#         trx_results = [p.get() for p in core_responses]
#         assert len(
#             trx_results) == max_trxs, f"Not all trx responses were returned from core {core_responses}"
#         if all([v.success == True for v in trx_results]):
#             if any([len(v.data) > 0 for v in trx_results]):
#                 print()
#             hash_responses = [{"txHash": v.tx_hash} for v in trx_results]
#             if check_transactions_same_block(hash_responses, no_of_trx=max_trxs):
#                 success = True
#                 banned_time = time.time()
#                 break
#         try_count += 1
#         time.sleep(0.2)
#     pool.close()
#     pool.join()
#     assert success, f"Banned scenario not reached"
#     return banned_time



class Transaction:

    def __init__(self, id, wallet_name, txn_type_to_prepare="VOTE"):

        self.pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
        # Retrieve and store key data that's required for the proof of work calculation
        self.block_height, self.block_hash, self.chain_id = networkMod.get_key_node_details()
        self.wallet_name = wallet_name
        self.public_key = utils.trader_lookup(self.wallet_name)
        self.id = id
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

    def prepare_trx(self):
        self.get_nonce()
        # Log in to wallet ready to sign transactions
        wallet_name = self.wallet_name
        pub_key = self.public_key
        wcli = walletsMod.get_wallet_client(get_base_url()["walletserver"])
        r = wcli.login(wallet_name, good_wallet_pass())
        assert r.status_code == 200

        self.input_data, self.input_data_serialised = walletsMod.prepare_transaction_to_submit(
            proposal_id=self.id,
            block_height=self.block_height,
            chain_id=self.chain_id,
            txn_type_to_prepare=self.txn_type_to_prepare,
        )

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
        return self.resp


# def check_party_is_banned_for_epoch(wallet_name, id, banned_epoch):
#     """
#     epoch comes from core node
#     trx submitted to core node
#     """
#     current_epoch = networkMod.get_api_statistics().statistics.epoch_seq
#     party = utils.trader_lookup(wallet_name)
#     c = 0
#     while current_epoch == banned_epoch:
#         t = Transaction(id, wallet_name)
#         t.build_submit_to_core()
#         if "party is banned" in t.resp.data:
#             c += 1
#             if c % 5 == 0:
#                 logging.info(f"Party {party} still banned {current_epoch=}")
#             time.sleep(0.2)
#             continue
#         else:
#             # party no longer banned -we must be in next epoch
#             current_epoch = networkMod.get_api_statistics().statistics.epoch_seq
#             logging.info(f"Party {party} no longer banned {current_epoch=}")
#             break
#
#     assert current_epoch>banned_epoch


# def check_party_is_banned_for_duration(wallet_name, id, start_time, duration, tolerance=5):
#     """
#     epoch comes from core node
#     trx submitted to core node
#     """
#     party = utils.trader_lookup(wallet_name)
#     c = 0
#     while time.time() < start_time+duration+tolerance:
#         t = Transaction(id, wallet_name)
#         t.build_submit_to_core()
#         if "party is banned" in t.resp.data:
#             c += 1
#             if c % 5 == 0:
#                 elapsed = int(time.time() - start_time)
#                 logging.info(f"Party {party} still banned {elapsed}s")
#             time.sleep(0.2)
#             continue
#         else:
#             # party no longer banned -we must have exceeded duration
#             elapsed = int(time.time() - start_time)
#             logging.info(f"Party {party} no longer banned {elapsed}s")
#             break
#
#     current_time = int(time.time())
#     expected_lift = int(start_time+duration)
#     assert current_time >expected_lift
#     logging.info(f"Party {party} ban lifted at {current_time} which is {current_time-start_time}s - duration ban was {duration}s")




def check_transactions_same_block(pool_wallet_response, no_of_trx=4):
    # To work out which scenario happened, we should bear in mind:
    # If a proposal returns a tx_hash and that hash can be found in tendermint, it was in a block.
    # If a proposal returns a tx_hash and that hash cannot be found in tendermint, it was spam_rejected (wrong reason)
    # Therefore, if we do not receive a tx_hash or it cannot be found in tendermint, we know it was spam rejected
    # (wrong reason) and can infer success/failure from that. Otherwise, we can query the exact block a transction
    # made it into, and judge which scenario we achieved.
    # Given they may be split across multiple blocks, we need to retry over a couple seconds, since the second block
    # may not have been created yet.
    now = time.time()
    while time.time() < now + 3:
        blocks = []
        for w in pool_wallet_response:
            if "txHash" in w:
                tx_hash = w["txHash"]
                if tendermint.transaction_in_block(tx_hash):
                    blocks.append(int(tendermint.return_tm_details(tx_hash)["height"]))
        if len(blocks) == 0:
            logging.info(f"Transactions not yet in block. Waiting.")
            time.sleep(0.2)
            continue
        if len(set(blocks)) > 2:
            logging.info(f"Trx spread over too many blocks. Did not achieve case: {blocks}")
            # Can return immediately. We definitely failed.
            return False
        block_1 = min(blocks)
        block_2 = max(blocks)
        if block_1 == block_2 and len(blocks) == no_of_trx:
            logging.info(f"{no_of_trx} trx in one block. Succeeded.")
            return True
        # Any other cases, try again for a moment, it may become clearer.
        logging.info(
            f"Not sure what happened yet, got these blocks {blocks} for the transactions. Sleep and try again."
        )
        time.sleep(0.2)
    return False


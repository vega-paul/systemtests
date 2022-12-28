# spam https://github.com/vegaprotocol/specs-internal/blob/master/protocol/0062-SPAM-spam_protection.md
import json
import time
from datetime import datetime
from itertools import count

import pytest

import uuid
import settings
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.walletMod import walletsMod as Wallet
from modules.marketTrad import marketsTrading
from modules.utils import utils, tendermint
from modules.vegacapsule import network

from settings import *
import logging
from decorators import timefunc
import base64
from modules.apiMod.apiMod import get_api

import vega.api.v1.core_pb2 as core_proto
import vega.commands.v1.commands_pb2 as commands_protos
import vega.commands.v1.transaction_pb2 as transaction_proto
import vega.commands.v1.signature_pb2 as signature_proto

api = get_api()


@pytest.mark.parametrize("epoch_length, ban_duration, sleep_time", [
    ('200s', 30, 2),
])
@pytest.mark.spam
@pytest.mark.network_infra
@pytest.mark.pow
def test_too_many_transactions_in_same_block_with_pow_difficulty_switched_off(context, market, epoch_length, ban_duration, sleep_time):
    """
    Linking too many transactions to the same block is detected and leads to a blocking of that account
    (if the increasing difficulty is turned off) (0072-SPPW-003)
    """


    # Create a trader to pump in the orders
    marketsTrading.traders(settings.context, count=1, deposit=True, trader_type='valid_proposer')

    spam_pow_transaction_per_block = 2
    governMod.param_change(context=settings.context, keyChange="spam.pow.numberOfTxPerBlock",
                           valChange=spam_pow_transaction_per_block)

    pow_difficulty_param_value = 0
    governMod.param_change(context=settings.context, keyChange="spam.pow.increaseDifficulty",
                           valChange=str(pow_difficulty_param_value))


    retries = 2
    try_count = 1

    success = False
    workers = []
    ban_timestamp = time.time()
    while try_count <= retries and not success:
        ban_timestamp = time.time()
        logging.info(f'Trying for the {try_count=} time.')
        pool = utils.return_pool(workers=4)
        for _ in range (0,4):
            workers.append(pool.apply_async(func=submit_transaction_to_node))
        # result = [p.get() for p in workers]
        # logging.info(f'{result=}')
        for w in workers:
            tx_hashes = w.get()
        logging.info(f'{tx_hashes=}')

        ebus_evnts = utils.scan_events(
            busEventTypeDict.get("TxErrEvent")["Name"],
            search_list=["Vote on Proposal - party is banned from sending transactions"],
            tmout=time.time() + 10,
        )
        logging.info(f'Found event: {ebus_evnts=}')

        if ebus_evnts != []:
            logging.info(
                f"{json.loads(ebus_evnts[0]).get('txErrEvent').get('errMsg') == 'Vote on Proposal - party is banned from sending transactions'=}")
            success = json.loads(ebus_evnts[0]).get('txErrEvent').get('errMsg') == 'Vote on Proposal - party is banned from sending transactions'

        if success:
            ban_timestamp = time.time()
            logging.info(f'Success is: {success} and new ban time is: {datetime.utcfromtimestamp(ban_timestamp).strftime("%Y-%m-%dT%H:%M:%SZ")}')

        try_count += 1

    assert success, f"Failed to achieve ban."

    # logging.info(f'entering poll_until_ban_expires: {poll_until_ban_expires=}')
    poll_until_ban_expires(context=settings.context, ban_duration=ban_duration, epoch_length=epoch_length, ban_timestamp=ban_timestamp, proposer=settings.context["valid_proposer"][0][0])


@pytest.mark.parametrize("epoch_length, ban_duration, sleep_time", [
    ('200s', 30, 2),
])
@pytest.mark.spam
@pytest.mark.pow
@pytest.mark.network_infra
def test_too_many_transactions_in_same_block_with_pow_difficulty_switched_on(context, market, epoch_length, ban_duration, sleep_time):
    """
    Linking too many transactions with a low difficulty level to a block is detected and leads to blocking of the account
    (if increasing difficulty is turned on) (0072-SPPW-004)
    """
    order_range = 4
    retries = 5
    # Create a trader to pump in the orders
    marketsTrading.traders(settings.context, count=1, deposit=True, trader_type='spam_trader_1')

    # Update the required network params for the test
    spam_pow_transaction_per_block = 3
    governMod.param_change(context=settings.context, keyChange="spam.pow.numberOfTxPerBlock",
                           valChange=str(spam_pow_transaction_per_block))

    pow_difficulty_param_value = 1
    governMod.param_change(context=settings.context, keyChange="spam.pow.increaseDifficulty",
                           valChange=str(pow_difficulty_param_value))

    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Log in to the spam trader's wallet ready to sign transactions
    wallet_name = settings.context["spam_trader_1"][0]
    pub_key = context["pubkeys"][wallet_name]
    wcli = Wallet.WalletClient(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200

    utils.reset_epoch(context=settings.context, epoch_len=epoch_length)

    # There is a good chance that all the orders might not be submitted / get through in the same block
    # So retry 5 times before failing test
    test_success = False
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    for count in range(retries):
        # Create a random transaction ID and calculate the nonce to reuse
        # Calculate the nonce based on exact difficulty level for this test
        tx_id_list = []
        nonce_list = []
        logging.info(f"PoW Difficulty Level is {pow_difficulty}")
        for i in range(0, order_range):
            tx_id = utils.get_new_transaction_identifier()
            tx_id_list.append(tx_id)
            logging.info(f"Transaction ID is {tx_id}")
            # Perform proof of work calculations to get the nonce value
            nonce, hash_data = Wallet.proof_of_work(blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty,
                                                    hashFunction="sha3_24_rounds", exact_nonce=True)
            nonce_list.append(nonce)

        transaction_hash = []
        order_reference = f"spam-order-{uuid.uuid4()}-"
        for i in range(order_range):
            input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(context=settings.context,
                                                                                     block_height=block_height,
                                                                                     chain_id=chain_id,
                                                                                     txn_type_to_prepare="ORDER",
                                                                                     order_ref=order_reference+str(i))

            # Generate the signature for the input data
            base64_input_data = base64.b64encode(input_data_serialised).decode('ASCII')
            r = wcli.signtx(base64_input_data, pub_key)
            hex_signature = json.loads(r.text)["hexSignature"]

            resp = Wallet.submit_transaction(input_data=input_data, signature=hex_signature,
                                             pub_key=pub_key, tx_id=tx_id_list[i],
                                             nonce=nonce_list[i])
            logging.info(f"Tran No {i} Resp code is {resp.code} Resp is {resp}")
            transaction_hash.append(str(resp.tx_hash))

        ban_timestamp = time.time()

        # Iterate and count the number of valid orders that have made to the block
        valid_orders_count = 0
        for i in range(order_range):
            order = ordersMod.Get_Order_ByRef(ref_id=order_reference+str(i), timeout=3, assert_response=False)
            logging.info(f"Order details are {order}")
            if order != {}:
                valid_orders_count += 1

        # Check if only 3 of the 4 orders from above have gone through, else try again
        if valid_orders_count != spam_pow_transaction_per_block:
            utils.wait_next_block()
            continue

        # Assert if the total number of transactions is equal to the network param
        logging.info(f'{valid_orders_count=}')
        logging.info(f'{spam_pow_transaction_per_block=}')
        assert valid_orders_count == spam_pow_transaction_per_block, f"Expected {spam_pow_transaction_per_block} orders , received {valid_orders_count} orders"
        test_success = True
        break

    if not test_success:
        assert False, f"Test failure due to test unable to submit all orders in the same block"

    poll_until_ban_expires(context=settings.context, ban_duration=ban_duration, epoch_length=epoch_length, ban_timestamp=ban_timestamp, proposer=settings.context["spam_trader_1"][0])


def poll_until_ban_expires(context, ban_duration, epoch_length, ban_timestamp, proposer):
    # get the unix time now
    now = time.time()

    # this is the ban duration that will be used to timeout
    timeout = ban_duration
    exit_timestamp = None
    # polling until the ban expires
    while time.time() <= now + timeout + 5:

        # format information for the log
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        formatted_now = datetime.utcfromtimestamp(now).strftime(fmt)
        expire_time = now + timeout
        formatted_expire_time = datetime.utcfromtimestamp(expire_time).strftime(fmt)
        formatted_ban_timestamp = datetime.utcfromtimestamp(ban_timestamp).strftime(fmt)

        # calculate elapsed time from when the ban started
        elapsed_since_ban = time.time() - ban_timestamp
        logging.info(
            f'Waiting for ban at {formatted_ban_timestamp} period started at {formatted_now} of {ban_duration} sec - elapsed {elapsed_since_ban} - to expire at {formatted_expire_time}.')

        wallet_exception = ordersMod.limit_order_submit(context,
                                                        market=context["MarketID"],
                                                        size=6,
                                                        price=1000,
                                                        side="Sell",
                                                        trader=proposer,
                                                        tforce="GTC",
                                                        confirm_order=False,
                                                        ord_ref='spam_final'
                                                        )
        logging.info(f'wallet exception is {wallet_exception=}')
        if wallet_exception != '{"error":"party is banned from sending transactions"}':
            exit_timestamp = time.time()
            logging.info(f'Exited while at elapsed {elapsed_since_ban} - with expired ban at {formatted_expire_time}.')
            break
        utils.wait_next_block()

    # log and assert that when exiting the banned loop minus when the ban started is just about the ban duration
    logging.info(
        f'{ban_duration=} - 5 < exit_timestamp - ban_timestamp = {exit_timestamp - ban_timestamp} < {ban_duration=} + 5')
    logging.info(
        f'{epoch_length=}, {ban_duration=}, ban_timestamp:{datetime.utcfromtimestamp(ban_timestamp).strftime(fmt)}, exit_timestamp:{datetime.utcfromtimestamp(exit_timestamp).strftime(fmt)}')
    assert ban_duration - 5 < exit_timestamp - ban_timestamp < ban_duration + 5, f'Ban duration not according to formula: ban_duration - 5 < exit_timestamp - ban_timestamp < ban_duration + 5'

    # Now that ban is over, check and ensure the party can successfully place transactions
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=7,
                                 price=1000,
                                 side="Sell",
                                 trader=proposer,
                                 tforce="GTC",
                                 confirm_order=True,
                                 ord_ref='order_after_ban'
                                 )

@pytest.mark.parametrize("epoch_length, ban_duration, sleep_time", [
    ('140s', 30, 2),
    ('1776s', 37, 2)
])
@pytest.mark.spam
@pytest.mark.network_infra
def test_spam_blocked_for_duration(context, epoch_length, ban_duration, sleep_time):
    """
    If 50% of a parties votes/transactions are post-block-rejected, it is blocked for 4 Epochs and unblocked afterwards again (0062-SPAM-008)
    Parties that continue spamming are blocked and eventually unblocked again (0062-SPAM-011)
    A blocked account is unblocked after the maximum of 1/48 of an Epoch or 30 seconds. (0072-SPPW-006)
    It is possible for spam transactions to fill a block (0062-SPAM-010)
    """

    # 4 proposals from same party (concurrently)
    # 2 will be blocked and 2 accepted
    # so party is blocked for the maximum of 1/48 of an Epoch or 30 seconds
    # settings.context['spam_np_proposer'] = settings.context['valid_proposer'][0]
    # settings.context = settings.context


    proposer = settings.context['spam_np_proposer'][0]
    logging.info(f'{proposer=}')
    if not governMod.network_param_equals('spam.protection.max.proposals', '2'):
        governMod.param_change(settings.context, 'spam.protection.max.proposals', '2')

    # governMod.param_change(context=context, keyChange="validators.epoch.length", valChange=epoch_length)
    utils.reset_epoch(settings.context, epoch_len=epoch_length)

    logging.info(f"Submitting multiple proposals in epoch...")
    market_profile = [
        {"proposer": proposer, "state": "Open", "proposal_exception_expected": 'Spam', 'ref': '1_possible_spam'},
        {"proposer": proposer, "state": "Open", "proposal_exception_expected": 'Spam', 'ref': '2_possible_spam'},
        {"proposer": proposer, "state": "Open", "proposal_exception_expected": 'Spam', 'ref': '3_possible_spam'},
        {"proposer": proposer, "state": "Open", "proposal_exception_expected": 'Spam', 'ref': '4_possible_spam'}]


    retries = 10
    try_count = 1
    # In this case, we need the following things to be true:
    # - A party which is not currently over their max proposals per epoch
    # - That party to submit at least one valid proposal in a block.
    # - That party to submit at least as many proposals in the same block which are deemed invalid, due to being over
    # that party's per-epoch limit
    # This will cause them to be banned for 4 epochs for submitting too many proposals in a block, which is a subtly
    # different case to the case where proposals are rejected for too many per epoch, and the party is not banned, just
    # rejected/ignored for current epoch.
    # We will attempt this as follows:
    # Submit 4 proposals. We hope they will all be in the same block, but they may not. There are several ways these
    # proposals may actually be spread, some of which will trigger the banning, and some of which will trigger the
    # normal case where proposals are simply rejected (without a txHash) because they are over the regular per-epoch
    # limit, for the rest of the current epoch.
    # Valid: Block 1: All 4 proposals. Result Banned.
    # Valid: Block 1: 1 proposal, Block 2: 3 proposals. Result: Banned.
    # Invalid: Block 1: 3 proposals, Block 2: 1 proposal. Result: Not banned (33% props invalid in block 1).
    # Invalid: Block 1: 2 proposals, Block 2: 2 proposals. Result: Not banned (spam rejections on proposals 3&4).
    # Invalid: Any case with proposals spread over 3 or 4 blocks. Result: Not banned (spam rejections on proposals 3&4).

    success = False
    ban_timestamp = None
    pool = utils.return_pool(workers=4)
    while try_count <= retries and not success:
        pool_wallet_response = utils.submit_to_pool(settings.context, governMod.just_propose_market, market_profile, pool=pool)
        assert len(pool_wallet_response) == 4, f"Not all proposal responses were returned {pool_wallet_response}"
        if scenario_achieved(pool_wallet_response):
            ban_timestamp = time.time()
            success = True
            break
        try_count += 1

        utils.pause_until_new_epoch()

    if not ban_timestamp:
        ban_timestamp = time.time()

    assert success, f"Failed to get proposals in the right blocks. See logs for more details."

    # party should be blocked for 4 epochs
    logging.info(f"Checking {proposer=} is banned from submitting proposal for the next {ban_duration} seconds")

    # get the unix time now
    now = time.time()

    # this is the ban duration that will be used to timeout
    timeout = ban_duration + 5

    while time.time() <= now + timeout:

        proposal_response = governMod.just_propose_market(settings.context, proposer, 'Open',
                                                          wallet_exception_expected=True,
                                                          proposal_exception_expected='Spam')

        if 'party is banned from submitting proposal until the earlier between' in proposal_response:
            continue
        else:
            break

    logging.info(f'ban_duration - tolerance: {ban_duration - 3}')
    logging.info(f'time.time() - ban_timestamp - 3: {time.time() - ban_timestamp}')
    logging.info(f'ban_duration + tolarance: {ban_duration + 3}')
    assert ban_duration - 3 < time.time() - ban_timestamp < ban_duration + 3, f'Ban not according to ban duration plus/minus tolerance.'


def scenario_achieved(pool_wallet_response):
    # To work out which scenario happened, we should bear in mind:
    # If a proposal returns a tx_hash and that hash can be found in tendermint, it was in a block.
    # If a proposal returns a tx_hash and that hash cannot be found in tendermint, it was spam_rejected (wrong reason)
    # Therefore, if we do not receive a tx_hash or it cannot be found in tendermint, we know it was spam rejected
    # (wrong reason) and can infer success/failure from that. Otherwise, we can query the exact block a transction
    # made it into, and judge which scenario we achieved.
    # Given they may be split across multiple blocks, we need to retry over a couple seconds, since the second block
    # may not have been created yet.
    now = time.time()
    while time.time() < now + 2:
        blocks = []
        for w in pool_wallet_response:
            if 'txHash' in w:
                tx_hash = w['txHash']
                if tendermint.transaction_in_block(tx_hash):
                    blocks.append(int(tendermint.return_tm_details(tx_hash)['height']))
        if len(blocks) == 0:
            logging.info(f"Transactions not yet in block. Waiting.")
            time.sleep(0.2)
            continue
        if len(set(blocks)) > 2:
            logging.info(f"Proposals spread over too many blocks. Did not achieve case: {blocks}")
            # Can return immediately. We definitely failed.
            return False
        if len(blocks) == 2:
            logging.info(f"Only two proposals made it into the block. Did not achieve case: {blocks}")
            return False
        block_1 = min(blocks)
        block_2 = max(blocks)
        if block_1 == block_2 and len(blocks) == 4:
            logging.info(f"Four proposals in one block. Succeeded.")
            return True
        if blocks.count(block_1) == 3:
            logging.info(f"Only 3 proposals in first block. Did not achieve case: {blocks}")
            return False
        if blocks.count(block_2) == 3:
            logging.info(f"Case achieved, 3 proposals in second block: {blocks}")
            return True
        # Any other cases, try again for a moment, it may become clearer.
        logging.info(f"Not sure what happened yet, got these blocks {blocks} for the transactions. Sleep and try again.")
        time.sleep(0.2)
    return False

def submit_transaction_to_node():
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a simple transaction to be submitted to core
    # Creating a vote submission transaction for testing purposes
    # Providing a dummy / arbitrary value for the proposal ID
    transaction_type = "vote_submission"
    transaction = commands_protos.VoteSubmission(
        value=proposalVoteDict.get("Yes")["Val"],
        proposal_id="b87b72b13c426cabb4fe929586dfd5eb3dd3b30ed0461269afc10679e2254d24"
    )

    transaction_info = {transaction_type: transaction}

    # Create a random transaction ID
    tx_id = utils.get_new_transaction_identifier()
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty,
                                            hashFunction="sha3_24_rounds")
    logging.info(f"pow input tid {tx_id}, {block_hash} {block_height} ")
    logging.info(f"PoW Data is nonce {nonce} and hash data is {hash_data.hex()}")

    # Create the input data
    input_data = transaction_proto.InputData(
        nonce=int(networkMod.make_nonce()) + 1,  # this is different from the pow nonce and must not be zero
        block_height=block_height,
        **transaction_info
    )

    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()

    # Generate a valid Signature from one of the wallets available
    wallet_name = settings.context["valid_proposer"][0][0]
    pub_key = settings.context["valid_proposer"][0][1]

    # Generate the signature for the input data
    base64_input_data = base64.b64encode(input_data_serialised).decode('ASCII')
    wcli = Wallet.WalletClient(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200
    r = wcli.signtx(base64_input_data, pub_key)
    logging.info(f"Signature is {r.text}")
    base64_signature = json.loads(r.text)["base64Signature"]
    signature = base64.b64decode(json.loads(r.text)["base64Signature"].encode())
    signature = signature.hex()
    hex_signature = json.loads(r.text)["hexSignature"]

    # Use the hex signature
    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        signature=signature_proto.Signature(
            value=hex_signature,
            algo="vega/ed25519",
            version=1,
        ),
        pub_key=pub_key,
        version=3,
        pow=transaction_proto.ProofOfWork(
            tid=tx_id.decode(),
            nonce=nonce
        ),
    )

    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(
        tx=trans, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC
    )

    # Then submit the request - currently causes an INTERNAL-ERROR which I suspect is because
    # the junk signature won't verify. This is a bug, it should return a valid SubmitTransactionReponse
    # with a reasonable error code and an error string saying what user input was wrong
    api.grpc_stub_trd_core.SubmitTransaction(request)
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

from tests.spam.spam_test import setup_spam_proposer

api = get_api()


@pytest.mark.parametrize(
    "epoch_length, ban_duration, sleep_time",
    [
        ("200s", 30, 2),
    ],
)
@pytest.mark.spam
@pytest.mark.network_infra
@pytest.mark.pow
def test_too_many_transactions_in_same_block_with_pow_difficulty_switched_off(
    context, market, epoch_length, ban_duration, sleep_time
):
    """
    Linking too many transactions to the same block is detected and leads to a blocking of that account
    (if the increasing difficulty is turned off) (0072-SPPW-003)
    After having been banned for too many votes and unbanned, with the maximum number of votes in that epoch exceeded,
    any additional votes are rejected without a new ban. (0062-SPAM-020)
    """
    spam_pow_transaction_per_block = 2
    governMod.param_change(
        context=settings.context,
        keyChange="spam.pow.numberOfTxPerBlock",
        valChange=spam_pow_transaction_per_block,
    )

    pow_difficulty_param_value = 0
    governMod.param_change(
        context=settings.context,
        keyChange="spam.pow.increaseDifficulty",
        valChange=str(pow_difficulty_param_value),
    )
    spam_max_votes = 1
    if not governMod.network_param_equals("spam.protection.max.votes", str(spam_max_votes)):
        governMod.param_change(context, "spam.protection.max.votes", str(spam_max_votes))

    # Set up 5 users as we need a new user for each retry as the same user can't achieve a ban in the same epoch
    networkMod.stakeholders(
        settings.context,
        ("spam_proposer", 5, governMod.token_threshold(type="Asset")),
        deposit=True,
        force_new=True,
    )

    utils.reset_epoch(context=settings.context, epoch_len=epoch_length)
    start_epoch = networkMod.getEpochData().epoch.seq

    retries = 5
    try_count = 0

    success = False
    workers = []
    ban_timestamp = time.time()
    while try_count <= retries and not success:
        # We need a different proposal ID every time we try to achieve a ban for a user
        context["spam_test_proposal_id"] = f"{INVALID_TEST_PROPOSAL_ID}{utils.stringRand(2)}"
        logging.info(f"Test proposal ID is {context['spam_test_proposal_id']}")
        ban_timestamp = time.time()
        logging.info(f"Trying for the {try_count=} time.")
        pool = utils.return_pool(workers=4)
        for _ in range(0, 4):
            workers.append(pool.apply_async(submit_transaction_to_node, (try_count,)))

        for w in workers:
            tx_hashes = w.get()
        logging.info(f"{tx_hashes=}")

        pool.close()
        pool.join()

        ebus_evnts = utils.scan_events(
            busEventTypeDict.get("TxErrEvent")["Name"],
            search_list=["Vote on Proposal - party is banned from sending transactions"],
            tmout=time.time() + 10,
        )
        logging.info(f"Found event: {ebus_evnts=}")

        if ebus_evnts != []:
            logging.info(
                f"{json.loads(ebus_evnts[0]).get('txErrEvent').get('errMsg') == 'Vote on Proposal - party is banned from sending transactions'=}"
            )
            success = (
                json.loads(ebus_evnts[0]).get("txErrEvent").get("errMsg")
                == "Vote on Proposal - party is banned from sending transactions"
            )

        if success:
            ban_timestamp = time.time()
            logging.info(
                f'Success is: {success} and new ban time is: {datetime.utcfromtimestamp(ban_timestamp).strftime("%Y-%m-%dT%H:%M:%SZ")}'
            )
            if not networkMod.wait_for_voting_ban_to_be_applied(
                trader_pub_key=context["spam_proposer"][try_count][1], raise_error=False
            ):
                success = False
            else:
                break

        try_count += 1
        # Wait for a couple of blocks to prevent overlap
        utils.wait_next_block(no_of_blocks=2)

    assert success, f"Failed to achieve ban."

    # Now check and ensure the user is banned to submit votes by checking the spam statistics end point
    networkMod.wait_for_voting_ban_to_be_applied(trader_pub_key=context["spam_proposer"][try_count][1])

    poll_until_ban_expires(
        context=settings.context,
        ban_duration=ban_duration,
        epoch_length=epoch_length,
        ban_timestamp=ban_timestamp,
        proposer=settings.context["spam_proposer"][try_count][0],
    )

    # Now check and ensure the user ban to submit votes has been lifted
    networkMod.wait_for_voting_ban_to_be_lifted(trader_pub_key=context["spam_proposer"][try_count][1])
    # Now that the ban has been lifted , all further votes should be rejected
    # So submit a number of votes e.g. 5 votes for the same user and ensure it gets rejected
    voter = governMod.Voter(context["spam_proposer"][try_count][0], context["spam_proposer"][try_count][1])
    for i in range(5):
        logging.info(f"Proposal ID is {context['spam_test_proposal_id']}")
        governMod.submit_vote_and_check_rejected(context, context["spam_test_proposal_id"], voter)
    # Once again check and ensure the user is not banned to submit votes by checking the spam statistics end point
    networkMod.wait_for_voting_ban_to_be_lifted(trader_pub_key=context["spam_proposer"][try_count][1])
    # Now that the vote gets rejected , make sure the user can submit transactions by placing an order
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=7,
        price=1000,
        side="Sell",
        trader=settings.context["spam_proposer"][try_count][0],
        tforce="GTC",
        confirm_order=True,
        ord_ref="order_after_ban",
    )
    # Assert and make sure we are still in the same epoch
    assert start_epoch == networkMod.getEpochData().epoch.seq, f"Epoch has rolled over during the test."


@pytest.mark.parametrize(
    "epoch_length, ban_duration, sleep_time",
    [
        ("200s", 30, 2),
    ],
)
@pytest.mark.spam
@pytest.mark.pow
@pytest.mark.network_infra
def test_too_many_transactions_in_same_block_with_pow_difficulty_switched_on(
    context, market, epoch_length, ban_duration, sleep_time
):
    """
    Linking too many transactions with a low difficulty level to a block is detected and leads to blocking of the account
    (if increasing difficulty is turned on) (0072-SPPW-004)
    """
    order_range = 4
    retries = 5
    # Create a trader to pump in the orders
    marketsTrading.traders(settings.context, count=1, deposit=True, trader_type="spam_trader_1")

    # Update the required network params for the test
    spam_pow_transaction_per_block = 3
    governMod.param_change(
        context=settings.context,
        keyChange="spam.pow.numberOfTxPerBlock",
        valChange=str(spam_pow_transaction_per_block),
    )

    pow_difficulty_param_value = 1
    governMod.param_change(
        context=settings.context,
        keyChange="spam.pow.increaseDifficulty",
        valChange=str(pow_difficulty_param_value),
    )

    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Log in to the spam trader's wallet ready to sign transactions
    wallet_name = settings.context["spam_trader_1"][0]
    pub_key = context["pubkeys"][wallet_name]
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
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
            nonce, hash_data = Wallet.proof_of_work(
                blockHash=block_hash,
                txID=tx_id,
                difficulty=pow_difficulty,
                hashFunction="sha3_24_rounds",
                exact_nonce=True,
            )
            nonce_list.append(nonce)

        transaction_hash = []
        order_reference = f"spam-order-{uuid.uuid4()}-"
        for i in range(order_range):
            input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(
                context=settings.context,
                block_height=block_height,
                chain_id=chain_id,
                txn_type_to_prepare="ORDER",
                order_ref=order_reference + str(i),
            )

            # Generate the signature for the input data
            base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
            r = wcli.signtx(base64_input_data, pub_key)
            hex_signature = json.loads(r.text)["hexSignature"]

            resp = Wallet.submit_transaction(
                input_data=input_data,
                signature=hex_signature,
                pub_key=pub_key,
                tx_id=tx_id_list[i],
                nonce=nonce_list[i],
            )
            logging.info(f"Tran No {i} Resp code is {resp.code} Resp is {resp}")
            transaction_hash.append(str(resp.tx_hash))

        ban_timestamp = time.time()

        # Iterate and count the number of valid orders that have made to the block
        valid_orders_count = 0
        for i in range(order_range):
            order = ordersMod.Get_Order_ByRef(ref_id=order_reference + str(i), timeout=3, assert_response=False)
            logging.info(f"Order details are {order}")
            if order != {}:
                valid_orders_count += 1

        # Check if only 3 of the 4 orders from above have gone through, else try again
        if valid_orders_count != spam_pow_transaction_per_block:
            # Wait for a couple of blocks to prevent overlap
            utils.wait_next_block(no_of_blocks=2)
            continue

        # Assert if the total number of transactions is equal to the network param
        logging.info(f"{valid_orders_count=}")
        logging.info(f"{spam_pow_transaction_per_block=}")
        assert (
            valid_orders_count == spam_pow_transaction_per_block
        ), f"Expected {spam_pow_transaction_per_block} orders , received {valid_orders_count} orders"
        test_success = True
        break

    if not test_success:
        assert False, f"Test failure due to test unable to submit all orders in the same block"

    poll_until_ban_expires(
        context=settings.context,
        ban_duration=ban_duration,
        epoch_length=epoch_length,
        ban_timestamp=ban_timestamp,
        proposer=settings.context["spam_trader_1"][0],
    )


@pytest.mark.parametrize("scenario", ["Increment_POW_Difficulty", "Use_Different_Historic_Block", "Use_Invalid_Block"])
@pytest.mark.spam
@pytest.mark.pow
@pytest.mark.network_infra
@pytest.mark.spam_new_tests
def test_submit_transactions_more_than_network_param_spam_pow_number_of_tx_per_block_in_same_block(
    context, market, scenario
):
    """
    For each transaction less than or equal to spam.pow.numberOfTxPerBlock in a block
    spam.pow.difficulty zeros are needed in the proof-of-work (0072-SPPW-008)
    For each spam.pow.numberOfTxPerBlock sized block of transactions greater than spam.pow.numberOfTxPerBlock
    an additional 0 is required in the proof-of-work (1 additional zero for the first batch,
    two additional for the second batch etc) (0072-SPPW-009)
    For a given block, a user is able to submit more than spam.pow.numberOfTxPerBlock transactions with only
    spam.pow.difficulty zeros by tying them to one or more historic blocks all of which
    are within spam.pow.numberOfPastBlocks blocks (0072-SPPW-010)
    Using a block older than spam.pow.numberOfPastBlocks blocks prior to the current block is detected and leads to a
    temporary banning of the account (0072-SPPW-011)
    """
    # Submit 9 orders , in batches of 3 , where for every batch
    # If scenario == Increment_POW_Difficulty, then increment the value of param spam.pow.difficulty by 1
    # If scenario == Use_Different_Historic_Block, then use a different historic block
    # If scenario == Use_Invalid_Block, then use an invalid block from the past to generate proof of work
    order_range = 9
    retries = 5
    # Create a trader to pump in the orders
    marketsTrading.traders(settings.context, count=1, deposit=True, trader_type="spam_trader_1")

    # Wait for a fresh new epoch to start the test, else may get unpredictable results due to overlap with other tests
    utils.pause_until_new_epoch()

    # Update the required network params for the test
    spam_pow_transaction_per_block = 3
    if not governMod.network_param_equals("spam.pow.numberOfTxPerBlock", str(spam_pow_transaction_per_block)):
        governMod.param_change(
            context=settings.context,
            keyChange="spam.pow.numberOfTxPerBlock",
            valChange=str(spam_pow_transaction_per_block),
        )

    pow_difficulty_param_value = 0
    if not governMod.network_param_equals("spam.pow.increaseDifficulty", str(pow_difficulty_param_value)):
        governMod.param_change(
            context=settings.context,
            keyChange="spam.pow.increaseDifficulty",
            valChange=str(pow_difficulty_param_value),
        )

    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    spam_pow_no_of_past_blocks = 10
    if scenario == "Use_Invalid_Block":
        original_past_blocks_param_value = int(networkMod.return_network_param("spam.pow.numberOfPastBlocks"))
        if not governMod.network_param_equals("spam.pow.numberOfPastBlocks", str(spam_pow_no_of_past_blocks)):
            governMod.param_change(
                context=settings.context,
                keyChange="spam.pow.numberOfPastBlocks",
                valChange=str(spam_pow_no_of_past_blocks),
            )
        # Now that the parameter spam_pow_no_of_past_blocks has been changed , wait for the number of blocks to elapse
        # This is important to wait untill all the past blocks are flushed out
        utils.pause_for_n_blocks(original_past_blocks_param_value + 5)
        block_height, block_hash, chain_id = networkMod.get_key_node_details()
        utils.pause_for_n_blocks(spam_pow_no_of_past_blocks + 5)

    # Log in to the spam trader's wallet ready to sign transactions
    wallet_name = settings.context["spam_trader_1"][0]
    pub_key = context["pubkeys"][wallet_name]
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200

    # There is a good chance that all the orders might not be submitted / get through in the same block
    # So retry 5 times before failing test
    test_success = False
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    for count in range(retries):
        # Create a random transaction ID and calculate the nonce to reuse
        # Calculate the nonce based on exact difficulty level for this test
        tx_id_list = []
        nonce_list = []
        block_height_list = []
        logging.info(f"PoW Difficulty Level is {pow_difficulty}")
        for i in range(0, order_range):
            # Increment the value of the network param spam.pow.difficulty for every 3 transactions
            if i % spam_pow_transaction_per_block == 0:
                if scenario == "Increment_POW_Difficulty":
                    pow_difficulty += 1
                elif scenario == "Use_Different_Historic_Block":
                    utils.pause_for_n_blocks(n_blocks=2)
                    (
                        block_height,
                        block_hash,
                        chain_id,
                    ) = networkMod.get_key_node_details()
                    utils.pause_for_n_blocks(n_blocks=2)
            tx_id = utils.get_new_transaction_identifier()
            tx_id_list.append(tx_id)
            logging.info(f"Transaction ID is {tx_id}")
            # Perform proof of work calculations to get the nonce value
            nonce, hash_data = Wallet.proof_of_work(
                blockHash=block_hash,
                txID=tx_id,
                difficulty=pow_difficulty,
                hashFunction="sha3_24_rounds",
                exact_nonce=True,
            )
            assert (
                Wallet.count_zeros(hash_data) == pow_difficulty
            ), f"Count of zeros for PoW don't match, found {Wallet.count_zeros(hash_data)}, expected {pow_difficulty}"
            nonce_list.append(nonce)
            block_height_list.append(block_height)

        transaction_hash = []
        input_data_list = []
        hex_signature_list = []
        order_reference = f"{scenario}-{uuid.uuid4()}-"
        for i in range(order_range):
            input_data, input_data_serialised = Wallet.prepare_transaction_to_submit(
                context=settings.context,
                block_height=block_height_list[i],
                chain_id=chain_id,
                txn_type_to_prepare="ORDER",
                order_ref=order_reference + str(i),
            )
            input_data_list.append(input_data)

            # Generate the signature for the input data
            base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
            r = wcli.signtx(base64_input_data, pub_key)
            hex_signature = json.loads(r.text)["hexSignature"]
            hex_signature_list.append(hex_signature)

        for i in range(order_range):
            resp = Wallet.submit_transaction(
                input_data=input_data_list[i],
                signature=hex_signature_list[i],
                pub_key=pub_key,
                tx_id=tx_id_list[i],
                nonce=nonce_list[i],
            )
            logging.info(f"Iteration {count} Tran No {i} Resp code is {resp.code} Resp is {resp}")
            transaction_hash.append(str(resp.tx_hash))

        ban_timestamp = time.time()

        # Iterate and count the number of valid orders that have made to the block
        valid_orders_count = 0
        for i in range(order_range):
            order = ordersMod.Get_Order_ByRef(ref_id=order_reference + str(i), timeout=3, assert_response=False)
            txn_block = tendermint.transaction_in_block(str(transaction_hash[i]), return_block_height=True)
            if i == 0:
                txn_block_to_check = txn_block
            logging.info(f"Order details in block {txn_block} are {order}")
            if order != {} and txn_block_to_check == txn_block:
                valid_orders_count += 1

        if scenario == "Use_Invalid_Block":
            # Check if none of the orders from above have gone through, else try again
            if valid_orders_count != 0:
                block_height, block_hash, chain_id = networkMod.get_key_node_details()
                # Wait for a couple of blocks for the above block to become stale
                utils.pause_for_n_blocks(spam_pow_no_of_past_blocks + 2)
                continue
            else:
                # None of the order have gone through which is what we expect and the party should NOT be banned
                ordersMod.limit_order_submit(
                    context,
                    market=context["MarketID"],
                    size=7,
                    price=1000,
                    side="Sell",
                    trader=settings.context["spam_trader_1"][0],
                    tforce="GTC",
                    confirm_order=True,
                    ord_ref="order_after_ban",
                )
                test_success = True
                break
        else:
            # Check if all the orders from above have gone through, else try again
            if valid_orders_count != spam_pow_transaction_per_block * 3:
                logging.info(f"Managed to get in only {valid_orders_count} orders, try again !!!")
                pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
                # Wait for a couple of blocks to prevent overlap
                utils.wait_next_block(no_of_blocks=5)
                continue

        # Assert if the total number of transactions is equal to the network param * 3 as we are placing 3 batches
        # with the value of
        logging.info(f"{valid_orders_count=}")
        logging.info(f"{spam_pow_transaction_per_block=}")
        assert (
            valid_orders_count == spam_pow_transaction_per_block * 3
        ), f"Expected {spam_pow_transaction_per_block} orders , received {valid_orders_count} orders"
        test_success = True
        break

    if not test_success:
        assert False, f"Test failure due to test unable to submit all orders in the same block"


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
            f"Waiting for ban at {formatted_ban_timestamp} period started at {formatted_now} of {ban_duration} sec - elapsed {elapsed_since_ban} - to expire at {formatted_expire_time}."
        )

        wallet_exception = ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=6,
            price=1000,
            side="Sell",
            trader=proposer,
            tforce="GTC",
            confirm_order=False,
            ord_ref="spam_final",
        )
        logging.info(f"wallet exception is {wallet_exception=}")
        if "party is banned from submitting all transactions until" not in wallet_exception:
            exit_timestamp = time.time()
            logging.info(f"Exited while at elapsed {elapsed_since_ban} - with expired ban at {formatted_expire_time}.")
            break
        utils.wait_next_block()

    # log and assert that when exiting the banned loop minus when the ban started is just about the ban duration
    logging.info(
        f"{ban_duration=} - 5 < exit_timestamp - ban_timestamp = {exit_timestamp - ban_timestamp} < {ban_duration=} + 5"
    )
    logging.info(
        f"{epoch_length=}, {ban_duration=}, ban_timestamp:{datetime.utcfromtimestamp(ban_timestamp).strftime(fmt)}, exit_timestamp:{datetime.utcfromtimestamp(exit_timestamp).strftime(fmt)}"
    )
    assert (
        ban_duration - 5 < exit_timestamp - ban_timestamp < ban_duration + 5
    ), f"Ban duration not according to formula: ban_duration - 5 < exit_timestamp - ban_timestamp < ban_duration + 5"

    # Now that ban is over, check and ensure the party can successfully place transactions
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=7,
        price=1000,
        side="Sell",
        trader=proposer,
        tforce="GTC",
        confirm_order=True,
        ord_ref="order_after_ban",
    )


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
            if "txHash" in w:
                tx_hash = w["txHash"]
                if tendermint.transaction_in_block(tx_hash):
                    blocks.append(int(tendermint.return_tm_details(tx_hash)["height"]))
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
        logging.info(
            f"Not sure what happened yet, got these blocks {blocks} for the transactions. Sleep and try again."
        )
        time.sleep(0.2)
    return False


def submit_transaction_to_node(trader_index=0):
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a simple transaction to be submitted to core
    # Creating a vote submission transaction for testing purposes
    # Providing a dummy / arbitrary value for the proposal ID
    transaction_type = "vote_submission"
    context = settings.get_context()
    logging.info(f"Proposal ID inside submit txn is {context['spam_test_proposal_id']}")
    transaction = commands_protos.VoteSubmission(
        value=proposalVoteDict.get("Yes")["Val"],
        proposal_id=context["spam_test_proposal_id"],
    )

    transaction_info = {transaction_type: transaction}

    # Create a random transaction ID
    tx_id = utils.get_new_transaction_identifier()
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash,
        txID=tx_id,
        difficulty=pow_difficulty,
        hashFunction="sha3_24_rounds",
    )
    logging.info(f"pow input tid {tx_id}, {block_hash} {block_height} ")
    logging.info(f"PoW Data is nonce {nonce} and hash data is {hash_data.hex()}")

    # Create the input data
    input_data = transaction_proto.InputData(
        nonce=int(networkMod.make_nonce()) + 1,  # this is different from the pow nonce and must not be zero
        block_height=block_height,
        **transaction_info,
    )

    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()

    # Generate a valid Signature from one of the wallets available
    wallet_name = settings.context["spam_proposer"][trader_index][0]
    pub_key = settings.context["spam_proposer"][trader_index][1]

    # Generate the signature for the input data
    base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
    wcli = Wallet.get_wallet_client(get_base_url()["walletserver"])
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
        pow=transaction_proto.ProofOfWork(tid=tx_id.decode(), nonce=nonce),
    )

    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(tx=trans, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC)
    api.grpc_stub_trd_core.SubmitTransaction(request)

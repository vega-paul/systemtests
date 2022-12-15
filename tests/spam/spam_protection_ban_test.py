import json
import time
from datetime import datetime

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
# spam https://github.com/vegaprotocol/specs-internal/blob/master/protocol/0062-SPAM-spam_protection.md




@pytest.fixture(scope="module", autouse=True)
@timefunc
def setup_spam_proposer():
    networkMod.stakeholders(settings.context, ('spam_proposer', 1, governMod.token_threshold(type='Asset')),
                            deposit=True)

    utils.reset_epoch(settings.context, epoch_len='5s')
    if not governMod.network_param_equals('spam.protection.proposal.min.tokens',
                                         settings.context[network_params]['spam.protection.proposal.min.tokens']):
        governMod.param_change(settings.context, 'spam.protection.proposal.min.tokens',
                               settings.context[network_params]['spam.protection.proposal.min.tokens'])
    if not governMod.network_param_equals('spam.protection.voting.min.tokens',
                                         settings.context[network_params]['spam.protection.voting.min.tokens']):
        governMod.param_change(settings.context, 'spam.protection.voting.min.tokens',
                               settings.context[network_params]['spam.protection.voting.min.tokens'])

    settings.context['spam_np_proposer'] = settings.context['spam_proposer'][0]
    settings.context = settings.context


@pytest.fixture(autouse=True)
def restart_network():
    yield
    network.Network.reset_network()


@pytest.mark.parametrize("epoch_length, ban_duration, sleep_time", [
    ('5s', 30, 2),
    ('1776s', 37, 2)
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
    marketsTrading.traders(settings.context, count=1, deposit=False, trader_type='spam_trader_1')

    spam_pow_transaction_per_block = 3
    governMod.param_change(context=settings.context, keyChange="spam.pow.numberOfTxPerBlock",
                           valChange=str(spam_pow_transaction_per_block))


    pow_difficulty_param_value = 0
    governMod.param_change(context=settings.context, keyChange="spam.pow.increaseDifficulty",
                           valChange=str(pow_difficulty_param_value))

    # Pump in the orders
    order_profile_dict = [
        {"market": context["MarketID"], 'size': 1, 'price': 995, 'side': 'Sell',
         'trader': context["spam_trader_1"][0],
         'tforce': 'GTC', 'confirm_order': False, 'confirm_status': False},
        {"market": context["MarketID"], 'size': 2, 'price': 996, 'side': 'Sell',
         'trader': context["spam_trader_1"][0],
         'tforce': 'GTC', 'confirm_order': False, 'confirm_status': False},
        {"market": context["MarketID"], 'size': 3, 'price': 997, 'side': 'Sell',
         'trader': context["spam_trader_1"][0],
         'tforce': 'GTC', 'confirm_order': False, 'confirm_status': False},
        {"market": context["MarketID"], 'size': 4, 'price': 998, 'side': 'Sell',
         'trader': context["spam_trader_1"][0],
         'tforce': 'GTC', 'confirm_order': False, 'confirm_status': False},
    ]

    utils.reset_epoch(context=settings.context, epoch_len=epoch_length)

    retries = 10
    try_count = 1

    success = False
    pool = utils.return_pool(workers=4)
    while try_count <= retries and not success:
        order_list = utils.submit_to_pool(settings.context, ordersMod.limit_order_submit, order_profile_dict, pool=pool)
        valid_orders_count = 0
        for i in range(0, len(order_list)):
            order = ordersMod.Get_Order_ByRef(ref_id=order_list[i][0], timeout=3, assert_response=False)
            logging.info(f"Order details are {order}")
            if order != {}:
                valid_orders_count += 1
        if valid_orders_count == spam_pow_transaction_per_block:
            success = True
            ban_timestamp = time.time()
            break
        try_count += 1

    assert success, f"Failed to get orders in the right blocks. See logs for more details."

    # Assert if the total number of transactions is equal to the network param
    assert valid_orders_count == spam_pow_transaction_per_block, f"Expected {spam_pow_transaction_per_block} orders , received {valid_orders_count} orders"

    poll_until_ban_expires(context=settings.context, ban_duration=ban_duration, epoch_length=epoch_length, ban_timestamp=ban_timestamp)


@pytest.mark.parametrize("epoch_length, ban_duration, sleep_time", [
    ('5s', 30, 2),
    ('1776s', 37, 2)
])
@pytest.mark.spam
@pytest.mark.pow
@pytest.mark.network_infra
def test_too_many_transactions_in_same_block_with_pow_difficulty_switched_on(context, market, epoch_length, ban_duration, sleep_time):
    """
    Linking too many transactions with a low difficulty level to a block is detected and leads to blocking of the account
    (if increasing difficulty is turned on) (0072-SPPW-004)
    """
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
    wallet_name = context["spam_trader_1"][0]
    pub_key = context["pubkeys"][wallet_name]
    wcli = Wallet.WalletClient(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200

    utils.reset_epoch(context=settings.context, epoch_len=epoch_length)

    # There is a good chance that all the orders might not be submitted / get through in the same block
    # So retry 5 times before failing test
    test_success = False
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    for count in range(5):
        # Create a random transaction ID and calculate the nonce to reuse
        # Calculate the nonce based on exact difficulty level for this test
        tx_id_list = []
        nonce_list = []
        logging.info(f"PoW Difficulty Level is {pow_difficulty}")
        for i in range(0, 4):
            tx_id = utils.get_new_transaction_identifier()
            tx_id_list.append(tx_id)
            logging.info(f"Transaction ID is {tx_id}")
            # Perform proof of work calculations to get the nonce value
            nonce, hash_data = Wallet.proof_of_work(blockHash=block_hash, txID=tx_id, difficulty=pow_difficulty,
                                                    hashFunction="sha3_24_rounds", exact_nonce=True)
            nonce_list.append(nonce)

        transaction_hash = []
        order_reference = f"{uuid.uuid4()}-"
        for i in range(4):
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
        for i in range(4):
            order = ordersMod.Get_Order_ByRef(ref_id=order_reference+str(i), timeout=3, assert_response=False)
            logging.info(f"Order details are {order}")
            if order != {}:
                valid_orders_count += 1

        # Check if only 3 of the 4 orders from above have gone through, else try again
        if valid_orders_count != spam_pow_transaction_per_block:
            continue

        # Assert if the total number of transactions is equal to the network param
        assert valid_orders_count == spam_pow_transaction_per_block, f"Expected {spam_pow_transaction_per_block} orders , received {valid_orders_count} orders"
        test_success = True
        break

    if not test_success:
        assert False, f"Test failure due to test unable to submit all orders in the same block"

    poll_until_ban_expires(context=settings.context, ban_duration=ban_duration, epoch_length=epoch_length, ban_timestamp=ban_timestamp)


def poll_until_ban_expires(context, ban_duration, epoch_length, ban_timestamp):
    # get the unix time now
    now = time.time()

    # this is the ban duration that will be used to timeout
    timeout = ban_duration

    # polling until the ban expires
    while time.time() <= now + timeout:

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
                                                        trader=context["spam_trader_1"][0],
                                                        tforce="GTC",
                                                        confirm_order=False
                                                        )
        if wallet_exception != '{"error":"party is banned from sending transactions"}':
            exit_timestamp = time.time()
            logging.info(f'wallet exception is {wallet_exception=}')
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
                                 trader=context["spam_trader_1"][0],
                                 tforce="GTC",
                                 confirm_order=True
                                 )



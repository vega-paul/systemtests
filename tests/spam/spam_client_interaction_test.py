import logging
import time

import pytest

import settings
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils, tendermint
from modules.walletMod import walletsMod

max_block_retries = 10
spam_break_rules_msg = "the transaction per block limit has been reached"


@pytest.fixture(autouse=True)
def client_interaction_setup(market, traders):
    # start the tx per block at default
    reset_spam_pow_numberofTxPerBlock()
    yield
    reset_spam_pow_numberofTxPerBlock()


def reset_spam_pow_numberofTxPerBlock():
    governMod.param_change(settings.context, keyChange="spam.pow.numberOfTxPerBlock", valChange=10)


def set_spam_pow_numberofTxPerBlock(value):
    proposal = governMod.param_change(settings.context, keyChange="spam.pow.numberOfTxPerBlock", valChange=value)
    # determine block for above NP
    return int(proposal.state_block)


def set_spam_pow_difficulty(value):
    proposal = governMod.param_change(settings.context, keyChange="spam.pow.difficulty", valChange=value)
    # determine block for above NP
    return int(proposal.state_block)


def get_spam_pow_difficulty():
    return int(networkMod.return_network_param("spam.pow.difficulty"))


def get_spam_pow_numberOfTxPerBlock():
    return int(networkMod.return_network_param("spam.pow.numberOfTxPerBlock"))


def set_spam_pow_increase_difficulty(value):
    proposal = governMod.param_change(settings.context, keyChange="spam.pow.increaseDifficulty", valChange=value)
    # determine block for above NP
    return int(proposal.state_block)


def set_spam_pow_numberOfPastBlocks(value):
    proposal = governMod.param_change(settings.context, keyChange="spam.pow.numberOfPastBlocks", valChange=value)
    # determine block for above NP
    return int(proposal.state_block)


def set_wallet_v2(context):
    settings.context["use_wallet_v1"] = False


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_decreased_max_trx_not_sent():
    """
    The parameter spam.pow.numberofTxPerBlock is decreased. Verify that:
    The new parameter is communicated to and adapted/used by the wallet, i.e., if a user has too many transactions according
    to the new parameter, the wallet does not submit the excess transactions and returns an appropriate error message OR
    delays sending the transactions. (0011-NP-CLIE-001)
    """
    set_spam_pow_numberofTxPerBlock(3)
    set_spam_pow_increase_difficulty(0)
    height_register, hash_responses, wallet_warnings, trx_block_register = submit_trxs(
        number_trxs_to_send=5, max_trx=3, async_trx=False
    )
    assert len(wallet_warnings) == 2
    assert all("the transaction per block limit has been reached" in ww for ww in wallet_warnings)
    assert len(hash_responses) == 3


@pytest.mark.full
@pytest.mark.spam_wallet
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/7716")
def test_spam_pow_wallet_submits_excess_with_higher_pow_difficulty():
    """
    The parameter spam.pow.numberofTxPerBlock is decreased.
    The new parameter is communicated to and adapted/used by the wallet, i.e., if a user has too many transactions according
    to the new parameter, AND if the parameter spam.pow.increaseDifficulty is set to 1, the wallet submits the excess
    transactions by submitting a PoW of higher difficulty. (0011-NP-CLIE-002)
    """
    set_spam_pow_difficulty(4)
    base_pow_diff = get_spam_pow_difficulty()
    set_spam_pow_increase_difficulty(1)
    set_spam_pow_numberofTxPerBlock(2)
    to_send = 4
    max_trxs = 2
    height_register, hash_responses, wallet_warnings, _ = submit_trxs(
        number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
    )
    assert len(wallet_warnings) == 0
    assert len(hash_responses) == to_send
    max_trx_set = height_register[:max_trxs]
    excess_trxs = height_register[max_trxs:]
    logging.info(f"{max_trx_set=}")
    logging.info(f"{excess_trxs=}")
    assert all(
        x[1] >= base_pow_diff for x in max_trx_set
    ), f"Found trx pow difficulty < base_difficulty in 1st batch {max_trx_set}"
    assert all(
        x[1] >= base_pow_diff + 1 for x in excess_trxs
    ), f"Found trx pow difficulty < base_difficulty+1 in excess {excess_trxs}"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_multi_height_tied_block_increase_max():
    """
    The parameter spam.pow.numberOfTxPerBlock is increased. Verify that:
    This is communicated to the wallet, and the wallet uses the new parameter for each transaction tied to a block with a height higher than the one in which the change happened.
    This means that a wallet, for each transaction tied to a block with a height lower than the one in which the change happened will honour the previous limit. (0011-NP-CLIE-003)
    This means that a wallet, for each transaction tied to a block with a height higher than the one in which the change happened will honour the new limit. (0011-NP-CLIE-004)
    """

    # process trx set in first tied block
    set_spam_pow_numberofTxPerBlock(1)
    set_spam_pow_increase_difficulty(0)
    to_send = 3
    max_trxs = 1
    height_register, hash_responses, wallet_warnings, trx_block_register = submit_trxs(
        number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
    )
    assert len(wallet_warnings) == to_send - max_trxs
    assert len(hash_responses) == max_trxs

    # process trx set in second tied block
    max_trxs = 3
    np_block_height = set_spam_pow_numberofTxPerBlock(max_trxs)
    logging.info(
        f"set_spam_pow_numberofTxPerBlock increased to 3 now - next batch all expected to be accepted in 1 block and tied to 1 block"
    )
    trx_honoured = False
    now = time.time()
    while time.time() < now + 20:
        height_register, hash_responses, wallet_warnings, _ = submit_trxs(
            number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
        )
        trx_tied_block = int(height_register[0][2])
        # loop until transaction tied to blocks greater that np block
        # should honour the new np value i.e. 3
        if trx_tied_block > np_block_height:
            trx_honoured = True
            break

    logging.info(f"left loop {get_spam_pow_numberOfTxPerBlock()}")
    assert trx_honoured, f"Timed out searching for trx with tied block > NP trx block"

    # Ensure above trx tied to a block with a height higher than the one in which the change happened will honour the new limit
    assert len(wallet_warnings) == 0
    assert len(hash_responses) == to_send


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_difficulty_increased():
    """
    The parameter spam.pow.difficulty is increased. Verify that:
    This is communicated to the wallet, and the wallet uses the new parameter for each transaction tied to a block with a
    height higher than the one in which the change happened. (0011-NP-CLIE-005)
    """

    to_send = 4
    max_trxs = 2
    set_spam_pow_increase_difficulty(1)
    set_spam_pow_numberofTxPerBlock(max_trxs)
    np_block_height = set_spam_pow_difficulty(2)
    increase_pow_diff = get_spam_pow_difficulty()

    retry = 0
    retry_max = 5
    base_pow_diff = increase_pow_diff
    trx_honoured = False
    while retry <= retry_max and not trx_honoured:
        retry = +1
        # increase base difficulty each retry
        base_pow_diff += 1
        np_block_height = set_spam_pow_difficulty(base_pow_diff)
        logging.info(f"Retry #{retry} Increase base difficulty to {base_pow_diff}")
        now = time.time()
        while now + 20 > time.time():
            height_register, hash_responses, wallet_warnings, _ = submit_trxs(
                number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
            )
            trx_tied_block = int(height_register[0][2])
            # loop until transaction tied to blocks greater that np block
            # should honour the new np value i.e. 10
            if trx_tied_block > np_block_height:
                trx_honoured = True
                break

    assert trx_honoured, f"Timed out searching for trx with tied block > NP base diff block"

    max_trx_set = height_register[:max_trxs]
    excess_trxs = height_register[max_trxs:]
    logging.info(f"{max_trx_set=}")
    logging.info(f"{excess_trxs=}")
    assert all(
        x[1] >= base_pow_diff for x in max_trx_set
    ), f"Found trx pow difficulty < base_difficulty in 1st batch {max_trx_set}"
    assert all(
        x[1] >= base_pow_diff + 1 for x in excess_trxs
    ), f"Found trx pow difficulty < base_difficulty+1 in excess {excess_trxs}"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_difficulty_decreased():
    """
    The parameter spam.pow.difficulty is decreased. Verify that
    This is communicated to the wallet, and the wallet uses these new parameters for each transaction tied to a block with
    a height higher than the one in which the change happened. (0011-NP-CLIE-006)
    """

    to_send = 4
    max_trxs = 2
    set_spam_pow_increase_difficulty(1)
    set_spam_pow_numberofTxPerBlock(max_trxs)
    np_block_height = set_spam_pow_difficulty(6)
    pow_diff = get_spam_pow_difficulty()

    retry = 0
    retry_max = 5
    trx_honoured = False
    base_pow_diff = pow_diff
    while retry <= retry_max and not trx_honoured:
        retry = +1
        # decrease base difficulty each retry
        base_pow_diff -= 1
        np_block_height = set_spam_pow_difficulty(base_pow_diff)
        logging.info(f"Retry #{retry} Decrease base difficulty to {base_pow_diff}")
        now = time.time()
        while now + 20 > time.time():
            height_register, hash_responses, wallet_warnings, _ = submit_trxs(
                number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
            )
            trx_tied_block = int(height_register[0][2])
            # loop until transaction tied to blocks greater that np block
            # should honour the new np value i.e. 10
            if trx_tied_block > np_block_height:
                trx_honoured = True
                break

    assert trx_honoured, f"Timed out searching for trx with tied block > NP base diff block"

    max_trx_set = height_register[:max_trxs]
    excess_trxs = height_register[max_trxs:]
    logging.info(f"{max_trx_set=}")
    logging.info(f"{excess_trxs=}")
    assert all(
        x[1] >= base_pow_diff for x in max_trx_set
    ), f"Found trx pow difficulty < base_difficulty in 1st batch {max_trx_set}"
    assert all(
        x[1] >= base_pow_diff + 1 for x in excess_trxs
    ), f"Found trx pow difficulty < base_difficulty+1 in excess {excess_trxs}"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_increase_difficulty_set_one():
    """
    The parameter spam.pow.increaseDifficulty is changed from 0 to 1. Verify that
    This is communicated to the wallet, and wallet uses the new parameter for each transaction tied to a block with a height
    higher than the one in which the change happened. This requires the wallet to be subjected to a difficulty increase due
    to too many messages (0011-NP-CLIE-007)
    """
    to_send = 6
    max_trxs = 3
    set_spam_pow_increase_difficulty(0)
    set_spam_pow_numberofTxPerBlock(max_trxs)
    set_spam_pow_difficulty(1)
    pow_diff = get_spam_pow_difficulty()

    retry = 0
    retry_max = 10
    trx_honoured = False
    while retry <= retry_max and not trx_honoured:
        retry = +1
        # decrease base difficulty each retry
        base_pow_diff = pow_diff - retry
        np_block_height = set_spam_pow_increase_difficulty(1)
        logging.info(f"Retry #{retry} Increase base difficulty to {base_pow_diff}")
        now = time.time()
        while now + 20 > time.time():
            height_register, hash_responses, wallet_warnings, _ = submit_trxs(
                number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
            )
            trx_tied_block = int(height_register[0][2])
            # loop until transaction tied to blocks greater that np block
            # should honour the new np value i.e. 10
            if trx_tied_block > np_block_height:
                trx_honoured = True
                break

    assert trx_honoured, f"Timed out searching for trx with tied block > NP base diff block"

    max_trx_set = height_register[:max_trxs]
    excess_trxs = height_register[max_trxs:]
    logging.info(f"{max_trx_set=}")
    logging.info(f"{excess_trxs=}")
    assert all(
        x[1] >= base_pow_diff for x in max_trx_set
    ), f"Found trx pow difficulty < base_difficulty in 1st batch {max_trx_set}"
    assert all(
        x[1] >= base_pow_diff + 1 for x in excess_trxs
    ), f"Found trx pow difficulty < base_difficulty+1 in excess {excess_trxs}"


@pytest.mark.full
@pytest.mark.spam_wallet
def test_spam_pow_decrease_difficulty_set_to_zero():
    """
    The parameter spam.pow.decreaseDifficulty is changed from 1 to 0. Verify that
    This is communicated to the wallet, and wallet uses the new parameter for each transaction tied to a block with a
    height higher than the one in which the change happened. The wallet should submit no more than spam.pow.numberofTxPerBlock
    number of transactions when tied to a block higher than the one in which the change happened. In case of excess
    transactions (i.e. greater than spam.pow.numberofTxPerBlock), transactions should not be sent and returns an
    appropriate error message OR reprocesses the transactions. (0011-NP-CLIE-008)
    """
    to_send = 4
    max_trxs = 3
    set_spam_pow_increase_difficulty(1)
    set_spam_pow_numberofTxPerBlock(max_trxs)
    set_spam_pow_difficulty(4)
    pow_diff = get_spam_pow_difficulty()

    retry = 0
    retry_max = 5
    trx_honoured = False
    while retry <= retry_max and not trx_honoured:
        retry = +1
        # decrease base difficulty each retry
        base_pow_diff = pow_diff - retry
        np_block_height = set_spam_pow_increase_difficulty(0)
        logging.info(f"Retry #{retry} spam.pow.increaseDifficulty=0")
        now = time.time()
        while now + 20 > time.time():
            height_register, hash_responses, wallet_warnings, _ = submit_trxs(
                number_trxs_to_send=to_send, max_trx=max_trxs, async_trx=False
            )
            trx_tied_block = int(height_register[0][2])
            # loop until transaction tied to blocks greater that np block
            # should honour the new np value i.e. 10
            if trx_tied_block > np_block_height:
                trx_honoured = True
                break

    assert trx_honoured, f"Timed out searching for trx with tied block > NP base diff block"
    assert len(wallet_warnings) == 1, "Expected 1 trx rejected warning msg"
    assert all("the transaction per block limit has been reached" in ww for ww in wallet_warnings)
    assert len(height_register) == 3, "Expected 3 accepted trxs"


def submit_trxs(number_trxs_to_send, max_trx=None, multi_block=None, async_trx=True):
    logging.info(f"Submitting trxs {number_trxs_to_send=}")
    market = settings.context["MarketID"]
    tr1 = settings.context["traders"][1]
    met_block_reqs = False
    try_count = 0
    order_profile = [
        {
            "market": market,
            "size": 5,
            "price": 1000,
            "side": "Buy",
            "trader": tr1,
            "tforce": "GTC",
            "confirm_order": False,
        }
    ]

    while try_count <= max_block_retries and not met_block_reqs:
        logging.info(f"retry submit trx {get_spam_pow_numberOfTxPerBlock()}")
        try_count += 1
        if async_trx:
            logging.info(f"Submitting a batch of orders in via a work pool #{try_count}")
            trx_wallet_responses = ordersMod.submit_limit_orders_to_pool(order_profile, duplicate=number_trxs_to_send)
        else:
            trx_wallet_responses = []
            logging.info(f"Submitting a batch of orders serially #{try_count}")
            for t in range(number_trxs_to_send):
                trx_wallet_responses.append(
                    ordersMod.limit_order_submit(
                        settings.context,
                        market=market,
                        price=1000,
                        side="Buy",
                        trader=tr1,
                        tforce="GTC",
                        confirm_order=False,
                    )
                )
        return_args = parse_wallet_responses(trx_wallet_responses, max_trx, multi_block)
        if return_args["success"]:
            break
        logging.info(f"Pausing for 2 blocks... #{try_count}")
        utils.pause_for_n_blocks(2)
    assert return_args["success"]
    heights_register = return_args["heights_register"]
    hash_responses = return_args["hash_responses"]
    wallet_warnings = return_args["wallet_warnings"]
    trx_block_register = return_args["trx_block_register"]
    logging.info(f"Blocked Trxs {len(heights_register)=} {len(hash_responses)=} {len(wallet_warnings)=}")

    return heights_register, hash_responses, wallet_warnings, trx_block_register


def confirm_excess_sent_at_higher_difficulty(wallet_responses, normal_difficulty, higher_difficulty):
    # calc difficulties for each trx

    for wr in wallet_responses:
        input_data = wr[""]
        tx_id = wr[""]
        nonce = wr[""]
        block_height, leading_zeros = walletsMod.get_difficulty_level_used_in_transaction(
            input_data=None, tx_ix=None, nonce=None
        )


def parse_wallet_responses(trx_wallet_responses, max_trx=None, multi_block=None, all_tied=True):
    """
    Parse the wallet responses - build registers and establish success
    """
    logging.info(f"parse_wallet_responses {get_spam_pow_numberOfTxPerBlock()}")
    success = False
    now = time.time()
    while time.time() < now + 120:
        trx_block_register = []
        tied_height_register = []
        heights_register = []
        wallet_warnings = []
        hash_responses = []
        for idx, w in enumerate(trx_wallet_responses):
            # logging.info(f"processing Response#{idx} {w}")
            if "transactionHash" in w:
                tx_hash = w["transactionHash"]
                hash_responses.append(w)
                if tendermint.transaction_in_block(tx_hash):
                    trx_block_height = int(tendermint.return_tm_details(tx_hash)["height"])
                    trx_block_register.append(trx_block_height)

                    # return tied_block and difficulty
                    trx_pow_tied_block_height, submitted_difficulty_level = return_tied_block(w)
                    tied_height_register.append(trx_pow_tied_block_height)
                    logging.info("Processing wallet response - updating register")

                    if all_tied:
                        # if any block heights are not unique then we need to retry
                        if not trx_block_register.count(trx_block_register[0]) == len(trx_block_register):
                            logging.info(
                                f"Failed to find all trxs tied to same block height {trx_block_height} - current register[0] {trx_block_register[0]}...need to resend trxs"
                            )
                            return {"success": False}

                        # if any tied heights are not unique then we need to retry
                        if not tied_height_register.count(tied_height_register[0]) == len(tied_height_register):
                            logging.info(
                                f"Trx found tied to unique block {trx_pow_tied_block_height} - register has {tied_height_register[0]}..."
                            )
                            return {"success": False}
                    heights_register.append((trx_block_height, submitted_difficulty_level, trx_pow_tied_block_height))
                else:
                    logging.info(f"No tendermint trx in block? - retrying")
                    break
            else:
                logging.info("Processing wallet response - warning found")
                wallet_warnings.append(w)
        if len(trx_block_register) == 0:
            logging.info(f"Transactions not yet in block according to tendermint. Waiting.")
            time.sleep(0.2)
            continue
        # did we update register for each trx?
        if all_tied:
            if len(hash_responses) == len(heights_register):
                success = True

        if multi_block and len(set(trx_block_register)) > 1:
            logging.info(f"Trxs spread over too many blocks. Did not achieve case: retrying")
            return {
                "success": False,
                "heights_register": heights_register,
                "hash_responses": hash_responses,
                "wallet_warnings": wallet_warnings,
                "trx_block_register": trx_block_register,
            }

        if success:
            break

    return {
        "success": success,
        "heights_register": heights_register,
        "hash_responses": hash_responses,
        "wallet_warnings": wallet_warnings,
        "trx_block_register": trx_block_register,
    }


def return_tied_block(trx):
    tx_id = trx["transaction"]["pow"]["tid"]
    nonce = trx["transaction"]["pow"].get("nonce", 0)
    input_data = trx["transaction"]["input_data"]
    logging.info(f"getting trx difficulty level {tx_id=} {nonce=} {input_data=}")
    return walletsMod.get_difficulty_level_used_in_transaction(input_data, tx_id, nonce)

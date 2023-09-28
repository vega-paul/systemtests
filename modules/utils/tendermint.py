import time
import requests
import logging
import settings


def transaction_verify(txHash):
    url = settings.get_base_url()["tendermint_node"] + f"/tx?hash=0x{txHash}&prove=true"
    logging.info(f"Making request to: {url}")
    response = requests.get(url)
    assert "result" in response.json(), f"Did not find transaction hash in tendermint: {response.json()}"
    logging.info(f"Transaction found at block height: {response.json()['result']['height']}")


def trusted_block_hash(block_height=None):
    """
    Request the latest block data from tendermint and return the trusted height/hash that can be used
    for tendermint's statesync
    """
    if block_height is None:
        url = settings.get_base_url()["tendermint_node"] + "/block"
    else:
        url = settings.get_base_url()["tendermint_node"] + "/block?height=" + str(block_height)
    logging.info(f"Making request to: {url}")
    response = requests.get(url)
    assert "result" in response.json(), f"could not query block information from tendermint"

    json_response = response.json()
    logging.info(json_response)
    trusted_height = json_response["result"]["block"]["header"]["height"]
    trusted_hash = json_response["result"]["block_id"]["hash"]

    logging.info(f"Found height: {trusted_height}, hash: {trusted_hash}")
    return trusted_height, trusted_hash


def transaction_in_block(txHash, return_block_height=False, max_wait=3):
    url = settings.get_base_url()["tendermint_node"] + f"/tx?hash=0x{txHash}&prove=true"
    logging.info(f"Making request to: {url}")
    now = time.time()
    wait_time = now + max_wait
    while time.time() <= wait_time:
        response = requests.get(url)
        trx_in_block = "result" in response.json()
        if trx_in_block:
            logging.info(f"Transaction found at block height: {response.json()['result']['height']}")
            if return_block_height:
                return response.json()["result"]["height"]
            else:
                return trx_in_block
        else:
            time.sleep(0.2)
    return trx_in_block


def return_tm_details(txHash, timeout=3):
    """
    getting a hash back doesn't mean being included in a block
    it means at the time it was submitted it passed checktx
    if it doesn't go immediately to the next block, it will get checktx-ed again, and may fail that one
    """
    now = time.time()
    while now + timeout >= time.time():
        url = settings.get_base_url()["tendermint_node"] + f"/tx?hash=0x{txHash}&prove=true"
        logging.info(f"Making request to: {url}")
        tm_trx = requests.get(url).json()
        logging.info(f"Response: {tm_trx}")
        try:
            return tm_trx["result"]
        except KeyError:
            time.sleep(0.5)
            continue
    raise AssertionError(f"Tendermint API {url} does not return result object")


def block_details(block, tmout=10):
    url = settings.get_base_url()["tendermint_node"] + f"/block?height={block}"
    res = requests.get(url).json()

    now = time.time()
    while "result" not in res.keys() and time.time() < now + tmout:
        res = requests.get(url).json()
        time.sleep(1)
    assert "result" in res.keys(), f"could not get block data for block {block}, {res}"
    return res["result"]


def block_time(block, tmout=10):
    """
    Return the time of the given block as supplied by tendermint.
    """
    details = block_details(block, tmout=tmout)
    return details["block"]["header"]["time"]


def submit_transaction_to_tendermint(trans_to_send):
    url = settings.get_base_url()["tendermint_node"] + f"/broadcast_tx_sync?tx={trans_to_send}"
    logging.info(f"Making request to: {url}")
    response = requests.get(url)
    txn_hash = response.json()["result"]["hash"]
    return txn_hash

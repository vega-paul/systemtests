import requests
import logging
import settings

def transaction_verify(txHash):
    url = settings.BASE_URL["tendermint_node"] + f"/tx?hash=0x{txHash}&prove=true"
    logging.info(f"Making request to: {url}")
    response = requests.get(url)
    assert "result" in response.json(), f"Did not find transaction hash in tendermint: {response.json()}"
    logging.info(f"Transaction found at block height: {response.json()['result']['height']}")

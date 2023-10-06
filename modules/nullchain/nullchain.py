import requests

import settings
import logging
from settings import get_base_url

NULL_CHAIN = settings.NULL_BLOCK_CHAIN


def move_forward(seconds: int):
    """
    Move network forwards for given number of seconds
    """
    if NULL_CHAIN:
        nullchain_url = get_base_url()["nullchain_url"]
        resp = requests.post(f"{nullchain_url}/api/v1/forwardtime", json={"forward": f"{seconds}s"})

        if resp.status_code != 200: 
            logging.error(f"Failed to move null chain network forward. Status code {resp.status_code}: {resp.content}")
    else:
        logging.error("Failed to move null chain forward. NULL_BLOCK_CHAIN disabled in the settings")

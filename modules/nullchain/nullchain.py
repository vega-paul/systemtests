import requests

import settings
from settings import get_base_url

NULL_CHAIN = settings.NULL_BLOCK_CHAIN


def move_forward(seconds: int):
    """
    Move network forwards for given number of seconds
    """
    if NULL_CHAIN:
        nullchain_url = get_base_url()["nullchain_url"]
        requests.post(f"{nullchain_url}/api/v1/forwardtime", json={"forward": f"{seconds}s"})

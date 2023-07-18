import requests
from settings import get_base_url

def move_forward(seconds: int):
    """
    Move network forwards for givent number of seconds
    """
    nullchain_url = get_base_url()["nullchain_url"]
    requests.post(f"{nullchain_url}/api/v1/forwardtime", json={"forward": f"{seconds}s"})    

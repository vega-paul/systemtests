"""
Utilities for calling into vega wallet
"""
import json
import subprocess

from settings import *
from modules.apiMod import apiMod


def list():
    """
    returns a list of vega wallet keys
    """
    command = ['/Users/paulwebb/repos/networkdata/', "./vegawallet", "list", "--home-path", str(NETWORK_HOME_PATH)+'/wallet']
    output = subprocess.run(command,
                            capture_output=True,
                            universal_newlines=True,
                            encoding='UTF-8')
    all_keys= json.loads(output.stdout)
    return all_keys

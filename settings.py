import os
import shutil
import logging

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

LOGGER = logging.getLogger()

def get_vegatools():
    """Looks for vegatools. Respect, in order:
    Environment variable VEGATOOLS, explictly pointing to binary.
    'vegatools' on path
    'vegatools-linux-amd64' on path
    """
    vegatools = os.getenv("VEGATOOLS")

    if vegatools is None:
        vegatools = shutil.which("vegatools")

    if vegatools is None:
        # Linux may be using an explicitly named binary. (This is true for CI)
        vegatools = shutil.which("vegatools-linux-amd64")

    logging.info(f"Vegatools binary found at: {vegatools}")
    return vegatools

VEGATOOLS = get_vegatools()

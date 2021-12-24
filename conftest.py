import glob
import logging
import os
import signal
import subprocess
import sys
import time

import pytest

from settings import ROOT_DIR, VEGATOOLS

LOGGER = logging.getLogger(__name__)


def clean_eventscanner_dir():
    files = glob.glob(ROOT_DIR + '/eventscanner/*')
    for f in files:
        os.remove(f)


def get_scanners():
    scanners = glob.glob(ROOT_DIR + '/scripts/scanners/*')
    # Grab all scanners. "eventscanner_generic" is a base script to save on duplication.
    # "__pycache__" entry in list sometimes causes problems. Insist we only pick up *.py files
    scanners = [s for s in scanners if "eventscanner_generic.py" not in s and s.endswith(".py")]
    return scanners


def kill_vegatools():
    # TODO: Let's do a better job of this? Would be better to launch via our own script, and have tests kill that
    #  owner. That way we don't risk blowing away any other vegatools in use on the machine.
    if os.name != "nt":
        os.system("kill $(ps aux | grep '[ve]gatools stream' | awk '{print $2}')")
    else:
        os.system("taskkill /IM 'vegatools.exe' /F")


def check_scanners_for_errors(popens):
    timeout = 1
    now = time.time()
    # Either wait for one for a full {timeout} seconds, or if less than two seconds (indicates an error)
    # Up to two seconds for each remaining scanner to see if they error too.
    for popen in popens:
        if (time.time() - now) < timeout:
            try:
                err = popen.wait(timeout)
            except subprocess.TimeoutExpired:
                # This is fine. It means the scanner is working.
                pass
    any_failed=False
    for popen in popens:
        if popen.poll() is not None:
            any_failed = True
            out, err = popen.communicate()
            LOGGER.error(f"Error starting scanner: \n{out}\n{err}")
        else:
            LOGGER.info(f"Scanner started successfully.")
    assert not any_failed, "Failed to start all scanners. Please check the logs."


@pytest.fixture(scope="session", autouse=True)
def set_up(request):
    LOGGER.info(f"Scanner cleanup")
    assert os.path.exists(VEGATOOLS) is not None, "Please ensure vegatools is available on the path."
    LOGGER.info(f"Using vegatools found at: {VEGATOOLS}")
    kill_vegatools()
    clean_eventscanner_dir() # Can only do this once existing processes have been killed
    # Use the same python binary we're using to run the tests.
    python_command = sys.executable
    scanners_list = get_scanners()
    popens = [subprocess.Popen([python_command, s],
                             start_new_session=True,
                             stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT,
                             shell=False)
            for s in scanners_list]

    pids = [popen.pid for popen in popens]
    LOGGER.info(f"Scanners starting {pids}")
    check_scanners_for_errors(popens)
    yield
    LOGGER.info(f"Killing Scanners {pids}")
    for popen in popens:
        # Only do it if it hasn't already terminated, i.e: If in error.
        if popen.poll() is None:
            os.kill(popen.pid, signal.SIGTERM)

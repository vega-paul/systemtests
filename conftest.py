import glob
import logging
import os
import signal
import subprocess
import sys

import pytest

from settings import ROOT_DIR, VEGATOOLS

LOGGER = logging.getLogger(__name__)

files = glob.glob(ROOT_DIR + '/eventscanner/*')
for f in files:
    os.remove(f)

scanners = glob.glob(ROOT_DIR + '/scripts/scanners/*')
# Grab all scanners. "eventscanner_generic" is a base script to save on duplication.
scanners_list = [s for s in scanners if "eventscanner_generic.py" not in s]


@pytest.fixture(scope="session", autouse=True)
def set_up(request):
    LOGGER.info(f"Scanner cleanup")
    assert os.path.exists(VEGATOOLS) is not None, "Please ensure vegatools is available on the path."
    os.system("kill $(ps aux | grep '[ve]gatools stream' | awk '{print $2}')")
    # Use the same python binary we're using to run the tests.
    python_command = sys.executable
    pids = [subprocess.Popen([python_command, s],
                             start_new_session=True,
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.STDOUT,
                             shell=False).pid
            for s in scanners_list]
    LOGGER.info(f"Scanners starting {pids}")
    yield
    LOGGER.info(f"Killing Scanners {pids}")
    [os.killpg(pid, signal.SIGTERM) for pid in pids]

import glob
import os
import signal
import subprocess
import pytest
import logging
from settings import ROOT_DIR

LOGGER = logging.getLogger(__name__)

files = glob.glob(ROOT_DIR + '/eventscanner/*')
for f in files:
    os.remove(f)

scanners = glob.glob(ROOT_DIR + '/scripts/scanners/*')
scanners_list = [s for s in scanners]


@pytest.fixture(scope="session", autouse=True)
def set_up(request):
    LOGGER.info(f"Scanner cleanup")
    os.system("kill $(ps aux | grep '[ve]gatools stream' | awk '{print $2}')")
    pids = [subprocess.Popen(["python3", s],
                             start_new_session=True,
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.STDOUT,
                             shell=False).pid
            for s in scanners_list]
    LOGGER.info(f"Scanners starting {pids}")
    yield
    LOGGER.info(f"Killing Scanners {pids}")
    [os.killpg(pid, signal.SIGTERM) for pid in pids]

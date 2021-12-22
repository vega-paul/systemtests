import glob
import os
import signal
import subprocess
import pytest
import logging
from settings import ROOT_DIR

LOGGER = logging.getLogger(__name__)

# files = glob.glob(ROOT_DIR + '/eventscanner/*')
# for f in files:
#     if "BUS" in f:
#         os.remove(f)

# scanners = glob.glob(ROOT_DIR + '/scripts/scanners/*')
# scanners_list = [s for s in scanners]

# scanners = glob.glob(ROOT_DIR + '/eventscanner/scanners')
with open(ROOT_DIR + '/eventscanner/scanners') as f:
    scanners_list = f.read().splitlines()


@pytest.fixture(scope="session", autouse=True)
def set_up(request):
    LOGGER.info(f"Scanner cleanup")
    os.system("kill $(ps aux | grep '[ve]gatools stream' | awk '{print $2}')")


    for event_type in scanners_list:
        # cmd = f"vegatools stream --address=0.0.0.0:1127 -t {event_type} > {ROOT_DIR}/eventscanner/{event_type}.txt",
        args = ["vegatools",
                "stream",
                "--address=0.0.0.0:1127",
                "-t",
                f"{event_type}",
                ">",
                f"{ROOT_DIR}/eventscanner/{event_type}.txt"]
        out = subprocess.run(args,
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
            shell=True)
        LOGGER.info(out)
    # pids = [subprocess.Popen(["python3", s],
    #                          start_new_session=True,
    #                          stdout=subprocess.DEVNULL,
    #                          stderr=subprocess.STDOUT,
    #                          shell=False).pid
    #         for s in scanners_list]
    # LOGGER.info(f"Scanners starting {pids}")
    yield
    # LOGGER.info(f"Killing Scanners {pids}")
    # [os.killpg(pid, signal.SIGTERM) for pid in pids]

import glob
import os
import subprocess
import pytest
from settings import ROOT_DIR


files = glob.glob(ROOT_DIR + '/eventscanner/*')
for f in files:
    os.remove(f)


@pytest.fixture(scope="session", autouse=True)
def set_up(request):
    os.system("kill $(ps aux | grep '[ve]gatools stream' | awk '{print $2}')")
    subprocess.Popen(["python3", ROOT_DIR + "/scripts/scanners/eventscanner_delegation_bal.py"],  start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    subprocess.Popen(["python3", ROOT_DIR + "/scripts/scanners/eventscanner_deposit.py"],  start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    subprocess.Popen(["python3", ROOT_DIR + "/scripts/scanners/eventscanner_epoch.py"],  start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    subprocess.Popen(["python3", ROOT_DIR + "/scripts/scanners/eventscanner_network_param.py"],  start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    subprocess.Popen(["python3", ROOT_DIR + "/scripts/scanners/eventscanner_order.py"],  start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    subprocess.Popen(["python3", ROOT_DIR + "/scripts/scanners/eventscanner_proposal.py"],  start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    subprocess.Popen(["python3", ROOT_DIR + "/scripts/scanners/eventscanner_stake_linking.py"],  start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    subprocess.Popen(["python3", ROOT_DIR + "/scripts/scanners/eventscanner_tx_error.py"],  start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    subprocess.Popen(["python3", ROOT_DIR + "/scripts/scanners/eventscanner_vote.py"],  start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    subprocess.Popen(["python3", ROOT_DIR + "/scripts/scanners/eventscanner_withdrawal.py"],  start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    subprocess.Popen(["python3", ROOT_DIR + "/scripts/scanners/eventscanner_trades.py"],  start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    yield
    # os.system("kill $(ps aux | grep '[ve]gatools stream' | awk '{print $2}')")








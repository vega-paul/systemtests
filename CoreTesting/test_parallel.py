from multiprocessing import Process, log_to_stderr
import time
import uuid
from google.protobuf.empty_pb2 import Empty
from CoreTesting.modules.apiMod import apiMod
from CoreTesting.modules import grpc_stub_trd_data
from CoreTesting.modules.smartContractsMod import stakingMod
from settings import *
import logging
import sys


def test_run_process(context):
    web3_instances = {
        'token': stakingMod.web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': stakingMod.web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }

    # q = multiprocessing.Queue()
    token_instance = web3_instances['token'][0]
    token = stakingMod.random_token_amount(token_instance,1)
    # for i in range(2):
    #     initialize_logging()
    #     p = multiprocessing.Process(target=stakingMod.set_stake_holder, args=(context, token))
    #     p.start()
    #     # p.join()

    num_processes = 5
    processes = []
    log_to_stderr(logging.INFO)
    for i in range(5):
        p = Process(target=stakingMod.set_stake_holder, args=(context, token))
        p.start()
        processes.append(p)
    for p in processes:
        p.join()

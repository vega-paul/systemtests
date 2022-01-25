import logging.handlers
from logging.handlers import QueueHandler, QueueListener
from modules.smartContractsMod import stakingMod
from settings import *
import logging


def worker_init(q):
    # all records from worker processes go to qh and then into q
    qh = QueueHandler(q)
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    logger.addHandler(qh)


def logger_init():
    q = multiprocessing.Queue()
    # this is the handler for all log records
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s.%(msecs)03d:[%(levelname)s] %(process)s    %(filename)s:%(funcName)s:%(lineno)s   %(message)s"))

    # ql gets records from the queue and sends them to the handler
    ql = QueueListener(q, handler)
    ql.start()

    logger = logging.getLogger(__name__)
    logger.setLevel(logging.INFO)
    # add the handler to the logger so records from this process are handled
    logger.addHandler(handler)

    return ql, q


def test2_run_pool(context,):
    q_listener, q = logger_init()
    logging.info('hello from main thread')
    web3_instances = {
        'token': stakingMod.web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': stakingMod.web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }

    token_instance = web3_instances['token'][0]
    token = stakingMod.random_token_amount(token_instance, 1)

    st = (token, 1)
    staking_profile = []
    for i in range(1):
        staking_profile.append(st)
    nprocs = multiprocessing.cpu_count()
    logging.info(f"Number of CPU cores: {nprocs}")
    nprocs = 6
    pool = multiprocessing.Pool(nprocs, worker_init, [q])
    # pool = multiprocessing.Pool(processes=nprocs)

    multi_result = pool.starmap(stakingMod.set_stake_holder,
                                [(context, sp[0], idx) for idx,sp in enumerate(staking_profile)      ])
    pool.close()
    pool.join()
    q_listener.stop()
    # logging.info(multi_result)


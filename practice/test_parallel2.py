import multiprocessing as mp
from modules.smartContractsMod import stakingMod
from settings import *
import logging



# def worker_init(q):
#     # all records from worker processes go to qh and then into q
#     qh = QueueHandler(q)
#     logger = logging.getLogger()
#     logger.setLevel(logging.INFO)
#     logger.addHandler(qh)
#
#
# def logger_init():
#     q = multiprocessing.Queue()
#     # this is the handler for all log records
#     handler = logging.StreamHandler()
#     handler.setFormatter(logging.Formatter("%(asctime)s.%(msecs)03d:[%(levelname)s] %(process)s    %(filename)s:%(funcName)s:%(lineno)s   %(message)s"))
#
#     # ql gets records from the queue and sends them to the handler
#     ql = QueueListener(q, handler)
#     ql.start()
#
#     logger = logging.getLogger(__name__)
#     logger.setLevel(logging.INFO)
#     # add the handler to the logger so records from this process are handled
#     logger.addHandler(handler)
#
#     return ql, q



##########################################


# import time
# import traceback
# import multiprocessing, threading, logging, sys
#
# DEFAULT_LEVEL = logging.DEBUG
#
# formatter = logging.Formatter("%(levelname)s: %(asctime)s - %(name)s - %(process)s - %(message)s")
#
# class SubProcessLogHandler(logging.Handler):
#     """handler used by subprocesses
#
#     It simply puts items on a Queue for the main process to log.
#
#     """
#
#     def __init__(self, queue):
#         logging.Handler.__init__(self)
#         self.queue = queue
#
#     def emit(self, record):
#         self.queue.put(record)
#
# class LogQueueReader(threading.Thread):
#     """thread to write subprocesses log records to main process log
#
#     This thread reads the records written by subprocesses and writes them to
#     the handlers defined in the main process's handlers.
#
#     """
#
#     def __init__(self, queue):
#         threading.Thread.__init__(self)
#         self.queue = queue
#         self.daemon = True
#
#     def run(self):
#         """read from the queue and write to the log handlers
#
#         The logging documentation says logging is thread safe, so there
#         shouldn't be contention between normal logging (from the main
#         process) and this thread.
#
#         Note that we're using the name of the original logger.
#
#         """
#         # Thanks Mike for the error checking code.
#         while True:
#             try:
#                 record = self.queue.get()
#                 # get the logger for this record
#                 logger = logging.getLogger(record.name)
#                 logger.callHandlers(record)
#             except (KeyboardInterrupt, SystemExit):
#                 raise
#             except EOFError:
#                 break
#             except:
#                 traceback.print_exc(file=sys.stderr)
#
# class LoggingProcess(multiprocessing.Process):
#
#     def __init__(self, queue):
#         multiprocessing.Process.__init__(self)
#         self.queue = queue
#
#     def _setupLogger(self):
#         # create the logger to use.
#         logger = logging.getLogger('test.subprocess')
#         # The only handler desired is the SubProcessLogHandler.  If any others
#         # exist, remove them. In this case, on Unix and Linux the StreamHandler
#         # will be inherited.
#
#         for handler in logger.handlers:
#             # just a check for my sanity
#             assert not isinstance(handler, SubProcessLogHandler)
#             logger.removeHandler(handler)
#         # add the handler
#         handler = SubProcessLogHandler(self.queue)
#         handler.setFormatter(formatter)
#         logger.addHandler(handler)
#
#         # On Windows, the level will not be inherited.  Also, we could just
#         # set the level to log everything here and filter it in the main
#         # process handlers.  For now, just set it from the global default.
#         logger.setLevel(DEFAULT_LEVEL)
#         self.logger = logger
#
#     def run(self):
#         self._setupLogger()
#         logger = self.logger
#         # and here goes the logging
#         p = multiprocessing.current_process()
#         logger.info('hello from process %s with pid %s' % (p.name, p.pid))
#
#
# def test_mp_loging():
#     # queue used by the subprocess loggers
#     queue = multiprocessing.Queue()
#     # Just a normal logger
#     logger = logging.getLogger('test')
#     handler = logging.StreamHandler()
#     handler.setFormatter(formatter)
#     logger.addHandler(handler)
#     logger.setLevel(DEFAULT_LEVEL)
#     logger.info('hello from the main process')
#     # This thread will read from the subprocesses and write to the main log's
#     # handlers.
#     log_queue_reader = LogQueueReader(queue)
#     log_queue_reader.start()
#     # create the processes.
#     for i in range(10):
#         p = LoggingProcess(queue)
#         p.start()
#     # The way I read the multiprocessing warning about Queue, joining a
#     # process before it has finished feeding the Queue can cause a deadlock.
#     # Also, Queue.empty() is not realiable, so just make sure all processes
#     # are finished.
#     # active_children joins subprocesses when they're finished.
#     while multiprocessing.active_children():
#         time.sleep(.1)



# def test_run_pool(context,):
#     q_listener, q = logger_init()
#     logging.info('hello from main thread')
#     web3_instances = {
#         'token': stakingMod.web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
#         'bridge': stakingMod.web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
#     }
#
#     token_instance = web3_instances['token'][0]
#     token = stakingMod.random_token_amount(token_instance, 1)
#
#     st = (token, 1)
#     staking_profile = []
#     for i in range(6):
#         staking_profile.append(st)
#     nprocs = multiprocessing.cpu_count()
#     logging.info(f"Number of CPU cores: {nprocs}")
#     nprocs = 6
#     pool = multiprocessing.Pool(nprocs, worker_init, [q])
#     # pool = multiprocessing.Pool(processes=nprocs)
#
#     multi_result = pool.starmap(stakingMod.set_stake_holder,
#                             [(context, sp[0], idx) for idx,sp in enumerate(staking_profile)      ])
#     pool.close()
#     pool.join()
#     q_listener.stop()
#     logging.info(multi_result)


# def create_logger():
#     import multiprocessing, logging
#     logger = multiprocessing.get_logger()
#     logger.setLevel(logging.INFO)
#     formatter = logging.Formatter(\
#         '[%(asctime)s| %(levelname)s| %(processName)s] %(message)s')
#     handler = logging.FileHandler('logs/your_file_name.log')
#     handler.setFormatter(formatter)
#
#     # this bit will make sure you won't have
#     # duplicated messages in the output
#     if not len(logger.handlers):
#         logger.addHandler(handler)
#     return logger
#

# def test_mp_loging():
#     from multiprocessing import Pool
#     logger = create_logger()
#     logger.info('Starting pooling')
#     p = Pool()
def test_run_pool(context,):
    nprocs = multiprocessing.cpu_count()
    logging.info(f"Number of CPU cores: {nprocs}")

    mp.get_logger()

    # q_listener, q = logger_init()
    logging.info('hello from main thread')
    web3_instances = {
        'token': stakingMod.web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': stakingMod.web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }

    token_instance = web3_instances['token'][0]
    token = stakingMod.random_token_amount(token_instance, 1)

    st = (token, 1)
    staking_profile = []
    for i in range(3):
        staking_profile.append(st)

    nprocs = 3
    pool = mp.Pool(processes=nprocs)

    multi_result = pool.starmap(stakingMod.set_stake_holder,
                                [(context, sp[0], idx) for idx,sp in enumerate(staking_profile)      ])
    pool.close()
    pool.join()
    # q_listener.stop()
    logging.info(multi_result)
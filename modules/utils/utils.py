import inspect
import sys
from google.protobuf.json_format import MessageToDict


# Thead pool processes will also need to rewrite their assertions. Main process won't need to do it twice. Thead pool
# processes will import this file first, since worker_init lives here.
if "modules.utils.assertion_rewriter" not in sys.modules:
    import modules.utils.assertion_rewriter


from dateutil import tz
from google.protobuf.empty_pb2 import Empty
import json
import logging.handlers
from logging.handlers import QueueHandler, QueueListener
import multiprocessing.pool
import psycopg2
import time
from typing import List, Optional
import settings
from decorators import timefunc
from modules.apiMod.apiMod import get_api
from modules.walletMod import walletsMod
from settings import *
from modules.networkMod import networkMod
from modules.govMod import governMod
from multiprocessing.pool import Pool
from modules.vegacapsule.vega_commands import announce_node, list_wallet_keys
from modules.transferMod.transferMod import Transfers
from requests.structures import CaseInsensitiveDict
import zipfile
import os, glob
import git
import grpc
import vega.api.v1.core_pb2 as core_v1_api
from data_node.api.v2 import trading_data_pb2 as trd_v2
import random
import datetime
import dateutil.parser

logger = logging.getLogger()
queue_listener = None
worker_init_lock = multiprocessing.Lock()
worker_init_exception = None

api = get_api()


def return_queue_listener():
    """Return the queue listener object used for logging"""
    return queue_listener


def propstate(in_state):
    if type(in_state) == int:
        return gov._PROPOSAL_STATE.values_by_number[in_state].name
    else:
        return proposalStateDict[in_state].get("Name")


def wait_for_new_snapshot():
    """
    Wait until the network has taken a new snapshot and return its the block height
    """
    last_snapshot = max([int(s["blockHeight"]) for s in networkMod.get_api_core_snapshots()])
    timeout = time.time() + int(networkMod.return_network_param("snapshot.interval.length")) + 5
    logging.info(f"waiting for next snapshot, last_snapshot: {last_snapshot}")
    while time.time() < timeout:
        snapshot = max([int(s["blockHeight"]) for s in networkMod.get_api_core_snapshots()])
        if snapshot > last_snapshot:
            break
        time.sleep(0.5)

    snapshot = max([int(s["blockHeight"]) for s in networkMod.get_api_core_snapshots()])
    assert snapshot > last_snapshot, f"next snapshot never happened, last_snapshot was at {last_snapshot}"
    logging.info(f"next snapshot found and taken at: {snapshot}")
    return snapshot


def wait_for_epoch(target_epoch, max_wait=30):
    epoch_data = api.grpc_stub_trd_data_v2.GetEpoch(Empty())
    epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000  # billionths of a second
    target_epoch = int(target_epoch)
    cur_epoch = int(epoch_data.epoch.seq)
    no_epochs = target_epoch - cur_epoch
    now = time.time()
    wait_time = max(epoch_expiry, now) + max_wait

    logging.info(f"epoch length set as {networkMod.return_network_param('validators.epoch.length')}")
    logging.info(f"Current epoch {cur_epoch} waiting for {no_epochs} epochs... to target epoch {target_epoch}")

    while time.time() <= wait_time:
        epoch_data = api.grpc_stub_trd_data_v2.GetEpoch(Empty())
        epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
        new_epoch = int(epoch_data.epoch.seq)

        if target_epoch < new_epoch:
            logging.info(f"Reached target epoch {target_epoch} already some time ago - debugging ?")
            break

        if new_epoch == target_epoch:
            logging.info(f"Reached target epoch {target_epoch}")
            break
        elif new_epoch != cur_epoch:
            cur_epoch = new_epoch
            # Reset wait time, we're at least making progress.
            wait_time = max(epoch_expiry, now) + max_wait
            logging.info(
                f"Reached new epoch {new_epoch}. Waiting up to: {int(wait_time - time.time())} seconds for target epoch: {target_epoch}"
            )
        time.sleep(0.2)

    new_epoch = int(epoch_data.epoch.seq)
    assert new_epoch == target_epoch, f"Did not reach epoch {target_epoch}."


def pause_until_new_epoch(max_wait=30, no_epochs=1):
    epoch_data = api.grpc_stub_trd_data_v2.GetEpoch(Empty())
    epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000  # billionths of a second
    cur_epoch = int(epoch_data.epoch.seq)
    # Have to wait at least 30 seconds after expected epoch expiry, or now, whichever is latest.
    # It is possible for data node to report an earlier epoch during checkpoint restart, and report
    # an epoch old enough that we'd otherwise immediately jump the loop.
    logging.info(f"epoch length set as {networkMod.return_network_param('validators.epoch.length')}")
    logging.info(f"Current epoch {cur_epoch} pausing for {no_epochs} epochs...")
    target_epoch = cur_epoch + no_epochs
    now = time.time()
    logging.info(f'epoch_expiry: {datetime.datetime.utcfromtimestamp(epoch_expiry).strftime("%Y-%m-%dT%H:%M:%SZ")}')
    wait_time = max(epoch_expiry, now) + max_wait
    logging.info(f"Waiting up to {wait_time - now} seconds for new epoch.")
    while time.time() <= wait_time:
        epoch_data = api.grpc_stub_trd_data_v2.GetEpoch(Empty())
        epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
        new_epoch = int(epoch_data.epoch.seq)
        if new_epoch >= target_epoch:
            logging.info(f"Reached epoch {target_epoch}")
            break
        elif new_epoch != cur_epoch:
            cur_epoch = new_epoch
            # Reset wait time, we're at least making progress.
            wait_time = max(epoch_expiry, now) + max_wait
            logging.info(
                f"Reached new epoch {new_epoch}. Waiting up to: {int(wait_time - time.time())} seconds for target epoch: {target_epoch}"
            )
        time.sleep(0.2)

    new_epoch = int(epoch_data.epoch.seq)
    assert (
        new_epoch == target_epoch
    ), f"Did not reach epoch CHECK FOR CONSENSUS PANIC!!!!!!!!!!!!!!!!!!!!! Expected epoch: {target_epoch}."


def pause_for_n_blocks(n_blocks=None, target_block=None):
    """
    Poll the network's block height until n_blocks have passed
    """
    if n_blocks is not None:
        timeout = time.time() + (3 * n_blocks)  # block time is about a second, waiting 3x this should do
        stats = networkMod.get_api_statistics()
        block_height = int(stats.statistics.block_height) + n_blocks
        logging.info(f"Pausing until node reach block {block_height}")
        while time.time() <= timeout and int(stats.statistics.block_height) < block_height:
            time.sleep(0.2)
            stats = networkMod.get_api_statistics()

        assert (
            stats.statistics.block_height >= block_height
        ), f"did not reach block-height {block_height} got to {stats.statistics.block_height}"
    else:
        logging.info(f"Pausing until node reach block {target_block}....")
        if target_block is not None:
            curr_block = int(networkMod.get_api_statistics().statistics.block_height)
            while curr_block < target_block:
                time.sleep(1)
                curr_block = int(networkMod.get_api_statistics().statistics.block_height)
    logging.info(f"Now at block {int(networkMod.get_api_statistics().statistics.block_height)}")


def stringRand(size):
    return uuid.uuid4().hex.upper()[0:size]


def convert_kwargs(kwargs):
    return ", ".join(f"{key}={value}" for key, value in kwargs.items())


def setup_quick_user(context):
    user = stringRand(10)
    pub_wallet = walletsMod.wallet_create_auth(user, good_wallet_pass())
    context["pubkeys"][user] = pub_wallet
    return user, pub_wallet


def worker_init(q, context):
    """Used to initialise workers in the pool. Sets up logging and the connections to the vega network, and sets the
    context object, which can be used by worker threads."""
    # If this function ever fails, Python enters an infinite retry loop where it attempts to repopulate
    # the worker pool with another thread to attempt to complete the remaining tasks. If that happens, store the
    # exception so that other threads (and their tasks) can stop attempting to succeed in the init, and allow their
    # tasks to fail with whatever error.
    # This seems to be about the best we can do.
    # https://stackoverflow.com/questions/47586645/how-to-handle-initializer-error-in-multiprocessing-pool
    global worker_init_exception
    try:
        worker_init_lock.acquire()
        if worker_init_exception is not None:
            logging.error(f"A previous thread failed with {worker_init_exception}. Not attempting worker init.")
            return
        # Only the first thread in the new context needs to initialise the env. Grab a lock to ensure that only one does.
        # If we've already established a data channel, we know that the new "spawn" context has been set up, and this worker
        # can do nothing.
        settings.context = context  # ensures worker streams have access to context state
        if api.data_channel is None:
            settings.setup_base_urls()
            handler = QueueHandler(q)
            logger.handlers.clear()
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
            logging.info(f"Logging set up for worker threads")
            # In the new context, one thread needs to open a connection to the nodes.
            # A future improvement might have each worker manager their own connection, but that's a bigger rework.
            api.refresh_channels()
    except BaseException as e:
        worker_init_exception = e
        logging.exception(
            f"Error initialising worker thread. Python would normally attempt to auto-retry if we raise exception, so just logging. Tasks will likely fail."
        )
    finally:
        worker_init_lock.release()


def logger_init(context):
    global queue_listener
    logger = logging.getLogger()
    if type(logger.handlers[0]) is QueueHandler:
        # We already set up logging, so just need to return the queue reference.
        #  However, Pytest sometimes adds extra logging handlers. Clear and keep the ones we already set up.
        handler = logger.handlers[0]
        logger.handlers.clear()
        logger.handlers.append(handler)
        # This might be fine, perhaps we can enable in future. For now, it probably means some initial state the child
        # threads need wasn't set up, which is probably a better thing to fix, since otherwise each child thread might
        # be trying to arrange this state, and won't automatically hand that extra state back to the parent.
        assert queue_listener is not None, "You're recursively launching threads! Probably wasn't intended?"
        return queue_listener.queue

    assert queue_listener is None, "Logging handlers not as expected. Someone/something has interfered with them."
    logging_queue = context.Manager().Queue()
    queue_handler = QueueHandler(logging_queue)
    queue_handler.setLevel(logging.INFO)
    queue_listener = QueueListener(logging_queue, respect_handler_level=False)
    queue_listener.start()
    non_queue_handlers = [
        h for h in logger.handlers if h not in queue_listener.handlers and type(h) is not QueueHandler
    ]
    for handler in non_queue_handlers:
        handler.setLevel(logging.INFO)
    queue_listener.handlers = tuple(list(queue_listener.handlers) + non_queue_handlers)
    logger.handlers.clear()
    logger.addHandler(queue_handler)
    logger.setLevel(logging.INFO)
    queue_handler.setLevel(logging.INFO)
    return logging_queue


def wrapped_worker(inqueue, outqueue, initializer=None, initargs=(), maxtasks=None, wrap_exception=False):
    try:
        worker_init_lock.acquire()
        logger = logging.getLogger()
        if not isinstance(logger.handlers[0], QueueHandler):
            handler = QueueHandler(initargs[0])
            logger.handlers.clear()
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
            logging.info(f"Logging set up for worker threads")
            logging.info(f"Doing things on {threading.current_thread().name}")
    finally:
        worker_init_lock.release()
    logging.info(f"Running wrapped worker")
    try:
        return multiprocessing.pool.worker(inqueue, outqueue, initializer, initargs, maxtasks, wrap_exception)
    except Exception as e:
        logging.exception(f"Worker experienced error!")
        raise


class ReplacementPool(Pool):
    def __init__(self, *args, **kwargs):
        logging.info(f"Using Replacement pool.")
        # Using this pool, storing the result, and *then* returning it allows us to see error information
        # that we normally wouldn't.
        result = super().__init__(*args, **kwargs)
        logging.info(f"Used replacement pool. Result was: {result}")
        return result

    @staticmethod
    def _repopulate_pool_static(
        ctx, Process, processes, pool, inqueue, outqueue, initializer, initargs, maxtasksperchild, wrap_exception
    ):
        """Bring the number of pool processes up to the specified number,
        for use after reaping workers which have exited.
        """
        global worker_init_exception
        try:
            worker_init_lock.acquire()
            logger = logging.getLogger()
            if not isinstance(logger.handlers[0], QueueHandler):
                handler = QueueHandler(initargs[0])
                logger.handlers.clear()
                logger.addHandler(handler)
                logger.setLevel(logging.INFO)
                logging.info(f"Logging set up for worker threads")
        finally:
            worker_init_lock.release()
        for i in range(processes - len(pool)):
            w = Process(
                ctx,
                target=multiprocessing.pool.worker,
                args=(inqueue, outqueue, initializer, initargs, maxtasksperchild, wrap_exception),
            )
            w.name = w.name.replace("Process", "PoolWorker")
            w.daemon = True
            w.start()
            pool.append(w)
            multiprocessing.pool.util.debug("added worker")

    @classmethod
    def _handle_workers(
        cls,
        cache,
        taskqueue,
        ctx,
        Process,
        processes,
        pool,
        inqueue,
        outqueue,
        initializer,
        initargs,
        maxtasksperchild,
        wrap_exception,
        sentinels,
        change_notifier,
    ):
        try:
            worker_init_lock.acquire()
            logger = logging.getLogger()
            if not isinstance(logger.handlers[0], QueueHandler):
                handler = QueueHandler(initargs[0])
                logger.handlers.clear()
                logger.addHandler(handler)
                logger.setLevel(logging.INFO)
                logging.info(f"Logging set up for worker threads")
        finally:
            worker_init_lock.release()
        thread = multiprocessing.pool.threading.current_thread()

        # Keep maintaining workers until the cache gets drained, unless the pool
        # is terminated.
        while thread._state == multiprocessing.pool.RUN or (cache and thread._state != multiprocessing.pool.TERMINATE):
            cls._maintain_pool(
                ctx,
                Process,
                processes,
                pool,
                inqueue,
                outqueue,
                initializer,
                initargs,
                maxtasksperchild,
                wrap_exception,
            )

            current_sentinels = [*cls._get_worker_sentinels(pool), *sentinels]

            cls._wait_for_updates(current_sentinels, change_notifier)
        # send sentinel to stop workers
        taskqueue.put(None)
        multiprocessing.pool.threading.util.debug("worker handler exiting")

    def join(self):
        """
        Overrides default Pool join implementation. This version still blocks until all underlying processes have
        completed, but by iterating and yielding allows our cross-thread logging executor time to bubble up to the
        surface and enable debugging.
        """
        multiprocessing.pool.util.debug("joining pool")
        if self._state == multiprocessing.pool.RUN:
            raise ValueError("Pool is still running")
        elif self._state not in (multiprocessing.pool.CLOSE, multiprocessing.pool.TERMINATE):
            raise ValueError("In unknown state")
        handlers = [self._worker_handler, self._task_handler, self._result_handler]
        now = 0
        while len(handlers) > 0:
            if time.time() > now + 30:
                logging.info("Waiting for pool to finish")
                now = time.time()
            for i in range(len(handlers)):
                handler = handlers[i]
                result = handler.join(0)
                if result is None and not handler.is_alive():
                    logging.info("Handler finished")
                    handlers.remove(handler)
                    break
                time.sleep(0)
        for p in self._pool:
            p.join()

    @staticmethod
    def _join_exited_workers(pool):
        """Cleanup after any worker processes which have exited due to reaching
        their specified lifetime.  Returns True if any workers were cleaned up.
        """
        cleaned = False
        for i in reversed(range(len(pool))):
            worker = pool[i]
            if worker.exitcode is not None:
                # worker exited
                logging.info("One of the workers exited with an error!")
                multiprocessing.pool.util.debug("cleaning up worker %d" % i)
                worker.join()
                cleaned = True
                del pool[i]
        return cleaned


def _replacement_context_pool(self, processes=None, initializer=None, initargs=(), maxtasksperchild=None):
    """Returns a process pool object"""
    return ReplacementPool(processes, initializer, initargs, maxtasksperchild, context=self.get_context())


multiprocessing.context.SpawnContext.Pool = _replacement_context_pool


def return_pool(workers=None):
    if workers is None:
        workers = MAX_POOL_WORKERS
    elif workers > MAX_POOL_WORKERS:
        logging.warning(
            f"Asked for more workers than MAX_POOL_LIMIT. Reducing to match limit. Please override env variable if you wish to override."
        )
        workers = MAX_POOL_WORKERS

    logging.info(f"Returning a pool - number of workers {workers}")
    context = multiprocessing.get_context("spawn")
    logging_queue = logger_init(context)
    multiprocessing.pool.worker = wrapped_worker
    pool = context.Pool(workers, worker_init, [logging_queue, get_context()])
    no_of_workers_allocated = pool._processes
    if no_of_workers_allocated < workers:
        logging.info(
            f"Worker pool has less workers {no_of_workers_allocated} than required {workers} - worker concurrency and subsequency results are compromised!"
        )
    return pool


def AddSubVegaTime(secs):
    if secs > 0:
        return int(api.grpc_stub_trd_data_v2.GetVegaTime(Empty()).timestamp) + int(secs) * 1000000000
    elif secs < 0:
        newTime = int(api.grpc_stub_trd_data_v2.GetVegaTime(Empty()).timestamp) - abs(int(secs)) * 1000000000
        # print(newTime)
        return newTime
    else:
        return None


def is_json(myjson):
    try:
        json.loads(myjson)
    except ValueError as e:
        return False
    return True


def scan_events(
    evts,
    marketId=None,
    trader=None,
    tmout=None,
    pubkey=None,
    ref=None,
    prop=None,
    state=None,
    search_list=None,
    OnlyFirstOrder=True,
    extra=None,
    node_id=None,
    epoch_seq=None,
    rows_reqd=None,
    version=None,
    tx_hash=None,
    order_id=None,
):
    if tmout is None:
        tmout = time.time() + 10

    # avoid very large timeout loops
    expected_wait = tmout - time.time()
    if expected_wait > settings.max_timeout_s:
        raise AssertionError(
            f"Timeout supplied {expected_wait=}s above acceptable limit {settings.max_timeout_s}s - failing"
        )
    # collect events from txt and filter if provided
    if search_list is None:
        search_list = []
    if not isinstance(search_list, list):
        search_list = [search_list]
    events_selected = []
    eventscanner_path = f"{ROOT_DIR}/eventscanner/"

    # cap timeout if needed for open proposals
    if state and "STATE_OPEN" in state and (tmout - time.time()) > 30:
        logging.info("Event bus search timeout capped")
        tmout = time.time() + 30

    evts = [evts] if isinstance(evts, str) else evts
    for event_type in evts:
        start_scan = time.time()
        logging.info(
            f"{event_type} scan - timeout is {int(tmout - time.time())}s - filters=nodeID {node_id} epoch={epoch_seq} marketId={marketId} trader={trader} pubkey={pubkey} ref={ref} prop={prop} state={state} tx_hash={tx_hash} OnlyFirstOrder={OnlyFirstOrder} version={version} search_list={search_list} rows_reqd={rows_reqd}"
        )
        if type(event_type) is str:
            logfilepath = eventscanner_path + event_type + ".txt"
            waiting_for_file = False
            while not pathlib.Path(logfilepath).exists():
                if time.time() > tmout:
                    return (
                        events_selected  # TODO: this is broken - the result is depending on order of events in "evts"
                    )
                if not waiting_for_file:
                    waiting_for_file = True
                    logging.info(
                        f"{event_type} scan - didn't find log file for {event_type}. Scanner may not have created file yet. Waiting patiently until {tmout}..."
                    )
                time.sleep(0.2)

            with open(logfilepath, "r") as logfile:
                rows_collected = 0
                while time.time() < tmout:
                    lets_return = False
                    logfile.seek(0)
                    for row in logfile:
                        if not is_json(row):
                            continue
                        if tx_hash and not row_check(row, tx_hash):
                            continue
                        add_row = False
                        # if row not already added to list
                        if row not in events_selected:
                            add_row = False

                            if "ORDER_EXPIRY" in event_type:
                                if row_check(row, marketId):
                                    try:
                                        found_ord = [ord for ord in row["expiredOrders"]["orderIds"] if ord == order_id]
                                        if len(found_ord) == 1:
                                            add_row = True
                                    except:
                                        continue

                            if "EPOCH" in event_type:
                                block_id_json_row = int(json.loads(row)["id"].split("-", 1)[0])
                                if not extra or (block_id_json_row > int(extra)):
                                    add_row = True

                            # votes - collect single matching proposal vote event
                            if "VOTE" in event_type:
                                if row_check(row, prop):
                                    if len(search_list) > 0:
                                        if search_list[0] != "and":
                                            if not any([search_string in row for search_string in search_list]):
                                                continue

                                        else:
                                            # skip 'and' in pos 0
                                            if not all(
                                                [
                                                    search_list[search_index] in row
                                                    for search_index in range(1, len(search_list))
                                                ]
                                            ):
                                                continue
                                    add_row = True

                            if "PROPOSAL" in event_type:
                                # proposals with known ID, ref and known State reqd - single record event
                                if row_check(row, state) and row_check(row, ref) and row_check(row, tx_hash):
                                    add_row = True
                                    # lets_return = True

                            # return specific order events if ref supplied
                            if "ORDER" in event_type:
                                version_string = f'"version":"{version}'
                                if (
                                    row_check(row, state)
                                    and row_check(row, ref)
                                    and row_check(row, trader)
                                    and row_check(row, marketId)
                                ):
                                    if not version or row_check(row, version_string):
                                        if len(search_list) > 0 and not any(
                                            [search_string in row for search_string in search_list]
                                        ):
                                            continue
                                        add_row = True
                                        if OnlyFirstOrder:  # only interested in one order to lets return
                                            lets_return = True
                                        # If we've otherwise now found the right number of events
                                        elif rows_reqd and len(events_selected) >= rows_reqd:
                                            lets_return = True

                            if "TRADE" in event_type:
                                if row_check(row, marketId):
                                    if len(search_list) > 0 and not all(
                                        [search_string in row for search_string in search_list]
                                    ):
                                        continue
                                    else:
                                        add_row = True

                            if any(substring in event_type for substring in ["DEPOSIT", "WITHDRAWAL"]):
                                if row_check(row, pubkey) and row_check(row, state):
                                    if len(search_list) > 0 and not any(
                                        [search_string in row for search_string in search_list]
                                    ):
                                        continue
                                    add_row = True

                            if "STAKE" in event_type:
                                if row_check(row, extra) and row_check(row, state):
                                    add_row = True
                                    lets_return = True
                                else:
                                    if row_check(row, pubkey):
                                        add_row = True

                            if event_type == "BUS_EVENT_TYPE_MARKET_DATA":
                                if row_check(row, marketId):
                                    if len(search_list) > 0:
                                        if not any([search_string in row for search_string in search_list]):
                                            continue
                                        else:
                                            add_row = True
                                    else:
                                        add_row = True

                            if event_type == "BUS_EVENT_TYPE_RISK_FACTOR":
                                if row_check(row, marketId):
                                    add_row = True

                            if event_type == "BUS_EVENT_TYPE_LIQUIDITY_PROVISION":
                                version_string = f'"version":"{version}'
                                if not version or row_check(row, version_string):
                                    if row_check(row, marketId) and all(
                                        [search_string in row for search_string in search_list]
                                    ):
                                        add_row = True
                                        if OnlyFirstOrder:
                                            lets_return = True

                            if event_type == "BUS_EVENT_TYPE_VALIDATOR_SCORE":
                                if row_check(row, epoch_seq) and row_check(row, node_id):
                                    add_row = True
                                    lets_return = True

                            if event_type == "BUS_EVENT_TYPE_LEDGER_MOVEMENTS":
                                if len(search_list) > 0 and not all(
                                    [search_string in row for search_string in search_list]
                                ):
                                    continue
                                add_row = True

                            if event_type == "BUS_EVENT_TYPE_VALIDATOR_RANKING":
                                parsed_row = json.loads(row)["rankingEvent"]
                                if row_check(row, node_id) and parsed_row["epochSeq"] == epoch_seq:
                                    add_row = True

                            if event_type == "BUS_EVENT_TYPE_VALIDATOR_UPDATE":
                                if len(search_list) > 0 and not all(
                                    [search_string in row for search_string in search_list]
                                ):
                                    continue
                                add_row = True

                            if event_type == "BUS_EVENT_TYPE_ERC20_MULTI_SIG_SIGNER_EVENT":
                                if len(search_list) > 0 and not all(
                                    [search_string in row for search_string in search_list]
                                ):
                                    continue
                                add_row = True

                            if event_type == "BUS_EVENT_TYPE_SETTLE_DISTRESSED":
                                if row_check(row, marketId) and row_check(row, pubkey):
                                    add_row = True
                                    lets_return = True

                            if event_type == "BUS_EVENT_TYPE_TRANSACTION_RESULT":
                                if all([row_check(row, item) for item in search_list]):
                                    add_row = True
                                    lets_return = True

                            if "TRANSFER" in event_type:
                                if len(search_list) > 0 and not all(
                                    [search_string in row for search_string in search_list]
                                ):
                                    continue
                                add_row = True

                            if event_type == "BUS_EVENT_TYPE_ACCOUNT":
                                if row_check(row, marketId) and row_check(row, tx_hash):
                                    if len(search_list) > 0:
                                        if all([search_string in row for search_string in search_list]):
                                            add_row = True
                                        else:
                                            continue
                                    else:
                                        add_row = True

                            if event_type in ["BUS_EVENT_TYPE_REWARD_PAYOUT_EVENT", "BUS_EVENT_TYPE_KEY_ROTATION"]:
                                if row_check(row, epoch_seq):
                                    if len(search_list) > 0:
                                        if all([str(search_string) in row for search_string in search_list]):
                                            add_row = True
                                        else:
                                            continue
                                    else:
                                        add_row = True

                            if event_type in ["BUS_EVENT_TYPE_ASSET"]:
                                if row_check(row, epoch_seq):
                                    if len(search_list) > 0:
                                        if all([str(search_string) in row for search_string in search_list]):
                                            add_row = True
                                        else:
                                            continue
                                    else:
                                        add_row = True

                            if event_type in [
                                "BUS_EVENT_TYPE_ETHEREUM_KEY_ROTATION",
                                "BUS_EVENT_TYPE_ERC20_MULTI_SIG_SIGNER_REMOVED",
                                "BUS_EVENT_TYPE_ERC20_MULTI_SIG_SIGNER_ADDED",
                            ]:
                                if row_check(row, tx_hash):
                                    if len(search_list) > 0:
                                        if all([str(search_string) in row for search_string in search_list]):
                                            add_row = True
                                        else:
                                            continue
                                    else:
                                        add_row = True

                            if event_type == "BUS_EVENT_TYPE_AUCTION":
                                if row_check(row, marketId) and row_check(row, search_list[0]):
                                    add_row = True
                                    # lets_return = True
                            if event_type == "BUS_EVENT_TYPE_MARKET_UPDATED":
                                if row_check(row, marketId):
                                    if len(search_list) > 0:
                                        if not any([search_string in row for search_string in search_list]):
                                            continue
                                        else:
                                            add_row = True
                                    else:
                                        add_row = True

                            if event_type == "BUS_EVENT_TYPE_ORACLE_DATA":
                                if row_check(row, pubkey):
                                    if len(search_list) > 0:
                                        if not any([search_string in row for search_string in search_list]):
                                            continue
                                        else:
                                            add_row = True
                                    else:
                                        add_row = True
                            if event_type == "BUS_EVENT_TYPE_ORACLE_SPEC":
                                if row_check(row, pubkey):
                                    if len(search_list) > 0:
                                        if not any([search_string in row for search_string in search_list]):
                                            continue
                                        else:
                                            add_row = True
                                    else:
                                        add_row = True
                            if event_type == "BUS_EVENT_TYPE_DELEGATION_BALANCE":
                                if row_check(row, tx_hash):
                                    add_row = True
                                    lets_return = True
                            if event_type == "BUS_EVENT_TYPE_PROTOCOL_UPGRADE_PROPOSAL":
                                # If we supplied search list and don't match it, skip this row.
                                if len(search_list) != 0 and not all(
                                    [search_string in row for search_string in search_list]
                                ):
                                    continue
                                # Or if we don't mach the tx_hash
                                if not row_check(row, tx_hash):
                                    continue
                                add_row = True
                                lets_return = True

                            if event_type == "BUS_EVENT_TYPE_TIME_UPDATE":
                                # If we supplied search list and don't match it, skip this row.
                                if len(search_list) != 0 and not all(
                                    [search_string in row for search_string in search_list]
                                ):
                                    continue
                                add_row = True
                            if event_type == "BUS_EVENT_TYPE_FUNDING_PERIOD_DATA_POINT":
                                if not row_check(row, marketId):
                                    continue
                                if len(search_list) > 0 and not all(
                                    [search_string in row for search_string in search_list]
                                ):
                                    continue
                                add_row = True
                                lets_return = True
                            if event_type == "BUS_EVENT_TYPE_BEGIN_BLOCK":
                                if len(search_list) != 0 and not all(
                                    [search_string in row for search_string in search_list]
                                ):
                                    continue
                                add_row = True
                            if event_type == "BUS_EVENT_TYPE_REFEREE_JOINED_REFERRAL_SET":
                                if row_check(row, tx_hash):
                                    add_row = True
                                    lets_return = True
                            if event_type == "BUS_EVENT_TYPE_REFERRAL_SET_CREATED":
                                if row_check(row, tx_hash):
                                    add_row = True
                                    lets_return = True
                            if event_type == "BUS_EVENT_TYPE_TEAM_CREATED":
                                if row_check(row, tx_hash):
                                    add_row = True
                                    lets_return = True
                            if event_type == "BUS_EVENT_TYPE_TEAM_UPDATED":
                                if row_check(row, tx_hash):
                                    add_row = True
                                    lets_return = True
                            if (
                                event_type == "BUS_EVENT_TYPE_REFERRAL_PROGRAM_STARTED"
                                or event_type == "BUS_EVENT_TYPE_REFERRAL_PROGRAM_UPDATED"
                                or event_type == "BUS_EVENT_TYPE_REFERRAL_PROGRAM_ENDED"
                            ):
                                if row_check(row, prop):
                                    add_row = True
                                    lets_return = True

                            if event_type in [
                                "BUS_EVENT_TYPE_VOLUME_DISCOUNT_PROGRAM_STARTED",
                                "BUS_EVENT_TYPE_VOLUME_DISCOUNT_PROGRAM_UPDATED",
                                "BUS_EVENT_TYPE_VOLUME_DISCOUNT_PROGRAM_ENDED",
                            ]:
                                if len(search_list) > 0:
                                    if all([str(search_string) in row for search_string in search_list]):
                                        add_row = True
                            if event_type == "BUS_EVENT_TYPE_PARTY_ACTIVITY_STREAK":
                                if row_check(row, epoch_seq):
                                    if len(search_list) > 0:
                                        if all([str(search_string) in row for search_string in search_list]):
                                            add_row = True
                                            lets_return = True
                                        else:
                                            continue

                        if add_row:
                            events_selected.append(row)
                            rows_collected += 1
                            if rows_reqd is not None and rows_collected == rows_reqd:
                                logging.info(f"{event_type} scan - reached maximum required event rows {rows_reqd}")
                                lets_return = True
                            if lets_return:
                                logging.debug(f"Found event - short circuit event scanner")
                                tmout = 0
                                # Initial just breaks out of the for loop in the log file
                                break
                    if lets_return:
                        # Second break jumps out of the while loop.
                        break
                    time.sleep(0.1)

            elapsed_scan = time.time() - start_scan
            logging.info(f"{event_type} scan - completed - found {len(events_selected)} event(s) in {elapsed_scan}secs")
            logging.debug("{event_type} scan - events collected %s" % [event for event in events_selected])

    stream = events_selected
    return stream


def row_check(row, filter):
    if filter is None:
        return True
    # If we were given a list, finding any is acceptable.
    if type(filter) == list:
        return any([f for f in filter if f in row])
    return True if filter in row else False


def get_epoch_for_event(event):
    """Returns the epoch that a particular event was in."""
    if isinstance(event, str):
        json_dict = json.loads(event)
    else:
        json_dict = event
    event_block_height = int(json_dict["id"].split("-")[0])
    epoch = networkMod.get_api_epoch_data()
    epoch_num = int(epoch["seq"])
    epoch_first_block = int(epoch["timestamps"]["firstBlock"])
    epoch_last_block = int(epoch["timestamps"]["lastBlock"])
    if event_block_height >= epoch_first_block:
        if epoch_last_block == 0:
            return epoch_num
        else:
            raise AssertionError("Block height is for an epoch we have not seen yet")
    while event_block_height > epoch_last_block and epoch_num > 0:
        epoch_num -= 1
        epoch = networkMod.get_api_epoch_data(id=epoch_num)
        epoch_first_block = int(epoch["timestamps"]["firstBlock"])
        if event_block_height >= epoch_first_block:
            return epoch_num
    raise AssertionError(f"Could not find epoch for event")


def block_height_from_event(event):
    """Returns the block height from an event"""
    if isinstance(event, str):
        event = json.loads(event)
    event_id = event["id"]
    return block_height_from_event_id(event_id)


def block_height_from_event_id(event_id):
    """Returns the block height from an event id"""
    return int(event_id.split("-")[0])


def get_epoch_data_for_event(event: dict, timeout_secs=None):
    """Similar to above but returns epoch object, and doesn't look at multiple epochs"""
    start = time.time()
    while True:
        try:
            height = block_height_from_event_id(event["id"])
            req = api.trd_v2.GetEpochRequest(block=height)
            resp = api.grpc_stub_trd_data_v2.GetEpoch(req)
            return resp.epoch
        except grpc._channel._InactiveRpcError as e:
            if e.details() != "NotFound error":
                raise e
            if timeout_secs is None:
                raise e
            if time.time() > start + timeout_secs:
                raise e
            time.sleep(1)


def get_vegatime_for_block_height(height):
    """Returns the vegatime time of the block at the given height."""
    block_event = scan_events(
        busEventTypeDict.get("BeginBlock")["Name"],
        search_list=f'"id":"{height}-1',
        rows_reqd=1,
    )[0]
    return get_vegatime_for_block_event(block_event)


def get_vegatime_for_block_event(event):
    """Returns the vegatime of the block. Provided event must either be the event string or json dict."""
    if isinstance(event, str):
        json_dict = json.loads(event)
    else:
        json_dict = event
    event_block_height = int(json_dict["id"].split("-")[0])
    from modules.utils.tendermint import block_details

    details = block_details(event_block_height, tmout=0)
    return details["block"]["header"]["time"]


def vega_time_to_timestamp(vega_time):
    """Converts a vega time string to a python datettime timestamp"""
    desired_date_precision = 26  # Vega sometimes strips/adds precision
    from_zone = tz.tzutc()
    to_zone = tz.tzlocal()
    dt = datetime.datetime.strptime(
        vega_time[:desired_date_precision].strip("Z"),
        "%Y-%m-%dT%H:%M:%S.%f",
    )
    # Correct timestamp, then return
    dt = dt.replace(tzinfo=from_zone)
    return dt.timestamp()


def pause_until_scanner_ready(event_type, max_wait=10):
    logging.debug(f"waiting for scanner for {event_type} to be ready")
    now = time.time()
    eventscanner_path = f"{ROOT_DIR}/eventscanner/"
    logfilepath = eventscanner_path + event_type + ".txt"
    while not os.path.exists(logfilepath):
        if time.time() > now + max_wait:
            assert False, f"scanner for {event_type} did not start in time"
        time.sleep(0.2)


def get_node_types():
    found_tendermint = []
    found_ersatz = []
    found_pending = []
    nodes = networkMod.get_node_details()

    for n in nodes:
        if n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_PENDING":
            found_pending.append(n)
        elif n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_ERSATZ":
            found_ersatz.append(n)
        elif n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT":
            found_tendermint.append(n)

    return found_tendermint, found_ersatz, found_pending


def wait_for_node_types(n_tendermint, n_ersatz, n_pending, do_assert=True):
    """
    Wait until the data-node reports the given number of each validator type
    """
    logging.info(f"waiting for node types (tm, ez, pending) {n_tendermint} {n_ersatz} {n_pending}...")

    now = time.time()
    while time.time() <= now + 90:
        found_tendermint, found_ersatz, found_pending = get_node_types()
        if n_tendermint == len(found_tendermint) and n_ersatz == len(found_ersatz) and n_pending == len(found_pending):
            logging.info("node types as expected")
            return found_tendermint, found_ersatz, found_pending
        logging.info(
            f"current node sets (tm, ez, pending) {len(found_tendermint)} {len(found_ersatz)} {len(found_pending)}"
        )
        time.sleep(1)

    if not do_assert:
        return found_tendermint, found_ersatz, found_pending

    assert (
        False
    ), f"expected (tm, ez, pending) {n_tendermint} {n_ersatz} {n_pending} found {len(found_tendermint)} {len(found_ersatz)} {len(found_pending)}"


def wait_for_node_removal(node_id, max_epoch_wait=15):
    """
    Wait until the node is no longer registered with the network because its been inactive for too long
    """
    logging.info(f"waiting for nodeid {node_id} to be removed due to inactivity")
    now = networkMod.get_api_epoch_data()["seq"]

    while True:
        epoch = networkMod.get_api_epoch_data()

        found = False
        for validator in epoch["validators"]:
            if validator["id"] == node_id:
                found = True
                break

        if not found:
            return  # its gone, good

        assert (
            int(epoch["seq"]) < int(now) + max_epoch_wait
        ), f"expected {node_id} to be removed from network due to inactivity, but it was not"
        pause_until_new_epoch()


def wait_until_epoch_length_updated(epoch_length):
    timeout = 5 * 60
    now = time.time()
    epoch_data = networkMod.getEpochData()
    epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
    epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    cur_epoch = epoch_data.epoch.seq
    last_epoch = 0

    while (epoch_expiry - epoch_start) != epoch_length and time.time() - now < timeout:
        if cur_epoch > last_epoch:
            logging.info(
                f"Waiting for updated epoch length {epoch_length}. Epoch: {cur_epoch} Length: {epoch_expiry - epoch_start}"
            )
            logging.info(f"Time until current epoch expiry: {epoch_expiry - now}")
        time.sleep(0.2)
        last_epoch = cur_epoch
        epoch_data = networkMod.getEpochData()
        cur_epoch = epoch_data.epoch.seq
        epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
        epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    assert (
        time.time() - now < timeout
    ), f"Timed out waiting for epoch length to update. Expected: {epoch_length} Current length: {epoch_expiry - epoch_start}"
    logging.info(f"Epoch length updated. Epoch: {cur_epoch} Length: {epoch_expiry - epoch_start}")


def reset_epoch(context, epoch_len="5s"):
    """
    Ensures the epoch length is set to the value specified. Returns True if a change was made, and False if the value
    was already set.
    """
    cur_epoch = networkMod.get_network_param("validators.epoch.length").network_parameter.value
    if not cur_epoch == str(epoch_len):
        logging.info(f"Resetting epoch length for tests from {cur_epoch} to {epoch_len}")
        proposer = context["valid_proposer"][0][0] if "valid_proposer" in context else None
        governMod.param_change(
            context,
            proposer=proposer,
            voter=proposer,
            keyChange="validators.epoch.length",
            valChange=epoch_len,
        )
        if epoch_len[-1] == "s":
            wait_until_epoch_length_updated(int(epoch_len[:-1]))
        elif epoch_len[-1] == "m":
            wait_until_epoch_length_updated(int(epoch_len[:-1]) * 60)
        else:
            raise AssertionError(f"Update function to cope with other time periods: {epoch_len[:-1]}")
        governMod.check_network_param("validators.epoch.length", epoch_len)
        return True
    logging.info(f"Epoch length already set to: {epoch_len}")
    return False


def inverse_trader_lookup(context, pubkey):
    assert len(pubkey) == 64, "Supplied pubkey is not 64 chars"
    logging.info(f"looking for pubkey: {pubkey}")
    try:
        trader = next(key for key, value in context["pubkeys"].items() if value == pubkey)
    except StopIteration:
        logging.info(f"Cant reverse lookup trader from pubkey {pubkey} - using vegawallet list cmd")
        trader = find_wallet(pubkey)
        if trader is None:
            return None
        logging.info(f"Found wallet {trader} for pubkey {pubkey}")
        context["pubkeys"][trader] = pubkey
    return trader


def trader_lookup(trader_id):
    return get_context()["pubkeys"][trader_id]


def inverse_asset_lookup(context, assetId):
    trader = next(key for key, value in context.items() if value == assetId)
    return trader


def staked_vega_eth_account_lookup(stakeholder):
    """Returns the eth account used to stake vega to an account."""
    # stakeholder lists in the context object are stored as tuples of wallet_id, pubkey, eth key.
    stakeholder_lists = [
        value
        for key, value in get_context().items()
        if isinstance(value, list) and len(value) > 0 and len(value[0]) == 3
    ]
    for st_list in stakeholder_lists:
        for tp in st_list:
            if tp[0] == stakeholder:
                logging.info(f"Eth account for trader {stakeholder} is {tp[2]}")
                return tp[2]
    raise AssertionError(f"Did not find record for staking eth account for trader {stakeholder} in {stakeholder_lists}")


def market_profile(profile):
    profile.append = {"closeTimeOffset": 6, "enactTimeOffset": 8}
    return profile


def pm_market_profile():
    p = {
        "closeTimeOffset": 6,
        "enactTimeOffset": 8,
        "horizon": 5,
        "probability": 0.95,
        "auctExt": 6,
        "sgm": 2.0,
    }
    return p


def get_transaction_result_by_hash(txHash, timeout=10):
    logging.info(f"Scanning TransactionResult using {txHash=}")
    return scan_events(
        busEventTypeDict.get("TransactionResult")["Name"],
        search_list=[txHash],
        tmout=time.time() + timeout,
        rows_reqd=1,
    )


def get_transaction_result(attributes: list, timeout=10):
    logging.info(f"Scanning TransactionResult using {attributes=}")
    return scan_events(
        busEventTypeDict.get("TransactionResult")["Name"],
        search_list=attributes,
        tmout=time.time() + timeout,
        rows_reqd=1,
    )


def find_failed_transaction_by_hash(txHash, timeout=10):
    ebus_evnts = get_transaction_result_by_hash(txHash, timeout)
    if len(ebus_evnts) == 1:
        if "failure" not in json.loads(ebus_evnts[0])["transactionResult"]:
            logging.info(f"Transaction result found for hash {txHash}, which did not fail.")
            ebus_evnts = []
    if len(ebus_evnts) == 0:
        logging.info(f"No TX Error events with txHash {txHash}")
        return ""
    return ebus_evnts[0]


def find_tx_errors(search_string):
    search_list = search_string if type(search_string) == list else [search_string]
    ebus_evnts = scan_events(
        busEventTypeDict.get("TransactionResult")["Name"],
        search_list=search_list,
        tmout=time.time() + 10,
    )
    if len(ebus_evnts) == 1:
        if "failure" not in json.loads(ebus_evnts[0])["transactionResult"]:
            logging.info(f"Transaction result found for hash {search_string}, which did not fail.")
            ebus_evnts = []
    if len(ebus_evnts) == 0:
        logging.info(f"Failed to find TxErrEvent with search string {search_string}")
        return []
    return ebus_evnts


def reset_dependent_parameters(context, param_key):
    """
    Reset dependent network parameters in an order which will prevent and error i.e
    if np1 must be > np2 but and a test has change np1 10 -> 5 and np2 7 -> 2, if we
    try to reset np2 first it will fail because 7 > 5.
    """

    # these are pairs of network parameters whoe values are dependent on other. They are such that the first in the pair
    # must have a bigger value then the second, and there for must be reset first if resetting increases their value
    dependent_parameters = [("network.validators.tendermint.number", "network.validators.multisig.numberOfSigners")]

    for param_pair in dependent_parameters:
        if param_pair[0] not in context[param_key]:
            continue
        if param_pair[1] not in context[param_key]:
            continue

        old_value = context[param_key][param_pair[0]]
        current_value = networkMod.return_network_param(param_pair[0])

        old_value_1 = context[param_key][param_pair[1]]
        current_value_1 = networkMod.return_network_param(param_pair[1])

        # If there is no change in the network param values , then don't try to reset the network params
        if int(old_value) == int(current_value) and int(old_value_1) == int(current_value_1):
            continue

        do_first_first = int(old_value) > int(current_value)

        if do_first_first:
            governMod.param_change(context, param_pair[0], old_value)

        governMod.param_change(context, param_pair[1], context[param_key][param_pair[1]])

        if not do_first_first:
            governMod.param_change(context, param_pair[0], old_value)


@timefunc
def reset_network_params(context, param_key=test_level_param_changes, clear_context=True):
    """
    teardown param changes and reset back to original setting
    """
    if param_key in context:
        if type(context[param_key]) != dict:
            raise AssertionError(f"context param for checking is not a dict {context[param_key]}")
        epoch_param = "validators.epoch.length"
        # if epoch reset needed - do this first
        if "validators.epoch.length" in context[param_key]:
            reset_epoch(context, context[param_key][epoch_param])

        epoch = networkMod.getEpochData().epoch.seq
        logging.info(f"Network Param reset - starting ({epoch=}")

        reset_dependent_parameters(context, param_key)

        # It's possible for network parameters to be overridden using Jenkins params
        # And they are stored in the env variable - SYSTEM_TESTS_NETWORK_PARAM_OVERRIDES
        # So first loop through those network params and assert that those vales are reset if required
        exception_list = [epoch_param]
        for key, val in SYSTEM_TESTS_NETWORK_PARAM_OVERRIDES.items():
            if key not in exception_list:
                current_val = networkMod.return_network_param(key)
                if current_val != val:
                    logging.info(f"Resetting overriden param {key} to {val} was {current_val}")
                    governMod.param_change(context, key, val)
                # Now add the key to the exception list so that the same keys aren't reset again in the below loop
                exception_list.append(key)

        already_reset_epoch = False
        for key, val in context[param_key].items():
            if key not in exception_list:
                logging.debug(f"Comparing param {key} : {val}")
                current_val = networkMod.return_network_param(key)
                if current_val != val:
                    logging.info(f"Resetting param {key} to {val} was {current_val}")
                    governMod.param_change(context, key, val)
        if clear_context:
            context[param_key] = {}
        logging.info(f"Network Param reset - completed")
    else:
        logging.info(f"param_key param set empty - nothing to reset")


def get_bond_penalty_ledger_events(market_id, lp_trader, current_epoch_no):
    """
    Bond penalty tx for the current epoch is emitted after the end block of the current epoch
    but before start block of next epoch
    """
    # get start block of current epoch
    start_block_for_epoch = networkMod.getEpochData(id=current_epoch_no).epoch.timestamps.first_block
    # roll to next epoch so that bond penalty event is emitted
    pause_until_new_epoch()

    search_list = [
        market_id,
        txferTypeDict["SLABondPenalty"]["Name"],
        settings.get_context()["pubkeys"][lp_trader],
        accTypeDict["Bond"]["Name"],
        accTypeDict["Insurance"]["Name"],
    ]
    # get all bond penalty events in ledger
    bond_penalty_ledger = scan_events(
        busEventTypeDict.get("Txfer")["Name"],
        search_list=search_list,
        tmout=time.time() + 5,
    )

    filter_ledger_by_epoch = []
    for entry in bond_penalty_ledger:
        entry_block = int(json.loads(entry)["id"].split("-")[0])
        # only interested in the event for current epoch
        if entry_block > start_block_for_epoch:
            filter_ledger_by_epoch.append(entry)

    return filter_ledger_by_epoch


def get_bond_slashing_ledger_events(market_id, lp_trader):
    search_list = [
        market_id,
        txferTypeDict["BondSlashing"]["Name"],
        settings.get_context()["pubkeys"][lp_trader],
        accTypeDict["Bond"]["Name"],
        accTypeDict["Insurance"]["Name"],
    ]
    # get all bond penalty events in ledger
    bond_penalty_ledger = scan_events(
        busEventTypeDict.get("Txfer")["Name"],
        search_list=search_list,
        tmout=time.time() + 5,
    )

    return bond_penalty_ledger


def get_entry_from_ledger_event(
    events, transfer_type, from_account_type, to_account_type, from_market=None, from_trader=None
):
    """
    From a single ledger event, retrieve a specific entry, using all the criteria above
    """
    found_entry = []
    match_criteria = {
        "transfer_type": {"expected": transfer_type, "actual": ""},
        "from_account_type": {"expected": from_account_type, "actual": ""},
        "to_account_type": {"expected": to_account_type, "actual": ""},
    }
    if from_market:
        match_criteria.update({"from_market": {"expected": from_market, "actual": ""}})
    if from_trader:
        match_criteria.update(
            {"from_trader": {"expected": settings.get_context()["pubkeys"][from_trader], "actual": ""}}
        )

    for event in events:
        json_event = json.loads(event)
        for entries in json_event["ledgerMovements"]["ledgerMovements"]:
            for entry in entries["entries"]:
                match_criteria["from_account_type"]["actual"] = entry["fromAccount"]["type"]
                match_criteria["to_account_type"]["actual"] = entry["toAccount"]["type"]
                match_criteria["transfer_type"]["actual"] = entry["type"]

                if from_market:
                    if "marketId" in entry["fromAccount"]:
                        match_criteria["from_market"]["actual"] = entry["fromAccount"]["marketId"]
                    else:
                        match_criteria["from_market"]["actual"] = ""

                if from_trader:
                    if "owner" in entry["fromAccount"]:
                        match_criteria["from_trader"]["actual"] = entry["fromAccount"]["owner"]
                    else:
                        match_criteria["from_trader"]["actual"] = ""

                found = True
                for criteria in match_criteria:
                    if match_criteria[criteria]["expected"] != match_criteria[criteria]["actual"]:
                        found = False
                        break

                if found:
                    found_entry.append(entry)

    # should never have a duplicate entry
    assert len(found_entry) == 1, f"Found duplicate entries in ledger envent {found_entry=}"
    return found_entry[0]


def formatNumber(num):
    if num % 1 == 0:
        return int(num)
    else:
        return num


def wait_next_block(no_of_blocks=1, start_block=None):
    if start_block is None:
        start_block = networkMod.get_api_statistics().statistics.block_height
    assert type(start_block) == int, f"Start block must be an integer"
    logging.info(f"Block height was {start_block}")
    new_block = start_block
    while new_block < start_block + no_of_blocks:
        time.sleep(0.2)
        new_block = networkMod.get_api_statistics().statistics.block_height
    logging.info(f"Block height now {new_block}")


def wait_for_block_height(target_height):
    height = networkMod.get_api_statistics().statistics.block_height
    assert type(target_height) == int, f"Height  must be an integer"
    timeout = (target_height - height) * 3 + 10  # Allow ~3 blocks per second plus 10 seconds, to be fairly safe.
    logging.info(f"Target block height is {target_height}. Current is: {height}. Waiting max {timeout} seconds.")
    now = time.time()
    while height < target_height and time.time() < now + timeout:
        height = networkMod.get_api_statistics().statistics.block_height
    assert height >= target_height
    logging.info(f"Block height now {height}")


def wait_for_signer_event(eth_address, event_type, nonce, max_wait=90):
    """
    Find any validator updates that happen
    """
    eth_address = get_w3().to_checksum_address(eth_address)
    logging.info(f"looking for event type {event_type} for address {eth_address}")

    signer_events = scan_events(
        busEventTypeDict.get("ERC20SignerEvent")["Name"],
        tmout=time.time() + max_wait,
        search_list=[
            eth_address,
            event_type,
            nonce,
        ],
        rows_reqd=1,
    )
    signer_events = [json.loads(e) for e in signer_events]
    for e in signer_events:
        logging.info(e)
    assert len(signer_events) > 0


def wait_for_validator_update(vega_pubkey, from_epoch, assert_results=True):
    """
    Find a validator-update event for the given vega key being in the given epoch.
    There should only ever be one per epoch.
    """
    logging.info(f"looking for validator update for {vega_pubkey} in epoch {from_epoch}")
    update_events = scan_events(
        busEventTypeDict.get("ValidatorUpdate")["Name"],
        tmout=time.time() + 20,
        search_list=[
            vega_pubkey,
            str(from_epoch),
        ],
        rows_reqd=1,
    )
    logging.info(f"found {len(update_events)} update events")
    update_events = [json.loads(e) for e in update_events]
    for evt in update_events:
        logging.info(f"{evt}")
    if assert_results:
        assert len(update_events) == 1, f"should only have one validator update for epoch, got {len(update_events)}"
    return update_events[0]


def announce_node_to_pending(network_node, pubkey, index, assert_results=True):
    logging.info(f"announcing node with pubkey {pubkey} into the validator set")

    tokens = networkMod.return_network_param("reward.staking.delegation.minimumValidatorStake")
    if tokens != "0":
        networkMod.set_stake_holder(
            get_context(), int(tokens), eth_account=index, pub_wallet=pubkey, already_scaled=True
        )
    network_node.wait_until_ready()

    from_epoch = int(networkMod.getEpochData().epoch.seq) + 1
    announce_node(network_node, from_epoch)
    validator_update = wait_for_validator_update(pubkey, from_epoch, assert_results=assert_results)
    logging.info(f"found update event: {validator_update}")
    node_id = validator_update["validatorUpdate"]["nodeId"]

    while int(networkMod.get_api_epoch_data()["seq"]) < int(from_epoch):
        pause_until_new_epoch()

    networkMod.get_node_details(node=node_id)
    return node_id


def announce_nodes_to_pending(node_list: list):
    threads = []
    for new_node in node_list:
        thread = threading.Thread(
            target=announce_node_to_pending, args=(new_node["network_node"], new_node["pubKey"], new_node["index"])
        )
        threads.append(thread)
        thread.start()

    for t in threads:
        t.join()


def submit_transfers(transfers: List[Transfers], reward_market_lists: List[List[str]]):
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor() as executor:
        for transfer, market_list in zip(transfers, reward_market_lists):
            executor.submit(transfer.transfer_to_reward_account, market_list)


def submit_to_pool(context, func, profile_dict, a_sync=False, duplicate=1, send_context=True, **kwargs):
    profile_dict = profile_dict * duplicate
    logging.info(f"Start - {duplicate=} x {profile_dict}")
    _now = time.time()
    if kwargs.get("pool", None) is not None:
        _pool_instance = kwargs.get("pool")
    else:
        # Limit the number of workers
        workers = min(len(profile_dict), MAX_POOL_WORKERS)
        _pool_instance = return_pool(workers=workers)
    if a_sync:
        _pool_call = _pool_instance.starmap_async
    else:
        _pool_call = _pool_instance.starmap
    args = [(func, dict_kwargs, send_context) for dict_kwargs in profile_dict]

    _worker_results = _pool_call(kwarg_map, args)
    _pool_instance.close()
    _pool_instance.join()
    logging.info(f"End {(time.time() - _now)}s")
    assert len(_worker_results) == len(profile_dict), f"Not all workers completed successfully"
    return _worker_results


def kwarg_map(f, kwargs, send_context=True):
    logging.info(f"-->Submitting {f} task to pool using {kwargs}")
    if send_context:
        return f(settings.get_context(), **kwargs)
    else:
        return f(**kwargs)


class ThreadWithResult(threading.Thread):
    def __init__(self, group=None, target=None, name=None, args=(), kwargs={}, *, daemon=None):
        super(ThreadWithResult, self).__init__(
            group=group, target=target, name=name, daemon=daemon, args=args, kwargs=kwargs
        )
        self.result = None
        self.exception = None

    def run(self):
        """Override default thread implementation to return function values."""
        try:
            if self._target:
                self.result = self._target(*self._args, **self._kwargs)
        except Exception as e:
            logging.exception(f"Exception on child thread.")
            self.exception = e
            # Raising does nothing. Exception is discarded, but we can re-raise in join
            raise
        finally:
            # Avoid a refcycle if the thread is running a function with
            # an argument that has a member that points to the thread.
            del self._target, self._args, self._kwargs

    def join(self, **kwargs):
        super(ThreadWithResult, self).join(**kwargs)
        if self.exception:
            raise self.exception
        return self.result


def create_generic_wallet():
    logging.info("Creating test wallet for all traders")
    recovery_phrase = "testing cherry manage trip absorb logic half number test shed logic purpose"
    wcli = walletsMod.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.importMnemonic("test_wallets_for_all", get_base_url()["walletpass"], recovery_phrase)
    assert r.status_code == 200


def new_trader():
    # generatr randome traderId
    wcli = walletsMod.get_wallet_client(get_base_url()["walletserver"])
    ruser = stringRand(10)
    pubkey = wcli.generatekey(passphrase=good_wallet_pass(), metadata=[{"name": ruser}])
    return ruser, pubkey


def trader_from_pubkey(pubkey):
    wcli = walletsMod.get_wallet_client(get_base_url()["walletserver"])
    keys = wcli.listkeys()["keys"]
    for k in keys:
        if k["key"] == pubkey:
            return k["name"]


def find_wallet(party):
    logging.info(f"Search local wallets for party {party}")
    cmd_wallets_list = list_wallet_keys()["wallets"]
    wcli = walletsMod.get_wallet_client(get_base_url()["walletserver"])
    for wallet in cmd_wallets_list:
        r = wcli.login(wallet, good_wallet_pass())
        if r.status_code == 200:
            wallet_pubkey = wcli.listkeys().json()["keys"][0]["pub"]
            if wallet_pubkey == party:
                return wallet
    return None


def get_new_transaction_identifier():
    return bytes(hex(random.getrandbits(256))[2:], "utf-8")


def fetch_latest_fe_graphql_queries_file():
    """Fetches the latest front-end queries artifact generated by their Generate Queries action."""
    artifacts_url = "https://api.github.com/repos/vegaprotocol/frontend-monorepo/actions/artifacts?name=queries"
    api = get_api()

    # Get a list of the artifacts available
    response = api.geturl(artifacts_url)
    if response.status_code != 200:
        raise Exception(
            f"Failed to fetch latest fe_graphql_queries.json file from {artifacts_url}. Response: {response}"
        )

    artifacts = response.json()["artifacts"]
    download_url = ""

    last_updated = datetime.datetime(1970, 1, 1)

    # Find the artifact with the latest queries file
    for artifact in artifacts:
        if artifact["expired"]:
            continue

        artifact_updated_at = datetime.datetime.strptime(artifact["updated_at"], "%Y-%m-%dT%H:%M:%SZ")

        if artifact_updated_at > last_updated:
            last_updated = artifact_updated_at
            download_url = artifact["archive_download_url"]

    if download_url == "":
        raise Exception(f"Failed to find latest queries file from {artifacts_url}. Found: {artifacts} in {response}")

    # Get the root path of the repo
    git_root = git.Repo(".", search_parent_directories=True).working_tree_dir

    # and construct the paths we are going to need
    queries_file_path = f"{git_root}/tests/API"
    zip_file_path = f"{queries_file_path}/queries.zip"
    queries_file = f"{queries_file_path}/queries.graphql"

    # Make sure we get rid of any old files
    if os.path.exists(zip_file_path):
        os.remove(zip_file_path)

    if os.path.exists(queries_file):
        os.remove(queries_file)

    # Download the artifact
    headers = CaseInsensitiveDict()
    headers["Accept"] = "application/vnd.github+json"
    token = os.environ["GITHUB_API_TOKEN"]
    headers["Authorization"] = "Bearer {}".format(token)
    receive = api.get_rest(rest_base_url=download_url, urls=[], headers=headers)

    try:
        with open(zip_file_path, "wb") as f:
            f.write(receive.content)
    except Exception:
        assert False, "Failed to fetch latest graphql queries file from github"

    try:
        # Unzip the artifact
        with zipfile.ZipFile(zip_file_path, "r") as zip_ref:
            zip_ref.extractall(queries_file_path)
    except Exception:
        assert False, "Failed to unzip latest graphql queries file retrieved from github"

    # Remove the zip file and clean up after ourselves
    if os.path.exists(zip_file_path):
        os.remove(zip_file_path)


def core_event_bus_sub(event_type=events_pb2.BUS_EVENT_TYPE_ALL, timeout=30):
    event_bus_req = core_v1_api.ObserveEventBusRequest(type=[event_type])
    return api.grpc_stub_trd_core.ObserveEventBus(iter([event_bus_req]), timeout=timeout)


def data_event_bus_sub(event_type=events_pb2.BUS_EVENT_TYPE_ALL, timeout=30):
    event_bus_req = trd_v2.ObserveEventBusRequest(type=[event_type])
    return api.grpc_stub_trd_data_v2.ObserveEventBus(iter([event_bus_req]), timeout=timeout)


def check_can_read_from_stream(event_stream):
    # We don't care what events are being received, we are just checking
    # if we are receiving events.
    try:
        for evt in event_stream:
            return True
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            logging.info(f"Failed to subscribe for event bus message")
        return False


def get_database_name(db_index=None):
    return "vega" + str(db_index)


def get_database_connection(db_name=None):
    conn = psycopg2.connect(database=db_name, user="vega", password="vega", host="127.0.0.1", port="5532")
    return conn


def execute_db_query(db_connection=None, db_index=None, query=None, commit=False):
    if db_connection is None and db_index is not None:
        db_connection = get_database_connection(db_name=get_database_name(db_index))

    # Creating a cursor object using the cursor() method
    cursor = db_connection.cursor()
    # Retrieving data
    cursor.execute(query)
    result = cursor.fetchall()
    cursor.close()
    if db_index is not None:
        if commit:
            db_connection.commit()
        db_connection.close()
    return result


def get_database_row_count_and_table_hash(golden_dn_index=None, restored_dn_index=None, assert_data=True):
    # First set up the database connections
    golden_db_connection = get_database_connection(db_name="vega" + str(golden_dn_index))
    restored_db_connection = get_database_connection(db_name="vega" + str(restored_dn_index))
    # Now get the list of all the db tables in the database
    query = (
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
        "and table_type = 'BASE TABLE' and table_name != 'goose_db_version' order by table_name"
    )

    # Retrieve it from the source database
    db_result = execute_db_query(db_connection=golden_db_connection, query=query)
    logging.info(f"List of tables in the source database are {db_result}")

    # time.sleep(1)
    # golden_db_connection.close()
    # restored_db_connection.close()

    # Now for the list of all the database tables , get row count and table hash for the source and restored node
    for table in db_result:
        if table[0] != "market_data":
            # time.sleep(1)
            # golden_db_connection = get_database_connection(db_name="vega" + str(golden_dn_index))
            # restored_db_connection = get_database_connection(db_name="vega" + str(restored_dn_index))
            # time.sleep(1)

            query = "SELECT count(*) FROM " + table[0]
            golden_db_row_count = execute_db_query(db_connection=golden_db_connection, query=query)
            restored_db_row_count = execute_db_query(db_connection=restored_db_connection, query=query)

            query = f"SELECT md5(CAST((array_agg({table[0]}.* order by {table[0]}))AS text)) FROM {table[0]}"
            golden_db_table_hash = execute_db_query(db_connection=golden_db_connection, query=query)
            restored_db_table_hash = execute_db_query(db_connection=restored_db_connection, query=query)

            history_tables = [
                "blocks",
                "balances",
                "ledger",
                "orders",
                "trades",
                "market_data",
                "delegations",
                "markets",
                "deposits",
                "withdrawals",
                "margin_levels",
                "checkpoints",
                "positions",
                "liquidity_provisions",
            ]
            if assert_data:
                if table[0] in history_tables:
                    logging.info(
                        f"DB-RESULT: Row count in table {table[0]} golden node - {golden_db_row_count[0][0]} restored node - {restored_db_row_count[0][0]}, table hash {golden_db_table_hash[0][0]} vs {restored_db_table_hash[0][0]}"
                    )
                else:
                    if golden_db_row_count != restored_db_row_count or golden_db_table_hash != restored_db_table_hash:
                        logging.info(
                            f"DB-MISMATCH: Row count in table {table[0]} golden node - {golden_db_row_count[0][0]} restored node - {restored_db_row_count[0][0]}, table hash {golden_db_table_hash[0][0]} vs {restored_db_table_hash[0][0]}"
                        )
                    else:
                        logging.info(
                            f"DB-MATCH: Row count in table {table[0]} golden node - {golden_db_row_count[0][0]} restored node - {restored_db_row_count[0][0]}, table hash {golden_db_table_hash[0][0]} vs {restored_db_table_hash[0][0]}"
                        )
            else:
                logging.info(
                    f"DB-RESULT: Row count in table {table[0]} golden node - {golden_db_row_count[0][0]} restored node - {restored_db_row_count[0][0]}"
                )

            # golden_db_connection.close()
            # restored_db_connection.close()

    golden_db_connection.close()
    restored_db_connection.close()


def get_database_data_retention_policies(datanode_index=None):
    # Now get the list of all data retention policies in the database
    query = "SELECT schedule_interval, config, hypertable_name FROM timescaledb_information.jobs WHERE timescaledb_information.jobs.proc_name = 'policy_retention'"

    # Retrieve the data from the database
    db_result = execute_db_query(db_index=datanode_index, query=query)
    logging.info(f"List of data retention policies are {db_result}")
    return db_result


def get_datanode_list_of_hypertables(datanode_index=None):
    # Now get the list of all the hypertables in the database
    query = "SELECT hypertable_name FROM timescaledb_information.hypertables"

    # Retrieve the data from the database
    db_result = execute_db_query(db_index=datanode_index, query=query)
    logging.info(f"List of data retention policies are {db_result}")
    return db_result


def get_hypertable_name_from_hypertable_id(datanode_index=None, table_id=None):
    # Query to get the list of materialised hypertables
    query = "SELECT *  FROM _timescaledb_catalog.continuous_agg WHERE mat_hypertable_id = " + str(table_id)

    # Retrieve the data from the database
    db_result = execute_db_query(db_index=datanode_index, query=query)
    logging.info(f"List of data retention policies are {db_result}")
    return db_result


def check_datanode_data_retention_config_against_data_retention_policies(
    datanode_index=None, datanode_type="conservative"
):
    data_retention_config = DATANODE_STANDARD_DATA_RETENTION_POLICIES
    data_retention_policies = get_database_data_retention_policies(datanode_index=datanode_index)
    if datanode_type == "archive":
        assert (
            data_retention_policies == []
        ), f"No retention policies expected for archive node, but found {data_retention_policies}"
        return

    for i in range(len(data_retention_policies)):
        match_found = False
        hypertable_name = str(data_retention_policies[i][2])
        if "_materialized_hypertable_" in hypertable_name:
            # Retrieve the actual hypertable name from another view
            hypertable_name_result = get_hypertable_name_from_hypertable_id(
                datanode_index=datanode_index, table_id=data_retention_policies[i][1]["hypertable_id"]
            )
            logging.info(f"Table name is {hypertable_name}")
            hypertable_name = hypertable_name_result[0][3]
        if datanode_type == "minimal":
            assert data_retention_policies[i][1]["drop_after"] == "1 day"
            match_found = True
        else:
            for j in range(len(data_retention_config)):
                if data_retention_config[j]["HypertableOrCaggName"] == hypertable_name:
                    data_retention_period = data_retention_config[j]["DataRetentionPeriod"]
                    data_retention_period = data_retention_period.replace("months", "mons")
                    data_retention_period = data_retention_period.replace("month", "mon")
                    if "mins" in data_retention_period:
                        data_retention_period = data_retention_period.split(" ")[0]
                        data_retention_period = f"00:{data_retention_period}:00"
                    assert data_retention_period == data_retention_policies[i][1]["drop_after"]
                    match_found = True
                    break
        if not match_found:
            assert False, f"Data retention policy NOT found for table {hypertable_name}"


def trigger_database_data_retention_job(datanode_index=None):
    # Manually trigger the database data retention job
    query = "SELECT _timescaledb_internal.start_background_workers()"

    # Retrieve the data from the database
    db_result = execute_db_query(db_index=datanode_index, query=query, commit=True)
    logging.info(f"Manual data retention job trigger status is {db_result}")
    return db_result


def update_database_data_retention_job_schedule(db_connection=None, datanode_index=None):
    # Manually trigger the database data retention job
    query = "SELECT job_id, job_id FROM timescaledb_information.jobs WHERE timescaledb_information.jobs.proc_name = 'policy_retention'"

    if db_connection is None:
        db_connection = get_database_connection(db_name=get_database_name(datanode_index))

    # Retrieve the data from the database
    db_result = execute_db_query(db_connection=db_connection, query=query)
    logging.info(f"List of retention job ID's is {db_result}")
    for i in range(len(db_result)):
        query = f"SELECT alter_job({db_result[i][1]}, schedule_interval => INTERVAL '1 min')"
        db_result_status = execute_db_query(db_connection=db_connection, query=query)
        logging.info(f"Retention job update status {db_result_status}")
    return db_result


def update_database_data_retention_policy(datanode_index=None, data_retention_period="10 minutes"):
    db_connection = get_database_connection(db_name=get_database_name(datanode_index))

    # List existing data retention policies
    query = "SELECT schedule_interval, config, hypertable_name FROM timescaledb_information.jobs WHERE timescaledb_information.jobs.proc_name = 'policy_retention'"
    db_retention_tables = execute_db_query(db_connection=db_connection, query=query)
    logging.info(f"Existing data retention for tables {db_retention_tables}")

    for i in range(len(db_retention_tables)):
        hypertable_name = db_retention_tables[i][2]
        if "_materialized_hypertable_" in hypertable_name:
            # Retrieve the actual hypertable name from another view
            hypertable_name_result = get_hypertable_name_from_hypertable_id(
                datanode_index=datanode_index, table_id=db_retention_tables[i][1]["hypertable_id"]
            )
            logging.info(f"Table name is {hypertable_name}")
            hypertable_name = hypertable_name_result[0][3]

            if "_1_day" not in hypertable_name:
                query = f"select remove_continuous_aggregate_policy('{hypertable_name}', true);"
                db_result = execute_db_query(db_connection=db_connection, query=query, commit=True)
                logging.info(f"Remove Continuous Aggregate Policy query status {db_result}")

                query = f"select add_continuous_aggregate_policy('{hypertable_name}', start_offset => INTERVAL '1 day', end_offset => INTERVAL '1 hour', schedule_interval => INTERVAL '2 minute')"
                db_result = execute_db_query(db_connection=db_connection, query=query)
                logging.info(f"Add Continuous Aggregate Policy query status {db_result}")
        else:
            # Change the chunk time interval for the all the tables to X minutes
            query = f"SELECT set_chunk_time_interval('{hypertable_name}', INTERVAL '2 minutes')"
            db_result = execute_db_query(db_connection=db_connection, query=query)
            logging.info(f"Chunk time interval update status {db_result}")

            # Remove existing data retention policy
            query = f"select remove_retention_policy('{hypertable_name}', true)"
            db_result = execute_db_query(db_connection=db_connection, query=query)
            logging.info(f"Data retention policy removal query result {db_result}")

            # Add new data retention policy
            query = (
                f"select add_retention_policy('{hypertable_name}', INTERVAL '2 minutes', false, INTERVAL '1 minute')"
            )
            db_result = execute_db_query(db_connection=db_connection, query=query)
            logging.info(f"Add data retention policy query result {db_result}")

    db_connection.commit()


def check_datanode_history_tables_row_count(golden_dn_index=None, restored_dn_index=None, zero_row_count=True):
    # First set up the database connections
    golden_db_connection = get_database_connection(db_name="vega" + str(golden_dn_index))
    restored_db_connection = get_database_connection(db_name="vega" + str(restored_dn_index))

    # Retrieve and print the data retention policies from the database
    data_retention_policies = get_database_data_retention_policies(datanode_index=restored_dn_index)
    logging.info(f"Data Retention policies from the database - {data_retention_policies}")

    # Now for the list of all the database tables , get row count and table hash for the source and restored node
    for table in DATANODE_HISTORY_TABLES:
        if table != "withdrawals":
            query = "SELECT count(*) FROM " + table
            golden_db_row_count = execute_db_query(db_connection=golden_db_connection, query=query)
            restored_db_row_count = execute_db_query(db_connection=restored_db_connection, query=query)

            logging.info(f"Query is {query}, result is {restored_db_row_count}")
            # TODO: Change the below if condition check to assert when the issue is resolved
            # Core issue - https://github.com/vegaprotocol/vega/issues/7529
            if zero_row_count:
                # assert restored_db_row_count[0][0] == 0
                if restored_db_row_count[0][0] == 0:
                    assert True
                else:
                    logging.info(
                        f"******* Data NOT cleared down for table {table}, row count is {restored_db_row_count} *******"
                    )
            else:
                assert restored_db_row_count[0][0] > 0

    golden_db_connection.close()
    restored_db_connection.close()


def convert_normal_timestamp_to_unix_timestamp(timestamp=None):
    timestamp = dateutil.parser.parse(timestamp)
    return datetime.datetime.timestamp(timestamp)


def clean_up_files(file_path=None):
    for file in glob.glob(f"{file_path}"):
        os.remove(f"{file}")


def latest_block_time():
    last_block_event = scan_events("BUS_EVENT_TYPE_TIME_UPDATE")[-1]
    block_ts = json.loads(last_block_event)["timeUpdate"].get("timestamp")
    ms_removed = int(float(block_ts) / 1000000000)  # billionths of a second
    return ms_removed


def seconds_to_nanoseconds(timestamp):
    """Returns the timestamp corrected to nanoseconds."""
    return int(timestamp) * 1_000_000_000


def nanoseconds_to_seconds(timestamp):
    """Returns the timestamp corrected to seconds."""
    return int(timestamp) / 1_000_000_000


def _get_block_and_time_dict(st_block):
    block_info = []
    # Get all blocks for the current test
    block_events = scan_events(
        busEventTypeDict.get("BeginBlock")["Name"],
        tmout=time.time() + 0.1,
    )
    err_message = None
    for block in block_events:
        block_dict = eval(block)  # Safely convert string to dictionary
        block_number = block_dict["beginBlock"]["height"]

        if st_block and int(block_number) < int(st_block):
            continue

        try:
            date = get_vegatime_for_block_event(block)
            block_info.append({"block_number": block_number, "date": date})
        except AssertionError as e:
            if f"height {block_number} must be less than or equal to the current blockchain height" in str(e):
                logging.info(
                    f"Skipping block {block_number} which could not be found. Believe this is due to checkpoint restart."
                )
            else:
                logging.exception(f"Error getting blocktime for {block_number}!")
            if not err_message:
                err_message = f"Error retrieving some block times! Check logs. If there was a checkpoint restart, this is expected. TODO: Fix by calculating from old events!"
            continue
    return block_info, err_message


def check_for_slow_block_times(st_block=None):
    try:
        err_strings = []
        # Generate a list of blocks and times from the test so that we can calculate gaps.
        block_info, err_msg = _get_block_and_time_dict(st_block=st_block)
        # Sometimes we'll fail to retrieve some block times due to checkpoints or other reasons. Make a note if so.
        if err_msg:
            err_strings.append(err_msg)

        if len(block_info) == 0:
            err_strings.append("Error checking for slow blocks: No block info found")
            return "\n".join(err_strings)

        # Add in the gaps
        this_block_timestamp = vega_time_to_timestamp(block_info[0]["date"])
        next_block_timestamp = None
        for i in range(len(block_info)):
            if i >= len(block_info) - 1:
                # Behave For last block, add nothing.
                block_info[i]["gap"] = "NA - (Stopped looking here)"
                break
            next_block_timestamp = vega_time_to_timestamp(block_info[i + 1]["date"])
            block_info[i]["gap"] = next_block_timestamp - this_block_timestamp
            this_block_timestamp = next_block_timestamp

        # Calculate if any have high diff. Ignore last block, which doesn't have a gap.
        max_block_time = 0
        for b in block_info[:-1]:
            if b["gap"] < SLOW_BLOCK_LIMIT:
                continue

            err_strings.append(f"{b['block_number']}: {b['date']} ({b['gap']} secs)")
            max_block_time = max(max_block_time, b["gap"])

        if max_block_time:
            err_strings.append(f"Longest measured block time: {max_block_time}")
            return "\n".join(err_strings)
    except:
        logging.exception(
            f"Unable to detect slow block times due to exception. Recording exception in failure message instead"
        )


def assert_funding_period_data_point_event(
    market: governMod.Market, price: int, source: str, twap: Optional[int] = None
):
    search_list = [
        '"dataPointType":"{source}"'.format(source=source),
        '"price":"{price:d}"'.format(price=int(price * 1e18)),  # not sure where 1e18 comes from
    ]

    if twap is not None:
        search_list.append(
            '"twap":"{price:d}"'.format(price=int(price * 1e18)),  # not sure where 1e18 comes from
        )

    events = scan_events(
        "BUS_EVENT_TYPE_FUNDING_PERIOD_DATA_POINT",
        marketId=market.id,
        search_list=search_list,
        tmout=time.time() + 30,
    )
    assert len(events) > 0, "Could not find funding period data point"


class BatchProposals:
    def __init__(self, type="NetworkParam", func=governMod.just_propose_param):
        self.param_set = []
        self.context = settings.context
        self.type = type
        self.func = func
        self.count = 0

    def add_np(self, key, value, state="Enacted", proposal_exception_expected=False):
        self.param_set.append(
            {
                "keyChange": key,
                "valChange": value,
                "proposer": None,
                "state": state,
                "proposal_exception_expected": proposal_exception_expected,
                "closeTimeOffset": PROPOSAL_BASE_TIME + 1,
                "enactTimeOffset": PROPOSAL_BASE_TIME + 2,
            }
        )

    def add_market(
        self,
        proposer,
        state,
        data_sources,
        enactTimeOffset,
        submit_only,
        sla_submit=True,
        sla_provider=None,
        return_market_id=False,
        proposal_exception_expected=None,
        wallet_exception_expected=None,
        reset=False,
    ):
        self.param_set.append(
            {
                "proposer": proposer,
                "state": state,
                "data_sources": data_sources,
                "enactTimeOffset": enactTimeOffset,
                "submit_only": submit_only,
                "return_market_id": return_market_id,
                "sla_submit": sla_submit,
                "sla_provider": sla_provider,
                "wallet_exception_expected": wallet_exception_expected,
                "proposal_exception_expected": proposal_exception_expected,
                "reset": reset,
            },
        )

    def set_spam(self):
        assert self.count > 0
        governMod.param_change(settings.context, "spam.protection.max.proposals", str(self.count))

    def create_proposers(self, count=0):
        self.count = count
        if self.count == 0:
            self.count = len(self.param_set)
        self.count = min(10, self.count)
        self.set_spam()
        stakeholder_profile = ("batch_proposer", self.count, int(networkMod.token_threshold(type=self.type)))
        self.batch_proposers = [
            p[0] for p in networkMod.stakeholders(settings.context, stakeholder_type=stakeholder_profile)
        ]

    def submit(self, chunk_size=None):
        if len(self.param_set) > 0:
            self.context["allow_trx_retries"] = True
            proposer_params = []

            max_proposers = len(self.batch_proposers)
            proposer_seq = 0

            for param_dict in self.param_set:
                if proposer_seq == max_proposers:
                    proposer_seq = 0
                param_dict["proposer"] = self.batch_proposers[proposer_seq]
                proposer_seq += 1
                proposer_params.append(param_dict)

            if chunk_size is not None:
                segments = list(segment_batch(proposer_params, chunk_size))
            else:
                segments = [proposer_params]

            full_results = []
            for seg in segments:
                logging.info(f"Processing {len(seg)} proposals")
                self.seg_results = submit_to_pool(self.context, self.func, profile_dict=seg)
                full_results += self.seg_results
            self.results = full_results
        self.context["allow_trx_retries"] = False


# Yield successive n-sized
# chunks from l.
def segment_batch(l, chunk_size):
    # looping till length l
    for i in range(0, len(l), chunk_size):
        yield l[i : i + chunk_size]

import functools
import time
import logging


def timefunc(func):
    @functools.wraps(func)
    def time_closure(*args, **kwargs):
        """time_wrapper's doc string"""
        start = time.perf_counter()
        fname = func.__name__
        timer_start_str = f"START {fname}"
        logging.info("=" * len(timer_start_str))
        logging.info(timer_start_str)
        logging.info("=" * len(timer_start_str))
        result = func(*args, **kwargs)
        time_elapsed = time.perf_counter() - start
        timer_str = f"END {func.__name__} Timer: {time_elapsed}"
        logging.info("=" * len(timer_str))
        logging.info(timer_str)
        logging.info("=" * len(timer_str))
        return result

    return time_closure

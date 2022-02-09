import functools
import time
import logging


def timefunc(func):
    @functools.wraps(func)
    def time_closure(*args, **kwargs):
        """time_wrapper's doc string"""
        start = time.perf_counter()
        fname = func.__name__
        logging.info("="*len(fname))
        logging.info(fname)
        logging.info("="*len(fname))
        result = func(*args, **kwargs)
        time_elapsed = time.perf_counter() - start
        timer_str = f"{func.__name__}, Time: {time_elapsed}"
        logging.info("="*len(timer_str))
        logging.info(timer_str)
        logging.info("="*len(timer_str))
        return result

    return time_closure

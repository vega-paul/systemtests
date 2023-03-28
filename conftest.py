import glob
import inspect
import json
import logging
import os
import pathlib
import pkgutil
import psutil
import pytest
import re
import subprocess
import sys
import time

# Import the rewriter first.
from modules.utils import assertion_rewriter
from settings import *
from modules.utils import utils
from modules.apiMod import apiMod
from modules.networkMod import networkMod

from settings import ROOT_DIR


api = apiMod.get_api()

eventscanner_path = os.path.join(ROOT_DIR, "eventscanner")


# Ignore the bdd python files, they'll only file
collect_ignore_glob = ["*_bdd.py"]
event_scanner_list = []
test_results = []


#   conftest hooks
def pytest_configure(config):
    """
    Allows plugins and conftest files to perform initial configuration.
    This hook is called for every plugin and initial conftest
    file after command line options have been parsed.
    """


def pytest_unconfigure(config):
    """
    called before test process is exited.
    """


# As per: https://docs.pytest.org/en/latest/example/simple.html#making-test-result-information-available-in-fixtures
# Enable querying success/failure of test.
@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    # execute all other hooks to obtain the report object
    outcome = yield
    rep = outcome.get_result()

    # set a report attribute for each phase of a call, which can
    # be "setup", "call", "teardown"

    if rep.failed:
        logging.info(f"Marking test as failed for use in tearDown")
        logging.info(f"stderr {rep.failed}")
        item.failed = rep.failed


def clean_eventscanner_dir():
    files = glob.glob(eventscanner_path + "/*")
    for f in files:
        os.remove(f)


def start_scanners(clean=True, reason=None):
    python_command = sys.executable
    scanners_list = get_scanners()
    global event_scanner_list
    working_dir = pathlib.Path().resolve()
    pythonpath = ":".join(
        [
            working_dir.as_posix(),
            (working_dir / "vegaapiclient" / "generated").as_posix(),
        ]
    )
    start_args = [
        [python_command, s] if clean else [python_command, s, "--append", "--reason", str(reason)]
        for s in scanners_list
    ]
    event_scanner_list = [
        subprocess.Popen(
            args,
            start_new_session=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            shell=False,
            cwd=working_dir.as_posix(),
            env=dict(os.environ, PYTHONPATH=f'{os.getenv("PYTHONPATH")};' + pythonpath),
        )
        for args in start_args
    ]
    pids = [popen.pid for popen in event_scanner_list]
    logging.info(f"Scanners starting {pids}")
    check_scanners_for_errors(event_scanner_list)


def get_scanners():
    scanners = glob.glob(ROOT_DIR + "/scripts/scanners/*")
    # Grab all scanners. "eventscanner_generic" is a base script to save on duplication.
    # "__pycache__" entry in list sometimes causes problems. Insist we only pick up *.py files
    scanners = [s for s in scanners if "eventscanner_generic.py" not in s and s.endswith(".py")]
    return scanners


def get_vega_stream_processes():
    processes = []
    for p in psutil.process_iter(["name"]):
        try:
            if "vega" in p.name() and "stream" in p.cmdline():
                processes.append(p)
        except psutil.NoSuchProcess as e:
            logging.debug(f"Skipping process which disappeared.")
    return processes


def kill_vegatools():
    # TODO: Let's do a better job of this? Would be better to launch via our own script, and have tests kill that
    #  owner. That way we don't risk blowing away any other vega streams in use on the machine.

    for p in get_vega_stream_processes():
        try:
            logging.info(f"Killing preexisting vega streaming process: {p.cmdline()}")
            p.kill()
        except psutil.NoSuchProcess as e:
            logging.debug(f"Unable to kill vega streaming process which is already dead: {p}")

    now = time.time()
    timeout = 5
    while len(get_vega_stream_processes()) > 0 and time.time() < now + timeout:
        logging.info(f"Waiting for killed processes to die.")
        time.sleep(0.2)
    assert time.time() < now + timeout, f"Old stream processes did not die within timeout."
    logging.info(f"No outstanding vega stream processes.")


def check_scanners_for_errors(popens):
    timeout = 60
    now = time.time()
    eventscanner_path = f"{ROOT_DIR}/eventscanner/"
    # Firstly, wait up to 1 second to see if we've opened a log file for each scanner. The scanners can't really be
    # considered opened Until this has happened.
    scanner_log_files = glob.glob(eventscanner_path + "*")
    ps = None
    logging.info(f"Waiting up to {timeout} seconds for scanners to start. Waiting for all log files to appear.")
    logged_found_all = False
    while time.time() <= now + timeout:
        scanner_log_files = glob.glob(eventscanner_path + "*")
        ps = get_vega_stream_processes()
        if len(ps) < len(popens):
            logging.info(f"Waiting for {len(popens)} vega stream processes. Found: {len(ps)}")
            time.sleep(0.2)
            continue
        elif not logged_found_all:
            logged_found_all = True
            logging.info(f"Found all expected vega stream processes.")
        if len(scanner_log_files) < len(popens):
            logging.info(f"Waiting for {len(popens)} event log files. Found: {len(scanner_log_files)}")
            time.sleep(0.2)
            continue
        else:
            logging.info(f"Found all expected log files.")
            break
    all_found = len(scanner_log_files) == len(popens) and len(ps) >= len(popens)
    logging.info(
        f"Found all logs and vegatools stream processes: {all_found}. Now checking error states of scanner processes."
    )
    # Save this result, but first check all the popens, since their stdout/err gives more useful logging.
    any_failed = False
    for popen in popens:
        if popen.poll() is not None:
            any_failed = True
            out, err = popen.communicate()
            logging.error(f"Error starting scanner: \n{out}\n{err}")
    assert not any_failed, "Failed to start all scanners. Please check the logs."
    assert all_found, f"Did not start all scanners. Expected: {len(popens)} files, found: {len(scanner_log_files)}"
    logging.info(f"All scanners started successfully.")


def flush_logging():
    # Logging stops after running this function. If we don't do this, the test thread can error because it might attempt
    # to kill the thread while the listener thread is emptying logs, and hence still has the logging lock.
    queue_listener = utils.return_queue_listener()
    if queue_listener is not None:
        logging.info("Closing the logger thread.")
        try:
            queue_listener.stop()
        except BrokenPipeError:
            pass


def kill_scanners():
    global event_scanner_list
    pids = [popen.pid for popen in event_scanner_list]
    logging.info(f"Killing Scanners {pids}")
    for popen in event_scanner_list:
        # Only do it if it hasn't already terminated, i.e: If in error.
        if popen.poll() is None:
            # We have to kill both the parent, and the children (since the scanner process launches another subprocess.
            # If we leave the children running, they still lock the files).
            parent = psutil.Process(popen.pid)
            children = parent.children(recursive=True)
            processes = [parent, *children]
            for p in processes:
                try:
                    p.kill()
                except psutil.NoSuchProcess:
                    pass
        else:
            out, err = popen.communicate()
            logging.info(f"Event scanner had reported errors:\n Out:\n{out}\nErr:\n{err}")
    event_scanner_list = []


def restart_scanners(clean=True, reason=None):
    logging.info(f"Restarting scanners in clean mode: {clean}")
    kill_scanners()
    kill_vegatools()
    if clean:
        clean_eventscanner_dir()  # Can only do this once existing processes have been killed
    start_scanners(clean=clean, reason=reason)


def get_caller_doc():
    frame = inspect.currentframe().f_back.f_back
    for objref in frame.f_globals.values():
        if inspect.isfunction(objref):
            if objref.func_code == frame.f_code:
                return objref.__doc__
        elif inspect.isclass(objref):
            for name, member in inspect.getmembers(objref):
                if inspect.ismethod(member):
                    if member.im_func.func_code == frame.f_code:
                        return member.__doc__


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_call(item):
    yield
    # Ensure we got all the logging out of the other workers before moving on.
    queue_listener = utils.return_queue_listener()
    if queue_listener:
        try:
            queue_listener.stop()
        except BrokenPipeError:
            pass
        queue_listener.start()


@pytest.fixture(scope="session")
def channel_setup():
    """Setups up the connections for the test session."""
    # Open the connection to vega.
    logging.info(f"Attempting to establish connection with test network...")
    setup_base_urls()
    api.refresh_channels()


@pytest.fixture(scope="session", autouse=True)
def set_up(request, channel_setup, context):
    st = f"Setup Session {request.node.name}"
    logging.info("*" * len(st))
    logging.info(st)
    logging.info("*" * len(st))
    session_start_time = time.time()

    logging.info(f"Scanner cleanup")
    # assert os.path.exists(VEGATOOLS), "Please ensure vegatools is available on the path."
    # logging.info(f"Using vegatools found at: {VEGATOOLS}")
    kill_vegatools()
    clean_eventscanner_dir()  # Can only do this once existing processes have been killed

    # Use the same python binary we're using to run the tests.
    start_scanners()
    context["current_test_name"] = request.node.name[:90]

    yield
    kill_scanners()
    flush_logging()
    session_finish_time = time.time()

    __save_ac_coverage()

    st_end = f"Teardown Session {request.node.name} {round(session_finish_time - session_start_time, 2)}s"
    logging.info("*" * len(st_end))
    logging.info(st_end)
    logging.info("*" * len(st_end))


@pytest.fixture(scope="module", autouse=True)
def all_module_setup_teardown(request, context):
    st = f"Setup Top Level Root Module {request.node.name}"
    logging.info("*" * len(st))
    logging.info(st)
    logging.info("*" * len(st))
    module_start_time = time.time()
    context["current_test_name"] = request.node.name[:90]
    yield
    # reset all network params to network startup values from context
    if not "LNL" in request.node.fspath.dirname:
        utils.reset_network_params(context, param_key=network_params, clear_context=False)
    module_finish_time = time.time()
    st_end = f"Teardown Top Level Root Module {request.node.name} {round(module_finish_time - module_start_time, 2)}s"
    logging.info("*" * len(st_end))
    logging.info(st_end)
    logging.info("*" * len(st_end))


# Relies on pytest_runtest_makereport plugin, defined elsewhere in this module.
@pytest.fixture(scope="function", autouse=True)
def all_test_setup_teardown(request, context, report_acs):
    function_start_block = networkMod.get_api_statistics().statistics.block_height
    st = f"Setup Function {request.node.name} (block #{function_start_block})"
    logging.info("*" * len(st))
    logging.info(st)
    logging.info("*" * len(st))
    request.node.failed = False
    last_log_lines = get_last_log_lines()

    restore_wallet_version = False
    if request.node.get_closest_marker("wallet_v1"):
        logging.info("test is using V1 wallet")
        # put in the context that we want to use V1
        restore_wallet_version = True
        context["use_wallet_v1"] = True

    context["current_test_name"] = request.node.name[:90]

    yield
    test_start_time = time.time()
    function_finish_block = networkMod.get_api_statistics().statistics.block_height
    st_start = f"Teardown Function {request.node.name} {test_start_time}s (block #{function_finish_block})"
    logging.info("*" * len(st_start))
    logging.info(st_start)
    logging.info("*" * len(st_start))

    if restore_wallet_version:
        logging.info("switching back to V2 wallet")
        context["use_wallet_v1"] = False
        # put in the context that we want to use V1 again

    if request.node.failed:
        logging.info("Saving logs for failed test")
    # Network tests may/will restart the loggers, so can't rely on contents of logs being as expected.
    # TODO: Fix handling those logs gracefully, collecting all in that case.
    if request.node.get_closest_marker("network_infra") is None:
        save_logs(request, last_log_lines)
    else:
        save_logs(request, [])
    # LNL tests don't want network params reset at the end of each test.
    if request.node.get_closest_marker("lnl_create") is None:
        utils.reset_network_params(context)

    context["cancel_traders"] = []
    test_finish_time = time.time()
    st_end = f"Teardown Function {request.node.name} {round(test_finish_time-test_start_time,2)}s"
    logging.info("*" * len(st_end))
    logging.info(st_end)
    logging.info("*" * len(st_end))


def get_last_log_lines():
    """Get the last complete log lines from each log file, so that we know which log lines were new for this test.
    Saves copying exponentially longer logs for failed tests."""
    log_lines = {}
    # Make a note of the last complete line we saw so that we can ignore those when we save logs for failing tests.
    files = glob.glob(eventscanner_path + "/*")
    for f in files:
        last_line = ""
        with open(f, "r") as log_file:
            # Read all in at once. Last line will be one of the last two (the last one may be halfway through a write,
            # in which case it will fail a json parse. We can safely ignore it.
            lines = log_file.readlines()[-2:]
        # If the log file isn't empty...
        if lines:
            last_line = lines[0]
            try:
                json.loads(lines[1])
                last_line = lines[1]
            except ValueError:
                logging.debug("Ignoring last line of log file. Bad json. Probably just caught it during a write.")
            except IndexError:
                pass
                # There was only one line in the log file. This is fine.
        log_lines[f] = last_line
    return log_lines


def save_logs(request, last_lines=None):
    module_name = request.module.__name__
    class_name = None if not request.cls else request.cls.__name__
    test_name = request.node.name
    log_path = [name for name in [ROOT_DIR, "test_logs", module_name, class_name, test_name] if name is not None]
    log_path = os.path.join(*log_path)

    logging.debug(f"Saving eventscanner files for test to {log_path}")

    # address os issue with large files
    log_path = log_path[:255]

    os.makedirs(log_path, exist_ok=True)

    files = glob.glob(eventscanner_path + "/*")
    # Copy all lines that came after the last line we saw before the test began.
    for f in files:
        last_line = last_lines[f] if f in last_lines else ""
        with open(f, "r") as log_file:
            lines = log_file.readlines()
        if lines:
            start_copy_from = 0
            if last_line:
                # Check for the last line backwards. For long-running tests, likely closer to this end.
                for i in range(0, len(lines)):
                    if last_line == lines[-i]:
                        start_copy_from = -(i - 1)
                        break
                    if i == len(lines) - 1 and last_line:
                        assert False, f"Couldn't find a match for {last_line}"
            new_file_path = os.path.join(log_path, pathlib.Path(f).name)
            if pathlib.Path(new_file_path).exists():
                os.remove(new_file_path)
            with open(new_file_path, "w") as new_file:
                new_file.writelines(lines[start_copy_from:])


def __get_acs(docstring):
    """
    Parses AC codes mentioned in a test case docstring. R
    """
    acs = []
    if docstring is not None:
        ac_regex = "([0-9]{4}(-NP)?-[A-Z]{4})-([0-9]{3})"
        matches = re.findall(ac_regex, docstring)
        for match in matches:
            # Groups 0 and 2 contain the information we want, plus a "-" which has been stripped
            acs.append(f"{match[0]}-{match[2]}")
    return acs


@pytest.fixture()
def report_acs(request):
    """Records any ACs that the current test claims to exercise, so that we can report coverage achieved by a particular
    run."""
    test = request.node
    test_name = test.name
    location = test.location[0]
    docstring = test.obj.__doc__
    acs = __get_acs(docstring)
    yield
    result = "Failed" if test.failed else "Passed"
    test_results.append((test_name, location, "/".join(acs), result))


def __save_ac_coverage():
    """
    Outputs the saved test case coverage report.
    """
    acs = [i[-2] for i in test_results]
    # ACs are "/" separated within each test, since each test may have multiple ACs, and we want a non "," separator.
    num_acs = sum([len(i.split("/")) for i in acs])
    logging.info(f"Saving coverage report. Found {num_acs} in {len(test_results)} tests")
    coverage_report_path = pathlib.Path(ROOT_DIR, "test_logs", f"coverage-report.csv")
    if coverage_report_path.exists():
        os.remove(coverage_report_path)
    with open(coverage_report_path, "w+") as coverage_file:
        for test in test_results:
            coverage_file.write(",".join(test) + "\n")

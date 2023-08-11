import traceback
from datetime import datetime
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
from modules.assetsMod import astsMod
from modules import govMod
from modules.networkMod import networkMod
from modules.vegacapsule import network

api = apiMod.get_api()

eventscanner_path = os.path.join(ROOT_DIR, "eventscanner")


# Ignore the bdd python files, they'll only file
collect_ignore_glob = ["*_bdd.py"]
test_results = []
event_scanner = None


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
        logging.info(f"Checking for network errors.")
        errors = check_for_network_errors()
        for i in range(len(errors)):
            rep.longrepr.addsection(f"STACK FOUND IN VEGA LOGS. STACK {i+1} of {len(errors)}", errors[i])
        info = check_for_slow_block_times()
        if info:
            rep.longrepr.addsection(
                f"ONE OR MORE SLOW BLOCKS DETECTED DURING THIS TEST. IT **MIGHT** BE RELATED TO YOUR FAILURE. PLEASE DON'T BLAME IT WITHOUT FURTHER EVIDENCE. BLOCK TIMES FOLLOW BELOW FOR CONVENIENCE. (NOTE, THESE ARE CALCULATED BASED ON VEGATIME, WHICH IS WHEN VEGA THINKS IT CREATED THE BLOCK, NOT WHEN TENDERMINT COMMITTED IT.",
                info,
            )


def check_for_slow_block_times():
    try:
        err_strings = []
        # Generate a list of blocks and times from the test so that we can calculate gaps.
        block_info, err_msg = _get_block_and_time_dict()
        # Sometimes we'll fail to retrieve some block times due to checkpoints or other reasons. Make a note if so.
        if err_msg:
            err_strings.append(err_msg)

        if len(block_info) == 0:
            err_strings.append("Error checking for slow blocks: No block info found")
            return "\n".join(err_strings)

        # Add in the gaps
        this_block_timestamp = utils.vega_time_to_timestamp(block_info[0]["date"])
        next_block_timestamp = None
        for i in range(len(block_info)):
            if i >= len(block_info) - 1:
                # Behave For last block, add nothing.
                block_info[i]["gap"] = "NA - (Stopped looking here)"
                break
            next_block_timestamp = utils.vega_time_to_timestamp(block_info[i + 1]["date"])
            block_info[i]["gap"] = next_block_timestamp - this_block_timestamp
            this_block_timestamp = next_block_timestamp

        # Calculate if any have high diff. Ignore last block, which doesn't have a gap.
        max_block_time = max([b["gap"] for b in block_info[:-1]])
        slow_blocks = max_block_time > SLOW_BLOCK_LIMIT
        if slow_blocks:
            err_strings.append(f"Longest measured block time: {max_block_time}")
            err_strings.extend([f"{d['block_number']}: {d['date']} ({d['gap']} secs)" for d in block_info])
            return "\n".join(err_strings)
    except:
        logging.exception(
            f"Unable to detect slow block times due to exception. Recording exception in failure message instead"
        )
        tb_string = "\n".join(traceback.format_exception(*sys.exc_info()))
        return f"Failed while checking for slow block times. Exception met was:\n{tb_string}"


def _get_block_and_time_dict():
    block_info = []
    # Get all blocks for the current test
    block_events = utils.scan_events(
        busEventTypeDict.get("BeginBlock")["Name"],
        tmout=time.time() + 0.1,
    )
    err_message = None
    for block in block_events:
        block_dict = eval(block)  # Safely convert string to dictionary
        block_number = block_dict["beginBlock"]["height"]
        try:
            date = utils.get_vegatime_for_block_event(block)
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


def check_for_network_errors():
    """Checks the running network for errors."""
    errors = []
    # Deliberate late import because conftest is imported too early to happily import this module so early.
    # Later refactory/tidying may alleviate this issue.
    from modules.vegacapsule.network import Network

    nodes = Network.list_nodes()

    # Check which nodes are responding to API requests
    problem_nodes = []
    for node in nodes:
        if Network.node_up(node):
            logging.info(f"Node: {node.get_name()} is up.")
        else:
            logging.info(f"Node: {node.get_name()} is not up.")
            problem_nodes.append(node)

    nodes = [n for n in nodes if n not in problem_nodes]
    if len(nodes) == 0:
        logging.error(f"Vegacapsule reports no network nodes found! Is the network completely dead?")
        return [f"Vegacapsule reports no network nodes found! Is the network completely dead?"]
    # Check which nodes still appear to be producing blocks
    block_heights = [(node, int(node.statistics(as_json=True)["blockHeight"])) for node in nodes]
    current_block = max([h for n, h in block_heights])
    timeout = time.time() + 10
    while time.time() < timeout:
        if len(nodes) == 0:
            break

        # Any node which is now above "current block" is producing new blocks.
        nodes = [n for n in nodes if int(n.statistics(as_json=True)["blockHeight"]) <= current_block]

        try:
            node_block_times = [
                (
                    n,
                    utils.vega_time_to_timestamp(n.statistics(as_json=True)["vegaTime"]),
                )
                for n in nodes
            ]
        except ValueError as e:
            logging.exception(
                f"Something went wrong attempting to parse the above block times: {[n.statistics(as_json=True)['vegaTime'] for n in nodes]}"
            )
            raise
        # If they're all older than 10 seconds, let's assume it has all stopped working and jump this loop (to prevent many tests waiting 10 seconds one after the other if the network has died.
        hung_nodes = [n for n, t in node_block_times if time.time() - t > 10]
        if any(hung_nodes):
            problem_nodes.extend(hung_nodes)
            break

    if len(problem_nodes) > 0:
        logging.info(
            f"The following nodes do not appear to be producing new blocks: {[n.get_name() for n in problem_nodes]}"
        )
    else:
        logging.info(f"Network appears to be alive. No problems detected with any nodes.")

    # Look for errors in the logs to add.
    for node in problem_nodes:
        errors.extend(find_stack_traces_in_node_logs(node))
    return errors


def find_stack_traces_in_node_logs(node):
    """Looks for stack traces in the network logs"""

    logs_dir = str(pathlib.Path(NETWORK_HOME_PATH, "logs"))
    files = glob.glob(str(pathlib.Path(logs_dir, node.get_name())) + ("/*"))
    stack_traces = []

    for file in files:
        with open(file, "r") as f:
            file_contents = f.read()
            stack_lines = [l for l in file_contents.split("\n") if "panic" in l]
            stack_traces.extend(stack_lines)
    # Replace weird newlines
    stack_traces = [s.replace("\\n\\t", "\n") for s in stack_traces]

    return stack_traces


def clean_eventscanner_dir():
    files = glob.glob(eventscanner_path + "/*")
    for f in files:
        os.remove(f)


def start_scanners(clean=True, reason=None):
    global event_scanner
    # Use the same python binary we're using to run the tests.
    python_command = sys.executable
    working_dir = pathlib.Path().resolve()
    pythonpath = ":".join(
        [
            working_dir.as_posix(),
            (working_dir / "vegaapiclient" / "generated").as_posix(),
        ]
    )
    s = str(pathlib.Path(ROOT_DIR + "/scripts/scanners/", "eventscanner_all.py"))
    start_args = [python_command, s] if clean else [python_command, s, "--append", "--reason", str(reason)]

    event_scanner = subprocess.Popen(
        start_args,
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        shell=False,
        cwd=working_dir.as_posix(),
        env=dict(os.environ, PYTHONPATH=f'{os.getenv("PYTHONPATH")};' + pythonpath),
    )
    pid = event_scanner.pid
    logging.info(f"Scanner starting {pid}")
    check_scanner_for_errors(event_scanner)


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


def check_scanner_for_errors(popen):
    timeout = 10
    now = time.time()
    # Scanner opens logs for each file type on the fly. If we can find the being block file, that means we're listening
    # and will create each subsequent file as required.
    eventscanner_path = f"{ROOT_DIR}/eventscanner/"
    begin_block_log_file = pathlib.Path(eventscanner_path, "BUS_EVENT_TYPE_BEGIN_BLOCK.txt")
    ps = None
    logging.info(f"Waiting for begin_block log file to show scanner is running... Waiting up to {timeout} seconds.")
    found_log = False
    while time.time() <= now + timeout:
        ps = get_vega_stream_processes()
        if len(ps) < 1:
            logging.info(f"Waiting for {1} vega stream processes. Found: {len(ps)}")
            time.sleep(0.1)
            continue
        if begin_block_log_file.exists():
            logging.info("Found log file. Scanner is running.")
            found_log = True
            break
        else:
            logging.info(f"No log file found at: {begin_block_log_file}.")
            time.sleep(0.1)
            continue
    logging.info(
        f"Finished looking for logs and vegatools stream process. Found: {found_log}. Now checking error states of scanner process."
    )
    # Save this result, but first check all the popens, since their stdout/err gives more useful logging.
    failed = False
    if popen.poll() is not None:
        failed = True
        out, err = popen.communicate()
        logging.error(f"Error starting scanner: \n{out}\n{err}")
    assert not failed, "Failed to start all scanners. Please check the logs."
    assert found_log, f"Did not start scanner. Did not find log file at {begin_block_log_file}"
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


def kill_scanner():
    global event_scanner
    pid = event_scanner.pid
    logging.info(f"Killing Scanners {pid}")
    # Only do it if it hasn't already terminated, i.e: If in error.
    if event_scanner.poll() is None:
        # We have to kill both the parent, and the children (since the scanner process launches another subprocess.
        # If we leave the children running, they still lock the files).
        parent = psutil.Process(event_scanner.pid)
        children = parent.children(recursive=True)
        processes = [parent, *children]
        for p in processes:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
    out, err = event_scanner.communicate()
    logging.info(f"Event scanner had reported errors:\n Out:\n{out}\nErr:\n{err}")
    event_scanner = None


def restart_scanners(clean=True, reason=None):
    logging.info(f"Restarting scanners in clean mode: {clean}")
    kill_scanner()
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


def enact_net_param_overrides():
    """Overrides network parameters to match those specified in the overrides environment variable"""
    params = SYSTEM_TESTS_NETWORK_PARAM_OVERRIDES
    for key, val in params.items():
        logging.info(f"Overriding network param as per environment variables. {key}: {val}")
        govMod.governMod.param_change(get_context(), keyChange=key, valChange=val, reset_param=False)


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

    if NO_DATA_NODE_TEST_CASE:
        yield
        return

    start_scanners()

    context["current_test_name"] = request.node.name[:90]
    enact_net_param_overrides()

    yield
    kill_scanner()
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
    save_logs(request, last_log_lines)
    # LNL tests don't want network params reset at the end of each test.
    if request.node.get_closest_marker("lnl_create") is None:
        utils.reset_network_params(context)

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

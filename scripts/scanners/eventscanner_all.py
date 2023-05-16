import argparse
import json
import pathlib
import logging
import subprocess
import sys


try:
    import settings
except ModuleNotFoundError:
    # Our package structure means we can't import settings from outside of test runs. Work around that.
    path_to_settings = str(pathlib.Path(__file__).resolve().parent.parent.parent)
    sys.path.append(path_to_settings)
    import settings
from settings import ROOT_DIR, get_base_url, VEGA_BIN

settings.setup_base_urls()
url = get_base_url()["local_vegatools"]
logging.getLogger().setLevel(logging.INFO)
event_log_files = {}


def launch_event_scanner():
    append = args.append
    logging.info(f"Launching scanner for all events. Append mode: {append}")
    open_mode = "ab" if append else "wb"
    proc = subprocess.Popen(
        [
            VEGA_BIN,
            "tools",
            "stream",
            f"--address={url}",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    while True:
        line = proc.stdout.readline()
        write_line_to_logs(line, open_mode)

    out, error = p.communicate()
    logging.info(out)
    if error is not None:
        logging.error(error)


def write_line_to_logs(line, open_mode):
    json_dict = json.loads(line)
    file = get_event_log_file(json_dict["type"], open_mode)
    file.write(line)
    file.flush()


def get_event_log_file(event, open_mode):
    global event_log_files
    try:
        return event_log_files[event]
    except KeyError:
        log_file = open(f"{ROOT_DIR}/eventscanner/{event}.txt", open_mode)
        event_log_files[event] = log_file
        # If we were in append mode, note that this is where the log restarted
        if open_mode == "ab":
            # Can't guarantee last use of file was clean. In fact, killing the scanner ends with error and no linebreak.
            log_file.write(f"\nSCANNERS WERE RESET AT THIS POINT FOR REASON: {args.reason}\n".encode())
        return log_file


parser = argparse.ArgumentParser(description="Redirect local vegatools events to a log file, named for the event.")

# Can optionally run in "append" mode.
parser.add_argument(
    "--append",
    dest="append",
    default=False,
    required=False,
    action="store_true",
    help="Specify if you wish to append to existing log files rather than overwrite",
)
parser.add_argument(
    "--reason",
    dest="reason",
    required=False,
    help="Specify if you wish to append to existing log files rather than overwrite",
)
args = parser.parse_args()

if __name__ == "__main__":
    launch_event_scanner()

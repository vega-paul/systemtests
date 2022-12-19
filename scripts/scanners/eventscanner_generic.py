import argparse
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


def launch_event_scanner(events_to_filter):
    append = args.append
    logging.info(f"Launching {events_to_filter} scanner. Append mode: {append}")
    open_mode = 'ab' if append else 'wb'
    with open(F"{ROOT_DIR}/eventscanner/{events_to_filter}.txt", open_mode) as output:
        if append:
            # Can't guarantee last use of file was clean. In fact, killing the scanner ends with error and no linebreak.
            output.writelines([bytes(f"\nSCANNERS WERE RESET AT THIS POINT FOR REASON: {args.reason}\n", "utf8")])
            output.flush()  # Make sure this beats the stdout.
        p = subprocess.Popen(
            [
                VEGA_BIN,
                "tools",
                "stream",
                f"--address={url}",
                "-t",
                f"{events_to_filter}",
            ],
            stdout=output,
            stderr=subprocess.PIPE,
        )
        out, error = p.communicate()
        logging.info(out)
        if error is not None:
            logging.error(error)

parser = argparse.ArgumentParser(description="Redirect local vegatools events to a log file, named for the event.")
if __name__ == "__main__":
    # If running this file manually, must specify event to filter
    parser.add_argument("event_to_filter", type=str, help="A single event you wish to filter for. (Multiple events " +
                                                          "currently not supported). i.e: BUS_EVENT_TYPE_TIME_UPDATE")

# Can optionally run in "append" mode.
parser.add_argument("--append", dest="append", default=False, required=False, action="store_true",
                        help="Specify if you wish to append to existing log files rather than overwrite")
parser.add_argument("--reason", dest="reason", required=False,
                        help="Specify if you wish to append to existing log files rather than overwrite")
args = parser.parse_args()

if __name__ == "__main__":
    launch_event_scanner(args.event_to_filter.strip())

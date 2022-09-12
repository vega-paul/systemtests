import argparse
import pathlib
import logging
import subprocess
import sys

try:
    from settings import ROOT_DIR, VEGATOOLS, BASE_URL, VEGA_BIN
except ModuleNotFoundError:
    # Our package structure means we can't import settings from outside of test runs. Work around that.
    path_to_settings = str(pathlib.Path(__file__).resolve().parent.parent.parent)
    sys.path.append(path_to_settings)
    from settings import ROOT_DIR, VEGATOOLS, BASE_URL, VEGA_BIN


url = BASE_URL["local_vegatools"]


def launch_event_scanner(events_to_filter):
    with open(F"{ROOT_DIR}/eventscanner/{events_to_filter}.txt", 'wb') as output:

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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Redirect local vegatools events to a log file, named for the event.")
    parser.add_argument("event_to_filter", type=str, help="A single event you wish to filter for. (Multiple events " +
                                                          "currently not supported). i.e: BUS_EVENT_TYPE_TIME_UPDATE")
    args = parser.parse_args()
    launch_event_scanner(args.event_to_filter.strip())

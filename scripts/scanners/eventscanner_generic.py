import argparse
import logging
import subprocess

from settings import ROOT_DIR, VEGATOOLS, BASE_URL


url = BASE_URL["local_vegatools"]


def launch_event_scanner(events_to_filter):
    with open(F"{ROOT_DIR}/eventscanner/{events_to_filter}.txt", 'wb') as output:

        p = subprocess.Popen(
            [
                VEGATOOLS,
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

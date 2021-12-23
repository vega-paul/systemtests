import os
from settings import ROOT_DIR, VEGATOOLS, BASE_URL

url = BASE_URL["local_vegatools"]

def launch_event_scanner(events_to_filter):
    os.system(
        f"{VEGATOOLS} stream --address={url} -t {events_to_filter} > {ROOT_DIR}/eventscanner/{events_to_filter}.txt")
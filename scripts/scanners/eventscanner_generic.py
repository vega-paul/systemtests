import os
from settings import ROOT_DIR, VEGATOOLS

def launch_event_scanner(events_to_filter):
    os.system(
        f"{VEGATOOLS} stream --address=0.0.0.0:1127 -t {events_to_filter} > {ROOT_DIR}/eventscanner/{events_to_filter}.txt")
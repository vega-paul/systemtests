import os
from settings import ROOT_DIR

events_to_filter = "BUS_EVENT_TYPE_DELEGATION_BALANCE"

os.system(f"vegatools stream --address=0.0.0.0:1127 -t {events_to_filter} > {ROOT_DIR}/eventscanner/{events_to_filter}.txt")


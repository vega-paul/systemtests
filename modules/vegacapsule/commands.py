
# import cmd
import subprocess
import json
from settings import *

def list_validators():
    command = [ VEGACAPSULE_BIN, "nodes", "ls-validators", "--home-path", str(NETWORK_HOME_PATH) ]
    output = subprocess.run(command,
        capture_output=True,
        universal_newlines=True,
        encoding='UTF-8')

    return json.loads(output.stdout)
from settings import ROOT_DIR
import json
import pathlib


class Genesis(object):
    def __init__(self):
        with open(pathlib.Path(f"{ROOT_DIR}/docker/zero-genesis.json")) as f:
            genesis = json.load(f)
            np = genesis["app_state"]["network_parameters"]

            for key, val in np.items():
                key = key.replace('.', '_')
                self.__setattr__(key, val)

    def __getattr__(self, attr):
        return self[attr]
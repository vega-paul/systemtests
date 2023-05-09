import logging

from settings import ROOT_DIR
import json
import pathlib


class Genesis(object):
    def __init__(self, genesis_path=None):
        logging.info(f"mainnet genesis path={genesis_path}")
        assert genesis_path is not None, f"No genesis_path has been supplied?"
        with open(pathlib.Path(genesis_path)) as f:
            self.genesis = json.load(f)
            np = self.genesis["app_state"]["network_parameters"]

            for key, val in np.items():
                key = key.replace(".", "_")
                self.__setattr__(key, val)

            override_params = None
            if "network_parameters_checkpoint_overwrite" in self.genesis["app_state"]:
                override_params = self.genesis["app_state"]["network_parameters_checkpoint_overwrite"]
            # Sometimes explicitly set to None in JSON. Other times might be missing.
            override_params = [] if override_params is None else override_params
            override_dict = {}
            for param in override_params:
                override_dict[param] = self.genesis["app_state"]["network_parameters"][param]
            self._override_params = override_dict

    def __getattr__(self, attr):
        return self[attr]

    def __getitem__(self, item):
        return self.genesis["app_state"]["network_parameters"][item]

    @property
    def override_params(self):
        return self._override_params

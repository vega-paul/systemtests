from settings import ROOT_DIR
import json
import pathlib


class Genesis(object):
    def __init__(self, genesis_path=f"{ROOT_DIR}/docker/zero-genesis.json"):
        with open(pathlib.Path(genesis_path)) as f:
            self.genesis = json.load(f)
            np = self.genesis["app_state"]["network_parameters"]

            for key, val in np.items():
                key = key.replace('.', '_')
                self.__setattr__(key, val)

            override_params = self.genesis["app_state"]["network_parameters_checkpoint_overwrite"]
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

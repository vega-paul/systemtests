
from modules.assetsMod import astsMod
from modules.networkMod import networkMod


class FuturesMarket():
    def __init__(self, proposal):
        super().__init__()
        self._proposal = proposal
        self._asset_details = None

    @property
    def id(self):
        return self._proposal.id

    def _get_asset_details(self):
        if self._asset_details is not None:
            return self._asset_details
        else:
            self._asset_details = astsMod.get_asset_by_id(self._proposal.assetId)

    def min_lp_commitment(self):
        minLpStakeQuantumMultiple = networkMod.get_network_param(
        "market.liquidityProvision.minLpStakeQuantumMultiple"
    ).network_parameter.value
        quantum = self._get_asset_details()["details"]["quantum"]

        return int(quantum) * int(minLpStakeQuantumMultiple)
        


    
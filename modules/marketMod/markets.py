from decimal import Decimal
from modules.assetsMod import astsMod
from modules.networkMod import networkMod


class FuturesMarket:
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

    def _get_asset_details(self):
        if self._asset_details is not None:
            return self._asset_details
        else:
            self._asset_details = astsMod.get_asset_by_id(self._proposal.assetId)

    @staticmethod
    def format_to_multiplier(multiplier, value):
        return ("%.{0}f".format(multiplier) % float(value)).replace(".", "")

    def min_lp_commitment(self):
        minLpStakeQuantumMultiple = networkMod.get_network_param(
            "market.liquidityProvision.minLpStakeQuantumMultiple"
        ).network_parameter.value
        quantum = self._get_asset_details()["details"]["quantum"]

        return int(quantum) * int(minLpStakeQuantumMultiple)

    def get_min_lp_order_size_at_price(self, price: Decimal):
        # scale order price
        price_multiplier = self._get_market_details()["decimalPlaces"]
        # scale order size
        size_multiplier = self._get_market_details()["positionDecimalPlaces"]

        # scale order price
        formatted_price = self._format_to_multiplier(price_multiplier, price)

        asset_decimals = self._get_asset_details()["details"]["decimals"]
        # order value in asset is calculated using formatted_price * size * (10 ** (asset_decimals - precision_price - precision_size))
        # balanced formula to return size when value=price or price when value=size
        formatted_size = self.min_lp_commitment() / (
            formatted_price * (10 ** (asset_decimals - price_multiplier - size_multiplier))
        )

        size = formatted_size / (10**size_multiplier)
        return size

    def get_min_lp_order_price_at_size(self, size: Decimal):
        # price multiplier
        price_multiplier = self._get_market_details()["decimalPlaces"]

        # size multiplier
        size_multiplier = self._get_market_details()["positionDecimalPlaces"]

        # scale to market precision
        formatted_size = self._format_to_multiplier(size_multiplier, size)

        asset_decimals = self._get_asset_details()["details"]["decimals"]
        # order value in asset is calculated using formatted_price * size * (10 ** (asset_decimals - precision_price - precision_size))
        # balanced formula to return size when value=price or price when value=size
        formatted_price = self.min_lp_commitment() / (
            formatted_size * (10 ** (asset_decimals - price_multiplier - size_multiplier))
        )

        # scale to asset precision
        price = formatted_price / (10**price_multiplier)
        return price

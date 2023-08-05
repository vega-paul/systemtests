from decimal import Decimal

import settings
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod


class FuturesMarket:
    def __init__(self, proposal):
        super().__init__()
        self.proposal = proposal
        self._asset_details = None

    @property
    def id(self):
        return self.proposal.id

    def _get_asset_details(self):
        if self._asset_details is not None:
            return self._asset_details
        else:
            self._asset_details = astsMod.get_asset_by_id(self.proposal.assetId)

        return self._asset_details

    @staticmethod
    def format_to_multiplier(multiplier, value):
        return ("%.{0}f".format(multiplier) % float(value)).replace(".", "")



    def get_min_lp_order_price_size(self, commitment=None, price: int = None, size: int = None):
        """
        Return min size or price which equal the commitment supplied by the LP
        All params expected to be without precision
        """

        md = marketsTrading.get_market(self.id)
        price_multiplier = int(md["decimalPlaces"])
        size_multiplier = int(md["positionDecimalPlaces"])
        asset_decimals = int(self._get_asset_details()["details"]["decimals"])

        if commitment is None:
            commitment = settings.sla_default_commitment

        # commitment = astsMod.scale_to_asset_decimal_places(self.proposal.assetId, commitment)

        if price is not None:

            size = int(commitment / price)
            return size
        elif size is not None:
            price = int(commitment / size)
            return price
        else:
            raise AssertionError(f"Didnt supply price or size")
        #
        #     # scale to market precision
        #     formatted_price = marketsTrading.apply_market_precision(self.proposal.id, price=price)
        #
        #     # order value in asset is calculated using formatted_price * size * (10 ** (asset_decimals - precision_price - precision_size))
        #     # balanced formula to return size when value=price or price when value=size
        #     formatted_size = commitment / (
        #         formatted_price * (10 ** (asset_decimals - price_multiplier - size_multiplier))
        #     )
        #
        #     size = formatted_size / (10**size_multiplier)
        #     return size
        # elif size is not None:
        #     # scale to market precision
        #     formatted_size = marketsTrading.apply_position_precision(self.proposal.id, size=size)
        #
        #     # order value in asset is calculated using formatted_price * size * (10 ** (asset_decimals - precision_price - precision_size))
        #     # balanced formula to return size when value=price or price when value=size
        #     formatted_price = commitment / (
        #         formatted_size * (10 ** (asset_decimals - price_multiplier - size_multiplier))
        #     )
        #
        #     price = formatted_price / (10**size_multiplier)
        #     return price
        # else:
        #     raise AssertionError(f"Didnt supply price or size")

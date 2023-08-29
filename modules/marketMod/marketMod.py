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

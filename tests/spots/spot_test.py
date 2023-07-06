import pytest
import settings
from modules.utils import utils
from modules.assetsMod import astsMod
from modules.spotMod import spotMod


@pytest.fixture(autouse=True)
def spot_setup():
    asset_dict = [{"asset_name": "base_asset"}, {"asset_name": "quote_asset"}]
    asset_workers = utils.submit_to_pool(settings.get_context(), astsMod.create_asset, asset_dict, send_context=True)
    settings.context["base_asset"] = asset_workers[0]
    settings.context["quote_asset"] = asset_workers[1]


@pytest.mark.spot
@pytest.mark.full
def test_spot_market(proposer):
    """
    create a spot market for base asset and quoted asset and submit a trade
    """
    _spot = spotMod.SpotMarket()
    _spot.propose(proposer)
    _spot.reset_market()

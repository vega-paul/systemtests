import pytest

import settings
from modules.govMod import governMod
from modules.utils import utils
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.spotMod import spotMod


@pytest.fixture(autouse=True)
def spot_setup():

    asset_dict = [
        {"asset_name": "base_asset"},
        { "asset_name": "quote_asset"}
    ]
    asset_workers = utils.submit_to_pool(settings.get_context(),  astsMod.create_asset, asset_dict, send_context=True)
    settings.context["base_asset"] = asset_workers[0]
    settings.context["quote_asset"] = asset_workers[1]



@pytest.mark.network_infra
def test_spot_market(proposer):
    """
    create a spot market for base asset and quoted asset and submit a trade
    """

    _spot = spotMod.SpotMarket()
    _spot.propose(proposer)
    _spot.reset_market()

    # _propose.reset_market(context)
    # ordersMod.reset_market(context, _propose.id, asset_to_use=quote_asset, keep_orders=True, top_up_lp=False, cancel_lps=False, base_asset=base_asset)
    mkt_data = marketsTrading.get_market_data(_spot.id)
    # reset market from orders mod
    # submit buy order
    # submit sell order
    # spot orders match


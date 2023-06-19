import pytest
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.spotMod import spotMod

@pytest.spots.market
def test_spot_market(context, proposer, traders):
    '''
    create a spot market for base asset and quoted asset and submit a trade
    '''

    proposer = proposer
    traders = marketsTrading.traders(context, count=4, new_trader_set=True)
    base_asset = "base_asset"
    quote_asset = "quote_asset"

    base_asset_obj = astsMod.create_asset(context=context, asset_name=base_asset)
    quote_asset_obj = astsMod.create_asset(context=context, asset_name=quote_asset)

    _market = spotMod.SpotMarket(
        context=context,
        proposer=proposer,
        ins_base=base_asset_obj,
        ins_quote=quote_asset_obj,
        liqProv={"assetId": base_asset_obj},
    )

    _market.propose(proposer)
    # reset market from ordes mod
    # submit buy order
    # submit sell order
    # spot orders match


import pytest
from modules.utils import utils
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.spotMod import spotMod

@pytest.mark.network_infra
def test_spot_market(context, proposer):
    '''
    create a spot market for base asset and quoted asset and submit a trade
    '''

    proposer = proposer
    # traders = marketsTrading.traders(context, count=4, new_trader_set=True)
    base_asset = f"base_asset_{utils.stringRand(9)}"
    quote_asset = f"quote_asset_{utils.stringRand(9)}"

    base_asset_obj = astsMod.create_asset(context=context, asset_name=base_asset)
    quote_asset_obj = astsMod.create_asset(context=context, asset_name=quote_asset)

    _propose = spotMod.SpotMarket(
        context=context,
        proposer=proposer,
        ins_base=base_asset_obj,
        ins_quote=quote_asset_obj,
        submit_lp=False,
        # liqProv={"assetId": quote_asset_obj},
    )

    _propose.propose(proposer)
    # _propose.reset_market(context)
    ordersMod.reset_market(context, _propose.id, asset_to_use=quote_asset_obj, keep_orders=True, top_up_lp=False, cancel_lps=False, base_asset=base_asset_obj)
    mkt_data = marketsTrading.get_market_data(_propose.id)
    # reset market from orders mod
    # submit buy order
    # submit sell order
    # spot orders match


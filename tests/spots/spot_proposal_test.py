import settings
from modules.utils import utils
from modules.spotMod import spotMod
from modules.assetsMod import astsMod

def test_spot_proposal_with_wrong_assets(proposer):
    """
    Spot governance proposal fails with asset error, when quote_asset and base_asset has same assets.(0080-SPOT-017)
    """
    asset_dict = [{"asset_name": "base_asset"}]
    asset_workers = utils.submit_to_pool(settings.get_context(), astsMod.create_asset, asset_dict, send_context=True)
    settings.context["base_asset"] = asset_workers[0]
    spot_proposal = spotMod.SpotMarketProposal(
        base_asset=settings.context["base_asset"],
        quote_asset=settings.context["base_asset"],
    )
    spot_proposal.propose(proposer, wallet_exception_expected=True)
    spot_market = spotMod.SpotMarket.from_proposal(spot_proposal)
    assert spot_market.id is None



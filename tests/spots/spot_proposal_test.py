import settings
from modules.utils import utils
from modules.spotMod import spotMod
from modules.assetsMod import astsMod


def test_spot_proposal_with_wrong_assets(context, proposer):
    """
    Spot governance proposal fails with asset error, when quote_asset and base_asset has same assets.(0080-SPOT-017)
    """
    base_asset = astsMod.create_asset(context, asset_name="base_asset")
    spot_proposal = spotMod.SpotMarketProposal(base_asset=base_asset, quote_asset=base_asset)
    spot_proposal.propose(proposer, wallet_exception_expected=True)
    spot_market = spotMod.SpotMarket.from_proposal(spot_proposal)
    assert spot_market.id is None
    assert (
        "proposal_submission.terms.change.new_spot_market.changes.instrument.product.spot.quote_asset (is not a valid value)"
        in spot_proposal.wallet_exception
    )

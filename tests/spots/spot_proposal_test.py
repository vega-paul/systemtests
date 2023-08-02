from modules.spotMod import spotMod
import pytest


@pytest.mark.spot
@pytest.mark.full
def test_spot_proposal_with_wrong_assets(context, proposer, asset):
    """
    Spot governance proposal fails with asset error, when quote_asset and base_asset has same assets.(0080-SPOT-017)
    """
    spot_proposal = spotMod.SpotMarketProposal(base_asset=asset, quote_asset=asset)
    spot_proposal.propose(proposer, wallet_exception_expected=True)
    spot_market = spotMod.SpotMarket.from_proposal(spot_proposal)
    assert spot_market.id is None
    assert (
        "proposal_submission.terms.change.new_spot_market.changes.instrument.product.spot.quote_asset (is not a valid value)"
        in spot_proposal.wallet_exception
    )

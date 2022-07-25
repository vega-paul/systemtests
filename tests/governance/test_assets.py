import pytest

from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.utils import utils



@pytest.fixture(scope="module", autouse=True)
def setup_asset_proposals(context):
    """
    When calculating the participation rate of an auction,
    the participation rate of the votes takes in to account
    the total supply of the governance asset
    0028-GOVE-018
    """
    marketsTrading.traders(context, 3, trader_type='no_tokens')
    vote_token = governMod.token_threshold(type='Asset')
    stake_holder_profiles = [
        ('asset_threshold_proposer', 4, vote_token)]
    networkMod.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context['asset_threshold_proposer_traders'] = [x[0] for x in context['asset_threshold_proposer']]
    return


@pytest.mark.full
@pytest.mark.assets
def test_Deposit_BuiltIn_Asset_NegAmt(context):
    """
    Deposit negative amount funds of the newly created (Enacted) Asset
    """

    ruser, pubKey = utils.setup_quick_user(context)
    response = astsMod.deposit_asset(context,
                                     trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=-200
                                     )
    assert 'amount request exceed maximal amount of' in response


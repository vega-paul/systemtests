import json
import pytest
import requests
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson

from modules.assetsMod import astsMod
from modules.smartContractsMod import contractMod
from modules.walletMod import walletsMod
from modules.govMod import governMod
from modules import *
from settings import *
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from modules.utils import utils
from managers import layer
from decorators import *
from modules.govMod.governMod import Market, NetworkParam, Genesis

prep_data = layer.Prep_data()
network_params = Genesis()


@pytest.fixture(scope="module", autouse=True)
def setup_asset_proposals(context):
    """
    When calculating the participation rate of an auction,
    the participation rate of the votes takes in to account
    the total supply of the governance asset
    0028-GOVE-018
    """
    prep_data.traders(context, 3, trader_type='no_tokens')
    vote_token = governMod.token_threshold(type='Asset')
    stake_holder_profiles = [
        ('asset_threshold_proposer', 4, vote_token)]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)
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


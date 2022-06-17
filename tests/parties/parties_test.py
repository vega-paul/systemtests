import pytest

from managers import layer
from modules.acctsMod import accountsMod
from modules.apiMod import apiMod
from modules.orderMod import ordersMod
from modules.utils import utils

prep_data = layer.Prep_data()


@pytest.mark.full
def test_party_with_no_balance_no_transactions(context, market, proposer):
    """
    A party with no balance in any account must have their transactions rejected. (0017-PART-005)
    """
    # Grab a trader with no balance.
    trader = prep_data.traders(context, deposit=False, deposit_amount=0, asset_to_deposit=None, update_balance=False,
                               trader_type="no_balance")[0]
    accounts = apiMod.get_api_accounts(party_id=context["pubkeys"][trader])["accounts"]
    assert len(accounts) == 0  # Check we got a party with no asset, like we asked.
    ordersMod.limit_order_submit(context,
                                 market,
                                 "Buy",
                                 "1000",
                                 trader,
                                 "GTC",
                                 confirm_status="Rejected",
                                 reason="ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE"
                                 )

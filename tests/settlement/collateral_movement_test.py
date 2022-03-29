import logging
import time

import pytest

from managers import layer
from modules.acctsMod.accountsMod import CheckAccBalances
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.acctsMod.accountsMod import get_balances, wait_for_balances_greater
from modules.marketTrad.marketsTrading import wait_for_market_terminated, wait_for_market_settled
from modules.orderMod import ordersMod
from modules.utils import utils

from modules.orderMod.ordersMod import WaitOrderFilled
prep_data = layer.Prep_data()


@pytest.fixture(scope='module')
def available_stakeholders(context):
    stakeholder_type = "valid_proposer"
    return prep_data.stakeholders(context, stakeholder_type, force_new=False)


@pytest.fixture(scope='module')
def proposer(context,
             available_stakeholders,
             asset,
             ):
    prop = available_stakeholders[0][0]
    # Need to pass asset, but we need the "ID", and asset fixture has pubkey.
    a = list(context.keys())[list(context.values()).index(asset)]
    prep_data.top_up_stakeholders_if_needed(stakeholders=[prop], asset=a)
    return prop


@pytest.fixture(scope='function')
def traders(context):
    yield prep_data.traders(context, count=2,
                            deposit=True,
                            trader_type='traders',
                            new_trader_set=True,
                            deposit_amount=1000
                            )


@pytest.fixture(scope='module')
def asset(context):
    new_asset = prep_data.create_asset(context)
    return new_asset


@pytest.fixture(scope='module')
def liq_prov(proposer):
    return marketsTrading.GetLiqProfile()


ask = bid = 1000
# set expected values for fees, according to test defaults. todo: retrieve these values dynamically later, if possible
maker_fee = 4


@pytest.mark.settlement
@pytest.mark.parametrize('collateral_source', [
    ('margin_only', 1100),
    ('margin_and_general', 1500),
    pytest.param(('margin_general_and_insurance_pool', 1698),
                 marks=pytest.mark.skip(reason="This is flaky now. Figuring out insurance pool")),
    ('loss_socialisation', 2000)
])
def test_collateral_taken_from(
    context,
    proposer,
    traders,
    asset,
    collateral_source
):
    """
    0002-STTL-006
    Market is settled, collateral due is attempted from the trader's margin account first
    0002-STTL-007
    Market is settled, margin is insufficient, collateral due is attempted from the trader's general account
    0002-STTL-008
    Market is settled, collateral due is insufficient in margin and trader accounts, attempted from the insurance pool
    0002-STTL-009
    Market is settled, if collateral due is insufficient in margin and trader accounts,
    then it is attempted from the insurance pool
        """

    # create two traders on the market
    traders = traders[:2]

    # create a regular trading session, as follows:
    # 1/3 create an oracle
    oracle = governMod.Oracle(context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThanEqual",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    # 2/3 create a market
    _market = governMod.Market(context, proposer=proposer, assetId=asset, liqProv=marketsTrading.GetLiqProfile(assetId=asset), oracle=oracle)
    marketId, end_state = _market.propose(proposer, state="Enacted")
    # 3/3 Take the market into continuous trading
    ordersMod.reset_market(context, marketId, keep_orders=True)

    # place matching orders that will generate a trade

    order_profile_dict = [
        {"market": marketId, 'size': 1, 'price': bid, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": marketId, 'size': 1, 'price': ask, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'}
    ]
    buy_side, sell_side = prep_data.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    sell_order, ord_id_s = sell_side
    WaitOrderFilled(sell_order, timeout=15)

    # Check *some* margin has been taken
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=asset, market=marketId)
    # Send oracle message to cause the market to enter Trading Terminated
    oracle.send_message({oracle.termination_key_name: "True"})
    wait_for_market_terminated(marketId)
    wait_for_balances_greater(traders, [0, 0], type="ACCOUNT_TYPE_MARGIN", asset=asset, market=marketId)

    # record the post trade general and margin accounts balances
    buy_margin_post_trade, sell_margin_post_trade = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_MARGIN", market=marketId)
    buy_general_post_trade, sell_general_post_trade = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_GENERAL")

    source, settlement_price = collateral_source
    profit = settlement_price - bid
    loss = settlement_price - ask

    # Settle the market. Market requires information about a fair settlement price
    oracle.send_message({oracle.settlement_key_name: str(settlement_price)})
    wait_for_market_settled(marketId)
    wait_for_balances_greater([traders[0]], [buy_general_post_trade], type="ACCOUNT_TYPE_GENERAL", asset=asset)

    # record the post settlement general and margin accounts balances
    buy_general_post_settle, sell_general_post_settle = get_balances(traders, asset=asset, type="ACCOUNT_TYPE_GENERAL")

    # 0002-STTL-006
    if source == 'margin_only':
        # margin is sufficient to cover collateral due
        assert sell_margin_post_trade > loss
        # winning side gets profit and maker fee
        assert buy_general_post_settle == bid + profit + maker_fee
        # losing side gets remainder of margin account added
        margin_left = sell_margin_post_trade - loss
        assert sell_general_post_settle == sell_general_post_trade + margin_left
    # 0002-STTL-007
    if source == 'margin_and_general':
        # check that margin is insufficient to handle collateral due
        assert sell_margin_post_trade < loss
        # winning side gets profit and maker fee
        assert buy_general_post_settle == bid + profit + maker_fee
        # losing side is left with remainder of general account
        assert sell_general_post_settle == sell_general_post_trade + sell_margin_post_trade - loss
    # 0002-STTL-008
    if source == 'margin_general_and_insurance_pool':
        # winning side gets profit and maker fee, but no loss socialisation occurs
        assert buy_general_post_settle == bid + profit + maker_fee
        # losing side general account is empty
        assert sell_general_post_settle == 0
    # 0002-STTL-009
    if source == 'loss_socialisation':
        # winning side gets profit and maker fee, but pays loss socialisation fee
        assert buy_general_post_settle < bid + profit + maker_fee
        # losing side general account is empty
        assert sell_general_post_settle == 0



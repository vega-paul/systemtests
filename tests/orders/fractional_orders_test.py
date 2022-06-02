"""
0003-MTMK-0013 - Covered in 0016-PFUT-006
0029-FEES-013 - Covered in 0029-FEES-001
0038-OLIQ-006 - Covered in feature tests
"""
import logging
import pytest
from managers import layer
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.genMod import genesis
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils


prep_data = layer.Prep_data()
np = genesis.Genesis()


context = {}
layer.Prep_data.context = context


@pytest.fixture(scope='module')
def fractional_asset(context):
    new_asset = prep_data.create_asset(context)
    return new_asset


@pytest.mark.full
@pytest.mark.fractionals
def test_fractional_orders(context, proposer, fractional_asset):
    """
    0052-FPOS-001 - All proposed markets will have a decimal places property available via the API ()
    0052-FPOS-002 - An order created on the client with a price of 1 results in an order being created with a price of 1 * 10^[Market.DecimalPlaces]
    0001-MKTF-001 - Details of a market's instrument must be available for each market through the API
    0019-MCAL-008 - Margins are correctly calculated for markets with PDP > 0
    """
    proposer = proposer
    trader_start_balance = 2000
    traders = prep_data.traders(context, count=2, deposit_amount=trader_start_balance, new_trader_set=True)

    initial_buy, initial_sell = accountsMod.get_balances(traders, "ACCOUNT_TYPE_GENERAL", asset=fractional_asset)

    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThan",  # this will filter any settlement prices under 100
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    # propose market
    _market = governMod.Market(context, proposer=proposer, assetId=fractional_asset, oracle=oracle)
    marketId, end_state = _market.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, marketId, keep_orders=True)  # We have no orders to keep, but saves a few seconds.
    market_data = marketsTrading.get_market(marketId)
    pdp_precision = int(market_data['positionDecimalPlaces'])
    asset_precision = int(astsMod.get_asset_by_id(context['AssetID'])['details']['decimals'])
    logging.debug(f"\nMARKET DATA:\n{market_data}\n")

    ask = bid = 1000
    order_size = 1
    order1ref, order1id = ordersMod.limit_order_submit(
        context,
        market=marketId,
        size=order_size,
        price=ask,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )

    # 0052-FPOS-001
    # 0052-FPOS-002
    # check API price and size are scaled to market PDP units
    order = ordersMod.Get_Order_ByRef(order1ref)
    logging.debug(f'order details:{order}')
    assert int(order['price']) == ask * 10**pdp_precision
    assert int(order['size']) == order_size * 10**pdp_precision

    # check allocated margin for the active order
    accountsMod.wait_for_balances_greater([traders[0]], [0], type="ACCOUNT_TYPE_MARGIN", asset=fractional_asset, market=marketId)
    margin_buy = accountsMod.get_balances([traders[0]], "ACCOUNT_TYPE_MARGIN", asset=fractional_asset, market=marketId)
    general_buy = accountsMod.get_balances([traders[0]], "ACCOUNT_TYPE_GENERAL", asset=fractional_asset)

    logging.debug(f"\nAfter first order is placed, buy side acc balances\nmargin: {margin_buy}\ngeneral: {general_buy}")

    # 0019-MCAL-008
    # check API balances are scaled to asset precision for calculations
    assert margin_buy[0] + general_buy[0] == trader_start_balance * 10**asset_precision == initial_buy

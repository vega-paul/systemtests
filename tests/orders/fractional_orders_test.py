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
@pytest.mark.fractional_orders
@pytest.mark.parametrize('size, price, market_decimals, position_decimals', [
    (0.46, 500.00089, 5, 3),
    (1.46119, 1000.010842, 6, 5),
    (0.01, 1000.99, 5, 2)
])
def test_fractional_order_size_is_calculated_with_pdp(context, proposer, fractional_asset, size, market_decimals, position_decimals, price):
    """
    0052-FPOS-001 - All proposed markets will have a decimal places property available via the API ()
    0052-FPOS-002 - An order created on the client with a price of 1 results in an order being created with a price of 1 * 10^[Market.DecimalPlaces]
    0001-MKTF-001 - Details of a market's instrument must be available for each market through the API
    0019-MCAL-008 - Margins are correctly calculated for markets with PDP > 0
    0025-OCRE-001 - An order's size must be valid according to the Fractional Order Size spec
    """
    proposer = proposer
    trader_start_balance = 2000
    traders = prep_data.traders(context, count=2, deposit_amount=trader_start_balance, new_trader_set=True)

    initial_buy, initial_sell = accountsMod.get_balances(traders, "ACCOUNT_TYPE_GENERAL", asset=fractional_asset)

    oracle = governMod.Oracle(context=context,
                              public_key=proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThan",
                              settlement_value="0",
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="True"
                              )
    # propose market
    _market = governMod.Market(context, proposer=proposer, assetId=fractional_asset, oracle=oracle, dec=market_decimals, pos_dec=position_decimals)
    _market.propose(proposer, state="Enacted")

    # Take market into continuous trading so that we can open a position for two traders.
    ordersMod.reset_market(context, _market.id, keep_orders=True)  # We have no orders to keep, but saves a few seconds.

    # get precisions for further reference
    market_data = marketsTrading.get_market(_market.id)
    logging.info(f'market_data:{market_data}')
    position_decimal_places = int(market_data['positionDecimalPlaces'])
    market_decimal_places = int(market_data['decimalPlaces'])
    asset_precision = int(astsMod.get_asset_by_id(context['AssetID'])['details']['decimals'])

    logging.info(f"\nmarket_decimal_places: {position_decimal_places}\n"
                 f"asset precision: {asset_precision}\n"
                 f"market_decimal_places:{market_decimal_places}")

    ask = price
    order1ref, order1id = ordersMod.limit_order_submit(
        context,
        market=_market.id,
        size=size,
        price=ask,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )

    # 0052-FPOS-001
    # 0052-FPOS-002
    order = ordersMod.Get_Order_ByRef(order1ref)
    assert int(order['price']) == ask * 10**market_decimal_places
    assert int(order['size']) == size * 10**position_decimal_places

    # check allocated margin for the active order
    accountsMod.wait_for_balances_greater([traders[0]], [0], type="ACCOUNT_TYPE_MARGIN", asset=fractional_asset, market=_market.id)
    margin_buy = accountsMod.get_balances([traders[0]], "ACCOUNT_TYPE_MARGIN", asset=fractional_asset, market=_market.id)
    general_buy = accountsMod.get_balances([traders[0]], "ACCOUNT_TYPE_GENERAL", asset=fractional_asset)

    # 0019-MCAL-008
    # check API balances are scaled to asset precision for calculations
    assert margin_buy[0] + general_buy[0] == trader_start_balance * 10**asset_precision == initial_buy

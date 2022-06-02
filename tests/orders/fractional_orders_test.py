"""
0003-MTMK-0013 - Covered in 0016-PFUT-006
0052-FPOS-001 - All proposed markets will have a decimal places property available via the API ()
0052-FPOS-002 - An order created on the client with a price of 1 results in an order being created with a price of 1 * 10^[Market.DecimalPlaces]
0001-MKTF-001 - Details of a market's instrument must be available for each market through the API
"""


def test_fractional_orders():
    """
    0019-MCAL-008 - Margins are correctly calculated for markets with PDP > 0
    0029-FEES-013 - Fees are scaled correctly to the decimal precision
    0038-OLIQ-006 - LP order volume is implied correctly using fractional volume amounts. If amending a commitment
    size would reduce the market's supplied liquidity below the target stake, the amendment will be rejected
    """
    # create a market

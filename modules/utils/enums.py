from enum import Enum


class OrderSide(Enum):
    SIDE_BUY = "SIDE_BUY"
    SIDE_SELL = "SIDE_SELL"


class LPOrdersFilter(Enum):
    MARKET = 0
    TRADER_AND_MARKET = 1
    REFERENCE_AND_MARKET = 2
    TRADER = 3

from enum import Enum


class OrderSide(Enum):
    SIDE_BUY = "SIDE_BUY"
    SIDE_SELL = "SIDE_SELL"


class LPOrdersFilter(Enum):
    NONE = 0
    TRADER = 1
    REFERENCE = 2

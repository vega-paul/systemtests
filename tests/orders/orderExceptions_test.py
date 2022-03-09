import datetime
import time

import pytest

from managers.layer import Prep_data
from modules.acctsMod import accountsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import *

prep_data = Prep_data()

traders = []
for n in range(8):
    traders.append(utils.stringRand(10))


@pytest.fixture(autouse=True, scope='module')
def setup_order_exceptions_tests(context):
    prep_data.traders(context, count=3, deposit=True, new_trader_set=True)
    prep_data.traders(context, count=1, deposit=False, trader_type="zero_balance_trader")
    prep_data.market(context, create_new=True)
    return


@pytest.mark.parametrize(
    "order_param",
    ([["Buy", "GTC"], ["Sell", "GTC"], ["Buy", "GFN"], ["Sell", "GFN"]]),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.orders
def test_SubmitInvalidGTCOrder(context, order_param):
    """
    Order fails to submit when
    expiresAt is specified for GTC/GFN order.
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    # Place the order
    ordersMod.Limit_Order_Submit_Exception(context,
                                           market=context["MarketID_Enacted"],
                                           size=21,
                                           price=22,
                                           trader=context["traders"][0],
                                           side=order_param[0],
                                           tforce=order_param[1],
                                           expireInSecs=120,
                                           errMsg='{"errors":{"order_submission.expires_at":["is only available when the time in force is of type GTT"]}}',
                                           )


@pytest.mark.parametrize(
    "order_param",
    ([["Buy", "GTC"], ["Sell", "GTC"], ["Buy", "GFN"], ["Sell", "GFN"]]),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.orders
def test_SubmitZeroPriceGTCOrder(context, order_param):
    """
    Order fails to submit when
    price is 0 for GTC/GFN orders
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    # Place the Order with Price = 0
    ordersMod.Limit_Order_Submit_Exception(context,
                                           market=context["MarketID_Enacted"],
                                           size=21,
                                           price=0,
                                           side=order_param[0],
                                           tforce=order_param[1],
                                           trader=context["traders"][0],
                                           errMsg='{"errors":{"order_submission.price":["must be positive when the order is of type LIMIT"]}}',
                                           )


@pytest.mark.parametrize(
    "order_param",
    ([["Buy", "GTC"], ["Sell", "GTC"], ["Buy", "GFN"], ["Sell", "GFN"]]),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.orders
def test_SubmitZeroSizeGTCOrder(context, order_param):
    """
    Order fails to submit when
    size is 0 for GTC/GFN orders
    Acceptance Criteria - 0025-OCRE-additional-tests
    """

    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    # Place the Order with Size = 0
    ordersMod.Limit_Order_Submit_Exception(context,
                                           market=context["MarketID_Enacted"],
                                           size=0,
                                           price=100,
                                           side=order_param[0],
                                           tforce=order_param[1],
                                           trader=context["traders"][0],
                                           errMsg='{"errors":{"order_submission.size":["must be positive"]}}',
                                           )


@pytest.mark.parametrize("order_param", ["Buy", "Sell"], indirect=True)
@pytest.mark.full
@pytest.mark.orders
def test_SubmitZeroExpireGTTOrder(context, order_param):
    """
    Order fails to submit when
    expiresAt 0 for GTT orders
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    # Place the Order with Expires At = 0
    ordersMod.Limit_Order_Submit_Exception(
        context,
        market=context["MarketID_Enacted"],
        size=10,
        price=38,
        side=order_param,
        tforce="GTT",
        trader=context["traders"][0],
        expireInSecs=0,
        errMsg='{"errors":{"order_submission.expires_at":["must be positive"]}}',
    )


@pytest.mark.full
@pytest.mark.orders
def test_SubmitInvalidMarketIdOrder(
        context
):
    """
    Order is submitted for an invalid Market Id.
    Order is rejected due to Invalid Market Id.
    There is no balance on the traders Margin
    account balance.
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    mId = utils.stringRand(15)
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=mId,
                                                   size=5000,
                                                   price=70,
                                                   side="Sell",
                                                   trader=context["traders"][0],
                                                   tforce="GTT",
                                                   expireInSecs=60,
                                                   confirm_order=False,
                                                   )

    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=mId,
                                         trader=context["traders"][0],
                                         size=5000,
                                         price=70,
                                         status="Active",
                                         ordRef=ord_ref,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is False
    )
    assert accountsMod.GetPartyAccountBal(context, context["traders"][0], "Margin", context["AssetID"]) == 0


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.orders
def test_WashGTTOrder(context
                      ):
    """
    Trader submits both Buy and Sell order
    trying to create a Wash Trade.
    Second Sell order is Stopped.
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    logging.info("Step1. Trader A submits Buy Order 5@2")
    ord_ref_1, o_id_1 = ordersMod.Limit_Order_Submit(context,
                                                     market=context["MarketID_Enacted"],
                                                     size=5,
                                                     price=950,
                                                     side="Buy",
                                                     trader=context["traders"][0],
                                                     tforce="GTT",
                                                     expireInSecs=120,
                                                     )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         size=5,
                                         price=950,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    logging.info("Step2. Trader A submits Sell Order 5@2 - wash trade")
    ord_ref_2, o_id_2 = ordersMod.Limit_Order_Submit(context,
                                                     market=context["MarketID_Enacted"],
                                                     size=5,
                                                     price=950,
                                                     side="Sell",
                                                     trader=context["traders"][0],
                                                     tforce="GTT",
                                                     expireInSecs=120,
                                                     )
    logging.info("Step3. Checks Sell order is Rejected for SelfTrading")
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         size=5,
                                         price=950,
                                         status="Stopped",
                                         ordRef=ord_ref_2,
                                         reason="ORDER_ERROR_SELF_TRADING",
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    logging.info("Step3. Checks Buy order is still Active")
    order = ordersMod.Get_Order_ByRef(ord_ref_1)
    ordersMod.Verify_Order(
        context,
        order,
        marketId=context["MarketID_Enacted"],
        partyId=context["traders"][0],
        size="5",
        price="950",
        remaining="5",
        tif="GTT",
        status="Active",
        side="Buy",
        kind="Limit",
    )


@pytest.mark.parametrize(
    "order_param",
    (["Buy", "Active"], ["Sell", "Filled"]),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.orders
def test_SubmitDistantFutureGTTOrder(
        context, order_param
):
    """
    Limit order is submitted where expiresAt
    is set to couple of years
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    if order_param[0] == "Buy":
        trader = context["traders"][0]
    else:
        trader = context["traders"][1]

    ord_ref_1, ord_ref_2 = ordersMod.Limit_Order_Submit(context,
                                                        market=context["MarketID_Enacted"],
                                                        size=1,
                                                        price=1,
                                                        side=order_param[0],
                                                        trader=trader,
                                                        tforce="GTT",
                                                        expireInSecs=1000000000,
                                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=trader,
                                         size=1,
                                         price=1,
                                         status=order_param[1],
                                         ordRef=ord_ref_1,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )


@pytest.mark.full
@pytest.mark.orders
def test_NoFundsSubmitGTTOrder(
        context
):
    """
    Trader has no funds in the wallet and submits
    an order. Order is Rejected.
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    # Place the Order for a trader with zero balance
    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=5,
                                             price=200,
                                             side="Buy",
                                             trader=context["zero_balance_trader"][0],
                                             tforce="GTT",
                                             expireInSecs=120,
                                             )
    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["zero_balance_trader"][0],
                                        size=5,
                                        price=200,
                                        status="Rejected",
                                        ordRef=ord_ref_1,
                                        tforce="GTT",
                                        ordtype="Limit",
                                        )

    order = ordersMod.Get_Order_ByRef(ord_ref_1)
    if order is None:
        assert False, "Not found order with ref: {}".format(ord_ref_1)

    ordersMod.Verify_Order(context,
                           order,
                           marketId=context["MarketID_Enacted"],
                           partyId=context["zero_balance_trader"][0],
                           size="5",
                           price="200",
                           remaining="5",
                           tif="GTT",
                           status="Rejected",
                           side="Buy",
                           kind="Limit",
                           )


@pytest.mark.parametrize("order_param", ["Buy", "Sell"])

@pytest.mark.full
@pytest.mark.orders
def test_SubmitNegativePriceLimitOrder(context, order_param):
    """
    Limit Order has failed to submit with
    the negative price.
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    # Place the Order with Price < 0
    ordersMod.Limit_Order_Submit_Exception(context,
                                           market=context["MarketID_Enacted"],
                                           size=21,
                                           price=-1,
                                           side=order_param,
                                           tforce="GTC",
                                           trader=context["traders"][0],
                                           errMsg='{"errors":{"order_submission.price":["must be positive when the order is of type LIMIT"]}}',
                                           )


@pytest.mark.parametrize(
    "order_param",
    (["Buy", "Active"], ["Sell", "Filled"]),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.orders
def test_AmendZeroPriceGTCOrder(
        context,
        order_param,
):
    """
    Trader tries to amend order by setting price to 0.
    Order cannot be amended.
    Acceptance Criteria - 0004-AMND-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    if order_param[0] == "Buy":
        trader = context["traders"][0]
    else:
        trader = context["traders"][1]

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   size=1,
                                                   price=1,
                                                   side=order_param[0],
                                                   trader=trader,
                                                   tforce="GTC",
                                                   confirm_order=True
                                                   )
    ordersMod.Exception_Amend_Order(context,
                                    market=context["MarketID_Enacted"],
                                    trader=trader,
                                    errMsg="no amended fields have been provided",
                                    orderId=ord_id,
                                    price=0,
                                    )
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=trader,
                           size="1",
                           price="1",
                           tif="GTC",
                           status=order_param[1],
                           side=order_param[0],
                           kind="Limit",
                           )


@pytest.mark.parametrize("order_param", ["Buy", "Sell"])
@pytest.mark.full
@pytest.mark.orders
def test_AmendNegPriceGTCOrder(
        context,
        order_param,
):
    """
    Trader attempts to amend order using negative price.
    Order is not amended.
    Acceptance Criteria - 0004-AMND-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=1,
                                             price=1,
                                             side=order_param,
                                             trader=context["traders"][0],
                                             tforce="GTC",
                                             )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][0],
                                          size=1,
                                          price=1,
                                          # status='Active',
                                          ordRef=ord_ref_1,
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )
    ordersMod.Exception_Amend_Order(context,
                                    market=context["MarketID_Enacted"],
                                    trader=context["traders"][0],
                                    errMsg="Value out of range: -1",
                                    orderId=ord_id,
                                    price=-1,
                                    )
    order = ordersMod.Get_Order_ById(ord_id)
    print(order)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=context["traders"][0],
                           size="1",
                           price="1",
                           # remaining="1",
                           tif="GTC",
                           side=order_param,
                           kind="Limit",
                           )


@pytest.mark.full
@pytest.mark.orders
@pytest.mark.amend
def test_AmendExpiredGTTOrder(
        context
):
    """
    0004-AMND-019
    Trader submits Limit order that soon expires.
    After expiry, trader attempts to amend the order price.
    Order is not amended.
    Acceptance Criteria - 0004-AMND-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   size=300,
                                                   price=950,
                                                   side="Sell",
                                                   trader=context["traders"][1],
                                                   tforce="GTT",
                                                   expireInSecs=6,
                                                   confirm_order=True
                                                   )
    ord_id_1 = ordersMod.CheckOrderOnStream(context,
                                            market=context["MarketID_Enacted"],
                                            trader=context["traders"][1],
                                            size=300,
                                            price=950,
                                            status="Active",
                                            ordRef=ord_ref,
                                            tforce="GTT",
                                            ordtype="Limit",
                                            )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][1],
                                         size=300,
                                         price=950,
                                         status="Expired",
                                         ordRef=ord_ref,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=context["traders"][1],
                          orderId=ord_id,
                          price=900,
                          sizeDelta=20,
                          )

    # Check if the Order has been amended
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][1],
                                         size=300,
                                         price=950,
                                         status="Expired",
                                         ordRef=ord_ref,
                                         tforce="GTT",
                                         ordtype="Limit",
                                         )
            is not None
    )
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=context["traders"][1],
                           size="300",
                           price="950",
                           remaining="300",
                           tif="GTT",
                           # status="Expired",
                           side="Sell",
                           kind="Limit",
                           )


@pytest.mark.full
@pytest.mark.amend
def test_AmendSizePartiallyFilledIOCOrder(
        context
):
    """
    0004=AMND-001
    Trader submits Limit order.
    Another Market order is submitted which is PartiallyFilled
    with Limit order.
    Trader attempts to amend PartiallyFilled order
    and it fails.
    Acceptance Criteria - 0004-AMND-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=21,
                                 side="Buy",
                                 trader=context["traders"][0],
                                 tforce="GTC",
                                 )

    ord_ref, ord_id = ordersMod.Market_Order_Submit(context,
                                                    market=context["MarketID_Enacted"],
                                                    size=16000,
                                                    side="Sell",
                                                    trader=context["traders"][1],
                                                    tforce="IOC",
                                                    )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][1],
                                          status="PartiallyFilled",
                                          tforce="IOC",
                                          ordtype="Market",
                                          ordRef=ord_ref,
                                          size=16000,
                                          )
    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"], trader=context["traders"][1], orderId=ord_id, price=20,
                          error_msg="OrderError: Invalid Order ID",
                          )

    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=context["traders"][1],
                           size="16000",
                           price="0",
                           tif="IOC",
                           status="PartiallyFilled",
                           side="Sell",
                           kind="Market",
                           )


@pytest.mark.full
@pytest.mark.orders
def test_PrepSubMrktOrder_NoMarketId(context):
    """
    Submitting an order with no context["MarketID_Enacted"]
    specified
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ordersMod.Sub_Args_Order(context,
                             marketId=None,
                             size=10,
                             side="Buy",
                             trader=context["traders"][0],
                             ordType="Market",
                             tif="FOK",
                             errMsg='{"errors":{"order_submission.market_id":["is required"]}}',
                             )


@pytest.mark.parametrize("order_param", ["IOC", "FOK"], indirect=True)
@pytest.mark.full
@pytest.mark.orders
def test_PrepSubMrktOrder_NoSize(context, order_param):
    """
    Submitting a Market order where size is 0
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ordersMod.Sub_Args_Order(context,
                             marketId=context["MarketID_Enacted"],
                             size=None,
                             side="Buy",
                             trader=context["traders"][0],
                             ordType="Market",
                             tif=order_param,
                             errMsg='{"errors":{"order_submission.size":["must be positive"]}}',
                             )


@pytest.mark.parametrize("order_param", ["IOC", "FOK"], indirect=True)
@pytest.mark.full
@pytest.mark.orders
def test_PrepSubMrktOrder_NegSize(context, order_param):
    """
    Submitting an order with negative size
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ordersMod.Sub_Args_Order(context,
                             marketId=context["MarketID_Enacted"],
                             size=-5,
                             side="Buy",
                             ordType="Market",
                             tif=order_param,
                             trader=context["traders"][0],
                             errMsg="Value out of range: -5",
                             )


@pytest.mark.full
@pytest.mark.orders
def test_PrepSubOrder_NoTiF(context):
    """
    Submitting an order where TimeInForce
    is not specified
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ordersMod.Sub_Args_Order(context,
                             marketId=context["MarketID_Enacted"],
                             size=10,
                             side="Buy",
                             ordType="Market",
                             tif=None,
                             trader=context["traders"][0],
                             errMsg='{"errors":{"order_submission.time_in_force":["is required","is expected to be of type FOK or IOC when order is of type MARKET"]}}',
                             )

    ordersMod.Sub_Args_Order(context,
                             marketId=context["MarketID_Enacted"],
                             size=10,
                             side="Buy",
                             ordType="Limit",
                             tif=None,
                             trader=context["traders"][0],
                             errMsg='{"errors":{"order_submission.price":["is required when the order is of type LIMIT"],"order_submission.time_in_force":["is required"]}}',
                             )


@pytest.mark.parametrize("order_param", ["GTC", "GTT", "GFN", "GFA"], indirect=True)
@pytest.mark.full
@pytest.mark.orders
def test_PrepSubMrktOrder_InvalidTiF(context, order_param):
    """
    Submitting an order where TimeInForce
    for Market order is incorrectly specified
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ordersMod.Sub_Args_Order(context,
                             marketId=context["MarketID_Enacted"],
                             size=10,
                             side="Buy",
                             ordType="Market",
                             tif=order_param,
                             trader=context["traders"][0],
                             errMsg='"order_submission.time_in_force":["is expected to be of type FOK or IOC when order is of type MARKET"]',
                             )


@pytest.mark.parametrize("order_param", ["Market", "Limit"], indirect=True)
@pytest.mark.full
@pytest.mark.orders
def test_PrepSubOrder_UnspecifiedTiF(context, order_param):
    """
    Submitting an order where TimeInForce
    is Unspecified
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ordersMod.Sub_Args_Order(context,
                             marketId=context["MarketID_Enacted"],
                             size=10,
                             side="Buy",
                             ordType=order_param,
                             tif="Unspecified",
                             trader=context["traders"][0],
                             errMsg='"order_submission.time_in_force":["is required"',
                             )


@pytest.mark.parametrize(
    "order_param",
    [
        "GTC",
        "GTT",
    ],
    indirect=True,
)
@pytest.mark.full
@pytest.mark.orders
def test_SubmitInvalidOrderType(context, order_param):
    """
    User submits an order where Type is unspecified
    Order is rejected
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ordersMod.Sub_Args_Order(context,
                             marketId=context["MarketID_Enacted"],
                             size=20,
                             side="Buy",
                             tif=order_param,
                             trader=context["traders"][0],
                             ordType="Unspecified",
                             errMsg='"order_submission.type":["is required"]',
                             )


@pytest.mark.parametrize(
    "order_param",
    [
        "GTC",
        "GTT",
    ],
    indirect=True,
)
@pytest.mark.full
@pytest.mark.orders
def test_SubmitInvalidSideType(context, order_param):
    """
    User submits an order where Side is unspecified
    Order is rejected
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ordersMod.Sub_Args_Order(context,
                             marketId=context["MarketID_Enacted"],
                             size=20,
                             side="Unspecified",
                             tif=order_param,
                             trader=context["traders"][0],
                             ordType="Market",
                             errMsg='"order_submission.side":["is required"]',
                             )


@pytest.mark.full
@pytest.mark.orders
def test_SubmitNetworkOrderType(context):
    """
    User submits an order where Type is Network
    Order is rejected
    Acceptance Criteria - 0014-ORDT-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ordersMod.Sub_Args_Order(context,
                             marketId=context["MarketID_Enacted"],
                             size=20,
                             side="Buy",
                             tif="GTC",
                             trader=context["traders"][0],
                             ordType="Network",
                             errMsg='{"errors":{"order_submission.type":["is unauthorised"]}}',
                             )


@pytest.mark.full
@pytest.mark.orders
def test_SubmitManyInvalidArgs(context):
    """
    User submits an order where few args are invalid.
    Order is rejected
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ordersMod.Sub_Args_Order(context,
                             marketId=context["MarketID_Enacted"],
                             size=20,
                             side="Unspecified",
                             tif="Unspecified",
                             trader=context["traders"][0],
                             ordType="Unspecified",
                             errMsg='{"errors":{"order_submission.side":["is required"],"order_submission.time_in_force":["is required"],"order_submission.type":["is required"]}}',
                             )


@pytest.mark.parametrize("order_param", ["Market", "Limit"], indirect=True)
@pytest.mark.full
@pytest.mark.orders
def test_SubmitOrderNoSide(context, order_param):
    """
    User submits an order where Side is not specified.
    Order is rejected
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ordersMod.Sub_Args_Order(context,
                             marketId=context["MarketID_Enacted"],
                             size=20,
                             tif="GTC",
                             trader=context["traders"][0],
                             ordType=order_param,
                             errMsg='"order_submission.side":["is required"]',
                             )


@pytest.mark.full
@pytest.mark.orders
def test_InvalidTimestampGTT(
        context
):
    """
    GTT order is sent with invalid format of
    the timestamp. Order is Rejected.
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    for tst in ["tsformat", "negts", "hrfmt"]:
        if tst == "tsformat":
            expireAt = str(
                (datetime.datetime.now() + datetime.timedelta(0, 100)).strftime(
                    "%Y%m%d%H%M%S"
                )
            )
        elif tst == "negts":
            expireAt = str(utils.AddSubVegaTime(-60))
        elif tst == "hrfmt":
            expireAt = str(
                (datetime.datetime.now() + datetime.timedelta(0, 100)).strftime(
                    "%H%M%S"
                )
            )
        oref, oid = ordersMod.Limit_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=5,
                                            price=200,
                                            side="Buy",
                                            trader=context["traders"][0],
                                            tforce="GTT",
                                            expireInSecs=expireAt,
                                            )
        ord_id = ordersMod.CheckOrderOnStream(context,
                                              market=context["MarketID_Enacted"],
                                              trader=context["traders"][0],
                                              size=5,
                                              price=200,
                                              status="Rejected",
                                              ordRef=oref,
                                              tforce="GTT",
                                              ordtype="Limit",
                                              )
        order = ordersMod.Get_Order_ById(ord_id)
        ordersMod.Verify_Order(context,
                               order,
                               id=ord_id,
                               marketId=context["MarketID_Enacted"],
                               partyId=context["traders"][0],
                               size="5",
                               price="200",
                               remaining="5",
                               tif="GTT",
                               status="Rejected",
                               reason="InvalidExpiryDateTime",
                               side="Buy",
                               kind="Limit",
                               )


@pytest.mark.skip(reason="Some issue - Revisit Muthu")
def test_NoWash_DifferentMarkets(
        context
):
    """
    Trader submits Buy order on one market
    and Sell order on another market.
    Both orders are Active (no Wash Trade).
    """
    # TODO: Revisit this test case
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=5,
                                             price=965,
                                             side="Buy",
                                             trader=context["traders"][0],
                                             tforce="GTC",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         size=5,
                                         price=965,
                                         status="Active",
                                         ordRef=ord_ref_1,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )
    # Save the Market ID
    market_id = context["MarketID_Enacted"]
    # Create another Market
    prep_data.market(context, create_new=True)

    ord_ref_2 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=5,
                                             price=965,
                                             side="Sell",
                                             trader=context["traders"][0],
                                             tforce="GTC",
                                             )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["traders"][0],
                                         size=5,
                                         price=965,
                                         status="Active",
                                         ordRef=ord_ref_2,
                                         tforce="GTC",
                                         ordtype="Limit",
                                         )
            is not None
    )

    order = ordersMod.Get_Order_ByRef(ord_ref_1)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=market_id,
                           partyId=context["traders"][0],
                           size="5",
                           price="965",
                           remaining="5",
                           tif="GTC",
                           status="Active",
                           side="Buy",
                           kind="Limit",
                           )
    order = ordersMod.Get_Order_ByRef(ord_ref_2)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=context["MarketID_Enacted"],
                           partyId=context["traders"][0],
                           size="5",
                           price="965",
                           remaining="5",
                           tif="GTC",
                           status="Active",
                           side="Sell",
                           kind="Limit",
                           )


@pytest.mark.parametrize("order_param", ["IOC", "FOK"])
@pytest.mark.full
@pytest.mark.orders
@pytest.mark.amend
def test_AmendGTC_IOC_FOK_Order(
        context,
        order_param,
):
    """
    0004-AMND-007
    Trader attempts to amend order from GTC->IOC/FOK.
    Orders cannot be amended.
    Acceptance Criteria - 0004-AMND-additional-tests
    """
    # Reset the Market
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ord_ref_1, ord_id_1 = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             size=1,
                                             price=1,
                                             side="Buy",
                                             trader=context["traders"][0],
                                             tforce="GTC",
                                             )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][0],
                                          size=1,
                                          price=1,
                                          status='Active',
                                          ordRef=ord_ref_1,
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )
    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=context["traders"][0],
                          orderId=ord_id,
                          timeInForce=order_param,
                          error_msg="OrderError: Cannot amend TIF to FOK or IOC",
                          )

    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=context["traders"][0],
                           size="1",
                           price="1",
                           remaining="1",
                           tif="GTC",
                           side="Buy",
                           kind="Limit",
                           )


@pytest.mark.parametrize("order_param", ["IOC", "FOK"])
@pytest.mark.full
@pytest.mark.orders
@pytest.mark.amend
def test_AmendGTT_IOC_FOK_Order(
        context,
        order_param,
):
    """
    0004-AMND-007
    Trader amend order timeInForce GTT->IOC/FOK.
    Order is not amended.
    Acceptance Criteria - 0004-AMND-additional-tests
    """
    ord_ref_1, ord_id = ordersMod.Limit_Order_Submit(context,
                                                     market=context["MarketID_Enacted"],
                                                     size=1,
                                                     price=1,
                                                     side="Buy",
                                                     trader=context["traders"][0],
                                                     tforce="GTT",
                                                     expireInSecs=120,
                                                     confirm_order=True
                                                     )
    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=context["traders"][0],
                          orderId=ord_id,
                          timeInForce=order_param,
                          error_msg="OrderError: Cannot amend TIF to FOK or IOC",
                          )

    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           id=ord_id,
                           marketId=context["MarketID_Enacted"],
                           partyId=context["traders"][0],
                           size="1",
                           price="1",
                           remaining="1",
                           tif="GTT",
                           side="Buy",
                           kind="Limit",
                           )


@pytest.mark.skip(reason="allow bvt to run")
def test_OpenAuction_InvalidGTTOrders(
        context
):
    """
    Orders from OpenAuction are not valid orders.
    There are no trades on Uncrossing.
    """
    liqProvDict = dict()
    liqProvDict["commitment"] = 26000
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", "1"],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", "1"],
    ]
    newMarketId = governMod.NewMarket(context,
                                      proposer=traders[1],
                                      voter=traders[2],
                                      assetId=context["AssetID"],
                                      enactTimeOffset=20,
                                      state="Passed",
                                      liqProv=liqProvDict,
                                      )
    marketsTrading.CheckMarketData(marketId=newMarketId, state="OpenAuction")

    ordersMod.Limit_Order_Submit_Exception(context,
                                           market=newMarketId,
                                           size=5,
                                           price=22000,
                                           side="Buy",
                                           tforce="GFA",
                                           trader=traders[1],
                                           expireInSecs=120,
                                           errMsg="non GTT order with expiry",
                                           )
    ordersMod.Limit_Order_Submit_Exception(context,
                                           market=newMarketId,
                                           size=5,
                                           price=22000,
                                           side="Buy",
                                           tforce="GFN",
                                           expireInSecs=120,
                                           errMsg="non GTT order with expiry",
                                           )
    ordersMod.Limit_Order_Submit_Exception(context,
                                           market=newMarketId,
                                           size=5,
                                           price=22000,
                                           side="Buy",
                                           tforce="IOC",
                                           trader=traders[1],
                                           expireInSecs=120,
                                           errMsg="non GTT order with expiry",
                                           )
    ordersMod.Limit_Order_Submit_Exception(context,
                                           market=newMarketId,
                                           size=5,
                                           price=22000,
                                           side="Buy",
                                           tforce="FOK",
                                           trader=traders[1],
                                           expireInSecs=120,
                                           errMsg="non GTT order with expiry",
                                           )
    # time.sleep(10)
    # CheckMarketData(marketId=newMarketId, state='Continuous')
    # trades = GetTradesForMarket(newMarketId)
    # assert len(trades) == 0, \
    #     "There should be no trades for market: {}".format(newMarketId)


@pytest.mark.parametrize(
    "order_param",
    (
            [
                2,
                "Buy",
                traders[0],
                "GTC",
                "midPrice",
                -1,
                "must be positive",
            ],
            [
                2,
                "Buy",
                traders[0],
                "GTC",
                "midPrice",
                0,
                "must be positive",
            ],
            [
                6,
                "Buy",
                traders[1],
                "GTC",
                "bestBidPrice",
                -20,
                "must be positive or zero",
            ],
            [
                2,
                "Sell",
                traders[2],
                "GTT",
                "bestOfferPrice",
                -50,
                "must be positive or zero",
            ],
            [
                20,
                "Buy",
                traders[2],
                "GTT",
                "bestOfferPrice",
                50,
                "cannot have a reference of type BEST_ASK when on BUY side",
            ],
            [
                20,
                "Sell",
                traders[2],
                "GTT",
                "bestBidPrice",
                -50,
                "cannot have a reference of type BEST_BID when on SELL side",
            ],
            [
                10,
                "Sell",
                traders[2],
                "GTC",
                "bestOfferPrice",
                50,
                "is expected to be an order of type LIMIT when the order is pegged",
                "Market",
            ],
            [
                5,
                "Sell",
                traders[2],
                "IOC",
                "bestOfferPrice",
                1005,
                "is expected to have a time in force of type GTT or GTC when the order is pegged",
            ],
            [
                15,
                "Buy",
                traders[2],
                "FOK",
                "bestBidPrice",
                -1500,
                "is expected to have a time in force of type GTT or GTC when the order is pegged",
            ],
            [
                25,
                "Buy",
                traders[2],
                "GFN",
                "bestBidPrice",
                -1500,
                "is expected to have a time in force of type GTT or GTC when the order is pegged",
            ],
            [
                15,
                "Sell",
                traders[2],
                "GFA",
                "bestOfferPrice",
                1500,
                "is expected to have a time in force of type GTT or GTC when the order is pegged",
            ],
            [
                15,
                "Sell",
                traders[-1],
                "Unspecified",
                "bestOfferPrice",
                1500,
                "is expected to have a time in force of type GTT or GTC when the order is pegged",
            ],
    ),
    indirect=True,
)
@pytest.mark.pegged
@pytest.mark.full
def test_SubmitInvalidPreparePeggedOrders(
        context, order_param
):
    """
    0037-OPEG-001, 0037-OPEG-002, 0037-OPEG-015
    Submits different types of Pegged orders that
    cannot be accepted.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    otype = "Limit"
    if "Market" in order_param:
        otype = "Market"
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    ordersMod.Exception_Pegged_Order_Submit(
        context,
        trader=ruser,
        market=context["MarketID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
        ordType=otype,
        errMsg=order_param[6],
    )


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [2, "Buy", traders[-1], "GTC", "midPrice", 500],
                [2, "Buy", traders[-1], "GTT", "bestBidPrice", 500],
            ]
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitPeggedInsuffAssets(
        context, order_param
):
    """
    Submits Pegged orders where user doesn't have
    enough assets to place the order.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=order_param[2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         expireInSecs=expireAt,
                                         )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         size=order_param[0],
                                         price=0,
                                         status="Rejected",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         reason="InsufficientAssets",
                                         pegOrdRef=order_param[4],
                                         pegOrdOff=order_param[5],
                                         )
            is not None
    )


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [20, 1000, "Buy", traders[-1], "GTC"],
                [25, 5000, "Buy", traders[-1], "GTT"],
                [25, 5000, "Buy", traders[-1], "IOC"],
                [25, 5000, "Buy", traders[-1], "FOK"],
            ]
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.orders
def test_SubmitLimitInsuffAssets(
        context,
        order_param,
):
    """
    Submit Limit orders where the trader has no sufficient funds.
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    expireAt = None
    if order_param[4] == "GTT":
        expireAt = 60
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=order_param[0],
                                        price=order_param[1],
                                        side=order_param[2],
                                        trader=context["zero_balance_trader"][0],
                                        tforce=order_param[4],
                                        expireInSecs=expireAt,
                                        )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["zero_balance_trader"][0],
                                         size=order_param[0],
                                         price=order_param[1],
                                         status="Rejected",
                                         ordRef=oref,
                                         tforce=order_param[4],
                                         ordtype="Limit",
                                         reason="ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE",
                                         )
            is not None
    )


@pytest.mark.parametrize(
    "order_param",
    ([[25, "Buy", traders[-1], "IOC"], [25, "Buy", traders[-1], "FOK"]]),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.orders
def test_SubmitMarketInsuffAssets(
        context,
        order_param,
):
    """
    Submit Market orders where the trader has no sufficient funds.
    Acceptance Criteria - 0025-OCRE-additional-tests
    """
    oref, oid = ordersMod.Market_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=context["zero_balance_trader"][0],
                                         tforce=order_param[3],
                                         )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=context["zero_balance_trader"][0],
                                         size=order_param[0],
                                         status="Rejected",
                                         ordRef=oref,
                                         ordtype="Market",
                                         reason="ORDER_ERROR_INSUFFICIENT_ASSET_BALANCE",
                                         )
            is not None
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_PartiallyFilledGFNOrder(
        context
):
    """
    User submits a GFN order.
    Order is PartiallyFilled with another order.
    """
    logging.info("Step1. Submit Limit Order of type GFN")
    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=5,
                                 price=11500,
                                 side="Buy",
                                 trader=context["traders"][1],
                                 tforce="GFN",
                                 )
    logging.info("Step2. Check order received on stream")
    # assert ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
    #                           trader=context["traders"][1],
    #                           size=5,
    #                           price=11500,
    #                           status='Active',
    #                           ordRef=ord_ref,
    #                           tforce='GFN',
    #                           ordtype='Limit') is not None

    ordersMod.Limit_Order_Submit(context,
                                 market=context["MarketID_Enacted"],
                                 size=25,
                                 price=12000,
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GFN",
                                 )
    time.sleep(5)
    logging.info("Step3. Check order received on stream")
    # assert ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
    #                           trader=context["traders"][1],
    #                           size=25,
    #                           price=11500,
    #                           status='PartiallyFilled',
    #                           ordRef=ord_ref,
    #                           tforce='GFN',
    #                           ordtype='Limit') is not None


@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", traders[3], "GTT", "bestBidPrice", -0, "bestStaticBidPrice"),
        (100, "Sell", traders[3], "GTT", "bestOfferPrice", 10, "bestStaticOfferPrice"),
        (100, "Buy", traders[3], "GTT", "midPrice", 15, "staticMidPrice"),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_Submit_Pegged_InsuffBal_Active(
        order_param,
        context
):
    """
    User submits Pegged order.
    As user has no funds the order will be Rejected.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=order_param[2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         expireInSecs=expireAt,
                                         )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         size=order_param[0],
                                         side=order_param[1],
                                         price=0,
                                         status="Rejected",
                                         reason="InsufficientAssets",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         )
            is not None
    )


@pytest.mark.parametrize(
    "order_param",
    [
        {
            "size": 100,
            "side": "Buy",
            "trader": 2,
            "tif": "GTT",
            "peg_ref": "midPrice",
            "price_delta": 15,
            "m_ref": "staticMidPrice",
            "amnd_tif": "FOK"
         },
{
            "size": 100,
            "side": "Sell",
            "trader": 1,
            "tif": "GTT",
            "peg_ref": "bestOfferPrice",
            "price_delta": 10,
            "m_ref": "bestStaticOfferPrice",
            "amnd_tif": "IOC"
         },
    ],
    indirect=True,
)
@pytest.mark.pegged
@pytest.mark.amend
@pytest.mark.full
def test_Amend_Pegged_InvalidTForce_Active(
        context,
        order_param,
):
    """
    Pegged orders is Active.
    User Amends the timeInForce from GTT to an invalid TiF.
    """
    if order_param["tif"] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param["m_ref"]))
    print(ref)
    if ref < 20:
        if order_param["ref"] == "midPrice" or order_param["ref"] == "bestBidPrice":
            ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=20,
                                         price=1000 + order_param["price_delta"],
                                         side=order_param["side"],
                                         trader=context["traders"][order_param["trader"]],
                                         tforce="GTC",
                                         )
            ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=20,
                                         price=1000 - order_param["price_delta"],
                                         side="Sell",
                                         trader=context["traders"][order_param["trader"]],
                                         tforce="GTC",
                                         )
        time.sleep(2)
        ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param["m_ref"]))
    expectedPrice = ref + order_param["price_delta"] if order_param["side"] == "Sell" \
        else ref - order_param["price_delta"]
    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param["size"],
                                         side=order_param["side"],
                                         trader=context["traders"][order_param["trader"]],
                                         tforce=order_param["tif"],
                                         pegRef=order_param["peg_ref"],
                                         pegOffset=order_param["price_delta"],
                                         expireInSecs=expireAt,
                                         )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][order_param["trader"]],
                                          size=order_param["size"],
                                          side=order_param["side"],
                                          price=expectedPrice,
                                          status="Active",
                                          ordRef=oref,
                                          tforce=order_param["tif"],
                                          ordtype="Limit",
                                          )
    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=context["traders"][order_param["trader"]],
                          orderId=ord_id,
                          timeInForce=order_param["amnd_tif"],
                          error_msg="OrderError: Cannot amend TIF to FOK or IOC",
                          )
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=context["MarketID_Enacted"],
                           partyId=context["traders"][order_param["trader"]],
                           size=order_param["size"],
                           side=order_param["side"],
                           price=expectedPrice,
                           status="Active",
                           tif=order_param["tif"],
                           kind="Limit",
                           )


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [2, "Buy", traders[1], "GTC", "midPrice", "staticMidPrice"],
                [2, "Buy", traders[1], "GTC", "bestBidPrice", "bestStaticBidPrice"],
            ]
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_SubmitPeggedZeroPrices(
        context, order_param
):
    """
    Submits Pegged orders where offset brings the price to zero.
    Orders are Parked.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[5]))
    if order_param[5] == "staticMidPrice":
        pegPrice = -ref
    elif order_param[5] == "bestStaticBidPrice":
        pegPrice = ref * -1
    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=order_param[2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=pegPrice,
                                         expireInSecs=expireAt,
                                         )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         size=order_param[0],
                                         price=0,
                                         status="Parked",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         ordtype="Limit",
                                         pegOrdRef=order_param[4],
                                         pegOrdOff=pegPrice,
                                         )
            is not None
    )


@pytest.mark.parametrize(
    "order_param",
    [
        (300, "Sell", traders[0], "GFN", "bestOfferPrice", 1000),
        (
                100,
                "Buy",
                traders[2],
                "GTT",
                "midPrice",
                -1500,
        ),
        (
                100,
                "Buy",
                traders[1],
                "GTC",
                "bestBidPrice",
                -1500,
        ),
        (
                100,
                "Sell",
                traders[0],
                "GTC",
                "Unspecified",
                1500,
        ),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_Amend_To_Pegged(
        order_param,
        context
):
    """
    Active Persistent order fail to amend to Pegged.
    """
    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=order_param[0],
                                           price=8500 + order_param[5],
                                           side=order_param[1],
                                           trader=order_param[2],
                                           tforce=order_param[3],
                                           expireInSecs=expireAt,
                                           )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=order_param[2],
                                          size=order_param[0],
                                          price=8500 + order_param[5],
                                          status="Active",
                                          ordRef=ord_ref,
                                          tforce=order_param[3],
                                          ordtype="Limit",
                                          )
    time.sleep(3)
    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=order_param[2],
                          orderId=ord_id,
                          pegRef=order_param[4],
                          pegOff=order_param[5],
                          )
    time.sleep(3)
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=context["MarketID_Enacted"],
                           partyId=order_param[2],
                           size=order_param[0],
                           side=order_param[1],
                           price=8500 + order_param[5],
                           status="Active",
                           tif=order_param[3],
                           kind="Limit",
                           )


@pytest.mark.parametrize(
    "order_param",
    [
        (100, "Buy", traders[2], "GTT", "midPrice", 15, "staticMidPrice"),
        (100, "Sell", traders[1], "GTT", "bestOfferPrice", 10, "bestStaticOfferPrice"),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_Amend_Pegged_InvalidExpiry_Active(
        context,
        order_param,
):
    """
    Pegged orders is Active.
    User Amends expiryAt field so that the order
    is Expired.
    """
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=20,
                                         price=1000 + order_param[5],
                                         side=order_param[1],
                                         trader=context["traders"][1],
                                         tforce="GTC",
                                         )
            ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=20,
                                         price=1000 - order_param[5],
                                         side="Sell",
                                         trader=context["traders"][2],
                                         tforce="GTC",
                                         )
        time.sleep(2)
        ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=order_param[2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         expireInSecs=expireAt,
                                         )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=order_param[2],
                                          size=order_param[0],
                                          side=order_param[1],
                                          price=expectedPrice,
                                          status="Active",
                                          ordRef=oref,
                                          tforce=order_param[3],
                                          ordtype="Limit",
                                          )
    time.sleep(8)
    newExpireTime = utils.AddSubVegaTime(-5)
    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=order_param[2],
                          orderId=ord_id,
                          expireInSecs=newExpireTime,
                          )
    assert (
            ordersMod.CheckOrderOnStream(context,
                                         market=context["MarketID_Enacted"],
                                         trader=order_param[2],
                                         size=order_param[0],
                                         side=order_param[1],
                                         price=expectedPrice,
                                         status="Expired",
                                         ordRef=oref,
                                         tforce=order_param[3],
                                         pegOrdRef=order_param[4],
                                         pegOrdOff=order_param[5],
                                         ordtype="Limit",
                                         )
            is not None
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_GetNonExistOrderVersion(
        context
):
    """
    Trader submits Limit order.
    Trader requests order by version id which does not exist.
    """
    oref, oid = ordersMod.Limit_Order_Submit(context,
                                        market=context["MarketID_Enacted"],
                                        size=5,
                                        price=15,
                                        side="Buy",
                                        trader=context["traders"][0],
                                        tforce="GTC",
                                        )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=context["traders"][0],
                                          size=5,
                                          side="Buy",
                                          price=15,
                                          status="Active",
                                          ordRef=oref,
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )
    time.sleep(2)
    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=ord_id, price=10
                          )
    time.sleep(2)
    order = ordersMod.Get_Order_ById(orderId=ord_id, ver=5)
    assert "order not found" in order


# @pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2900")
@pytest.mark.parametrize(
    "order_param",
    [(100, "Buy", traders[2], "GTC", "midPrice", 15, "staticMidPrice")],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_Amend_Pegged_FailPrice_Active(
        context,
        order_param,
):
    """
    Pegged orders is Active.
    User attempts to amend price, size and TiF of the order.
    Order cannot be amended.
    """

    ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    print(ref)
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=20,
                                         price=1000 + order_param[5],
                                         side=order_param[1],
                                         trader=context["traders"][1],
                                         tforce="GTC",
                                         )
            ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=20,
                                         price=1000 - order_param[5],
                                         side="Sell",
                                         trader=context["traders"][2],
                                         tforce="GTC",
                                         )
        time.sleep(2)
        ref = int(marketsTrading.GetMarketData(context["MarketID_Enacted"], marketData=order_param[6]))
    expectedPrice = ref + order_param[5]
    # oref, oid = ordersMod.Pegged_Order_Submit(context,market=context["MarketID_Enacted"],
    #                            size=100,
    #                            side=order_param[1],
    #                            trader=context["traders"][2],
    #                            tforce='GTT',
    #                            pegRef=order_param[4],
    #                            expireInSecs=60,
    #                            pegOffset=-15,
    #                            )
    # ord_id = ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
    #                             trader=context["traders"][2],
    #                             size=100,
    #                             side=order_param[1],
    #                             price=expectedPrice, status='Active',
    #                             ordRef=oref,
    #                             tforce='GTT',
    #                             ordtype='Limit')
    # time.sleep(8)
    # newExpireTime = utils.AddSubVegaTime(-5)
    # Amend_Order(market=context["MarketID_Enacted"],
    #             trader=context["traders"][2],
    #             orderId=ord_id,
    #             expireInSecs=newExpireTime
    #             )
    # oref, oid = ordersMod.Pegged_Order_Submit(context,market=context["MarketID_Enacted"],
    #                            size=100,
    #                            side='Sell',
    #                            trader=context["traders"][1],
    #                            tforce='GTT',
    #                            pegRef='bestOfferPrice',
    #                            expireInSecs=60,
    #                            pegOffset=10,
    #                            )
    # ord_id = ordersMod.CheckOrderOnStream(context,market=context["MarketID_Enacted"],
    #                             trader=context["traders"][1],
    #                             size=100,
    #                             side='Sell',
    #                             price=1025, status='Active',
    #                             ordRef=oref,
    #                             tforce='GTT',
    #                             ordtype='Limit')
    # time.sleep(8)
    # newExpireTime = utils.AddSubVegaTime(-5)
    # Amend_Order(market=context["MarketID_Enacted"],
    #             trader=context["traders"][1],
    #             orderId=ord_id,
    #             expireInSecs=newExpireTime
    #             )
    # time.sleep(3)
    ######
    oref, oid = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=order_param[0],
                                         side=order_param[1],
                                         trader=order_param[2],
                                         tforce=order_param[3],
                                         pegRef=order_param[4],
                                         pegOffset=order_param[5],
                                         )
    ord_id = ordersMod.CheckOrderOnStream(context,
                                          market=context["MarketID_Enacted"],
                                          trader=order_param[2],
                                          size=order_param[0],
                                          side=order_param[1],
                                          price=expectedPrice,
                                          status="Active",
                                          ordRef=oref,
                                          tforce=order_param[3],
                                          ordtype="Limit",
                                          )
    time.sleep(3)
    ordersMod.Amend_Order(context,
                          market=context["MarketID_Enacted"],
                          trader=order_param[2],
                          orderId=ord_id,
                          sizeDelta=20,
                          price=1000,
                          timeInForce="GTT",
                          expireInSecs=60,
                          )
    time.sleep(3)
    order = ordersMod.Get_Order_ById(ord_id)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=context["MarketID_Enacted"],
                           partyId=order_param[2],
                           size=order_param[0],
                           side=order_param[1],
                           price=expectedPrice,
                           status="Active",
                           tif=order_param[3],
                           kind="Limit",
                           )


@pytest.mark.parametrize("tif", ["IOC", "FOK"])
@pytest.mark.full
@pytest.mark.orders
def test_amend_market_order(
        context,
        market,
        trader,
        tif,
):
    """
    0004-AMND-001
    Trader attempts to amend a market order.
    Order is not amended.
    """
    ord_ref, ord_id = ordersMod.Market_Order_Submit(context,
                                            market,
                                            "Buy",
                                            trader,
                                            tif,
                                            size=1,
                                            )

    ordersMod.Amend_Order(context,
                          market,
                          trader,
                          ord_id,
                          sizeDelta=2,
                          error_msg="OrderError: Invalid Order ID",
                          )

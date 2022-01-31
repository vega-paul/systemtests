import pytest
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
import logging
from modules.utils import utils
from managers import layer

prep_data = layer.Prep_data()


@pytest.fixture(autouse=True)
def setup(context):
    prep_data.market(context, create_new=True)
    prep_data.traders(context, count=4, deposit=True)
    return


@pytest.mark.skip("pricing at 0 - bug")
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_FilledIOCMarketPartialOrder(
        context
):
    """
    0068-MATC-002
    User submits IOC Market order which is matched
    immediately with 2 other orders. Order is Cancelled.
    """

    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=200,
                                            side="Sell",
                                            trader=context["traders"][2],
                                            tforce="IOC")

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=200,
                                        price=0,
                                        status="PartiallyFilled",
                                        ordRef=ord_ref,
                                        tforce="IOC",
                                        ordtype="Market"
                                        )
    logging.info("Step4. Check markPrice is updated")
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', '100')


@pytest.mark.skip("pricing at 0 - bug")
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_FilledIOCMarketOrder(
        context
):
    """
    0068-MATC-001
    User submits IOC Market order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=2,
                                            side="Sell",
                                            trader=context["traders"][2],
                                            tforce="IOC")

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=2,
                                        price=950,
                                        status="Filled",
                                        ordRef=ord_ref,
                                        remaining=1,
                                        tforce="IOC",
                                        ordtype="Market"
                                        )

    logging.info("Step4. Check markPrice is updated")
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', '950')


@pytest.mark.skip("is expected to have a time in force of type GTT or GTC when the order is pegged")
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_IOCLimitOrderNoMatchLeftActive(
        context
):
    """
    0068-MATC-004
    User submits IOC Limit order which is not matched
    immediately with order. Order is left Active.
    """

    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    mprice = marketsTrading.GetMarketData(context["MarketID_Enacted"], 'markPrice')
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=960,
                                               side="Sell",
                                               trader=context["traders"][3],
                                               tforce="IOC",
                                               confirm_order=True
                                               )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=3,
                                        price=950,
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce="IOC",
                                        ordtype="Limit"
                                        )

    logging.info("Step4. Check markPrice is updated")
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', mprice)


@pytest.mark.skip("pricing at 0 - bug")
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_IOCLimitOrderPartialMatchCancelled(
        context
):
    """
    0068-MATC-005
    User submits IOC Limit order which is partially matched
    with order.  Order is Cancelled.
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    mprice = marketsTrading.GetMarketData(context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=2,
                                           price=950,
                                           side="Sell",
                                           trader=context["traders"][2],
                                           tforce="IOC"
                                           )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=1,
                                        price=950,
                                        status="PartiallyFilled",
                                        ordRef=ord_ref,
                                        remaining=1,
                                        tforce="IOC",
                                        ordtype="Limit")

    logging.info("Step4. Check markPrice is updated")
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', '950')


@pytest.mark.skip("pricing at 0 - bug")
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_FilledIOCOrder(
        context
):
    """
    0068-MATC-003
    User submits IOC Market order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=2,
                                            side="Sell",
                                            trader=context["traders"][2],
                                            tforce="IOC")

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=2,
                                        price=950,
                                        status="Filled",
                                        ordRef=ord_ref,
                                        tforce="IOC",
                                        ordtype="Market"
                                        )

    logging.info("Step4. Check markPrice is updated")
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', '950')


@pytest.mark.skip("is expected to have a time in force of type GTT or GTC when the order is pegged")
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_PeggedOrderActive(
        context
):
    """
    0068-MATC-006
    Pegged Orders are repriced and Filled with normal orders.
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])

    logging.info("Step1. Submit Limit order that Fills with Pegged")
    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=1,
                                         side='Buy',
                                         trader=context["traders"][3],
                                         tforce='IOC',
                                         pegOffset=100,
                                         pegRef='bestBidPrice'
                                         )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][3],
                                        size=1,
                                        side='Buy',
                                        price=800,
                                        status="Active",
                                        ordRef=oref,
                                        tforce='IOC',
                                        ordtype="Limit")


@pytest.mark.skip("is expected to have a time in force of type GTT or GTC when the order is pegged")
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_PeggedOrderParked(
        context
):
    """
    0068-MATC-007
    Pegged Orders with invalid price are parked
    """
    logging.info("Step1. Submit Limit order that Fills with Pegged")
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=1,
                                         side='Buy',
                                         trader=context["traders"][2],
                                         tforce='IOC',
                                         pegOffset=1000,
                                         pegRef='bestBidPrice'
                                         )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=1,
                                        side='Buy',
                                        price=0,
                                        status="Parked",
                                        ordRef=oref,
                                        tforce="IOC",
                                        ordtype="Limit"
                                        )


@pytest.mark.skip("pricing at 0 - bug")
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_FilledFOKMarketOrder(
        context
):
    """
    0068-MATC-008
    User submits FOC Market order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=2,
                                            side="Sell",
                                            trader=context["traders"][2],
                                            tforce="FOK")

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=2,
                                        price=950,
                                        status="Filled",
                                        ordRef=ord_ref,
                                        remaining=1,
                                        tforce="FOK",
                                        ordtype="Market"
                                        )

    logging.info("Step4. Check markPrice is updated")
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', '950')


@pytest.mark.skip(reason='FOK market Order filling should stop due to lack of available volume')
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_UnFilledFOKMarketOrder(
        context
):
    """
    0068-MATC-008
    User submits FOC Market order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=200,
                                            side="Sell",
                                            trader=context["traders"][2],
                                            tforce="FOK")

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=200,
                                        status="Stopped",
                                        ordRef=ord_ref,
                                        tforce="FOK",
                                        ordtype="Market"
                                        )

    logging.info("Step4. Check markPrice is updated")
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', '1000')


@pytest.mark.smoke
@pytest.mark.matching_engine
def test_FilledFOKLimitOrder(
        context
):
    """
    0068-MATC-009
    User submits FOC Limit order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=2,
                                           price=950,
                                           side="Sell",
                                           trader=context["traders"][2],
                                           tforce="FOK"
                                           )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=2,
                                        price=950,
                                        status="Filled",
                                        ordRef=ord_ref,
                                        tforce="FOK",
                                        ordtype="Limit"
                                        )

    logging.info("Step4. Check markPrice is updated")
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', '1000')


@pytest.mark.matching_engine
@pytest.mark.smoke
def test_UnFilledFOKLimitOrder(
        context
):
    """
    0068-MATC-009
    User submits FOC Limit order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=3,
                                           price=950,
                                           side="Sell",
                                           trader=context["traders"][2],
                                           tforce="FOK"
                                           )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=3,
                                        price=950,
                                        status="Stopped",
                                        ordRef=ord_ref,
                                        tforce="FOK",
                                        ordtype="Limit"
                                        )

    logging.info("Step4. Check markPrice is updated")
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', '1000')


@pytest.mark.skip(reason="is expected to have a time in force of type GTT or GTC when the order is pegged")
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_PeggedFOKOrderActive(
        context
):
    """
    0068-MATC-011
    FOK Pegged Orders are repriced and Filled with normal orders.
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])

    logging.info("Step1. Submit Limit order that Fills with Pegged")
    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=1,
                                         side='Buy',
                                         trader=context["traders"][0],
                                         tforce='FOK',
                                         pegOffset=100,
                                         pegRef='bestBidPrice'
                                         )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][0],
                                        size=1,
                                        side='Buy',
                                        price=800,
                                        status="Active",
                                        ordRef=oref,
                                        tforce='FOK',
                                        ordtype="Limit")


@pytest.mark.skip(reason="is expected to have a time in force of type GTT or GTC when the order is pegged")
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_PeggedFOKOrderParked(
        context
):
    """
    0068-MATC-012
    FOK Pegged Orders with invalid price are parked
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=1,
                                         side='Buy',
                                         trader=context["traders"][0],
                                         tforce='FOK',
                                         pegOffset=1000,
                                         pegRef='bestBidPrice'
                                         )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][0],
                                        size=1,
                                        side='Buy',
                                        price=0,
                                        status="Parked",
                                        ordRef=oref,
                                        tforce="FOK",
                                        ordtype="Limit"
                                        )


@pytest.mark.parametrize(
    "order_param",
    (
            ["GTT"],
            ["GTC"],
            ["GFN"],
    ),
    indirect=True,
)
@pytest.mark.skip(reason="wallet rejection stops test")
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_MarketOrderRejectionsWrongTIF(
        context,
        order_param
):
    """
    0068-MATC-013
    For Good 'Til Time (GTT) / Good 'Till Cancelled (GTC) / Good For Normal (GFN) orders:
    Incoming MARKET orders are marked as rejected.
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    order = ordersMod.Market_Order_Submit(context,
                                          market=context["MarketID_Enacted"],
                                          size=1,
                                          side="Buy",
                                          trader=context["traders"][2],
                                          tforce=order_param[0],
                                          )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=1,
                                        side='Buy',
                                        status="Rejected",
                                        ordRef=order,
                                        tforce="FOK",
                                        ordtype="Market"
                                        )


@pytest.mark.parametrize(
    "order_param",
    (
            ["GTT"],
            ["GTC"],
            ["GFN"],
    ),
    indirect=True,
)
@pytest.mark.usefixtures('market_reset')
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_FilledLimitOrder_GTT_GTC_GFN(
        context,
        order_param
):
    """
    0068-MATC-014
    For Good 'Til Time (GTT) / Good 'Till Cancelled (GTC) / Good For Normal (GFN) orders:
    Incoming LIMIT orders match if possible, any remaining is placed on the book.
    """
    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][4],
                                               tforce="GTC",
                                               confirm_order=True
                                               )
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=950,
                                               side="Sell",
                                               trader=context["traders"][3],
                                               tforce=order_param[0],
                                               expireInSecs=expireInSecs,
                                               confirm_order=True
                                               )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][4],
                                        price=950,
                                        status="Filled",
                                        ordRef=ord_ref,
                                        tforce=order_param[0],
                                        ordtype="Limit"
                                        )


@pytest.mark.parametrize(
    "order_param",
    (
            ["GTT"],
            ["GTC"],
            ["GFN"],
    ),
    indirect=True,
)
@pytest.mark.usefixtures('market_reset')
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_ActivePeggedOrder_GTT_GTC_GFN(
        context,
        order_param
):
    """
    0068-MATC-015
    For Good 'Til Time (GTT) / Good 'Till Cancelled (GTC) / Good For Normal (GFN) orders:
    Incoming PEGGED orders are repriced and placed on the book if the price is valid,
    """
    if order_param[0] == 'GFN':
        logging.info(
            'skipping GFN order_submission.time_in_force":["is expected to have a time in force of type GTT or GTC when the order is pegged')
        return
    if order_param[0] == "GTT":
        expireInSecs = 120
    else:
        expireInSecs = None

    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=1,
                                         side='Buy',
                                         trader=context["traders"][2],
                                         tforce=order_param[0],
                                         pegOffset=100,
                                         pegRef='bestBidPrice',
                                         expireInSecs=expireInSecs
                                         )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=1,
                                        side='Buy',
                                        price=800,
                                        status="Active",
                                        ordRef=oref,
                                        tforce=order_param[0],
                                        ordtype="Limit")


@pytest.mark.parametrize(
    "order_param",
    (
            ["GTT"],
            ["GTC"],
            ["GFN"],
    ),
    indirect=True,
)
@pytest.mark.matching_engine
@pytest.mark.smoke
def test_ParkedPeggedOrder_GTT_GTC_GFN(
        context,
        order_param
):
    """
    0068-MATC-016
    For Good 'Til Time (GTT) / Good 'Till Cancelled (GTC) / Good For Normal (GFN) orders:
    Incoming PEGGED orders are repriced and placed on the book if the price is valid,
    otherwise they are parked.
    """

    if order_param[0] == 'GFN':
        logging.info(
            'skipping GFN order_submission.time_in_force":["is expected to have a time in force of type GTT or GTC when the order is pegged')
        return
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=1,
                                         side='Buy',
                                         trader=context["traders"][1],
                                         tforce=order_param[0],
                                         pegOffset=1000,
                                         pegRef='bestBidPrice',
                                         expireInSecs=expireInSecs
                                         )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        size=1,
                                        side='Buy',
                                        price=0,
                                        status="Parked",
                                        ordRef=oref,
                                        tforce=order_param[0],
                                        ordtype="Limit"
                                        )


@pytest.mark.smoke
@pytest.mark.matching_engine
def test_NoBookVolumeEnterAuction(
        context,

):
    """
    0068-MATC-017
    A market will enter auction if the volume on either side of the book is empty.
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=200,
                                  side="Sell",
                                  trader=context["traders"][3],
                                  tforce="IOC"
                                  )

    marketsTrading.market_check(marketId=context["MarketID_Enacted"],
                                reqd_state='TRADING_MODE_MONITORING_AUCTION')


@pytest.mark.matching_engine
@pytest.mark.smoke
def test_PriceMovementEnterAuction(
        context,

):
    """
    0068-MATC-018
    A market will enter auction if the mark price moves
    by a larger amount than the price monitoring settings allow.
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=2000,
                                               price=2000,
                                               side="Buy",
                                               trader=context["traders"][4],
                                               tforce="GTC",
                                               confirm_order=True
                                               )
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=2000,
                                  side="Sell",
                                  trader=context["traders"][3],
                                  tforce="IOC"
                                  )

    marketsTrading.market_check(marketId=context["MarketID_Enacted"],
                                reqd_state='TRADING_MODE_MONITORING_AUCTION')


@pytest.mark.smoke
@pytest.mark.matching_engine
def test_LimitOrderWashTrades(
        context,
):
    """
    0068-MATC-019
    FAll attempts to self trade are prevented and the aggressive side is
    STOPPED even if partially filled. The passive side is left untouched
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])
    order = ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         size=1,
                                         side="Buy",
                                         price=970,
                                         trader=context["traders"][2],
                                         tforce='GTC',
                                         )

    stopped_order, id = ordersMod.Limit_Order_Submit(context,
                                                     market=context["MarketID_Enacted"],
                                                     size=1,
                                                     side="Sell",
                                                     price=970,
                                                     trader=context["traders"][2],
                                                     tforce='GTC',
                                                     confirm_order=True
                                                     )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        size=1,
                                        side='Sell',
                                        status="Stopped",
                                        ordRef=stopped_order,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )


@pytest.mark.parametrize(
    "order_param",
    (
            ["IOC"],
            ["FOK"],
            ["GFN"],
    ),
    indirect=True,
)
@pytest.mark.smoke
@pytest.mark.matching_engine1
def test_AuctionLimitRejectedInAuction_IOC_FOK_GFN(
        context, order_param

):
    """
    0068-MATC-021
    Incoming orders have their status set to REJECTED and are not processed further
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=1000,
                                               side="Buy",
                                               trader=context["traders"][1],
                                               tforce=order_param[0],
                                               confirm_order=True)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        size=1,
                                        side='Buy',
                                        status="Rejected",
                                        ordRef=ord_ref,
                                        tforce=order_param[0],
                                        ordtype="Limit"
                                        )


@pytest.mark.parametrize(
    "order_param",
    (
            ["GTC"],
            ["GTT"],
            ["GFA"],
            ["IOC"],
            ["FOK"],
            ["GFN"],
    ),
    indirect=True,
)
@pytest.mark.matching_engine1
def test_AuctionMarketOrdersRejected_GTC_GTT_GFA_IOC_FOK_GFN(
        context, order_param

):
    """
    0068-MATC-022
    All MARKET orders are rejected GTC_GTT_GFA_IOC_FOK_GFN
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')

    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=1,
                                            side="Buy",
                                            trader=context["traders"][1],
                                            tforce=order_param[0])

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        size=1,
                                        side='Buy',
                                        status="Rejected",
                                        ordRef=ord_ref,
                                        tforce=order_param[0],
                                        ordtype="Market"
                                        )


@pytest.mark.parametrize(
    "order_param",
    (
            ["GTC"],
            ["GTT"],
            ["GFA"]
    ),
    indirect=True,
)
@pytest.mark.matching_engine1
def test_AuctionLimitOrdersBookedNoMatching_GTC_GTT_GFA(
        context, order_param

):
    """
    0068-MATC-023
    LIMIT orders are placed into the book and no matching takes place
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')

    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               side="Buy",
                                               price='980',
                                               trader=context["traders"][1],
                                               tforce=order_param[0],
                                               expireInSecs=expireInSecs)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        size=1,
                                        side='Buy',
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce=order_param[0],
                                        ordtype="Limit"
                                        )


@pytest.mark.parametrize(
    "order_param",
    (
            ["GTC"],
            ["GTT"],
            ["GFA"]
    ),
    indirect=True,
)
@pytest.mark.matching_engine1
def test_LimitOrdersBookedNoMatching_GTC_GTT_GFA(
        context, order_param

):
    """
    0068-MATC-024
    The indicative price and volume values are updated after every change to the order book.
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')

    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    _ipb = marketsTrading.GetMarketData(marketId=context["MarketID_Enacted"], marketData='indicativePrice')
    _ivb = marketsTrading.GetMarketData(marketId=context["MarketID_Enacted"], marketData='indicativeVolume')

    assert int(_ipb) == 0
    assert int(_ivb) == 0

    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=1,
                                           side="Sell",
                                           price='1000',
                                           trader=context["traders"][1],
                                           tforce=order_param[0],
                                           expireInSecs=expireInSecs)

    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           size=1,
                                           side="Buy",
                                           price='1000',
                                           trader=context["traders"][1],
                                           tforce=order_param[0],
                                           expireInSecs=expireInSecs)

    _ipa = marketsTrading.GetMarketData(marketId=context["MarketID_Enacted"], marketData='indicativePrice')
    _iva = marketsTrading.GetMarketData(marketId=context["MarketID_Enacted"], marketData='indicativeVolume')

    assert int(_ipa) == 1000
    assert int(_iva) == 1

    marketsTrading.market_check(marketId=context["MarketID_Enacted"],
                                reqd_state='TRADING_MODE_MONITORING_AUCTION')


@pytest.mark.parametrize(
    "order_param",
    (
            ["GTC"],
            ["GTT"],
            ["GFA"]
    ),
    indirect=True,
)
@pytest.mark.matching_engine2
def test_AuctionPeggedOrdersParked_GTC_GTT_GFA(
        context, order_param

):
    """
    0068-MATC-025
    PEGGED orders are parked (and have their status set to PARKED).
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')

    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    ord_ref = ordersMod.Pegged_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=1,
                                            side="Buy",
                                            trader=context["traders"][1],
                                            tforce=order_param[0],
                                            expireInSecs=expireInSecs,
                                            pegOffset=1000,
                                            pegRef='bestBidPrice')

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        size=1,
                                        side='Buy',
                                        status="Parked",
                                        ordRef=ord_ref,
                                        tforce=order_param[0],
                                        ordtype="Limit"
                                        )


@pytest.mark.smoke
@pytest.mark.matching_engine3
def test_PeggedParkedIntoAuction(
        context

):
    """
    0068-MATC-026
    When a market moves into an auction:
    All PEGGED orders are parked (and have their status set to PARKED).
    """
    ordersMod.CancelOrdersResetMarket(context, market=context["MarketID_Enacted"])

    ord_ref = ordersMod.Pegged_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            size=1,
                                            side="Sell",
                                            trader=context["traders"][1],
                                            tforce="GTC",
                                            pegOffset=1000,
                                            pegRef='bestOfferPrice')

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        size=1,
                                        side='Sell',
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )

    # force market auction as empties one side of book
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=200,
                                  side="Sell",
                                  trader=context["traders"][2],
                                  tforce="IOC"
                                  )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        size=1,
                                        side='Sell',
                                        status="Parked",
                                        ordRef=ord_ref,
                                        tforce="GTC",
                                        ordtype="Limit",
                                        first=False
                                        )
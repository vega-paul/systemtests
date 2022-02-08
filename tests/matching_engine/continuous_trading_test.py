import time

import pytest
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
import logging
from managers import layer

prep_data = layer.Prep_data()


@pytest.fixture(autouse=True, scope='module')
def setup(context):
    prep_data.traders(context, count=4, deposit=True, new_trader_set=True)
    prep_data.traders(context, count=1, deposit=True, new_trader_set=True, trader_type='whales')
    prep_data.market(context, create_new=True)
    return


@pytest.mark.skip("pricing at 0 - bug")
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_FilledIOCMarketPartialOrder(
        context
):
    """
    0068-MATC-002
    User submits IOC Market order which is matched
    immediately with 2 other orders. Order is Cancelled.
    """

    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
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
@pytest.mark.full
@pytest.mark.matching_engine
def test_FilledIOCMarketOrder(
        context
):
    """
    0068-MATC-001
    User submits IOC Market order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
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
@pytest.mark.full
@pytest.mark.matching_engine
def test_IOCLimitOrderNoMatchLeftActive(
        context
):
    """
    0068-MATC-004
    User submits IOC Limit order which is not matched
    immediately with order. Order is left Active.
    """

    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    mprice = marketsTrading.GetMarketData(context["MarketID_Enacted"], 'markPrice')
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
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
@pytest.mark.full
@pytest.mark.matching_engine
def test_IOCLimitOrderPartialMatchCancelled(
        context
):
    """
    0068-MATC-005
    User submits IOC Limit order which is partially matched
    with order.  Order is Cancelled.
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    mprice = marketsTrading.GetMarketData(context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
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
@pytest.mark.full
@pytest.mark.matching_engine
def test_FilledIOCOrder(
        context
):
    """
    0068-MATC-003
    User submits IOC Market order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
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
@pytest.mark.full
@pytest.mark.matching_engine
def test_PeggedOrderActive(
        context
):
    """
    0068-MATC-006
    Pegged Orders are repriced and Filled with normal orders.
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         side='Buy',
                                         trader=context["traders"][3],
                                         tforce='IOC',
                                         pegOffset=100,
                                         pegRef='bestBidPrice'
                                         )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][3],
                                        side='Buy',
                                        price=800,
                                        status="Active",
                                        ordRef=oref,
                                        tforce='IOC',
                                        ordtype="Limit")


@pytest.mark.skip("is expected to have a time in force of type GTT or GTC when the order is pegged")
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_PeggedOrderParked(
        context
):
    """
    0068-MATC-007
    Pegged Orders with invalid price are parked
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         side='Buy',
                                         trader=context["traders"][2],
                                         tforce='IOC',
                                         pegOffset=1000,
                                         pegRef='bestBidPrice'
                                         )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        side='Buy',
                                        price=0,
                                        status="Parked",
                                        ordRef=oref,
                                        tforce="IOC",
                                        ordtype="Limit"
                                        )


@pytest.mark.skip("pricing at 0 - bug")
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_FilledFOKMarketOrder(
        context
):
    """
    0068-MATC-008
    User submits FOC Market order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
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
@pytest.mark.full
@pytest.mark.matching_engine
def test_UnFilledFOKMarketOrder(
        context
):
    """
    0068-MATC-008
    User submits FOC Market order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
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
@pytest.mark.full
@pytest.mark.matching_engine
def test_FilledFOKLimitOrder(
        context
):
    """
    0068-MATC-009
    User submits FOC Limit order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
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

    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', '950')


@pytest.mark.matching_engine
@pytest.mark.smoke
@pytest.mark.full
def test_UnFilledFOKLimitOrder(
        context
):
    """
    0068-MATC-009
    User submits FOC Limit order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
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
    marketsTrading.AssertMarketData(context["MarketID_Enacted"], 'markPrice', '950')


@pytest.mark.skip(reason="is expected to have a time in force of type GTT or GTC when the order is pegged")
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_PeggedFOKOrderActive(
        context
):
    """
    0068-MATC-011
    FOK Pegged Orders are repriced and Filled with normal orders.
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    logging.info("Step1. Submit Limit order that Fills with Pegged")
    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         side='Buy',
                                         trader=context["traders"][0],
                                         tforce='FOK',
                                         pegOffset=100,
                                         pegRef='bestBidPrice'
                                         )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][0],
                                        side='Buy',
                                        price=800,
                                        status="Active",
                                        ordRef=oref,
                                        tforce='FOK',
                                        ordtype="Limit")


@pytest.mark.skip(reason="is expected to have a time in force of type GTT or GTC when the order is pegged")
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_PeggedFOKOrderParked(
        context
):
    """
    0068-MATC-012
    FOK Pegged Orders with invalid price are parked
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         side='Buy',
                                         trader=context["traders"][0],
                                         tforce='FOK',
                                         pegOffset=1000,
                                         pegRef='bestBidPrice'
                                         )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][0],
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
@pytest.mark.full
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
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    order = ordersMod.Market_Order_Submit(context,
                                          market=context["MarketID_Enacted"],
                                          side="Buy",
                                          trader=context["traders"][2],
                                          tforce=order_param[0],
                                          )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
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
@pytest.mark.full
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
    ord_ref1, id = ordersMod.Limit_Order_Submit(context,
                                                market=context["MarketID_Enacted"],
                                                price=950,
                                                side="Buy",
                                                trader=context["traders"][1],
                                                tforce="GTC",
                                                confirm_order=True
                                                )
    ord_ref2, id = ordersMod.Limit_Order_Submit(context,
                                                market=context["MarketID_Enacted"],
                                                price=950,
                                                side="Sell",
                                                trader=context["traders"][3],
                                                tforce=order_param[0],
                                                expireInSecs=expireInSecs,
                                                confirm_order=True
                                                )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        price=950,
                                        status="Filled",
                                        ordRef=ord_ref2,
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
@pytest.mark.smoke
@pytest.mark.full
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
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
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
@pytest.mark.full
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
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    oref = ordersMod.Pegged_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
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
                                        side='Buy',
                                        price=0,
                                        status="Parked",
                                        ordRef=oref,
                                        tforce=order_param[0],
                                        ordtype="Limit"
                                        )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_NoBookVolumeEnterAuction(
        context,

):
    """
    0068-MATC-017
    A market will enter auction if the volume on either side of the book is empty.
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=50000,
                                  side="Sell",
                                  trader=context["traders"][3],
                                  tforce="IOC"
                                  )
    ordersMod.Market_Order_Submit(context,
                                  market=context["MarketID_Enacted"],
                                  size=50000,
                                  side="Buy",
                                  trader=context["traders"][3],
                                  tforce="IOC"
                                  )
    marketsTrading.market_check(marketId=context["MarketID_Enacted"],
                                reqd_state='TRADING_MODE_MONITORING_AUCTION')


@pytest.mark.skip("reason is we need a price monitoring market just for this test")
def test_PriceMovementEnterAuction(
        context,

):
    """
    0068-MATC-018
    A market will enter auction if the mark price moves
    by a larger amount than the price monitoring settings allow.
    """

    prep_data.market(context, prefix='MonitoredID', price_monitoring=True)
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               size=1,
                                               price=1001,
                                               side="Buy",
                                               trader=context["traders"][1],
                                               tforce="GTC",
                                               confirm_order=True
                                               )
    marketsTrading.market_check(marketId=context["MarketID_Enacted"],
                                reqd_state='TRADING_MODE_MONITORING_AUCTION')





@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_LimitOrderWashTrades(
        context,
):
    """
    0068-MATC-019
    FAll attempts to self trade are prevented and the aggressive side is
    STOPPED even if partially filled. The passive side is left untouched
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    order = ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         side="Buy",
                                         price=970,
                                         trader=context["traders"][2],
                                         tforce='GTC',
                                         )

    stopped_order, id = ordersMod.Limit_Order_Submit(context,
                                                     market=context["MarketID_Enacted"],
                                                     side="Sell",
                                                     price=970,
                                                     trader=context["traders"][2],
                                                     tforce='GTC',
                                                     confirm_order=True
                                                     )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        side='Sell',
                                        status="Stopped",
                                        ordRef=stopped_order,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_UncrossBookOnExitAuction(
        context,

):
    """
    0068-MATC-029
    When a market market exits an auction:
    The book is uncrossed.
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')

    gtc_order = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             side="Buy",
                                             price=970,
                                             trader=context["traders"][2],
                                             tforce='GTC',
                                             )

    gtt_order_match = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   side="Buy",
                                                   price=980,
                                                   trader=context["traders"][2],
                                                   tforce='GTT',
                                                   expireInSecs=120
                                                   )

    gtc_order_match = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   side="Sell",
                                                   price=970,
                                                   trader=context["traders"][3],
                                                   tforce='GTC'
                                                   )

    gtt_order = ordersMod.Limit_Order_Submit(context,
                                             market=context["MarketID_Enacted"],
                                             side="Sell",
                                             price=980,
                                             trader=context["traders"][3],
                                             tforce='GTC'
                                             )

    time.sleep(3)
    marketsTrading.market_check(context["MarketID_Enacted"])
    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        side='Sell',
                                        status="Filled",
                                        ordRef=gtc_order_match,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        side='Buy',
                                        status="Filled",
                                        ordRef=gtt_order_match,
                                        tforce="GTT",
                                        ordtype="Limit"
                                        )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_SelfTradingAllowedExitAuction(
        context,

):
    """
    0068-MATC-030
    When a market market exits an auction:
    Self trading is allowed during uncrossing.
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')

    order = ordersMod.Limit_Order_Submit(context,
                                         market=context["MarketID_Enacted"],
                                         side="Buy",
                                         price=970,
                                         trader=context["traders"][2],
                                         tforce='GTC',
                                         )

    check_order, id = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   side="Sell",
                                                   price=970,
                                                   trader=context["traders"][2],
                                                   tforce='GTC',
                                                   confirm_order=True
                                                   )

    ordersMod.reset_market(context, market=context["MarketID_Enacted"], keep_orders=True)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        side='Sell',
                                        status="Filled",
                                        ordRef=check_order,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_GFACancelledExitAuction(
        context,

):
    """
    0068-MATC-031
    When a market market exits an auction:
    All GFA orders are cancelled.
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')

    check_limit_buy = ordersMod.Limit_Order_Submit(context,
                                                   market=context["MarketID_Enacted"],
                                                   side="Buy",
                                                   price=970,
                                                   trader=context["traders"][0],
                                                   tforce='GFA',
                                                   )

    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      keep_orders=True)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][0],
                                        side='Buy',
                                        status="Cancelled",
                                        ordRef=check_limit_buy,
                                        tforce="GFA",
                                        ordtype="Limit"
                                        )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_PeggedOrdersRepricedExitAuction(
        context,

):
    """
    0068-MATC-032
    When a market market exits an auction:
    PEGGED orders are repriced where possible.
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')


    pegged_ref = ordersMod.Pegged_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               side='Buy',
                                               trader=context["traders"][2],
                                               tforce='GTC',
                                               pegOffset=100,
                                               pegRef='bestBidPrice'
                                               )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        side='Buy',
                                        status="Parked",
                                        ordRef=pegged_ref,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )

    ordersMod.reset_market(context, market=context["MarketID_Enacted"], keep_orders=True)
    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][2],
                                        side='Buy',
                                        status="Active",
                                        ordRef=pegged_ref,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_cancelActiveAndParkedOrdersInTrading(
        context

):
    """
    0068-MATC-033
    Any persistent order that is currently ACTIVE or PARKED can be canceled.
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    active_GTC, active_GTC_id = ordersMod.Limit_Order_Submit(context,
                                              market=context["MarketID_Enacted"],
                                              side="Buy",
                                              price=970,
                                              trader=context["traders"][0],
                                              tforce="GTC",
                                              confirm_order=True)
    active_GTT, active_gtt_id = ordersMod.Limit_Order_Submit(context,
                                              market=context["MarketID_Enacted"],
                                              side="Buy",
                                              price=971,
                                              trader=context["traders"][0],
                                              tforce="GTT",
                                              expireInSecs=120,
                                              confirm_order=True)
    parked_ref, parked_id = ordersMod.Pegged_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               side='Buy',
                                               trader=context["traders"][0],
                                               tforce='GTC',
                                               pegOffset=100,
                                               pegRef='bestBidPrice',
                                               confirm_order=True)

    ordersMod.cancel_traders_orders(context, traders=[context["traders"][0]])
    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][0],
                                        side='Buy',
                                        status="Cancelled",
                                        ordRef=active_GTT,
                                        tforce="GTT",
                                        ordtype="Limit"
                                        )

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][0],
                                        side='Buy',
                                        status="Cancelled",
                                        ordRef=active_GTC,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )
    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][0],
                                        side='Buy',
                                        status="Cancelled",
                                        ordRef=parked_ref,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_amend_price_active_and_parked_orders_in_trading(
        context

):
    """
    0068-MATC-034
    The price of any persistent order can be updated
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    active_GFA, GFA_id = ordersMod.Limit_Order_Submit(context,
                                                      market=context["MarketID_Enacted"],
                                                      side="Buy",
                                                      price=960,
                                                      trader=context["traders"][0],
                                                      tforce="GFN",
                                                      confirm_order=True)
    active_GTT, GTT_id = ordersMod.Limit_Order_Submit(context,
                                                      market=context["MarketID_Enacted"],
                                                      side="Buy",
                                                      price=961,
                                                      trader=context["traders"][0],
                                                      tforce="GTT",
                                                      expireInSecs=120,
                                                      confirm_order=True)
    parked_ref, pegg_id = ordersMod.Pegged_Order_Submit(context,
                                                        market=context["MarketID_Enacted"],
                                                        side='Buy',
                                                        trader=context["traders"][0],
                                                        tforce='GTC',
                                                        pegOffset=100,
                                                        pegRef='bestBidPrice',
                                                        confirm_order=True)

    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=GFA_id,
                          price=971, confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=GTT_id,
                          price=971)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=pegg_id,
                          pegRef='bestOfferPrice', pegOff=110)




def test_amend_size_active_and_parked_orders_in_trading(
        context

):
    """
    0068-MATC-035
    The size of any persistent order can be updated
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    active_GFA, GFA_id = ordersMod.Limit_Order_Submit(context,
                                                      market=context["MarketID_Enacted"],
                                                      side="Buy",
                                                      price=960,
                                                      trader=context["traders"][0],
                                                      tforce="GFN",
                                                      confirm_order=True)
    active_GTT, GTT_id = ordersMod.Limit_Order_Submit(context,
                                                      market=context["MarketID_Enacted"],
                                                      side="Buy",
                                                      price=961,
                                                      trader=context["traders"][0],
                                                      tforce="GTT",
                                                      expireInSecs=120,
                                                      confirm_order=True)
    parked_ref, pegg_id = ordersMod.Pegged_Order_Submit(context,
                                                        market=context["MarketID_Enacted"],
                                                        side='Buy',
                                                        trader=context["traders"][0],
                                                        tforce='GTC',
                                                        pegOffset=100,
                                                        pegRef='bestBidPrice',
                                                        confirm_order=True)

    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=GFA_id,
                          sizeDelta=2, confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=GTT_id,
                          sizeDelta=2, confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=pegg_id,
                          sizeDelta=2, confirm_amendment=True)


def test_amend_tif_persistent_orders_in_trading(
        context
):
    """
    0068-MATC-036
    The size of any persistent order can be updated
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])
    active_GFA, GFA_id = ordersMod.Limit_Order_Submit(context,
                                                      market=context["MarketID_Enacted"],
                                                      side="Buy",
                                                      price=960,
                                                      trader=context["traders"][0],
                                                      tforce="GFA",
                                                      confirm_order=True)
    active_GTT, GTT_id = ordersMod.Limit_Order_Submit(context,
                                                      market=context["MarketID_Enacted"],
                                                      side="Buy",
                                                      price=961,
                                                      trader=context["traders"][0],
                                                      tforce="GTT",
                                                      expireInSecs=120,
                                                      confirm_order=True)
    parked_ref, pegg_id = ordersMod.Pegged_Order_Submit(context,
                                                        market=context["MarketID_Enacted"],
                                                        side='Buy',
                                                        trader=context["traders"][0],
                                                        tforce='GTC',
                                                        pegOffset=100,
                                                        pegRef='bestBidPrice',
                                                        confirm_order=True)

    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=GFA_id,
                          timeInForce="GTT", confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=GTT_id,
                          timeInForce="GFA", confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=pegg_id,
                          timeInForce="GFA", confirm_amendment=True)


def test_update_cancelled_orders_rejected_trading(
        context

):
    """
    0068-MATC-037
    An update to an order that is not ACTIVE or PARKED (Stopped, Cancelled, Expired, Filled) will be rejected
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    limit_filled_p, limit_filled_p_id = ordersMod.Limit_Order_Submit(context,
                                                                  market=context["MarketID_Enacted"],
                                                                  side="Sell",
                                                                  price=960,
                                                                  trader=context["traders"][1],
                                                                  tforce='GFN',
                                                                  confirm_order=True)
    limit_filled_a, limit_filled_a_id = ordersMod.Limit_Order_Submit(context,
                                                                  market=context["MarketID_Enacted"],
                                                                  side="Buy",
                                                                  price=960,
                                                                  trader=context["traders"][3],
                                                                  tforce='GFN',
                                                                  confirm_order=True)

    limit_cancelled, limit_cancelled_id = ordersMod.Limit_Order_Submit(context,
                                                                       market=context["MarketID_Enacted"],
                                                                       side="Sell",
                                                                       price=960,
                                                                       trader=context["traders"][1],
                                                                       tforce='GFN',
                                                                       confirm_order=True)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        side='Sell',
                                        status="Cancelled",
                                        ordRef=limit_cancelled_id,
                                        tforce='GFN',
                                        ordtype="Limit"
                                        )

    limit_expired, limit_expired_id = ordersMod.Limit_Order_Submit(context,
                                                                   market=context["MarketID_Enacted"],
                                                                   side="Sell",
                                                                   price=960,
                                                                   trader=context["traders"][1],
                                                                   tforce='GTT',
                                                                   expireInSecs=1,
                                                                   confirm_order=True)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        side='Sell',
                                        status="Cancelled",
                                        ordRef=limit_expired,
                                        tforce='GFN',
                                        ordtype="Limit"
                                        )

    parked_ref, parked_id = ordersMod.Pegged_Order_Submit(context,
                                                          market=context["MarketID_Enacted"],
                                                          side="Buy",
                                                          trader=context["traders"][1],
                                                          tforce="GTC",
                                                          pegOffset=1000,
                                                          pegRef='bestBidPrice',
                                                          confirm_order=True)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        side='Buy',
                                        status="Parked",
                                        ordRef=parked_ref,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0],
                          orderId=limit_filled_p_id,
                          price=971, confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0],
                          orderId=limit_cancelled_id,
                          price=971, confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0],
                          orderId=limit_expired_id,
                          price=971, confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=parked_id,
                          pegRef='bestOfferPrice', pegOff=110)


    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0],
                          orderId=limit_filled_p_id,
                          sizeDelta=2, confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0],
                          orderId=limit_cancelled_id,
                          sizeDelta=2, confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0],
                          orderId=limit_expired_id,
                          sizeDelta=2, confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=parked_id,
                          sizeDelta=2, confirm_amendment=True)


    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0],
                          orderId=limit_filled_p_id,
                          timeInForce="GTT", confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0],
                          orderId=limit_cancelled_id,
                          timeInForce="GTT", confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0],
                          orderId=limit_expired_id,
                          timeInForce="GFA", confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=parked_id,
                          timeInForce="GFA", confirm_amendment=True)

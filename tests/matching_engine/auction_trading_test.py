import pytest
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
import logging
from modules.utils import utils
from managers import layer

prep_data = layer.Prep_data()


@pytest.fixture(autouse=True, scope='module')
def setup(context):
    prep_data.traders(context, count=1, deposit=True, new_trader_set=True, trader_type='whales')
    prep_data.traders(context, count=4, deposit=True, new_trader_set=True)
    prep_data.market(context, create_new=True)

    return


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
@pytest.mark.full
@pytest.mark.matching_engine
def test_AuctionLimitRejectedInAuction_IOC_FOK_GFN(
        context, order_param

):
    """
    0068-MATC-021
    Incoming orders have their status set to REJECTED and are not processed further
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')
    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               price=1000,
                                               side="Buy",
                                               trader=context["traders"][1],
                                               tforce=order_param[0],
                                               confirm_order=True)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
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
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')

    ord_ref = ordersMod.Market_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            side="Buy",
                                            trader=context["traders"][1],
                                            tforce=order_param[0])

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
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
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')

    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    ord_ref, id = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               side="Buy",
                                               price='980',
                                               trader=context["traders"][1],
                                               tforce=order_param[0],
                                               expireInSecs=expireInSecs)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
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
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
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
                                           side="Sell",
                                           price='1000',
                                           trader=context["traders"][1],
                                           tforce=order_param[0],
                                           expireInSecs=expireInSecs)

    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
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
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')

    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    ord_ref = ordersMod.Pegged_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            side="Buy",
                                            trader=context["traders"][1],
                                            tforce=order_param[0],
                                            expireInSecs=expireInSecs,
                                            pegOffset=1000,
                                            pegRef='bestBidPrice')

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        side='Buy',
                                        status="Parked",
                                        ordRef=ord_ref,
                                        tforce=order_param[0],
                                        ordtype="Limit"
                                        )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_PeggedParkedIntoAuction(
        context

):
    """
    0068-MATC-026
    When a market moves into an auction:
    All PEGGED orders are parked (and have their status set to PARKED).
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ord_ref = ordersMod.Pegged_Order_Submit(context,
                                            market=context["MarketID_Enacted"],
                                            side="Sell",
                                            trader=context["traders"][1],
                                            tforce="GTC",
                                            pegOffset=1000,
                                            pegRef='bestOfferPrice')

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        side='Sell',
                                        status="Active",
                                        ordRef=ord_ref,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )

    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION',
                                      keep_orders=True)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        side='Sell',
                                        status="Parked",
                                        ordRef=ord_ref,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_GFN_OrdersCancelledIntoAuction(
        context

):
    """
    0068-MATC-027
    When a market moves into an auction:
    All GFN orders are cancelled..
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ord_ref = ordersMod.Limit_Order_Submit(context,
                                           market=context["MarketID_Enacted"],
                                           side="Sell",
                                           price=960,
                                           trader=context["traders"][1],
                                           tforce='GFN')

    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION',
                                      keep_orders=True)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        side='Sell',
                                        status="Cancelled",
                                        ordRef=ord_ref,
                                        tforce='GFN',
                                        ordtype="Limit"
                                        )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_GTC_GTT_OrdersActiveIntoAuction(
        context

):
    """
    0068-MATC-028
    When a market moves into an auction:
    All GTC/GTT orders remain on the book untouched.
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"])

    ord_ref_GTT = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               side="Sell",
                                               price=960,
                                               trader=context["traders"][1],
                                               tforce="GTT",
                                               expireInSecs=120)
    ord_ref_GTC = ordersMod.Limit_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               side="Sell",
                                               price=960,
                                               trader=context["traders"][0],
                                               tforce="GTC")

    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION',
                                      keep_orders=True)

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        side='Sell',
                                        status="Active",
                                        ordRef=ord_ref_GTT,
                                        tforce="GTT",
                                        ordtype="Limit"
                                        )
    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][1],
                                        side='Sell',
                                        status="Active",
                                        ordRef=ord_ref_GTC,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_cancelActiveAndParkedOrdersInAuction(
        context

):
    """
    0068-MATC-033
    Any persistent order that is currently ACTIVE or PARKED can be canceled.
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')

    active_GFA = ordersMod.Limit_Order_Submit(context,
                                              market=context["MarketID_Enacted"],
                                              side="Buy",
                                              price=960,
                                              trader=context["traders"][0],
                                              tforce="GFA")
    active_GTT = ordersMod.Limit_Order_Submit(context,
                                              market=context["MarketID_Enacted"],
                                              side="Buy",
                                              price=961,
                                              trader=context["traders"][0],
                                              tforce="GTT",
                                              expireInSecs=120)
    parked_ref = ordersMod.Pegged_Order_Submit(context,
                                               market=context["MarketID_Enacted"],
                                               side='Buy',
                                               trader=context["traders"][0],
                                               tforce='GTC',
                                               pegOffset=100,
                                               pegRef='bestBidPrice')

    assert ordersMod.CheckOrderOnStream(context,
                                        market=context["MarketID_Enacted"],
                                        trader=context["traders"][0],
                                        side='Buy',
                                        status="Parked",
                                        ordRef=parked_ref,
                                        tforce="GTC",
                                        ordtype="Limit"
                                        )

    cancel_response = ordersMod.cancel_traders_orders(context, traders=[context["traders"][0]])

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
                                        ordRef=active_GFA,
                                        tforce="GFA",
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
def test_amend_price_persistent_orders_in_auction(
        context

):
    """
    0068-MATC-034
    The price of any persistent order can be updated
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')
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
                          price=971, confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=GTT_id,
                          price=971)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=pegg_id,
                          pegRef='bestOfferPrice', pegOff=110)



@pytest.mark.matching_engine_amend
def test_amend_size_persistent_orders_in_auction(
        context

):
    """
    0068-MATC-035
    The size of any persistent order can be updated
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')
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
                          sizeDelta=2, confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=GTT_id,
                          sizeDelta=2, confirm_amendment=True)
    ordersMod.Amend_Order(context, market=context["MarketID_Enacted"], trader=context["traders"][0], orderId=pegg_id,
                          sizeDelta=2, confirm_amendment=True)


@pytest.mark.matching_engine_amend
def test_amend_tif_persistent_orders_in_auction(
        context

):
    """
    0068-MATC-036
    The size of any persistent order can be updated
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')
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


@pytest.mark.matching_engine_amend
def test_update_cancelled_orders_rejected_auction(
        context

):
    """
    0068-MATC-037
    An update to an order that is not ACTIVE or PARKED (Stopped, Cancelled, Expired, Filled) will be rejected
    """
    ordersMod.reset_market(context, market=context["MarketID_Enacted"],
                                      state_reqd='TRADING_MODE_MONITORING_AUCTION')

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

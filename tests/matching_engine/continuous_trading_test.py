import logging
import time
import uuid
from typing import Tuple

import pytest

from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import NetworkParam
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils
from settings import *
from tests.matching_engine.auction_trading_test import check_market_events_for_trading_mode
from tests.trading.position_resolution_test import get_party_balance


@pytest.fixture()
def marketId(context):
    return context["MarketID"]


@pytest.fixture(autouse=True, scope='module')
def continuous_setup(context):
    marketsTrading.traders(context, count=4, deposit=True, new_trader_set=True)
    marketsTrading.traders(context, count=1, deposit=True, new_trader_set=True, trader_type='whales')
    governMod.market(context, create_new=True)




@pytest.mark.full
@pytest.mark.matching_engine
def test_FilledIOCMarketPartialOrder(
        context, marketId
):
    """
    0068-MATC-002
    If not enough volume is available to fully fill the order, the remaining will be cancelled
    """

    ordersMod.reset_market(context, market=marketId)
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                    market=marketId,
                                                    size=2000,
                                                    side="Sell",
                                                    trader=context["whales"][0],
                                                    tforce="IOC")

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["whales"][0],
                                                 size=2000,
                                                 price=0,
                                                 status="PartiallyFilled",
                                                 ordRef=ord_ref,
                                                 tforce="IOC",
                                                 ordtype="Market"
                                                 )


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_FilledIOCMarketOrder(
        context, marketId
):
    """
    0068-MATC-001
    Incoming MARKET orders will be matched against the opposite side of the book
    """

    ordersMod.reset_market(context, market=marketId)
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                    market=marketId,
                                                    size=2,
                                                    side="Sell",
                                                    trader=context["traders"][2],
                                                    tforce="IOC")

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][2],
                                                 size=2,
                                                 price=0,
                                                 status="Filled",
                                                 ordRef=ord_ref,
                                                 tforce="IOC",
                                                 ordtype="Market"
                                                 )

    marketsTrading.assert_market_price(marketId, 'markPrice', 950)


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_IOCLimitOrderNoMatchLeftActive(
        context, marketId
):
    """
    0068-MATC-004
    Incoming LIMIT orders will be matched against the opposite side of the book
    If there is no match the order will be cancelled
    """

    ordersMod.reset_market(context, market=marketId)
    mprice = marketsTrading.get_market_data(marketId, 'markPrice')
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ioc_ord_ref, ioc_id = ordersMod.limit_order_submit(context,
                                                       market=marketId,
                                                       price=960,
                                                       side="Sell",
                                                       trader=context["traders"][1],
                                                       tforce="IOC",
                                                       confirm_status="Stopped"
                                                       )

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][1],
                                                 size=1,
                                                 price=960,
                                                 status="Stopped",
                                                 ordRef=ioc_ord_ref,
                                                 tforce="IOC",
                                                 ordtype="Limit"
                                                 )

    marketsTrading.assert_market_price(marketId, 'markPrice', mprice, scaled=True)


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_IOCLimitOrderPartialMatchCancelled(
        context, marketId
):
    """
    0068-MATC-005
    Incoming LIMIT orders will be matched against the opposite side of the book
    If there is a partial match then the remaining will be cancelled
    """
    ordersMod.reset_market(context, market=marketId)
    mprice = marketsTrading.get_market_data(marketId, 'markPrice')
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               size=2,
                                               price=950,
                                               side="Sell",
                                               trader=context["traders"][2],
                                               tforce="IOC",
                                               confirm_status="PartiallyFilled",
                                               )

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][2],
                                                 price=950,
                                                 status="PartiallyFilled",
                                                 size=2,
                                                 ordRef=ord_ref,
                                                 remaining=1,
                                                 tforce="IOC",
                                                 ordtype="Limit")

    logging.info("Step4. Check markPrice is updated")
    marketsTrading.assert_market_price(marketId, 'markPrice', 950)


@pytest.mark.full
@pytest.mark.matching_engine
def test_FilledIOCOrder(
        context, marketId
):
    """
    0068-MATC-003
    Incoming LIMIT orders will be matched against the opposite side of the book,
    """

    ordersMod.reset_market(context, market=marketId)
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                    market=marketId,
                                                    size=2,
                                                    side="Sell",
                                                    trader=context["traders"][2],
                                                    tforce="IOC")

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][2],
                                                 size=2,
                                                 price=0,
                                                 status="Filled",
                                                 ordRef=ord_ref,
                                                 tforce="IOC",
                                                 ordtype="Market"
                                                 )

    logging.info("Step4. Check markPrice is updated")
    marketsTrading.assert_market_price(marketId, 'markPrice', 950)


@pytest.mark.parametrize(
    "order_param",
    (
            ["FOK"],
            ["IOC"],
    ),
    indirect=True,
)
@pytest.mark.pegged
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_PeggedOrderActive(
        context, marketId,
        order_param
):
    """
    0068-MATC-006, 0068-MATC-011, 0037-OPEG-015
    Incoming IOC or FOK PEGGED orders will be rejected by the wallet as they are not valid.
    """
    ordersMod.reset_market(context, market=marketId)

    wallet_response = ordersMod.pegged_order_submit(context,
                                                    market=marketId,
                                                    side='Buy',
                                                    trader=context["traders"][3],
                                                    tforce=order_param[0],
                                                    pegOffset=100,
                                                    pegRef='bestBidPrice',
                                                    confirm_order=False,  # Expecting an error.
                                                    )
    # wallet will reject

    assert "is expected to have a time in force of type GTT or GTC when the order is pegged" in wallet_response


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_FilledFOKMarketOrder(
        context, marketId
):
    """
    0068-MATC-008
    User submits FOC Market order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.reset_market(context, market=marketId)
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    fok_ord_ref, fok_ord_id = ordersMod.market_order_submit(context,
                                                            market=marketId,
                                                            size=2,
                                                            side="Sell",
                                                            trader=context["traders"][2],
                                                            tforce="FOK")

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][2],
                                                 size=2,
                                                 price=0,
                                                 status="Filled",
                                                 ordRef=fok_ord_ref,
                                                 tforce="FOK",
                                                 ordtype="Market"
                                                 )

    marketsTrading.assert_market_price(marketId, 'markPrice', 950)


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_UnFilledFOKMarketOrder(
        context, marketId
):
    """
    0068-MATC-008
    FOK order
    Incoming MARKET orders will be matched fully if the volume is available, otherwise the order is cancelled.
    """

    mprice =marketsTrading.get_market_data(marketId, 'markPrice')

    ordersMod.reset_market(context, market=marketId)
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )
    # submit order bigger than liquidity orders to clear book
    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                    market=marketId,
                                                    size=200000,
                                                    side="Sell",
                                                    trader=context["traders"][2],
                                                    tforce="FOK")

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][2],
                                                 size=200000,
                                                 status="Stopped",
                                                 ordRef=ord_ref,
                                                 tforce="FOK",
                                                 ordtype="Market"
                                                 )

    logging.info("Step4. Check markPrice is updated")
    marketsTrading.assert_market_price(marketId, 'markPrice', mprice, scaled=True)


@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_FilledFOKLimitOrder(
        context, marketId
):
    """
    0068-MATC-009
    User submits FOC Limit order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.reset_market(context, market=marketId)
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               size=2,
                                               price=950,
                                               side="Sell",
                                               trader=context["traders"][2],
                                               tforce="FOK"
                                               )

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][2],
                                                 size=2,
                                                 price=950,
                                                 status="Filled",
                                                 ordRef=ord_ref,
                                                 tforce="FOK",
                                                 ordtype="Limit"
                                                 )

    marketsTrading.assert_market_price(marketId, 'markPrice', 950)


@pytest.mark.matching_engine
@pytest.mark.smoke
@pytest.mark.full
def test_UnFilledFOKLimitOrder(
        context, marketId
):
    """
    0068-MATC-009
    User submits FOC Limit order which is matched
    immediately with 2 other orders. Order is immediately Filled.
    """

    ordersMod.reset_market(context, market=marketId)
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               size=2,
                                               price=950,
                                               side="Sell",
                                               trader=context["traders"][2],
                                               tforce="FOK"
                                               )

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][2],
                                                 size=2,
                                                 price=950,
                                                 status="Filled",
                                                 ordRef=ord_ref,
                                                 tforce="FOK",
                                                 ordtype="Limit"
                                                 )

    logging.info("Step4. Check markPrice is updated")
    marketsTrading.assert_market_price(marketId, 'markPrice', 950)


@pytest.mark.parametrize(
    "order_param",
    (
            ["GTT"],
            ["GTC"],
            ["GFN"],
    ),
    indirect=True,
)
@pytest.mark.full
@pytest.mark.matching_enginex
def test_MarketOrderRejectionsWrongTIF(
        context, marketId,
        order_param
):
    """
    0068-MATC-013
    For Good 'Til Time (GTT) / Good 'Till Cancelled (GTC) / Good For Normal (GFN) orders:
    Incoming MARKET orders are marked as rejected.
    """
    ordersMod.reset_market(context, market=marketId)
    wallet_response = ordersMod.market_order_submit(context,
                                                    market=marketId,
                                                    side="Buy",
                                                    trader=context["traders"][2],
                                                    tforce=order_param[0],
                                                    )
    # wallet will reject
    assert "is expected to be of type FOK or IOC when order is of type MARKET" in wallet_response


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
def test_FilledLimitOrder_GTT_GTC_GFN(
        context, marketId,
        order_param
):
    """
    0068-MATC-014
    For Good 'Til Time (GTT) / Good 'Till Cancelled (GTC) / Good For Normal (GFN) orders:
    Incoming LIMIT orders match if possible, any remaining is placed on the book.
    """
    ordersMod.reset_market(context, market=marketId)
    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None
    ord_ref1, id = ordersMod.limit_order_submit(context,
                                                market=marketId,
                                                price=950,
                                                side="Buy",
                                                trader=context["traders"][1],
                                                tforce="GTC",
                                                confirm_order=True
                                                )
    ord_ref2, id = ordersMod.limit_order_submit(context,
                                                market=marketId,
                                                price=950,
                                                side="Sell",
                                                trader=context["traders"][3],
                                                tforce=order_param[0],
                                                expireInSecs=expireInSecs,
                                                confirm_order=True
                                                )

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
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
            ["GTC"]
    ),
    indirect=True,
)
@pytest.mark.pegged
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_ActivePeggedOrder_GTT_GTC_GFN(
        context, marketId,
        order_param
):
    """
    0068-MATC-015, 0037-OPEG-002
    For Good 'Til Time (GTT) / Good 'Till Cancelled (GTC) / Good For Normal (GFN) orders:
    Incoming PEGGED orders are repriced and placed on the book if the price is valid
    """
    ordersMod.reset_market(context, market=marketId)
    if order_param[0] == "GTT":
        expireInSecs = 120
    else:
        expireInSecs = None

    oref, oid = ordersMod.pegged_order_submit(context,
                                              market=marketId,
                                              side='Buy',
                                              trader=context["traders"][2],
                                              tforce=order_param[0],
                                              pegOffset=100,
                                              pegRef='bestBidPrice',
                                              expireInSecs=expireInSecs
                                              )

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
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
            ["GTC"]
    ),
    indirect=True,
)
@pytest.mark.pegged
@pytest.mark.matching_engine
@pytest.mark.smoke
@pytest.mark.full
def test_ParkedPeggedOrder_GTT_GTC_GFN(
        context, marketId,
        order_param
):
    """
    0068-MATC-016, 0037-OPEG-017
    For Good 'Til Time (GTT) / Good 'Till Cancelled (GTC) / Good For Normal (GFN) orders:
    Incoming PEGGED orders are repriced and placed on the book if the price is valid,
    otherwise they are parked.
    """
    ordersMod.reset_market(context, market=marketId)
    if order_param[0] == "GTT":
        expireInSecs = 60
    else:
        expireInSecs = None

    oref, oid = ordersMod.pegged_order_submit(context,
                                              market=marketId,
                                              side='Buy',
                                              trader=context["traders"][1],
                                              tforce=order_param[0],
                                              pegOffset=1000,
                                              pegRef='bestBidPrice',
                                              expireInSecs=expireInSecs
                                              )

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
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
        context, marketId,

):
    """
    0068-MATC-017
    A market will enter auction if the volume on either side of the book is empty.
    """
    ordersMod.reset_market(context, market=marketId)
    ordersMod.market_order_submit(context,
                                  market=marketId,
                                  size=50000,
                                  side="Sell",
                                  trader=context["traders"][3],
                                  tforce="IOC"
                                  )
    ordersMod.market_order_submit(context,
                                  market=marketId,
                                  size=50000,
                                  side="Buy",
                                  trader=context["traders"][3],
                                  tforce="IOC"
                                  )
    marketsTrading.market_check(marketId=marketId,
                                reqd_state='TRADING_MODE_MONITORING_AUCTION')


def test_PriceMovementEnterAuction(
        context, marketId,

):
    """
    0068-MATC-018
    A market will enter auction if the mark price moves
    by a larger amount than the price monitoring settings allow.
    """
    monitored = governMod.market(context, prefix='MonitoredID', price_monitoring=True)

    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=monitored,
                                               price=980,
                                               side="Buy",
                                               trader=context["traders"][0],
                                               tforce="GTC",
                                               confirm_order=True
                                               )
    ord_ref, id = ordersMod.limit_order_submit(context,
                                               market=monitored,
                                               price=980,
                                               side="Sell",
                                               trader=context["traders"][2],
                                               tforce="GTC",
                                               confirm_order=True
                                               )
    marketsTrading.market_check(marketId=monitored,
                                reqd_state='TRADING_MODE_MONITORING_AUCTION')


@pytest.mark.full
@pytest.mark.matching_engine
def test_LimitOrderWashTrades(
        context, marketId,
):
    """
    0068-MATC-019
    FAll attempts to self trade are prevented and the aggressive side is
    STOPPED even if partially filled. The passive side is left untouched
    """
    ordersMod.reset_market(context, market=marketId)
    order = ordersMod.limit_order_submit(context,
                                         market=marketId,
                                         side="Buy",
                                         price=970,
                                         trader=context["traders"][2],
                                         tforce='GTC',
                                         )

    stopped_order, id = ordersMod.limit_order_submit(context,
                                                     market=marketId,
                                                     side="Sell",
                                                     price=970,
                                                     trader=context["traders"][2],
                                                     tforce='GTC',
                                                     confirm_order=True,
                                                     confirm_status="Stopped",
                                                     reason="ORDER_ERROR_SELF_TRADING"
                                                     )

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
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
        context, marketId,

):
    """
    0068-MATC-029
    When a market market exits an auction:
    The book is uncrossed.
    """
    ordersMod.reset_market(context, market=marketId,
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')

    gtc_order, gtc_id = ordersMod.limit_order_submit(context,
                                                     market=marketId,
                                                     side="Buy",
                                                     price=970,
                                                     trader=context["traders"][2],
                                                     tforce='GTC',
                                                     )

    gtt_order_match, gtt_mach_id = ordersMod.limit_order_submit(context,
                                                                market=marketId,
                                                                side="Buy",
                                                                price=980,
                                                                trader=context["traders"][2],
                                                                tforce='GTT',
                                                                expireInSecs=120
                                                                )

    gtc_order_match, gtc_mach_id = ordersMod.limit_order_submit(context,
                                                                market=marketId,
                                                                side="Sell",
                                                                price=970,
                                                                trader=context["traders"][3],
                                                                tforce='GTC'
                                                                )

    gtt_order, gtt_id = ordersMod.limit_order_submit(context,
                                                     market=marketId,
                                                     side="Sell",
                                                     price=980,
                                                     trader=context["traders"][3],
                                                     tforce='GTC'
                                                     )

    marketsTrading.market_check(marketId)
    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][2],
                                                 side='Sell',
                                                 status="Filled",
                                                 ordRef=gtc_order_match,
                                                 tforce="GTC",
                                                 ordtype="Limit"
                                                 )

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][2],
                                                 side='Buy',
                                                 status="Filled",
                                                 ordRef=gtt_order_match,
                                                 tforce="GTT",
                                                 ordtype="Limit"
                                                 )


@pytest.mark.full
@pytest.mark.matching_engine
def test_SelfTradingAllowedExitAuction(
        context, marketId,

):
    """
    0068-MATC-030
    When a market market exits an auction:
    Self trading is allowed during uncrossing.
    """
    ordersMod.reset_market(context, market=marketId,
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')

    order = ordersMod.limit_order_submit(context,
                                         market=marketId,
                                         side="Buy",
                                         price=970,
                                         trader=context["traders"][2],
                                         tforce='GTC',
                                         )

    check_order, id = ordersMod.limit_order_submit(context,
                                                   market=marketId,
                                                   side="Sell",
                                                   price=970,
                                                   trader=context["traders"][2],
                                                   tforce='GTC',
                                                   confirm_order=True
                                                   )

    ordersMod.reset_market(context, market=marketId, keep_orders=True)

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][2],
                                                 side='Sell',
                                                 status="Filled",
                                                 ordRef=check_order,
                                                 tforce="GTC",
                                                 ordtype="Limit"
                                                 )


@pytest.mark.full
@pytest.mark.matching_engine
def test_GFACancelledExitAuction(
        context, marketId,

):
    """
    0068-MATC-031
    When a market market exits an auction:
    All GFA orders are cancelled.
    """
    ordersMod.reset_market(context, market=marketId,
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')

    check_limit_buy, ch_lm_id = ordersMod.limit_order_submit(context,
                                                             market=marketId,
                                                             side="Buy",
                                                             price=970,
                                                             trader=context["traders"][0],
                                                             tforce='GFA',
                                                             )

    ordersMod.reset_market(context, market=marketId,
                           keep_orders=True)

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][0],
                                                 side='Buy',
                                                 status="Cancelled",
                                                 ordRef=check_limit_buy,
                                                 tforce="GFA",
                                                 ordtype="Limit"
                                                 )


@pytest.mark.pegged
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine
def test_PeggedOrdersRepricedExitAuction(
        context, marketId,

):
    """
    0068-MATC-032, 0037-OPEG-005
    When a market exits an auction:
    PEGGED orders are repriced where possible.
    """
    ordersMod.reset_market(context, market=marketId,
                           state_reqd='TRADING_MODE_MONITORING_AUCTION')

    pegged_ref, pegged_id = ordersMod.pegged_order_submit(context,
                                                          market=marketId,
                                                          side='Buy',
                                                          trader=context["traders"][2],
                                                          tforce='GTC',
                                                          pegOffset=100,
                                                          pegRef='bestBidPrice'
                                                          )

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][2],
                                                 side='Buy',
                                                 status="Parked",
                                                 ordRef=pegged_ref,
                                                 tforce="GTC",
                                                 ordtype="Limit"
                                                 )

    ordersMod.reset_market(context, market=marketId, keep_orders=True)
    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][2],
                                                 side='Buy',
                                                 status="Active",
                                                 ordRef=pegged_ref,
                                                 tforce="GTC",
                                                 ordtype="Limit"
                                                 )


@pytest.mark.pegged
@pytest.mark.smoke
@pytest.mark.full
@pytest.mark.matching_engine_x
def test_cancelActiveAndParkedOrdersInTrading(
        context, marketId

):
    """
    0068-MATC-033, 0037-OPEG-007
    Any persistent order that is currently ACTIVE or PARKED can be canceled.
    Orders which are not currently on the orderbook but are parked due to being in auction should also be affected by cancels. (0033-OCAN-004)
    """
    ordersMod.reset_market(context, market=marketId)
    active_GTC, active_GTC_id = ordersMod.limit_order_submit(context,
                                                             market=marketId,
                                                             side="Buy",
                                                             price=970,
                                                             trader=context["traders"][0],
                                                             tforce="GTC",
                                                             confirm_order=True)
    active_GTT, active_gtt_id = ordersMod.limit_order_submit(context,
                                                             market=marketId,
                                                             side="Buy",
                                                             price=971,
                                                             trader=context["traders"][0],
                                                             tforce="GTT",
                                                             expireInSecs=120,
                                                             confirm_order=True)
    parked_ref, parked_id = ordersMod.pegged_order_submit(context,
                                                          market=marketId,
                                                          side='Buy',
                                                          trader=context["traders"][0],
                                                          tforce='GTC',
                                                          pegOffset=1000,  # Should send this into parked
                                                          pegRef='bestBidPrice',
                                                          confirm_order=True,
                                                          confirm_status="Parked"
                                                          )
    active_peg, active_peg_id = ordersMod.pegged_order_submit(context,
                                                              market=marketId,
                                                              side='Buy',
                                                              trader=context["traders"][0],
                                                              tforce='GTC',
                                                              pegOffset=100,
                                                              pegRef='bestBidPrice',
                                                              confirm_order=True,
                                                              confirm_status="Active",
                                                              confirm_datanode=True
                                                              )
    ordersMod.cancel_traders_orders(context, traders=[context["traders"][0]])
    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][0],
                                                 side='Buy',
                                                 status="Cancelled",
                                                 ordRef=active_GTT,
                                                 tforce="GTT",
                                                 ordtype="Limit"
                                                 )

    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][0],
                                                 side='Buy',
                                                 status="Cancelled",
                                                 ordRef=active_GTC,
                                                 tforce="GTC",
                                                 ordtype="Limit"
                                                 )
    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][0],
                                                 side='Buy',
                                                 status="Cancelled",
                                                 ordRef=parked_ref,
                                                 tforce="GTC",
                                                 ordtype="Limit"
                                                 )
    assert ordersMod.find_and_verify_order_event(context,
                                                 market=marketId,
                                                 trader=context["traders"][0],
                                                 side='Buy',
                                                 status="Cancelled",
                                                 ordRef=active_peg,
                                                 tforce="GTC",
                                                 ordtype="Limit"
                                                 )


@pytest.mark.pegged
@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_amend_price_active_and_parked_orders_in_trading(
        context, marketId

):
    """
    0068-MATC-034, 0037-OPEG-006, 0037-OPEG-012, 0037-OPEG-014, 0037-OPEG-016, 0004-AMND-015
    The price of any persistent order can be updated
    """
    ordersMod.reset_market(context, market=marketId)

    order_profile_dict = [{"market": marketId,  'price':960, 'side':'Buy', 'trader':context["traders"][0], 'tforce':'GFN'},
                          {"market": marketId, 'price':961, 'side':'Buy', 'trader':context["traders"][0], 'tforce':'GTT', 'expireInSecs':120}]

    limit_results = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    active_GFA, GFA_id = limit_results[0]
    active_GTT, GTT_id = limit_results[1]

    order_profile_dict = [{"market": marketId,  'pegOffset':1000, 'pegRef':'bestBidPrice', 'side':'Buy', 'trader':context["traders"][0], 'tforce':'GTC','confirm_status':'Parked'},
                          {"market": marketId, 'pegOffset':100, 'pegRef':'bestBidPrice', 'side':'Buy', 'trader':context["traders"][0], 'tforce':'GTC', 'confirm_status':'Active'}]

    pegged_results = utils.submit_to_pool(context, ordersMod.pegged_order_submit, order_profile_dict)
    parked_ref, pegg_id = pegged_results[0]
    active_peg, active_peg_id = pegged_results[1]

    ordersMod.find_and_verify_order_event(context, market=marketId, trader=context["traders"][0],
                                          ordRef=active_peg, pegOrdRef='bestBidPrice', pegOrdOff=100,
                                          first=True, expected_events=1, price=861)

    amend_profile_dict = [
        {'market': marketId, 'trader': context['traders'][0], 'orderId': GFA_id, 'price': 971, 'confirm_amendment':True},
        {'market': marketId, 'trader': context['traders'][0], 'orderId': GTT_id, 'price': 971, 'confirm_amendment':True}]
    utils.submit_to_pool(context, ordersMod.amend_order, amend_profile_dict)

    # The last two amends will cause the pegged orders to have their price amended.
    ordersMod.find_and_verify_order_event(context, market=marketId, trader=context["traders"][0],
                                          ordRef=active_peg, pegOrdRef='bestBidPrice', pegOrdOff=100, amendVer=1,
                                          first=False, expected_events=2, price=871)
    assert ordersMod.Get_Order_ByRef(active_peg)["version"] == "1"  # Version should not be affected by price change.
    # Check that the parked order is still parked.
    ordersMod.CheckOrderStatus(order_ref=parked_ref, status="STATUS_PARKED")
    # Now deliberately amend the pegged orders and check that takes effect.
    ordersMod.amend_order(context, market=marketId, trader=context["traders"][0], orderId=pegg_id,
                          pegRef='bestBidPrice', pegOff=110, confirm_amendment=True)
    ordersMod.find_and_verify_order_event(context, market=marketId, trader=context["traders"][0],
                                          ordRef=parked_ref, pegOrdRef='bestBidPrice', pegOrdOff=110, amendVer=2,
                                          price=861)  # Only expect 1 matching event due to status change.
    ordersMod.amend_order(context, market=marketId, trader=context["traders"][0], orderId=active_peg_id,
                          pegRef='bestBidPrice', pegOff=120, confirm_amendment=True)
    ordersMod.find_and_verify_order_event(context, market=marketId, trader=context["traders"][0],
                                          ordRef=active_peg, pegOrdRef='bestBidPrice', pegOrdOff=120, amendVer=2,
                                          status="Active", price=851)


@pytest.mark.pegged
@pytest.mark.full
@pytest.mark.matching_engine
def test_amend_size_active_and_parked_orders_in_trading(
        context, marketId

):
    """
    0068-MATC-035, 0037-OPEG-016
    The size of any persistent order can be updated
    Active buy orders, an existing buy order is amended which increases its size. (0006-POSI-018)
    Active buy orders, an existing buy order is amended which decreases its size. (0006-POSI-019)
    """
    ordersMod.reset_market(context, market=marketId)
    active_GFA, GFA_id = ordersMod.limit_order_submit(context,
                                                      market=marketId,
                                                      side="Buy",
                                                      price=960,
                                                      trader=context["traders"][0],
                                                      tforce="GFN",
                                                      confirm_order=True,
                                                      ord_ref='jeremy-debug1'
                                                      )
    active_GTT, GTT_id = ordersMod.limit_order_submit(context,
                                                      market=marketId,
                                                      side="Buy",
                                                      price=961,
                                                      trader=context["traders"][0],
                                                      tforce="GTT",
                                                      expireInSecs=120,
                                                      confirm_order=True,
                                                      ord_ref='jeremy-debug2'
                                                      )
    parked_ref, pegg_id = ordersMod.pegged_order_submit(context,
                                                        market=marketId,
                                                        side='Buy',
                                                        trader=context["traders"][0],
                                                        tforce='GTC',
                                                        pegOffset=1000,
                                                        pegRef='bestBidPrice',
                                                        confirm_order=True,
                                                        confirm_status="Parked",
                                                        ord_ref='jeremy-debug3'
                                                        )
    active_peg, active_peg_id = ordersMod.pegged_order_submit(context,
                                                              market=marketId,
                                                              side='Buy',
                                                              trader=context["traders"][0],
                                                              tforce='GTC',
                                                              pegOffset=100,
                                                              pegRef='bestBidPrice',
                                                              confirm_order=True,
                                                              confirm_status="Active",
                                                              ord_ref = 'jeremy-debug4'
                                                              )

    ordersMod.amend_order(context, market=marketId, trader=context["traders"][0], orderId=GFA_id,
                          sizeDelta=2, confirm_amendment=True)
    ordersMod.amend_order(context, market=marketId, trader=context["traders"][0], orderId=GTT_id,
                          sizeDelta=2, confirm_amendment=True)
    # Also amend pegged orders. Confirm this has no effect on the "Parked" status of the parked order, and leaves
    # the active order active.
    ordersMod.amend_order(context, market=marketId, trader=context["traders"][0], orderId=pegg_id,
                          sizeDelta=2, confirm_amendment=True, status="Parked")
    ordersMod.CheckOrderStatus(order_id=pegg_id, status="STATUS_PARKED")
    ordersMod.amend_order(context, market=marketId, trader=context["traders"][0],
                          orderId=active_peg_id, sizeDelta=2, confirm_amendment=True)
    ordersMod.CheckOrderStatus(order_id=active_peg_id, status="STATUS_ACTIVE")

    # Active buy orders, an existing buy order is amended which decreases its size
    ordersMod.amend_order(context, market=marketId, trader=context["traders"][0], orderId=GFA_id,
                          sizeDelta=-2, confirm_amendment=True)
    ordersMod.amend_order(context, market=marketId, trader=context["traders"][0], orderId=GTT_id,
                          sizeDelta=-2, confirm_amendment=True)
    # Also amend pegged orders. Confirm this has no effect on the "Parked" status of the parked order, and leaves
    # the active order active.
    ordersMod.amend_order(context, market=marketId, trader=context["traders"][0], orderId=pegg_id,
                          sizeDelta=-2, confirm_amendment=True, status="Parked")
    ordersMod.CheckOrderStatus(order_id=pegg_id, status="STATUS_PARKED")
    ordersMod.amend_order(context, market=marketId, trader=context["traders"][0],
                          orderId=active_peg_id, sizeDelta=-2, confirm_amendment=True)
    ordersMod.CheckOrderStatus(order_id=active_peg_id, status="STATUS_ACTIVE")


@pytest.mark.full
@pytest.mark.matching_engine
@pytest.mark.order_amend
@pytest.mark.pegged
def test_amend_tif_persistent_orders_in_trading(
        context, marketId
):
    """
    0068-MATC-036, 0004-AMND-006
    Changing the TIF can only occur between GTC and GTT.
    Any attempt to amend to another TIF flag is rejected.
    A GTT must have an expiresAt value but a GTC must not have one.
    """
    ordersMod.reset_market(context, market=marketId)
    # active_GFN, GFN_id = ordersMod.limit_order_submit(context,
    #                                                   market=marketId,
    #                                                   side="Buy",
    #                                                   price=960,
    #                                                   trader=context["traders"][0],
    #                                                   tforce="GFN",
    #                                                   confirm_order=True)
    active_GTT, GTT_id = ordersMod.limit_order_submit(context,
                                                      market=marketId,
                                                      side="Buy",
                                                      price=961,
                                                      trader=context["traders"][0],
                                                      tforce="GTT",
                                                      expireInSecs=120,
                                                      confirm_order=True)
    pegg_ref, pegg_id = ordersMod.pegged_order_submit(context,
                                                      market=marketId,
                                                      side='Buy',
                                                      trader=context["traders"][0],
                                                      tforce='GTC',
                                                      pegOffset=100,
                                                      pegRef='bestBidPrice',
                                                      confirm_order=True)

    # ordersMod.amend_order(context, market=marketId, trader=context["traders"][0], orderId=GFN_id,
    #                       timeInForce="GTT", expireInSecs=120, confirm_amendment=True)
    ordersMod.amend_order(context, market=marketId, trader=context["traders"][0], orderId=GTT_id,
                          timeInForce="GTC", confirm_amendment=True)
    ordersMod.amend_order(context, market=marketId, trader=context["traders"][0], orderId=pegg_id,
                          timeInForce="GTT", expireInSecs=120, confirm_amendment=True)


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.matching_engine
def test_update_cancelled_orders_rejected_trading(
        context, marketId

):
    """
    0068-MATC-037, 0004-AMND-017, 0004-AMND-018, 0004-AMND-019
    An update to an order that is not ACTIVE or PARKED (Stopped, Cancelled, Expired, Filled) will be rejected
    """
    ordersMod.reset_market(context, market=marketId)

    limit_filled_p, limit_filled_p_id = ordersMod.limit_order_submit(context,
                                                                     market=marketId,
                                                                     side="Sell",
                                                                     price=960,
                                                                     trader=context["traders"][1],
                                                                     tforce='GFN',
                                                                     confirm_order=True)
    limit_filled_a, lm_fl_a_id = ordersMod.limit_order_submit(context,
                                                              market=marketId,
                                                              side="Buy",
                                                              price=960,
                                                              trader=context["traders"][3],
                                                              tforce='GFN')

    limit_filled = ordersMod.find_and_verify_order_event(context,
                                                         market=marketId,
                                                         trader=context["traders"][1],
                                                         side='Buy',
                                                         status="Filled",
                                                         ordRef=limit_filled_a,
                                                         tforce='GFN',
                                                         ordtype="Limit"
                                                         )

    limit_expired_ref, lm_ex_id = ordersMod.limit_order_submit(context, market=marketId,
                                                               side="Sell",
                                                               price=960,
                                                               trader=context["traders"][1],
                                                               tforce='GTT',
                                                               expireInSecs=5)

    limit_expired = ordersMod.find_and_verify_order_event(context,
                                                          market=marketId,
                                                          trader=context["traders"][1],
                                                          side='Sell',
                                                          status="Expired",
                                                          ordRef=limit_expired_ref,
                                                          tforce='GTT',
                                                          ordtype="Limit"
                                                          )

    cancel_ref, cancel_id = ordersMod.limit_order_submit(context, market=marketId,
                                                         side="Buy",
                                                         price=900,
                                                         trader=context["traders"][3],
                                                         tforce='GTC',
                                                         confirm_order=True)

    ordersMod.cancel_order(context, marketId, context["traders"][3], cancel_id)
    profile_dict = [
        {'market': marketId, 'trader': context['traders'][1], 'orderId': limit_filled, 'price': 971,
          'error_msg': "Invalid Order ID", 'confirm_amendment':False},
        {'market': marketId, 'trader': context['traders'][1], 'orderId': limit_expired, 'price': 971,
          'error_msg': "Invalid Order ID", 'confirm_amendment':False},
        {'market': marketId, 'trader': context['traders'][3], 'orderId': cancel_id, 'price': 971,
          'error_msg': "Invalid Order ID", 'confirm_amendment':False},

        {'market': marketId, 'trader': context['traders'][1], 'orderId': limit_filled, 'timeInForce': 'GTC',
          'error_msg': "Invalid Order ID", 'confirm_amendment':False},
        {'market': marketId, 'trader': context['traders'][1], 'orderId': limit_expired, 'timeInForce': 'GTC',
          'error_msg': "Invalid Order ID", 'confirm_amendment':False},
        {'market': marketId, 'trader': context['traders'][3], 'orderId': cancel_id, 'timeInForce': 'GTC',
          'error_msg': "Invalid Order ID", 'confirm_amendment':False},

        {'market': marketId, 'trader': context['traders'][1], 'orderId': limit_filled, 'sizeDelta': 2,
         'error_msg': "Invalid Order ID", 'confirm_amendment':False},
        {'market': marketId, 'trader': context['traders'][1], 'orderId': limit_expired, 'sizeDelta': 2,
         'error_msg': "Invalid Order ID", 'confirm_amendment':False},
        {'market': marketId, 'trader': context['traders'][3], 'orderId': cancel_id, 'sizeDelta': 4,
         'error_msg': "Invalid Order ID", 'confirm_amendment':False}
    ]
    utils.submit_to_pool(context, ordersMod.amend_order, profile_dict)


@pytest.mark.full
@pytest.mark.batch_instructions
@pytest.mark.matching_engine
def test_batch_basic_order_cancel_amend(
        context, marketId
):
    """
    0074-BTCH-001
    Given a market with a party having two orders, A and B, a batch transaction to cancel A, 
    amend B to B' and place a limit order which does not immediately execute C should result in 
    a market with orders B' and C.
    """

    ordersMod.reset_market(context, market=marketId)
    _, id_a = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    _, id_b = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=940,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    ord_ref = f"{uuid.uuid4()}"
    order_sub = ordersMod.create_order_request(
                                               marketId=marketId,
                                               price="930",
                                               side="Buy",
                                               tif="GTC",
                                               size=1,
                                               ordType="Limit",
                                               ordRef=ord_ref,
                                               )

    cancel_order = ordersMod.cancel_order_request(market=marketId, orderId=id_a)
                                
    amend_order = ordersMod.amend_order_request(market=marketId, orderId=id_b, price="900")

    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        create_orders=[order_sub],
        cancel_orders=[cancel_order],
        amend_orders=[amend_order]
    )

    latest_order_a = ordersMod.get_latest_order_by_id(id_a)
    latest_order_b = ordersMod.get_latest_order_by_id(id_b)
    latest_order_c = ordersMod.Get_Order_ByRef(ord_ref)
    assert latest_order_a["order"]["status"] == "STATUS_CANCELLED"
    assert int(latest_order_b["order"]["price"]) == 900
    assert latest_order_c["status"] == "STATUS_ACTIVE"


@pytest.mark.full
@pytest.mark.batch_instructions
@pytest.mark.matching_engine
def test_batch_basic_order_multiple_amends(
        context, marketId
):
    """
    0074-BTCH-002
    Any batch transaction containing more than one amend to the same order ID 
    should attempt to execute the first as normal but all further amends 
    should error without being executed.
    """

    ordersMod.reset_market(context, market=marketId)
    _, id_a = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=950,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )

    _, id_b = ordersMod.limit_order_submit(context,
                                               market=marketId,
                                               price=940,
                                               side="Buy",
                                               trader=context["traders"][3],
                                               tforce="GTC",
                                               confirm_order=True
                                               )
  
    amend_order = ordersMod.amend_order_request(market=marketId, orderId=id_b, price="900")
    amend_order_2 = ordersMod.amend_order_request(market=marketId, orderId=id_b, price="800")

    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        amend_orders=[amend_order, amend_order_2]
    )

    latest_order_b = ordersMod.get_latest_order_by_id(id_b)

    assert int(latest_order_b["order"]["price"]) == 900


@pytest.mark.full
@pytest.mark.batch_instructions
@pytest.mark.matching_engine
def test_batch_error_doesnt_stop_later_calls(
        context, marketId
):
    """
    0074-BTCH-003
    An error in any instruction should be logged and returned to
     the caller but later instructions should still be attempted. 
    """

    ordersMod.reset_market(context, market=marketId)

    ord_ref = f"{uuid.uuid4()}"
    order_sub = ordersMod.create_order_request(
                                               marketId=marketId,
                                               price="930",
                                               side="Buy",
                                               tif="GTC",
                                               size=1000000000000,
                                               ordType="Limit",
                                               ordRef=ord_ref,
                                               )
    ord_ref2 = f"{uuid.uuid4()}"
    order_sub2 = ordersMod.create_order_request(
                                               marketId=marketId,
                                               price="930",
                                               side="Buy",
                                               tif="GTC",
                                               size=1,
                                               ordType="Limit",
                                               ordRef=ord_ref2,
                                               )
    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        create_orders=[order_sub, order_sub2]
    )

    latest_order_1 = ordersMod.Get_Order_ByRef(ord_ref)
    latest_order_2 = ordersMod.Get_Order_ByRef(ord_ref2)

    assert latest_order_1["status"] == "STATUS_REJECTED"
    assert latest_order_1["reason"] == "ORDER_ERROR_MARGIN_CHECK_FAILED"
    
    assert latest_order_2["status"] == "STATUS_ACTIVE"

    amend_order = ordersMod.amend_order_request(market=marketId, orderId=latest_order_1["id"], price="1000000000000")
    amend_order_2 = ordersMod.amend_order_request(market=marketId, orderId=latest_order_2["id"], price="800")
    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        amend_orders=[amend_order, amend_order_2]
    )

    ordersMod.wait_for_order_price_to_equal(ord_ref2, 800)

    cancel_order = ordersMod.cancel_order_request(market=marketId, orderId=latest_order_1["id"])
    cancel_order_2 = ordersMod.cancel_order_request(market=marketId, orderId=latest_order_2["id"])
    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        cancel_orders=[cancel_order, cancel_order_2]
    )

    latest_order_2 = ordersMod.Get_Order_ByRef(ord_ref2)
    ordersMod.wait_for_order_status(ord_ref2, "STATUS_CANCELLED")


@pytest.mark.full
@pytest.mark.batch_instructions
@pytest.mark.matching_engine
def test_batch_price_auction_enters_mid_batch(
        context, marketId
):
    """
    0074-BTCH-005, 0074-BTCH-006
    If an instruction causes the market to enter a Price Monitoring Auction the 
    market should enter the auction immediately before continuing with later 
    instructions.
    """
    _market = governMod.Market(
        context,
        context["valid_proposer"][0][0],
        price_mon_triggers={"horizon": 1, "probability": '0.99', "auctionExtension": 10}
    )
    _market.propose(context["valid_proposer"][0][0],
                    state='Enacted')

    expected_auction_start = _market.event['proposal']['timestamp']
    market_id = _market.id
    # Check if data node has been refreshed and the auction start time has been updated

    marketsTrading.wait_for_market_data_update(market_id=market_id,
                                                             param="auctionStart",
                                                             exp_value=str(expected_auction_start))

    logging.info(f"Market Created is {market_id}")

    _, order_id = ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=30,
        size=2,
        trader=context['traders'][0],
        tforce="GTC",
        confirm_order=True
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Buy",
        price=100,
        trader=context['traders'][0],
        tforce="GTC",
    )

    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=100,
        trader=context['traders'][1],
        tforce="GTC",
    )
    ordersMod.limit_order_submit(context,
        market=market_id,
        side="Sell",
        price=102,
        trader=context['traders'][1],
        tforce="GTC",
        confirm_order=True, 
        confirm_datanode=True,
    )

    ord_ref = f"{uuid.uuid4()}"
    order_sub = ordersMod.create_order_request(
                                               marketId=market_id,
                                               price=str(marketsTrading.apply_market_precision(market_id, 30)),
                                               side="Sell",
                                               tif="GTC",
                                               size=1,
                                               ordType="Limit",
                                               ordRef=ord_ref,
                                               )
    ord_ref2 = f"{uuid.uuid4()}"
    order_sub2 = ordersMod.create_order_request(
                                               marketId=market_id,
                                               price=str(marketsTrading.apply_market_precision(market_id, 93)),
                                               side="Buy",
                                               tif="GFN",
                                               size=1,
                                               ordType="Limit",
                                               ordRef=ord_ref2,
                                               )
    marketsTrading.wait_for_market_state(market_id, "STATE_ACTIVE")
    
    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        create_orders=[order_sub, order_sub2]
    )
    
    order_state = ordersMod.Get_Order_ByRef(ord_ref2)
    assert order_state["status"] == "STATUS_REJECTED"
    assert order_state["reason"] == "ORDER_ERROR_CANNOT_SEND_GFN_ORDER_DURING_AN_AUCTION"


@pytest.mark.full
@pytest.mark.batch_instructions
@pytest.mark.matching_engine
def test_batch_price_cant_use_double_margin(
        context, marketId
):
    """
    0074-BTCH-006
    a batch consisting of two limit order placements C1 and C2 
    where the party has enough balance to place either of them 
    individually but not both should place C1 but reject C2
    """

    ordersMod.reset_market(context, market=marketId)

    ord_ref = f"{uuid.uuid4()}"
    order_sub = ordersMod.create_order_request(
                                               marketId=marketId,
                                               price="100",
                                               side="Buy",
                                               tif="GTC",
                                               size=100000000000,
                                               ordType="Limit",
                                               ordRef=ord_ref,
                                               )
    ord_ref2 = f"{uuid.uuid4()}"
    order_sub2 = ordersMod.create_order_request(
                                               marketId=marketId,
                                               price="100",
                                               side="Buy",
                                               tif="GTC",
                                               size=100000000000,
                                               ordType="Limit",
                                               ordRef=ord_ref2,
                                               )
    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        create_orders=[order_sub, order_sub2]
    )

    latest_order_1 = ordersMod.Get_Order_ByRef(ord_ref)
    latest_order_2 = ordersMod.Get_Order_ByRef(ord_ref2)

    assert latest_order_2["status"] == "STATUS_REJECTED"
    assert latest_order_2["reason"] == "ORDER_ERROR_MARGIN_CHECK_FAILED"
    
    assert latest_order_1["status"] == "STATUS_ACTIVE"


@pytest.mark.full
@pytest.mark.batch_instructions
@pytest.mark.matching_engine
def test_max_batch_size_limits_instructions_count(context, proposer, marketId):
    """
    0074-BTCH-007
    A batch transaction with more instructions than network.spam_protection.max_batch_size should fail.
    """
    # force a small value for batch size
    downsize_batch_max_instructions = NetworkParam(context, keyChange='spam.protection.max.batchSize', valChange='3')
    downsize_batch_max_instructions.propose(proposer)
    ordersMod.reset_market(context, market=marketId)

    # prepare more instructions that the batch can handle
    ord_ref = f"{uuid.uuid4()}"
    order_sub = ordersMod.create_order_request(
        marketId=marketId,
        price="101",
        side="Buy",
        tif="GTC",
        size=1,
        ordType="Limit",
        ordRef=ord_ref,
    )
    ord_ref2 = f"{uuid.uuid4()}"
    order_sub2 = ordersMod.create_order_request(
        marketId=marketId,
        price="102",
        side="Buy",
        tif="GTC",
        size=1,
        ordType="Limit",
        ordRef=ord_ref2,
    )
    ord_ref3 = f"{uuid.uuid4()}"
    order_sub3 = ordersMod.create_order_request(
        marketId=marketId,
        price="103",
        side="Buy",
        tif="GTC",
        size=1,
        ordType="Limit",
        ordRef=ord_ref3,
    )
    ord_ref4 = f"{uuid.uuid4()}"
    order_sub4 = ordersMod.create_order_request(
        marketId=marketId,
        price="104",
        side="Buy",
        tif="GTC",
        size=1,
        ordType="Limit",
        ordRef=ord_ref4,
    )
    # attempt sending batch and get the error back
    response = ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        create_orders=[order_sub, order_sub2, order_sub3, order_sub4]
    )
    assert "market batch instructions too big" in response
    # restore network param
    default_batch_size = NetworkParam(context, keyChange='spam.protection.max.batchSize', valChange='15')
    default_batch_size.propose(proposer)


@pytest.mark.full
@pytest.mark.batch_instructions
@pytest.mark.matching_engine
def test_order_of_executing_batch_instructions_is_respected(context, marketId):
    """
    0074-BTCH-008
    Instructions in the batch should be executed in the order Cancellations -> Amendments -> Creations.
    """
    ordersMod.reset_market(context, market=marketId)

    # place an order to be cancelled later as batch instruction
    ref1, id_1 = ordersMod.limit_order_submit(context,
                        market=marketId,
                        side="Buy",
                        price=940,
                        trader=context['traders'][3],
                        tforce="GTC",
                        confirm_order=True
                    )
    # prepare cancelation of order id_1
    cancel_order = ordersMod.cancel_order_request(market=marketId, orderId=id_1)

    # prepare amendment for cancelled order id_1. this should fail, but not stop the batch
    amend_order = ordersMod.amend_order_request(market=marketId, orderId=id_1, price="960")

    # prepare submission of an order matching the one above, to trigger wash trade.
    # if cancellation happens first, this goes on the book and stays active
    ord_ref2 = f"{uuid.uuid4()}"
    order2 = ordersMod.create_order_request(
        marketId=marketId,
        price="94000000",
        side="Sell",
        tif="GTC",
        size=1,
        ordType="Limit",
        ordRef=ord_ref2,
    )

    ordersMod.batch_transaction_submit(
        context,
        trader=context['traders'][3],
        create_orders=[order2],
        cancel_orders=[cancel_order],
        amend_orders=[amend_order]
    )

    # make sure the second order got on the book
    sell_side_order = ordersMod.Get_Order_ByRef(ord_ref2)
    buy_side_order = ordersMod.Get_Order_ByRef(ref1)
    assert sell_side_order["status"] == 'STATUS_ACTIVE'
    assert buy_side_order["status"] == 'STATUS_CANCELLED'


@pytest.mark.full
@pytest.mark.batch_instructions
@pytest.mark.matching_engine
def test_margin_released_in_batch_instructions_is_available_immediately(context, marketId):
    """
    0074-BTCH-009
    Margin released by cancellations or amendments within the batch should be immediately available for later instructions
    """
    ordersMod.reset_market(context, market=marketId)
    # setup a trader with low balance
    trader = marketsTrading.traders(context, deposit=True, deposit_amount=100, new_trader_set=True)[0]
    # setup an order that would eat up most trader balance
    ref1, id_1 = ordersMod.limit_order_submit(context,
                                              market=marketId,
                                              side="Sell",
                                              price=20000,
                                              trader=trader,
                                              tforce="GTC",
                                              confirm_order=True
                                              )
    ordersMod.wait_for_order_status(ref1, 'STATUS_ACTIVE')

    # setup an order that can be placed only if the first is cancelled, due to low balance
    ord_ref = f"{uuid.uuid4()}"
    order_sub = ordersMod.create_order_request(
        marketId=marketId,
        price="20000000000",
        side="Sell",
        tif="GTC",
        size=1,
        ordType="Limit",
        ordRef=ord_ref,
    )
    # setup cancellation of the initial order, to free some margin for the next one
    cancel_order = ordersMod.cancel_order_request(market=marketId, orderId=id_1)

    ordersMod.batch_transaction_submit(
        context,
        trader=trader,
        create_orders=[order_sub],
        cancel_orders=[cancel_order]
    )
    ordersMod.wait_for_order_status(ref1, "STATUS_CANCELLED")
    latest_order = ordersMod.Get_Order_ByRef(ord_ref)
    assert latest_order["status"] == "STATUS_ACTIVE"


@pytest.mark.full
@pytest.mark.batch_instructions
@pytest.mark.matching_engine
def test_position_resolution_happens_immediately_if_trader_distressed_during_batch_instructions(context, marketId):
    """
    0074-BTCH-010
    If an instruction within a batch causes another party to become distressed, position resolution should be attempted
    before further instructions within the batch are executed
    """
    # place order1 with trader 1
    # batch:
    #     cancel/amend something that will distress trader 1 (order1 should be canceled immediately)
    #     try to amend order1
    # check that order1 is canceled and no amendment happened
    trader_to_distress = marketsTrading.traders(context, count=1, deposit=True, deposit_amount=1300, new_trader_set=True)[0]
    trader1, trader2 = marketsTrading.traders(context, 2, deposit=True, new_trader_set=True)

    # Get the party balances before starting the test and assert
    party_gen_acc_bal, party_margin_acc_bal = get_party_balance(context, trader=trader_to_distress)
    # Assert that the acc balance of party is equal to the initial deposit
    assert party_gen_acc_bal == astsMod.scale_to_asset_decimal_places(asset=context["AssetID"], amount=1300)
    # Assert that the party's margin account balance is 0
    assert party_margin_acc_bal == 0

    # Place an order for the trader to be distressed - this one will be filled
    ord_ref1, ord_id = ordersMod.limit_order_submit(context,
                                                   market=marketId,
                                                   size=2,
                                                   price=105,
                                                   side="Sell",
                                                   trader=trader_to_distress,
                                                   tforce="GTC"
                                                   )
    # Place another order for the trader to be distressed - this order will NOT be filled, but will be stopped when
    # the trader is distressed
    ord_ref2, ord_id2 = ordersMod.limit_order_submit(context,
                                                   market=marketId,
                                                   size=1,
                                                   price=5000,
                                                   side="Sell",
                                                   trader=trader_to_distress,
                                                   tforce="GTC")
    ordersMod.wait_for_order_status(ord_ref1, 'STATUS_FILLED')
    ordersMod.wait_for_order_status(ord_ref2, 'STATUS_ACTIVE')

    # place several more orders which, after batch amends will trade and move the mark price, distressing first trader
    ord_ref3, ord_id3 = ordersMod.limit_order_submit(context,
                                                   market=marketId,
                                                   size=200,
                                                   price=4000,
                                                   side="Sell",
                                                   trader=trader1,
                                                   tforce="GTC"
                                                   )

    ord_ref4, ord_id4 = ordersMod.limit_order_submit(context,
                                                   market=marketId,
                                                   size=200,
                                                   price=40,  # this will be amended to 4000 in batch to trigger distress
                                                   side="Buy",
                                                   trader=trader2,
                                                   tforce="GTC"
                                                   )

    ord_ref5, ord_id5 = ordersMod.limit_order_submit(context,
                                                   market=marketId,
                                                   size=200,
                                                   price=41,  # this will be amended to 4001 in batch
                                                   side="Buy",
                                                   trader=trader2,
                                                   tforce="GTC"
                                                   )
    # make sure all orders are successfully placed and active
    ordersMod.wait_for_order_status(ord_ref3, 'STATUS_ACTIVE')
    ordersMod.wait_for_order_status(ord_ref4, 'STATUS_ACTIVE')
    ordersMod.wait_for_order_status(ord_ref5, 'STATUS_ACTIVE')

    # batch prep
    # setup amendments for orders 4 and 5, that will trade and distress initial trader, cancelling order 2
    amend_order4 = ordersMod.amend_order_request(market=marketId, orderId=ord_id4, price="400000000")
    amend_order5 = ordersMod.amend_order_request(market=marketId, orderId=ord_id5, price="400100000")

    new_ord_ref = f"{uuid.uuid4()}"
    new_order = ordersMod.create_order_request(
        marketId=marketId,
        price="5000_00000",  # this will trade with order2 if batch instruction fail to stop it
        side="Buy",
        tif="GTC",
        size=1,
        ordType="Limit",
        ordRef=new_ord_ref,
    )
    ordersMod.batch_transaction_submit(
        context,
        trader=trader2,
        amend_orders=[amend_order4, amend_order5],
        create_orders=[new_order])
    # after the batch, order4 matches order 3 and fills
    ordersMod.wait_for_order_status(ord_ref4, 'STATUS_FILLED')
    # the remaining order of the distressed trader will be stopped, despite having a matching order placed in batch
    ordersMod.wait_for_order_status(ord_ref2, 'STATUS_STOPPED')


@pytest.mark.full
@pytest.mark.batch_instructions
@pytest.mark.matching_engine
def test_order_for_same_type_batch_instructions_is_respected(context, marketId):
    """
    0074-BTCH-011
    Instructions within the same category within a batch should be executed in the order they are received. For example,
    if two Cancellations instructions are submitted in a batch: [C1, C2], then C1 should be executed before C2.
    """
    ordersMod.reset_market(context, market=marketId)
    trader = marketsTrading.traders(context, count=1, deposit_amount=2000, new_trader_set=True)[0]
    # place an order conventionally labeled with ID 2 first
    ref2, id_2 = ordersMod.limit_order_submit(context,
                                              market=marketId,
                                              side="Buy",
                                              price=942,
                                              trader=trader,
                                              tforce="GTC",
                                              confirm_order=True
                                              )
    # place an order conventionally labeled with ID 1 second
    ref1, id_1 = ordersMod.limit_order_submit(context,
                                              market=marketId,
                                              side="Buy",
                                              price=941,
                                              trader=trader,
                                              tforce="GTC",
                                              confirm_order=True
                                              )
    # prepare and send cancellation instructions in reverse order
    cancel_order1 = ordersMod.cancel_order_request(market=marketId, orderId=id_1)
    cancel_order2 = ordersMod.cancel_order_request(market=marketId, orderId=id_2)

    ordersMod.batch_transaction_submit(
        context,
        trader=trader,
        cancel_orders=[cancel_order1, cancel_order2])

    event_orders = utils.scan_events(busEventTypeDict.get("Order")["Name"], marketId=marketId, OnlyFirstOrder=False,
                                     search_list=[id_1, id_2])

    activation_id1, activation_id2 = get_sequence_ids(event_orders, id_1, id_2)
    cancelation_id1, cancelation_id2 = get_sequence_ids(event_orders, id_1, id_2, 'STATUS_CANCELLED')
    assert activation_id2 < activation_id1  # because order2 was created first
    assert cancelation_id2 > cancelation_id1  # because order1 was cancelled first


def get_seq_number(scan_events_item: str) -> int:
    """Trims a normal row from scan_events() and converts the sequence number to int"""
    return int(scan_events_item[7:13].replace('-', ''))


def get_sequence_ids(stream_scan_result: list, order_id1: str, order_id2: str, status: str = 'STATUS_ACTIVE') -> Tuple:
    """
    Takes an output form the scan_events() function and returns sequence numbers for matching conditions
    """
    seq_for_ord_id_1 = seq_for_ord_id_2 = 0
    for event in stream_scan_result:
        if status in event and order_id1 in event:
            seq_for_ord_id_1 = get_seq_number(event)
        elif status in event and order_id2 in event:
            seq_for_ord_id_2 = get_seq_number(event)
    assert seq_for_ord_id_1 > 0, f'No event with {status} found for order{order_id1}. Stream output:{stream_scan_result}'
    assert seq_for_ord_id_2 > 0, f'No event with {status} found for order{order_id2}. Stream output:{stream_scan_result}'
    return seq_for_ord_id_1, seq_for_ord_id_2



import json
import time

import pytest
from google.protobuf.json_format import MessageToJson

from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import *
from tests import conftest
from modules.apiMod.apiMod import API


api = API()

traders = []
for n in range(8):
    traders.append(utils.stringRand(10))


@pytest.fixture(autouse=True, scope='module')
def setup(context):
    marketsTrading.traders(context, count=1, deposit=True, new_trader_set=True, trader_type='whales')
    marketsTrading.traders(context, count=5, deposit=True, new_trader_set=True)
    governMod.market(context)


@pytest.mark.parametrize(
    "order_param",
    [
        (
                10,
                "Buy",
                "GTC",
                "bestBidPrice",
                20,
                "bestStaticBidPrice",
                30,
                "Sell",
                "GTC",
                "bestOfferPrice",
                40,
                "bestStaticOfferPrice",
        ),
    ],
    indirect=True,
)
@pytest.mark.cancelorders
@pytest.mark.full
def test_BulkCancelActivePeggedForTrader(
        order_param,
        context
):
    """
    Bulk Cancel large number of Active Pegged orders for a
    specific trader. Assert margin is released back to general acc.
    Margins must be recalculated after a cancel event (0033-OCAN-007)
    Every party that submits an order on a market will have a margin account for that market created. (0013-ACCT-007)
    Each party should only have one margin account per market. (0013-ACCT-008)
    Cannot have a non-zero balance on a margin account where there's no position / position size = 0 and no active orders. (0013-ACCT-009)
    """
    ordersMod.reset_market(context, market=context["MarketID"])
    ruser = marketsTrading.traders(context, deposit=True, update_balance=True, trader_type='temp')[0]
    mprice = marketsTrading.get_market_data(context["MarketID"], 'markPrice')
    pubKey = context["pubkeys"][ruser]

    pre_generalBal = int(
        accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID"])
        or 0
    )
    pre_margin_balance = int(
        accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID"])
        or 0
    )
    assert pre_margin_balance == 0, f"Expected 0 Margin Balance , received {pre_margin_balance}"

    for i in range(0, 2):
        oref1, oref1_id = ordersMod.pegged_order_submit(
            context,
            market=context["MarketID"],
            size=order_param[0],
            side=order_param[1],
            trader=ruser,
            tforce=order_param[2],
            pegRef=order_param[3],
            pegOffset=str(order_param[4]),
            confirm_order=True
        )
        oref2, oref2_id = ordersMod.pegged_order_submit(
            context,
            market=context["MarketID"],
            size=order_param[6],
            side=order_param[7],
            trader=ruser,
            tforce=order_param[8],
            pegRef=order_param[9],
            pegOffset=str(order_param[10]),
            confirm_order=True
        )
    time.sleep(3)
    orders = ordersMod.GetOrdersByParty(pubKey)["orders"]
    assert len(orders) == 4
    # Once the orders are placed, margin accounts are created and assets moved into the margin account
    margin_balance_after_orders = int(
        accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID"])
        or 0
    )
    assert margin_balance_after_orders > pre_margin_balance, f"Margin balance validation failed"
    # Retrieve and check that only one margin account per party / per asset / per market is created
    trader_margin_accounts = accountsMod.get_api_accounts(party_id=pubKey, type="ACCOUNT_TYPE_MARGIN",
                                                          asset=context["AssetID"])["accounts"]
    assert len(
        trader_margin_accounts) == 1, f"Expected 1 account for party, received {len(trader_margin_accounts)} accounts"

    ordersMod.cancel_traders_orders(context, [ruser])
    cancelled_orders = ordersMod.GetOrdersByParty(pubKey)["orders"]
    assert len(cancelled_orders) == 4
    assert [o['status'] == 'STATUS_CANCELLED' for o in cancelled_orders]
    time.sleep(5)  # allow time for data-node to refresh
    generalBal = int(
        accountsMod.GetPartyAccountBal(context, ruser, "General", context["AssetID"])
        or 0
    )
    marginBal = int(
        accountsMod.GetPartyAccountBal(context, ruser, "Margin", context["AssetID"])
        or 0
    )
    assert generalBal == pre_generalBal, f"General account for party {pubKey} has changed after cancellations to {generalBal} from {pre_generalBal}"
    assert marginBal == 0, f"Margin account for party {pubKey} should be zero after cancellations  {marginBal}"


@pytest.mark.cancelorders
@pytest.mark.full
def test_cancel_all_orders_for_party(context):
    """
    All orders for a given party across all markets will be removed from the vega system w
    hen a cancel all orders message is sent (0033-OCAN-003)
    """
    marketID1 = context['MarketID']
    governMod.market(context, prefix='Market2')
    marketID2 = context['Market2']
    tr1 = context['whales'][0]
    order_profile_dict = [
        {"market": marketID1, 'size': 5, 'price': 1020, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC'},
        {"market": marketID2, 'size': 5, 'price': 1021, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC'}]
    order_list_limit = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)

    order_profile_dict = [
        {"market": marketID1, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC', 'pegOffset': 100,
         'pegRef': 'bestBidPrice'},
        {"market": marketID2, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC', 'pegOffset': 100,
         'pegRef': 'bestBidPrice'}]
    order_list_pegged = utils.submit_to_pool(context, ordersMod.pegged_order_submit, order_profile_dict)
    order_list = order_list_limit + order_list_pegged
    order_len = len(order_list)
    ordersMod.cancel_order(context, trader=tr1)  # should cancel two orders from two markets
    refs = [ref[0] for ref in order_list]
    party = context['pubkeys'][tr1]
    ebus_evnts = utils.scan_events(
        busEventTypeDict.get("Order")["Name"],
        search_list=refs,
        tmout=time.time() + 10,
        trader=party,
        state='STATUS_CANCELLED',
        OnlyFirstOrder=False
    )
    assert len(
        ebus_evnts) == order_len, f"Failed to find {order_len} cancelled orders for two markets {refs} party {party}"
    logging.info(f"User cancelled {order_len} orders on two markets refs {refs} party {party}")


@pytest.mark.cancelorders
@pytest.mark.full
def test_cancel_all_orders_for_party_single_market(context):
    """
    All orders for a given partyID will be removed from a single market if a cancel all
    party orders per market message is sent (0033-OCAN-002)
    """
    marketID1 = context['MarketID']
    tr1 = context['whales'][0]
    order_profile_dict = [
        {"market": marketID1, 'size': 5, 'price': 1020, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC'}]
    order_list_limit = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    order_profile_dict = [
        {"market": marketID1, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC', 'pegOffset': 100,
         'pegRef': 'bestBidPrice'}]
    order_list_pegged = utils.submit_to_pool(context, ordersMod.pegged_order_submit, order_profile_dict)
    order_list = order_list_limit + order_list_pegged
    order_len = len(order_list)
    ordersMod.cancel_order(context, trader=tr1)  # should cancel two orders from market
    refs = [ref[0] for ref in order_list]
    party = context['pubkeys'][tr1]
    ebus_evnts = utils.scan_events(
        busEventTypeDict.get("Order")["Name"],
        search_list=refs,
        tmout=time.time() + 10,
        trader=party,
        state='STATUS_CANCELLED',
        OnlyFirstOrder=False
    )
    assert len(
        ebus_evnts) == order_len, f"Failed to find {order_len} cancelled orders for one market {refs} party {party}"
    logging.info(f"User cancelled {order_len} orders on one market refs {refs} party {party}")


@pytest.mark.cancelorders
@pytest.mark.full
def test_cancel_unmatched_party(context):
    """
    A cancellation for a party that does not match the party on the order will be rejected (0033-OCAN-005)
    """
    marketID1 = context['MarketID']
    tr1 = context['traders'][0]
    party = context['pubkeys'][tr1]
    cancelling_tr = context['traders'][1]
    order_profile_dict = [
        {"market": marketID1, 'size': 5, 'price': 1020, 'side': 'Buy', 'trader': tr1, 'tforce': 'GTC'}]
    order_list = utils.submit_to_pool(context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.cancel_order(context, orderId=order_list[0][1],
                           trader=cancelling_tr)  # should cancel two orders from market

    # check that order is still active
    ebus_evnts = utils.scan_events(
        busEventTypeDict.get("Order")["Name"],
        tmout=time.time() + 10,
        trader=party,
        ref=order_list[0][0],
        state='STATUS_ACTIVE',
        OnlyFirstOrder=False
    )
    assert len(ebus_evnts) == 1, f"Order is no longer active after cancelling using a different pubkey?"
    logging.info(f"A different pubkey to the order cannot cancel the order")


@pytest.mark.parametrize(
    "order_param",
    [
        ("Sell", traders[0], "IOC"),
        ("Buy", traders[1], "FOK"),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelOrderWashedTrade(
        context,
        order_param
):
    """
    User Submits a order that doesn't get matched due to Wash Trade.
    Order is Stopped and party is unable to Cancel Stopped order.
    """
    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                    market=context["MarketID"],
                                                    size=1,
                                                    side=order_param[0],
                                                    trader=order_param[1],
                                                    tforce=order_param[2],
                                                    )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=order_param[1],
                                                  side=order_param[0],
                                                  ordRef=ord_ref,
                                                  size=1,
                                                  status="Stopped",
                                                  tforce=order_param[2],
                                                  reason="SelfTrading",
                                                  ordtype="Market",
                                                  )
    time.sleep(2)
    ordersMod.cancel_order(context, market=context["MarketID"], trader=order_param[1], orderId=ordId)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Stopped"]["Name"]


@pytest.mark.parametrize(
    "order_param",
    ([28, "Buy", traders[2], "GTC", "bestBidPrice", 100, "bestStaticBidPrice"],),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelFullyFilledPeggedOrder(
        context,
        order_param,

):
    """
    Pegged Orders are FullyFilled with normal orders.
    Attempt to cancel Pegged Orders fails.
    """
    logging.info("Step1. Submit Limit order that PartiallyFills with Pegged")
    expireAt = None
    if order_param[4] == "GTT":
        expireAt = 60
    ref = marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6])
    print(ref)
    if ref < 1000:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.limit_order_submit(context,
                                         market=context["MarketID"],
                                         size=10,
                                         price=1100,
                                         side=order_param[1],
                                         trader=context["traders"][1],
                                         tforce="GTC",
                                         )
        # ordersMod.limit_order_submit(context,market=context["MarketID"],
        #                    size=1,
        #                    price=6000 - order_param[5],
        #                    side='Sell',
        #                    trader=context["traders"][2],
        #                    tforce='GTC',
        #                    )
        time.sleep(2)
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    oref, oid = ordersMod.pegged_order_submit(context,
                                              market=context["MarketID"],
                                              size=order_param[0],
                                              side=order_param[1],
                                              trader=order_param[2],
                                              tforce=order_param[3],
                                              pegRef=order_param[4],
                                              pegOffset=order_param[5],
                                              expireInSecs=expireAt,
                                              )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=order_param[2],
                                                  size=order_param[0],
                                                  status="Active",
                                                  ordRef=oref,
                                                  tforce=order_param[3],
                                                  ordtype="Limit",
                                                  pegOrdRef=order_param[4],
                                                  pegOrdOff=order_param[5],
                                                  )
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=10,
                                 price=900,
                                 side="Buy",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )
    oref, oid = ordersMod.limit_order_submit(context,
                                             market=context["MarketID"],
                                             size=48,
                                             price=800,
                                             side="Sell",
                                             trader=context["traders"][3],
                                             tforce="GTC",
                                             )

    time.sleep(2)
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][3],
                                                  size=48,
                                                  side="Sell",
                                                  price=800,
                                                  status="Filled",
                                                  ordRef=oref,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
            is not None
    )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=order_param[2], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelPartiallyFilledGTTOrder(
        context
):
    """
    User Submits a GTT order.
    Order is Partially Filled by another order.
    User successfully cancels the order.
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=context["MarketID"],
                                                   size=10,
                                                   price=10000,
                                                   side="Buy",
                                                   trader=context["traders"][3],
                                                   tforce="GTT",
                                                   expireInSecs=120,
                                                   )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][3],
                                                  size=10,
                                                  price=10000,
                                                  status="Active",
                                                  ordRef=ord_ref,
                                                  tforce="GTT",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=5,
                                 price=10000,
                                 side="Sell",
                                 trader=context["traders"][4],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ordersMod.find_and_verify_order_event(context,
                                          market=context["MarketID"],
                                          trader=context["traders"][3],
                                          size=10,
                                          price=10000,
                                          status="Active",
                                          remaining=5,
                                          ordRef=ord_ref,
                                          tforce="GTT",
                                          ordtype="Limit",
                                          )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][3], orderId=ordId)
    ordersMod.find_and_verify_order_event(context,
                                          market=context["MarketID"],
                                          trader=context["traders"][3],
                                          size=10,
                                          price=10000,
                                          status="Cancelled",
                                          remaining=5,
                                          ordRef=ord_ref,
                                          tforce="GTT",
                                          ordtype="Limit",
                                          )


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelPartiallyFilledIOCOrder(
        context
):
    """
    User Submits IOC order that is PartiallyFilled.
    User attempts to Cancel IOC order and it fails.
    """
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=5,
                                 price=41,
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )

    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                    market=context["MarketID"],
                                                    size=7,
                                                    side="Buy",
                                                    trader=context["traders"][3],
                                                    tforce="IOC",
                                                    )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][3],
                                                  ordRef=ord_ref,
                                                  size=7,
                                                  status="PartiallyFilled",
                                                  tforce="IOC",
                                                  ordtype="Market",
                                                  )
    time.sleep(2)
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][3], orderId=ordId)
    time.sleep(1)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["PartiallyFilled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelPartiallyFilledGFNOrder(
        context
):
    """
    User submits a GFN order.
    Order is PartiallyFilled with another order and then
    Cancelled.
    """
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    logging.info("Step1. Submit Limit Order of type GFN")
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=context["MarketID"],
                                                   size=5,
                                                   price=11500,
                                                   side="Buy",
                                                   trader=context["traders"][1],
                                                   tforce="GFN",
                                                   )
    logging.info("Step2. Check order received on stream")
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][1],
                                                  size=5,
                                                  price=11500,
                                                  status="Active",
                                                  ordRef=ord_ref,
                                                  tforce="GFN",
                                                  ordtype="Limit",
                                                  )
            is not None
    )

    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=context["MarketID"],
                                                   size=25,
                                                   price=11000,
                                                   side="Sell",
                                                   trader=context["traders"][2],
                                                   tforce="GFN",
                                                   )
    logging.info("Step3. Check order received on stream")
    ord_id = ordersMod.find_and_verify_order_event(context,
                                                   market=context["MarketID"],
                                                   trader=context["traders"][2],
                                                   size=25,
                                                   price=11000,
                                                   remaining=20,
                                                   status="Active",
                                                   ordRef=ord_ref,
                                                   tforce="GFN",
                                                   ordtype="Limit",
                                                   )
    logging.info("Step4. Cancel the order")
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][2], orderId=ord_id)
    logging.info("Step5. Check order is cancelled")
    ordersMod.find_and_verify_order_event(context,
                                          market=context["MarketID"],
                                          trader=context["traders"][2],
                                          size=25,
                                          status="Cancelled",
                                          remaining=20,
                                          ordRef=ord_ref,
                                          tforce="GFN",
                                          ordtype="Limit",
                                          )
    logging.info("Step4. Check markPrice has changed")
    marketsTrading.AssertMarkPrice(context["MarketID"], "11500")
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=5,
                                 price=11000,
                                 side="Buy",
                                 trader=context["traders"][1],
                                 tforce="GTC",
                                 )
    ordersMod.market_order_submit(context,
                                  market=context["MarketID"],
                                  size=5,
                                  # price=11001,
                                  side="Sell",
                                  trader=context["traders"][2],
                                  tforce="FOK",
                                  )


@pytest.mark.parametrize(
    "order_param",
    ([2, "Sell", traders[0], "GTC", "bestOfferPrice", 3000, "bestStaticOfferPrice"],),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_ParkActivePeggedRefCancelled(
        context,
        order_param
):
    """
    Check Active Pegged orders gets Parked when reference
    order is Cancelled.
    """
    # ordersMod.limit_order_submit(context,market=context["MarketID"],
    #                    size=25,
    #                    price=11000 + order_param[5],
    #                    side='Buy',
    #                    trader=context["traders"][1],
    #                    tforce='GTC',
    #                    )
    oref, oid = ordersMod.limit_order_submit(context,
                                             market=context["MarketID"],
                                             size=3,
                                             price=199000,
                                             side="Sell",
                                             trader=context["traders"][2],
                                             tforce="GTT",
                                             expireInSecs=60,
                                             )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][2],
                                                  size=3,
                                                  side="Sell",
                                                  status="Active",
                                                  ordRef=oref,
                                                  tforce="GTT",
                                                  ordtype="Limit",
                                                  )
    expectedPrice = 199000 + order_param[5]
    #
    oref, oid = ordersMod.pegged_order_submit(context,
                                              market=context["MarketID"],
                                              size=order_param[0],
                                              side=order_param[1],
                                              trader=order_param[2],
                                              tforce=order_param[3],
                                              pegRef=order_param[4],
                                              pegOffset=order_param[5],
                                              )
    ordId_1 = ordersMod.find_and_verify_order_event(context,
                                                    market=context["MarketID"],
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
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][2], orderId=ordId)
    time.sleep(3)
    order = ordersMod.Get_Order_ById(ordId_1)
    ordersMod.Verify_Order(context,
                           order,
                           marketId=context["MarketID"],
                           partyId=order_param[2],
                           size=order_param[0],
                           side=order_param[1],
                           price=203000,
                           status="Active",
                           tif=order_param[3],
                           kind="Limit",
                           )
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=25,
                                 price=14000,
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GTT",
                                 expireInSecs=60,
                                 )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=order_param[2], orderId=ordId_1)
    time.sleep(3)


@pytest.mark.full
@pytest.mark.smoke
def test_CancelGTCOrder(context
                        ):
    """
    User Submits a GTC order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    An order cancelled by orderID+marketID+partyID will be removed from the order book and an order update message will be emitted (0033-OCAN-001)
    """
    ordersMod.reset_market(context, market=context["MarketID"])
    logging.info("Step1. Submit Limit Buy GTC order")
    ord_ref_1, o_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=19,
        price=25,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][0],
                                                  size=19,
                                                  price=25,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    logging.info(f"Step2. Cancel GTC {ordId} order")
    scan_from = time.time()
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=ordId)
    logging.info(f"Step3. Check status = Cancelled for the GTC order {ord_ref_1}")
    ordersMod.find_and_verify_order_event(context,
                                          market=context["MarketID"],
                                          trader=context["traders"][0],
                                          size=19,
                                          price=25,
                                          status="Cancelled",
                                          ordRef=ord_ref_1,
                                          tforce="GTC",
                                          ordtype="Limit"
                                          )


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelGTTOrder(
        context
):
    """
    User Submits a GTT order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=10,
                                                       price=400000,
                                                       side="Sell",
                                                       trader=context["traders"][5],
                                                       tforce="GTT",
                                                       expireInSecs=120,
                                                       )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][5],
                                                  size=10,
                                                  price=400000,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTT",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    time.sleep(2)
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][5], orderId=ordId)
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][5],
                                                  size=10,
                                                  price=400000,
                                                  status="Cancelled",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTT",
                                                  ordtype="Limit",
                                                  )
            == ordId
    )


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelCancelledOrder(
        context
):
    """
    User Submits a GTT order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    User Cancels the order for the second time.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=10,
                                                       price=400000,
                                                       side="Sell",
                                                       trader=context["traders"][5],
                                                       tforce="GTT",
                                                       expireInSecs=120,
                                                       )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][5],
                                                  size=10,
                                                  price=400000,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTT",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    time.sleep(2)
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][5], orderId=ordId)
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][5],
                                                  size=10,
                                                  price=400000,
                                                  status="Cancelled",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTT",
                                                  ordtype="Limit",
                                                  )
            == ordId
    )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][5], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Cancelled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelPartiallyFilledGTCOrder(
        context
):
    """
    User Submits a GTC order.
    Order is PartiallyFilled by another order.
    User successfully cancels GTC order.
    """
    ord_ref, ord_id = ordersMod.limit_order_submit(context,
                                                   market=context["MarketID"],
                                                   size=30,
                                                   price=25,
                                                   side="Buy",
                                                   trader=context["traders"][0],
                                                   tforce="GTC",
                                                   )
    ordersMod.market_order_submit(context,
                                  market=context["MarketID"],
                                  size=20,
                                  side="Sell",
                                  trader=context["traders"][1],
                                  tforce="IOC",
                                  )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][0],
                                                  size=30,
                                                  price=25,
                                                  status="Active",
                                                  ordRef=ord_ref,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=ordId)
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][0],
                                                  size=30,
                                                  price=25,
                                                  status="Cancelled",
                                                  ordRef=ord_ref,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
            == ordId
    )
    # time.sleep(2)
    # response = ordersMod.Get_Order_ById(ordId)
    # assert response.get('status') == conftest.statusDict['Cancelled']


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelFilledGTCOrder(
        context
):
    """
    User Submits a GTC order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=10,
                                                       price=40,
                                                       side="Buy",
                                                       trader=context["traders"][3],
                                                       tforce="GTC",
                                                       )
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][3],
                                                  size=10,
                                                  price=40,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
            is not None
    )
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=21,
                                 price=40,
                                 side="Sell",
                                 trader=context["traders"][4],
                                 tforce="GTC",
                                 )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][3],
                                                  size=10,
                                                  price=40,
                                                  status="Filled",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][3], orderId=ordId)
    time.sleep(2)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelFilledGTTOrder(
        context
):
    """
    User Submits a GTT order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=41,
                                                       price=25,
                                                       side="Buy",
                                                       trader=context["traders"][3],
                                                       tforce="GTT",
                                                       expireInSecs=120,
                                                       )
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][3],
                                                  size=41,
                                                  price=25,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTT",
                                                  ordtype="Limit",
                                                  )
            is not None
    )
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=41,
                                 price=25,
                                 side="Sell",
                                 trader=context["traders"][4],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][3],
                                                  size=41,
                                                  price=25,
                                                  status="Filled",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTT",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][3], orderId=ordId)
    time.sleep(2)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelFilledIOC(
        context
):
    """
    User Submits an IOC order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=5,
                                 price=41,
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GTC",
                                 )

    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                    market=context["MarketID"],
                                                    size=5,
                                                    side="Buy",
                                                    trader=context["traders"][3],
                                                    tforce="IOC",
                                                    )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][3],
                                                  ordRef=ord_ref,
                                                  size=5,
                                                  status="Filled",
                                                  tforce="IOC",
                                                  ordtype="Market",
                                                  )
    assert isinstance(ordId, str)
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][3], orderId=ordId)
    time.sleep(2)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelFilledFOKOrder(
        context
):
    """
    User Submits a FOK order.
    Order is Filled by another order.
    User is unable to Cancel Filled order.
    """
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=50,
                                 price=42,
                                 side="Buy",
                                 trader=context["traders"][3],
                                 tforce="GTC",
                                 )
    ord_ref, ord_id = ordersMod.market_order_submit(context,
                                                    market=context["MarketID"],
                                                    size=15,
                                                    side="Sell",
                                                    trader=context["traders"][4],
                                                    tforce="FOK",
                                                    )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][4],
                                                  ordRef=ord_ref,
                                                  size=15,
                                                  status="Filled",
                                                  tforce="FOK",
                                                  ordtype="Market",
                                                  )
    assert isinstance(ordId, str)
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][4], orderId=ordId)
    time.sleep(2)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Filled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelExpiredGTTOrder(
        context
):
    """
    User Submits a GTT order that expires.
    User is unable to Cancel Expired order.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=300,
                                                       price=40,
                                                       side="Sell",
                                                       trader=context["traders"][0],
                                                       tforce="GTT",
                                                       expireInSecs=5,
                                                       )
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][0],
                                                  size=300,
                                                  price=40,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTT",
                                                  ordtype="Limit",
                                                  )
            is not None
    )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][0],
                                                  size=300,
                                                  price=40,
                                                  status="Expired",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTT",
                                                  ordtype="Limit",
                                                  )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][0], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Expired"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelInvalidOrderId(context):
    """
    User is unable to Cancel order with Invalid Id.
    """
    ordersMod.cancel_order(context,
                           market=context["MarketID"],
                           trader=context["traders"][4],
                           orderId="V1234001877-0000000118",
                           )
    time.sleep(3)
    response = ordersMod.Get_Order_ById("V1234001877-0000000118")
    assert "order not found" in str(response)


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelAllParamsInvalid(context):
    """
    User is unable to Cancel order with Invalid Id and Party Id.
    """
    print(traders[6])
    ordersMod.cancel_order(context,
                           market=utils.stringRand(10),
                           trader=context["traders"][6],
                           orderId="V1234001877-0000000118",
                           )
    time.sleep(3)
    response = ordersMod.Get_Order_ById("V1234001877-0000000118")
    assert "order not found" in str(response)


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelIncorrectMarketId(
        context
):
    """
    User is unable to Cancel order using wrong Market ID.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=19,
                                                       price=25,
                                                       side="Buy",
                                                       trader=context["traders"][0],
                                                       tforce="GTC",
                                                       )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][0],
                                                  size=19,
                                                  price=25,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    ordersMod.cancel_order(context, market=context["MrktID_1_Enacted"], trader=context["traders"][0], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Active"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelIncorrectPartyId(
        context
):
    """
    User is unable to Cancel order using different Party ID.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=19,
                                                       price=25,
                                                       side="Buy",
                                                       trader=context["traders"][0],
                                                       tforce="GTC",
                                                       )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][0],
                                                  size=19,
                                                  price=25,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][1], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Active"]["Name"]


@pytest.mark.skip
@pytest.mark.skip(reason="allow bvt to run")
def test_CheckPositionsAccountsForCancelledOrders(context):
    """
    Checks that the positions and
    """
    request = api.trd.PositionsByPartyRequest(party_id=context["pubkeys"][traders[5]])
    response = api.grpc_stub_trd_data.PositionsByParty(request)
    jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
    # print(jsons)
    assert abs(int(jsons["positions"][0]["openVolume"])) == 0
    assert abs(int(jsons["positions"][0]["unrealisedPnl"])) == 0
    assert abs(int(jsons["positions"][0]["realisedPnl"])) == 0
    assert int(jsons["positions"][0]["averageEntryPrice"]) == 0
    request = api.trd.PartyAccountsRequest(party_id=context["pubkeys"][traders[5]])
    response = api.grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        i = 0
        # print(jsons['accounts'])
        for i in range(0, len(jsons["accounts"])):
            if "type" in jsons["accounts"][i]:
                if jsons["accounts"][i]["type"] == "GENERAL" and (
                        jsons["accounts"][i]["asset"] == context["AssetID"]
                ):
                    assert tradersBTCBal[traders[5]] == int(
                        jsons["accounts"][i]["balance"]
                    )
                elif jsons["accounts"][i]["type"] == "MARGIN":
                    assert 0 == int(
                        jsons["accounts"][i]["balance"]
                    ), "Margin not set to 0"
    else:
        assert False


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelNoMarketId(
        context
):
    """
    Unable to Cancel order if Market ID not specified.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=19,
                                                       price=25,
                                                       side="Buy",
                                                       trader=context["traders"][0],
                                                       tforce="GTC",
                                                       )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][0],
                                                  size=19,
                                                  price=25,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    ordersMod.Exception_Order_Cancellation(context,
                                           market=None, trader=context["traders"][0], orderId=ordId,
                                           errMsg="cancel order failure"
                                           )


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelOrderIdExtra(
        context
):
    """
    User submits GTC order.
    User submits order Cancellation
    for OrderID that has extra characters.
    Order is not Cancelled.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=19,
                                                       price=25,
                                                       side="Buy",
                                                       trader=context["traders"][0],
                                                       tforce="GTC",
                                                       )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][0],
                                                  size=19,
                                                  price=25,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    ordersMod.cancel_order(context,
                           market=context["MarketID"],
                           trader=context["traders"][0],
                           orderId=ordId + utils.stringRand(10),
                           )
    time.sleep(3)
    order = ordersMod.Get_Order_ById(ordId)
    ordersMod.Verify_Order(context,
                           order,
                           id=ordId,
                           marketId=context["MarketID"],
                           partyId=traders[0],
                           size="19",
                           price="25",
                           remaining="19",
                           tif="GTC",
                           status="Active",
                           side="Buy",
                           kind="Limit",
                           )


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelNewPubKey(
        context
):
    """
    User submits GTC order.
    User generates new key and attempts to Cancel
    the order. Order is still Active.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=19,
                                                       price=25,
                                                       side="Buy",
                                                       trader=context["traders"][0],
                                                       tforce="GTC",
                                                       )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][0],
                                                  size=19,
                                                  price=25,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    pubKey = context["pubkeys"][traders[0]]
    newpubKey = walletsMod.GenNewWalletKey(context, traders[0])
    astsMod.deposit_asset(context,
                          trader_id=traders[0],
                          pubKey=newpubKey,
                          asset_id=context["AssetID"],
                          amount=1000000,
                          )


    ordersMod.Exception_Order_Cancellation(context,
                                           market=None, trader=context["traders"][0], orderId=ordId,
                                           errMsg="cancel order failure"
                                           )
    order = ordersMod.Get_Order_ById(ordId)
    ordersMod.Verify_Order(context,
                           order,
                           id=ordId,
                           marketId=context["MarketID"],
                           partyId=pubKey,
                           size="19",
                           price="25",
                           remaining="19",
                           tif="GTC",
                           status="Active",
                           side="Buy",
                           kind="Limit",
                           )


@pytest.mark.skip(reason="allow bvt to run")
def test_AmendCancelGTCOrder(
        context
):
    """
    User Submits a GTC order.
    User Amends order size.
    User Cancels the order.
    Order status is set to Cancelled.
    """
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=19,
                                                       price=25,
                                                       side="Buy",
                                                       trader=context["traders"][5],
                                                       tforce="GTC",
                                                       )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][5],
                                                  size=19,
                                                  price=25,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
    assert isinstance(ordId, str)
    ordersMod.amend_order(context,
                          market=context["MarketID"], trader=context["traders"][5], orderId=ordId, sizeDelta=2
                          )
    assert ordersMod.find_and_verify_order_event(context,
                                                 market=context["MarketID"],
                                                 trader=context["traders"][5],
                                                 size=21,
                                                 price=25,
                                                 status="Active",
                                                 ordRef=ord_ref_1,
                                                 tforce="GTC",
                                                 ordtype="Limit",
                                                 )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][5], orderId=ordId)
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][5],
                                                  size=21,
                                                  price=25,
                                                  status="Cancelled",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTC",
                                                  ordtype="Limit",
                                                  )
            is not None
    )


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [
                    19,
                    10,
                    "Buy",
                    traders[-1],
                    "GTC",
                    19,
                    10,
                    "Buy",
                    traders[-1],
                    "GTC",
                    19,
                    12,
                    "Buy",
                    traders[-1],
                    "GTC",
                    19,
                    12,
                    "Buy",
                    traders[-1],
                    "GTC",
                    19,
                    13,
                    "Buy",
                    traders[-1],
                    "GFN",
                    19,
                    13,
                    "Buy",
                    traders[-1],
                    "GTT",
                ]
            ]
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelAllForPartyMarket(
        context, order_param
):
    """
    Party submits number of Active orders.
    Party cancels all of the orders for the Market.
    """
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4],
                                 )
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=order_param[5],
                                 price=order_param[6],
                                 side=order_param[7],
                                 trader=order_param[8],
                                 tforce=order_param[9],
                                 )
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=order_param[10],
                                 price=order_param[11],
                                 side=order_param[12],
                                 trader=order_param[13],
                                 tforce=order_param[14],
                                 )
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=order_param[15],
                                 price=order_param[16],
                                 side=order_param[17],
                                 trader=order_param[18],
                                 tforce=order_param[19],
                                 )
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=order_param[20],
                                 price=order_param[21],
                                 side=order_param[22],
                                 trader=order_param[23],
                                 tforce=order_param[24],
                                 )
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=order_param[25],
                                 price=order_param[26],
                                 side=order_param[27],
                                 trader=order_param[28],
                                 tforce=order_param[29],
                                 expireInSecs=120,
                                 )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=traders[-1])
    time.sleep(6)
    jsons = ordersMod.GetOrdersByParty(context, traders[-1])
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
                jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
        ), "Order Id not Cancelled: {}".format(jsons["orders"][i]["id"])


@pytest.mark.parametrize(
    "order_param",
    (
            [
                [
                    20,
                    10,
                    "Buy",
                    traders[-3],
                    "GFN",
                    25,
                    10,
                    "Buy",
                    traders[-3],
                    "GTC",
                    30,
                    12,
                    "Buy",
                    traders[-3],
                    "GTC",
                    35,
                    12,
                    "Buy",
                    traders[-3],
                    "GFN",
                    2,
                    "Buy",
                    traders[-3],
                    "GTC",
                    "bestBidPrice",
                    -5,
                ]
            ]
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelAllPartyMultiMarkets(
        context,
        order_param,

):
    """
    Parties submits number of Active orders.
    Party cancels all of the orders for the Market.
    """
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    marketsTrading.EndLiqMonAuct(context, context["MrktID_1_Enacted"], traders)
    ordersMod.limit_order_submit(context,
                                 market=context["MrktID_1_Enacted"],
                                 size=order_param[0],
                                 price=order_param[1],
                                 side=order_param[2],
                                 trader=order_param[3],
                                 tforce=order_param[4],
                                 )
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=order_param[5],
                                 price=order_param[6],
                                 side=order_param[7],
                                 trader=order_param[8],
                                 tforce=order_param[9],
                                 )
    # marketsTrading.EndLiqMonAuct(context,context["MarketID"], traders)
    # marketsTrading.EndLiqMonAuct(context,context["MrktID_1_Enacted"] traders)
    ordersMod.limit_order_submit(context,
                                 market=context["MrktID_1_Enacted"],
                                 size=order_param[10],
                                 price=order_param[11],
                                 side=order_param[12],
                                 trader=order_param[13],
                                 tforce=order_param[14],
                                 )
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=order_param[15],
                                 price=order_param[16],
                                 side=order_param[17],
                                 trader=order_param[18],
                                 tforce=order_param[19],
                                 )
    ordersMod.pegged_order_submit(context,
                                  market=context["MarketID"],
                                  size=order_param[20],
                                  side=order_param[21],
                                  trader=order_param[22],
                                  tforce=order_param[23],
                                  pegRef=order_param[24],
                                  pegOffset=order_param[25],
                                  )
    ordersMod.cancel_order(context, trader=traders[-3])
    time.sleep(6)
    jsons = ordersMod.GetOrdersByParty(context, traders[-3])
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
                jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
        ), jsons["orders"][i]["id"]


@pytest.mark.parametrize(
    "order_param",
    (
            [2, "Buy", traders[3], "GTC", "midPrice", 500, "staticMidPrice"],
            [6, "Buy", traders[4], "GTC", "bestBidPrice", 20, "bestStaticBidPrice"],
            [2, "Sell", traders[5], "GTT", "bestOfferPrice", 3000, "bestStaticOfferPrice"],
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelActivePeggedOrder(
        context,
        order_param,

):
    """
    Trader submits Pegged order.
    Orders are Active.
    Trader cancels all the orders.
    """

    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.limit_order_submit(context,
                                         market=context["MarketID"],
                                         size=20,
                                         price=1000 + order_param[5],
                                         side=order_param[1],
                                         trader=context["traders"][1],
                                         tforce="GTC",
                                         )
        ordersMod.limit_order_submit(context,
                                     market=context["MarketID"],
                                     size=20,
                                     price=1000 - order_param[5],
                                     side="Sell",
                                     trader=context["traders"][2],
                                     tforce="GTC",
                                     )
        time.sleep(2)
    oref, oid = ordersMod.pegged_order_submit(context,
                                              market=context["MarketID"],
                                              size=order_param[0],
                                              side=order_param[1],
                                              trader=order_param[2],
                                              tforce=order_param[3],
                                              pegRef=order_param[4],
                                              pegOffset=order_param[5],
                                              expireInSecs=expireAt,
                                              )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=order_param[2],
                                                  size=order_param[0],
                                                  status="Active",
                                                  ordRef=oref,
                                                  tforce=order_param[3],
                                                  ordtype="Limit",
                                                  pegOrdRef=order_param[4],
                                                  pegOrdOff=order_param[5],
                                                  )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=order_param[2], orderId=ordId)
    ordersMod.find_and_verify_order_event(context,
                                          market=context["MarketID"],
                                          trader=order_param[2],
                                          size=order_param[0],
                                          status="Cancelled",
                                          remaining=order_param[0],
                                          ordRef=oref,
                                          tforce=order_param[3],
                                          ordtype="Limit",
                                          )


@pytest.mark.parametrize(
    "order_param",
    (
            [2, "Buy", traders[3], "GTC", "midPrice", 250000],
            [6, "Buy", traders[4], "GTC", "bestBidPrice", 20000],
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelParkedPeggedOrder(
        context,
        order_param,
):
    """
    Trader submits bestBid/Offer/mid Price Pegged orders.
    Orders are Parked.
    Trader cancels the orders
    """

    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60

    oref, oid = ordersMod.pegged_order_submit(context,
                                              market=context["MarketID"],
                                              size=order_param[0],
                                              side=order_param[1],
                                              trader=order_param[2],
                                              tforce=order_param[3],
                                              pegRef=order_param[4],
                                              pegOffset=order_param[5],
                                              expireInSecs=expireAt,
                                              )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=order_param[2],
                                                  size=order_param[0],
                                                  price=0,
                                                  side=order_param[1],
                                                  status="Parked",
                                                  ordRef=oref,
                                                  tforce=order_param[3],
                                                  ordtype="Limit",
                                                  pegOrdRef=order_param[4],
                                                  pegOrdOff=order_param[5],
                                                  )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=order_param[2], orderId=ordId)
    ordersMod.find_and_verify_order_event(context,
                                          market=context["MarketID"],
                                          trader=order_param[2],
                                          size=order_param[0],
                                          side=order_param[1],
                                          price=0,
                                          status="Cancelled",
                                          remaining=order_param[0],
                                          ordRef=oref,
                                          tforce="GTC",
                                          ordtype="Limit",
                                          )


@pytest.mark.parametrize("order_param", [["IOC"], ["FOK"]], indirect=True)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelRejectMarketOrd_InsufficientFees(
        context,
        order_param,

):
    """
    User submits a Market order but doesn't have
    sufficient funds for the fees.
    Order status is set to Rejected.
    User tries to cancel the Rejected order and fails.
    """
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=5,
                                 price=10,
                                 side="Buy",
                                 trader=context["traders"][1],
                                 tforce="GFN",
                                 )
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=200,
                                 price=10,
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GFN",
                                 )
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,
                                                       market=context["MarketID"],
                                                       size=300,
                                                       price=100,
                                                       side="Buy",
                                                       trader=context["traders"][0],
                                                       tforce="GTT",
                                                       expireInSecs=120,
                                                       )
    assert (
            ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=context["traders"][0],
                                                  size=300,
                                                  price=100,
                                                  status="Active",
                                                  ordRef=ord_ref_1,
                                                  tforce="GTT",
                                                  ordtype="Limit",
                                                  )
            is not None
    )

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    astsMod.deposit_asset(context,
                          trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=578
                          )
    ord_ref_1 = ordersMod.market_order_submit(context,
                                              market=context["MarketID"],
                                              size=19,
                                              side="Sell",
                                              trader=ruser,
                                              tforce=order_param[0],
                                              )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=ruser,
                                                  size=19,
                                                  price=0,
                                                  side="Sell",
                                                  status="Rejected",
                                                  ordRef=ord_ref_1,
                                                  tforce=order_param[0],
                                                  ordtype="Market",
                                                  reason="InsufficientFeeFunds",
                                                  )
    time.sleep(3)
    ordersMod.cancel_order(context, market=context["MarketID"], trader=ruser, orderId=ordId)
    ordersMod.limit_order_submit(context,
                                 market=context["MarketID"],
                                 size=20,
                                 price=100,
                                 side="Sell",
                                 trader=context["traders"][2],
                                 tforce="GTT",
                                 expireInSecs=120,
                                 )
    order = ordersMod.Get_Order_ById(ordId)
    ordersMod.Verify_Order(context,
                           order,
                           id=ordId,
                           marketId=context["MarketID"],
                           partyId=pubKey,
                           size="19",
                           price="0",
                           remaining="19",
                           tif=order_param[0],
                           status="Rejected",
                           side="Sell",
                           kind="Market",
                           )


@pytest.mark.parametrize(
    "order_param",
    [
        (
                1,
                "Buy",
                traders[-3],
                "GTC",
                "bestBidPrice",
                -20,
                "bestStaticBidPrice",
                1,
                "Sell",
                traders[-3],
                "GTC",
                "bestOfferPrice",
                10,
                "bestStaticOfferPrice",
        ),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelMultiParkedPeggedForTrader(
        context,
        order_param,

):
    """
    Cancel large number of Pegged Parked orders
    for a specific trader on a single market.
    """
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    for i in range(0, 10):
        oref, oid = ordersMod.pegged_order_submit(context,
                                                  market=context["MarketID"],
                                                  size=order_param[7],
                                                  side=order_param[8],
                                                  trader=order_param[9],
                                                  tforce=order_param[10],
                                                  pegRef=order_param[11],
                                                  pegOffset=order_param[12],
                                                  )
        assert (
                ordersMod.find_and_verify_order_event(context,
                                                      market=context["MarketID"],
                                                      trader=order_param[9],
                                                      size=order_param[7],
                                                      side=order_param[8],
                                                      ordRef=oref,
                                                      tforce=order_param[10],
                                                      ordtype="Limit",
                                                      )
                is not None
        )
    ordersMod.cancel_order(context, trader=traders[-3])
    time.sleep(6)
    jsons = ordersMod.GetOrdersByParty(context, traders[-3])
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
                jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
                or jsons["orders"][i]["status"]
                == conftest.statusDict.get("Stopped")["Name"]
        ), f"Order: {jsons['orders'][i]}"  # noqa E131


@pytest.mark.parametrize(
    "order_param",
    [
        (
                1,
                "Buy",
                traders[-3],
                "GTC",
                "bestBidPrice",
                -20,
                "bestStaticBidPrice",
                1,
                "Sell",
                traders[-3],
                "GTC",
                "bestOfferPrice",
                10,
                "bestStaticOfferPrice",
        ),
    ],
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelMultiActivePeggedForTrader(
        context,
        order_param,
):
    """
    Cancel large number of Active Pegged orders for a
    specific trader.
    """
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6]))
    print(ref)
    if ref < 200:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.limit_order_submit(context,
                                         market=context["MarketID"],
                                         size=20,
                                         price=1000 + order_param[5],
                                         side=order_param[1],
                                         trader=context["traders"][1],
                                         tforce="GTC",
                                         )
        ordersMod.limit_order_submit(context,
                                     market=context["MarketID"],
                                     size=20,
                                     price=1000 - order_param[5],
                                     side="Sell",
                                     trader=context["traders"][2],
                                     tforce="GTC",
                                     )
        time.sleep(2)
    for i in range(0, 2):
        oref, oid = ordersMod.pegged_order_submit(context,
                                                  market=context["MarketID"],
                                                  size=order_param[0],
                                                  side=order_param[1],
                                                  trader=order_param[2],
                                                  tforce=order_param[3],
                                                  pegRef=order_param[4],
                                                  pegOffset=order_param[5],
                                                  )
        ordersMod.find_and_verify_order_event(context,
                                              market=context["MarketID"],
                                              trader=order_param[2],
                                              size=order_param[0],
                                              side=order_param[1],
                                              status="Active",
                                              ordRef=oref,
                                              tforce=order_param[3],
                                              ordtype="Limit",
                                              )
        oref, oid = ordersMod.pegged_order_submit(context,
                                                  market=context["MarketID"],
                                                  size=order_param[7],
                                                  side=order_param[8],
                                                  trader=order_param[9],
                                                  tforce=order_param[10],
                                                  pegRef=order_param[11],
                                                  pegOffset=order_param[12],
                                                  )
        ordersMod.find_and_verify_order_event(context,
                                              market=context["MarketID"],
                                              trader=order_param[9],
                                              size=order_param[7],
                                              side=order_param[8],
                                              status="Active",
                                              ordRef=oref,
                                              tforce=order_param[10],
                                              ordtype="Limit",
                                              )
    ordersMod.cancel_order(context, trader=traders[-3])
    time.sleep(6)
    jsons = ordersMod.GetOrdersByParty(context, traders[-3])
    if not jsons["orders"]:
        assert False, "Expected orders but got none"
    for i in range(0, len(jsons["orders"])):
        assert (
                jsons["orders"][i]["status"] == conftest.statusDict.get("Cancelled")["Name"]
                or jsons["orders"][i]["status"]
                == conftest.statusDict.get("Stopped")["Name"]
        ), jsons["orders"][i]


@pytest.mark.parametrize(
    "order_param",
    (
            [
                20,
                "Sell",
                traders[0],
                "GTC",
                "bestOfferPrice",
                3000,
                "bestStaticOfferPrice",
                "Active",
            ],
            [
                20,
                "Buy",
                traders[1],
                "GTC",
                "bestBidPrice",
                -980,
                "bestStaticBidPrice",
                "Parked",
            ],
    ),
    indirect=True,
)
@pytest.mark.skip(reason="allow bvt to run")
def test_CancelCancelledPegged(
        context,
        order_param,
):
    """
    Cancelled Active/Parked Pegged order is cancelled for the second time.
    """
    ref = marketsTrading.get_market_data(context["MarketID"], marketData=order_param[6])
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            ordersMod.limit_order_submit(context,
                                         market=context["MarketID"],
                                         size=20,
                                         price=1000 + order_param[5],
                                         side=order_param[1],
                                         trader=context["traders"][1],
                                         tforce="GTC",
                                         )
        ordersMod.limit_order_submit(context,
                                     market=context["MarketID"],
                                     size=20,
                                     price=6000 - order_param[5],
                                     side="Sell",
                                     trader=context["traders"][2],
                                     tforce="GTC",
                                     )
        time.sleep(2)
        # ref = int(marketsTrading.get_market_data(context["MarketID"],
        #                         marketData=order_param[6]))
    # expectedPrice = int(ref) + order_param[5]
    oref, oid = ordersMod.pegged_order_submit(context,
                                              market=context["MarketID"],
                                              size=order_param[0],
                                              side=order_param[1],
                                              trader=order_param[2],
                                              tforce=order_param[3],
                                              pegRef=order_param[4],
                                              pegOffset=order_param[5],
                                              )
    ordId = ordersMod.find_and_verify_order_event(context,
                                                  market=context["MarketID"],
                                                  trader=order_param[2],
                                                  size=order_param[0],
                                                  side=order_param[1],
                                                  # price=expectedPrice,
                                                  status=order_param[7],
                                                  ordRef=oref,
                                                  tforce=order_param[3],
                                                  ordtype="Limit",
                                                  )
    time.sleep(2)
    ordersMod.cancel_order(context, market=context["MarketID"], trader=order_param[2], orderId=ordId)
    assert ordersMod.find_and_verify_order_event(context,
                                                 market=context["MarketID"],
                                                 trader=order_param[2],
                                                 size=order_param[0],
                                                 status="Cancelled",
                                                 remaining=order_param[0],
                                                 ordRef=oref,
                                                 tforce=order_param[3],
                                                 ordtype="Limit",
                                                 )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=order_param[2], orderId=ordId)
    time.sleep(3)
    response = ordersMod.Get_Order_ById(ordId)
    assert response.get("status") == conftest.statusDict["Cancelled"]["Name"]


@pytest.mark.skip(reason="allow bvt to run")
def test_CancelPartyMarketNoOrders(
        context
):
    """
    Party cancels all of the orders for the Market
    on which it doesn't have any orders.
    """

    ordersMod.cancel_order(context, market=context["MrktID_1_Enacted"], trader=traders[-1])
    time.sleep(4)
    morders = marketsTrading.GetOrdersByMarket(context["pytest.MrktID_1_Enacted"])
    pk = context["pubkeys"][traders[-1]]
    for i in range(len(morders["orders"])):
        assert (
            not morders["orders"][i]["partyId"] == context["pubkeys"][traders[-1]]
        ), (
            f"Not expected but "
            f"found order:"
            f"{morders['orders'][i]} "
            f"for party:"
            f" {pk}"
        )  # noqa E131

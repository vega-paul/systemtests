import json

import pytest
from google.protobuf.json_format import MessageToJson, MessageToDict
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import Market
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.networkMod.networkMod import get_network_param
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import limit_order_submit
from modules.utils import utils
from modules.utils.utils import wait_for_epoch
from modules.walletMod import walletsMod
from settings import *
from tests import conftest
from data_node.api.v2 import trading_data_pb2 as trd_v2
from modules.apiMod.apiMod import get_api

api = get_api()

global mdstream


@pytest.fixture(autouse=True, scope="module")
def setup_margins(context):
    marketsTrading.traders(context, count=5, deposit=True, trader_type="traders")


def test_NoMarginAcctsIfNoOrders(context):
    """
    Tests that the newly created accounts do not
    have Margin accounts if no orders.
    """
    for pubKey in context["pubkeys"]:
        accounts = accountsMod.list_accounts(party_id=pubKey)
        assert len(accounts) > 0

        for account in accounts:
            account = MessageToDict(account, including_default_value_fields=True)
            assert account["owner"] == pubKey
            assert "asset" in account
            assert "type" in account
            assert (
                account["type"] != conftest.accTypeDict.get("Margin")["Name"]
            ), "There should be no Margin account if no orders placed"


def test_MarginLevels(context):
    """
    Tests that margin levels are empty for the
    newly created accounts if no orders.
    """
    for pubKey in context["pubkeys"]:
        request = trd_v2.ListMarginLevelsRequest(party_id=pubKey)
        response = api.grpc_stub_trd_data_v2.ListMarginLevels(request)
        if response:
            jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
            assert jsons["marginLevels"]["edges"] == []
        else:
            assert False


def test_ReleaseMarginOnZeroPosSubmit(context):
    """
    Trader has position of +20.
    Trader Submits an order which trades and brings the
    position to 0.
    Margin acc balance should be 0.
    """
    ordersMod.submit_price_orders_volume(context, context["MarketID"], bestBid=1, bestAsk=2000000)

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=100000000)

    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=1410000,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        confirm_order=True,
    )

    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=1410000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )

    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        side="Sell",
        trader=ruser,
        price=1410000,
        tforce="GTC",
        confirm_order=True,
    )

    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=1410000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
        confirm_order=True,
    )
    accountsMod.WaitUpdatePartyAccountBal(context, party=ruser, accType="Margin", assetId=context["AssetID"], expbal=0)
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="General", assetId=context["AssetID"], expbal=100011280
    )
    assert marketsTrading.GetPartyPosition(context, trader=ruser, posFld="openVolume") == "0"


def test_ReleaseMarginOnZeroPosAmend(context):
    """
    Trader has position of +20.
    Trader Amends an order which trades and brings the
    position to 0.
    Margin acc balance should be 0.
    """

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=100000000)

    ord_ref_1, id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=19,
        price=25,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        confirm_order=True,
    )
    oref, id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=19,
        price=25,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
        confirm_order=True,
    )
    oref, ord_id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=19,
        side="Sell",
        trader=ruser,
        price=300,
        tforce="GTC",
        confirm_order=True,
    )
    oref, id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=19,
        price=200,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
        confirm_order=True,
    )
    ordersMod.amend_order(context, market=context["MarketID"], trader=ruser, orderId=ord_id, price=200)
    ordersMod.submit_price_orders_volume(context, context["MarketID"])

    ppos = int(marketsTrading.GetPartyPosition(context, trader=ruser, posFld="openVolume"))
    i = 0
    while ppos != 0:
        i += 1
        ppos = int(marketsTrading.GetPartyPosition(context, trader=ruser, posFld="openVolume"))
        if i > 15:
            assert False, f"Position: {ppos}, Exp: 0"
    accountsMod.WaitUpdatePartyAccountBal(context, party=ruser, accType="Margin", assetId=context["AssetID"], expbal=0)


def test_MarginCheckFailOnExistingPos(context):
    """
    Trader has position.
    Trader Submits an order which fails due to
    margin check failure.
    Margin acc balance remain the same.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    print(pubKey)
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=10000000)

    ebus_ord = utils.scan_events(grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15)

    ord_ref_1, id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=141000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        confirm_order=True,
    )

    oref, id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=141000,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
        confirm_order=True,
    )

    maccbal = int(accountsMod.GetPartyAccountBal(context, context, ruser, "Margin", context["AssetID"]))
    gaccbal = int(accountsMod.GetPartyAccountBal(context, context, ruser, "General", context["AssetID"]))

    oref, id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10000000,
        side="Sell",
        trader=ruser,
        price=141000000,
        tforce="GTC",
        confirm_order=True,
    )
    # assert accountsMod.GetSubStreamAcc(accs, context["AssetID"], 'Margin', 0), \
    #     "Margin acc bal not set to 0"
    # #time.sleep(2)
    # ov = marketsTrading.GetPartyPosition(context,trader=ruser, posFld='openVolume')
    # print(ov)
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="Margin", assetId=context["AssetID"], expbal=maccbal
    )
    accountsMod.WaitUpdatePartyAccountBal(
        context, party=ruser, accType="General", assetId=context["AssetID"], expbal=gaccbal
    )


def test_MarginLev_PartFillGTC(context):
    """
    Tests that on PartiallyFilled(Active) order
    margin is being recalculated.
    """
    # EndAuctionBidAsk(context["MrktID_Enacted"], traders)
    # mlevs = await asyncio.get_event_loop().run_in_executor(
    #     _executor,
    #     conftest.marginlevs_sub,
    #     context["MrktID_Enacted"],
    #     pytest.pubkeys[traders[3]],
    #     grpc_stub_trd_data,
    # )

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    print(pubKey)
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=1000)

    ord_ref_1, id = ordersMod.limit_order_submit(
        context,
        market=context["MrktID_Enacted"],
        size=4,
        price=100000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        confirm_order=True,
    )

    maccbal_bef = int(accountsMod.GetPartyAccountBal(context, context, ruser, "Margin", context["AssetID"]))
    gaccbal_bef = int(accountsMod.GetPartyAccountBal(context, context, ruser, "General", context["AssetID"]))

    ref, id = ordersMod.limit_order_submit(
        context,
        market=context["MrktID_Enacted"],
        size=3,
        price=100000,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        confirm_order=True,
    )

    maccbal_aft = int(accountsMod.GetPartyAccountBal(context, context, ruser, "Margin", context["AssetID"]))
    gaccbal_aft = int(accountsMod.GetPartyAccountBal(context, context, ruser, "General", context["AssetID"]))
    marketsTrading.assert_market_price(context["MrktID_Enacted"], "markPrice", "100000")


def test_RemainOne_PartFill_IOC(context):
    """
    Tests that on PartiallyFilled IOC order
    margin is being recalculated.
    """
    mlevs = conftest.marginlevs_sub(market=context["MrktID_Enacted"], pubKey=conftest.pubkeys[traders[6]])

    ord_ref, ord_id = ordersMod.market_order_submit(
        context,
        market=context["MrktID_Enacted"],
        size=500,
        side="Sell",
        trader=traders[6],
        tforce="IOC",
    )

    marketsTrading.CheckSubMarginLevels(
        mlevs,
        asset=context["AssetID"],
        maintMargin=3199997,
        initMargin=3839996,
        searchLev=3519996,
        collRelLev=4479995,
    )
    # time.sleep(2)
    # assert GetPartyAccountBal(context,traders[6], 'Margin',
    #


def test_ReleaseMarginWashGTC(context):
    """
    Trader submits both Buy and Sell order
    which create a Wash Trade.
    Second Sell order is Stopped.
    Trader cancels Buy order and margin is released.
    """

    margin_before = accountsMod.GetPartyAccountBal(context, traders[7], "Margin", context["AssetID"])
    margin_before = margin_before or 0

    ord_to_cancel, id_to_cancel = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=38,
        side="Buy",
        trader=context["traders"][7],
        tforce="GTC",
        confirm_order=True,
    )
    ord_ref_2, id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=38,
        side="Sell",
        trader=context["traders"][7],
        tforce="GTT",
        expireInSecs=120,
        confirm_order=True,
    )
    order = ordersMod.Get_Order_ByRef(ord_ref_2)
    ordersMod.Verify_Order(
        context,
        order,
        marketId=context["MarketID"],
        partyId=traders[7],
        size="10",
        price="38",
        remaining="10",
        tif="GTT",
        status="Stopped",
        side="Sell",
        reason="SelfTrading",
        kind="Limit",
    )

    # pre_cancel_margin = accountsMod.GetPartyAccountBal(context,traders[7], "Margin", context["AssetID"])

    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][7], orderId=id_to_cancel)

    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            size=10,
            price=38,
            side="Buy",
            status="Cancelled",
            trader=context["traders"][7],
            tforce="GTC",
            ordRef=ord_to_cancel,
        )
        is not None
    )
    assert accountsMod.GetPartyAccountBal(context, traders[7], "Margin", context["AssetID"]) == margin_before


def test_MultiMarketTradeMargin(context):
    """
    Tests that margin is correctly updated when
    trader is trading across different markets.
    """
    marketsTrading.EndLiqMonAuct(context, context["MarketID"], traders)
    marketsTrading.EndLiqMonAuct(context, context["MrktID_1_Enacted"], traders)

    mlevs_1 = conftest.marginlevs_sub(market=context["MrktID_1_Enacted"], pubKey=context["pubkeys"][traders[8]])

    ebus_ord = utils.scan_events(grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15)

    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=4,
        price=1000,
        side="Buy",
        trader=context["traders"][8],
        tforce="GTC",
    )

    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][8],
            size=4,
            price=1000,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
            ebusOrdList=ordEvts,
        )
        is not None
    )

    ebus_ord = utils.scan_events(grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15)

    ord_ref_2 = ordersMod.limit_order_submit(
        context,
        market=context["MrktID_1_Enacted"],
        size=1,
        price=1300000,
        side="Sell",
        trader=context["traders"][8],
        tforce="GTC",
    )

    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MrktID_1_Enacted"],
            trader=context["traders"][8],
            side="Sell",
            size=1,
            price=1300000,
            status="Active",
            ordRef=ord_ref_2,
            tforce="GTC",
            remaining=1,
            ordtype="Limit",
            ebusOrdList=ordEvts,
        )
        is not None
    )
    # time.sleep(2)
    # AssertMarkPrice(context["MarketID"], '100000')
    # marketTrading.CheckSubMarginLevels(mlevs, asset=context["AssetID"],
    #                      maintMargin=43,
    #                      initMargin=51,
    #                      searchLev=47,
    #                      collRelLev=60)
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=4,
        price=1000,
        side="Sell",
        trader=context["traders"][6],
        tforce="GTC",
    )
    assert marketsTrading.CheckSubMarginLevels(
        mlevs_1,
        asset=context["AssetID"],
        maintMargin=43,
        initMargin=51,
        searchLev=47,
        collRelLev=60,
    )


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2531")
@pytest.mark.full
@pytest.mark.smoke
def test_StoppedFOK_NonMatch(context, market, traders):
    """
    User submits FOK Market order which is not matched
    immediately. Order is Stopped. 0068-MATC-008
    """

    # need to ensure this markey order is not matching against anything on the book
    logging.info("Step1. Submit Market FOK order")
    ord_ref, ord_id = ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=100,
        side="Buy",
        trader=traders[0],
        tforce="FOK",
        confirm_order=False,  # We'll check it explicitly for this test.
    )
    marketsTrading.market_check(context["MarketID"])

    logging.info("Step2. Order doesn't Fills and it's Stopped")
    ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=traders[0],
        ordRef=ord_ref,
        size=100,
        status="Stopped",
        tforce="FOK",
        ordtype="Market",
    )
    logging.info("Step3. Submit a market order which should be matched")
    ordersMod.reset_market(context, market=context["MarketID"])

    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=50,
        side="Sell",
        price=999,
        trader=traders[1],
        tforce="GTC",  # We'll check it explicitly for this test.
    )
    ord_ref, ord_id = ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=50,
        side="Buy",
        trader=traders[0],
        tforce="FOK",
        confirm_order=False,  # We'll check it explicitly for this test.
    )
    ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=traders[0],
        ordRef=ord_ref,
        size=50,
        status="Filled",
        tforce="FOK",
        ordtype="Market",
    )


def test_RejectedFOK_MarginCheckFail(context):
    """
    User submits FOK Market order which is too big in size.
    Margin check fails and order is Rejected.
    """

    ord_ref, ord_id = ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=2500000000,
        side="Buy",
        trader=context["traders"][0],
        tforce="FOK",
    )

    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][0],
            ordRef=ord_ref,
            size=2500000000,
            status="Rejected",
            tforce="FOK",
            ordtype="Market",
            reason="MarginCheckFailed",
        )
        is not None
    )


def test_FilledFOKOrder(context):
    """
    User submits FOK Market order which is matched
    immediately. Order is Filled.
    Trader position is updated and markPrice.
    """
    global mdstream
    mlevs = conftest.marginlevs_sub(market=context["MarketID"], pubKey=context["pubkeys"][traders[5]])
    pos_sub_1 = conftest.party_positions_sub(pubKey=context["pubkeys"][traders[5]])

    ref, id = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        price=10000,
        side="Buy",
        trader=context["traders"][5],
        tforce="GTC",
        confirm_order=True,
    )
    marketsTrading.CheckSubMarginLevels(mlevs, asset=context["AssetID"], initMargin=31578)
    ord_ref, ord_id = ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        side="Sell",
        trader=context["traders"][2],
        tforce="FOK",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][2],
            ordRef=ord_ref,
            size=5,
            status="Filled",
            tforce="FOK",
            ordtype="Market",
        )
        is not None
    )
    marketsTrading.AssertPositions(
        context,
        pos_sub_1,
        partyId=traders[5],
        openVol=5,
        avgEntryPrc=10000,
    )
    # CheckMrktDataStream(mdstream, markPrice=100, openInt=9)


def test_StoppedIOC_NonMatch(context):
    """
    User submits IOC Market order which is not matched
    by another order. Order is Stopped.
    """
    mpriceBef = int(marketsTrading.get_market_data(context["MarketID"], marketData="markPrice"))

    ord_ref, ord_id = ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=100,
        side="Sell",
        trader=context["traders"][2],
        tforce="IOC",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][2],
            ordRef=ord_ref,
            size=100,
            status="Stopped",
            tforce="IOC",
            ordtype="Market",
        )
        is not None
    )
    mpriceAft = int(marketsTrading.get_market_data(context["MarketID"], marketData="markPrice"))
    assert mpriceBef == mpriceAft, "markPrice"
    marketsTrading.assert_market_price(context["MarketID"], "markPrice", "10000")


def test_IOC_PartialFill(context):
    """
    User submits IOC Market order which is partially matched
    by another order. Order is Partially filled.
    markPrice is updated.
    """
    marketsTrading.EndLiqMonAuct(context["MrktID_Enacted"], traders)
    mpriceBef = int(marketsTrading.get_market_data(context["MarketID"], marketData="markPrice"))
    bestAsk = int(marketsTrading.get_market_data(context["MarketID"])["marketData"]["bestOfferPrice"])

    astsMod.deposit_asset(
        context,
        trader_id=traders[3],
        pubKey=context["pubkeys"][traders[3]],
        asset_id=context["AssetID"],
        amount=100000000,
    )
    astsMod.deposit_asset(
        context,
        trader_id=traders[4],
        pubKey=context["pubkeys"][traders[4]],
        asset_id=context["AssetID"],
        amount=10000000000,
    )
    reset_ord = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=100,
        price=bestAsk - 1,
        side="Sell",
        trader=context["traders"][7],
        tforce="GTC",
        confirm_order=True,
    )

    ord_ref1 = ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=300,
        side="Sell",
        trader=context["traders"][3],
        tforce="IOC",
    )

    ord_ref2 = ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=100,
        side="Buy",
        trader=context["traders"][4],
        tforce="IOC",
    )

    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][3],
            ordRef=ord_ref1,
            size=300,
            remaining=200,
            status="PartiallyFilled",
            tforce="IOC",
            ordtype="Market",
            ebusOrdList=ordEvts,
        )
        is not None
    )
    mpriceAft = int(marketsTrading.get_market_data(context["MarketID"], marketData="markPrice"))
    assert mpriceBef != mpriceAft, "markPrice"

    # conftest.orders[traders[1]].append(ord_ref)
    # AssertMarkPrice(context["MarketID"], '100')


def test_RejectedIOC_MarginCheckFail(
    CheckMarketData,
    find_and_verify_order_event,
    market_order_submit,
    get_market_data,
    EndAuctionBidAsk,
    grpc_stub_trd_data,
    EBusGetAllEvents,
):
    """
    User submits IOC Market order which is Rejected
    as it fails Margin check. markPrice is not updated.
    """
    ordersMod.submit_price_orders_volume(context, context["MarketID"])
    marketsTrading.CheckMarketData(marketId=context["MarketID"], state="Continuous")
    mpriceBef = int(marketsTrading.get_market_data(context["MarketID"], marketData="markPrice"))

    ebus_ord = utils.scan_events(grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15)

    ord_ref, ord_id = ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=100000000000,
        side="Buy",
        trader=context["traders"][1],
        tforce="IOC",
    )

    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            ordRef=ord_ref,
            size=100000000000,
            status="Rejected",
            tforce="IOC",
            ordtype="Market",
            reason="MarginCheckFailed",
            ebusOrdList=ordEvts,
        )
        is not None
    )
    mpriceAft = int(marketsTrading.get_market_data(context["MarketID"], marketData="markPrice"))
    assert mpriceBef == mpriceAft, "markPrice"


def test_InsuffMarginUnParkedPegged(
    limit_order_submit,
    pegged_order_submit,
    find_and_verify_order_event,
    get_market_data,
    GetPartyAccountBal,
    market_order_submit,
    grpc_stub_trd_data,
    DepositAsset,
    wallet_create_auth,
    cancel_order,
    Verify_Order,
    EBusGetAllEvents,
):
    """
    Trader submits both Buy and Sell Pegged orders.
    Orders are Parked and no margin is taken.
    Another set of orders are placed and orders become Active.
    User does not have sufficient funds for the margin.
    """

    bestAsk = int(marketsTrading.get_market_data(context["MarketID"])["marketData"]["bestOfferPrice"])

    ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        side="Buy",
        trader=context["traders"][2],
        tforce="IOC",
    )
    ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        side="Sell",
        trader=context["traders"][1],
        tforce="IOC",
    )

    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    print(pubKey)
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=1000)

    ebus_ord = utils.scan_events(grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15)

    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=20000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=-10,
    )

    oref2 = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=20000,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        pegRef="bestOfferPrice",
        pegOffset=10,
    )

    orders = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=ruser,
            size=20000,
            status="Parked",
            ordRef=oref,
            tforce="GTC",
            ordtype="Limit",
            pegOrdRef="bestBidPrice",
            pegOrdOff=-10,
            ebusOrdList=orders,
        )
        is not None
    )
    maccbal_bef = int(accountsMod.GetPartyAccountBal(context, context, ruser, "Margin", context["AssetID"]))
    gaccbal_bef = int(accountsMod.GetPartyAccountBal(context, context, ruser, "General", context["AssetID"]))

    ebus_ord = utils.scan_events(grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15)

    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        price=920000,
        side="Buy",
        trader=context["traders"][5],
        tforce="GTC",
    )

    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        side="Sell",
        price=930000,
        trader=context["traders"][0],
        tforce="GTC",
    )
    ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        side="Sell",
        trader=context["traders"][4],
        tforce="IOC",
    )

    orders = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=ruser,
        size=20000,
        price=919990,
        side="Buy",
        status="Rejected",
        ordRef=oref,
        tforce="GTC",
        ordtype="Limit",
        reason="MarginCheckFailed",
        pegOrdRef="bestBidPrice",
        pegOrdOff=-10,
        ebusOrdList=orders,
    )
    # #time.sleep(3)
    maccbal = int(accountsMod.GetPartyAccountBal(context, context, ruser, "Margin", context["AssetID"]))
    gaccbal = int(accountsMod.GetPartyAccountBal(context, context, ruser, "General", context["AssetID"]))
    assert maccbal_bef == maccbal, "Margin acc. bal. should be the same"
    assert gaccbal_bef == gaccbal, "General acc. bal. should be the same"


@pytest.mark.skip
def test_ActivePeggedMargin(context):
    """
    Margin is correctly updated on the Active Pegged
    order.
    """

    ruser_a = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_a, good_wallet_pass())
    astsMod.deposit_asset(context, trader_id=ruser_a, pubKey=pubKey, asset_id=context["AssetID"], amount=100000)

    evtBusTypeList = [conftest.busEventTypeDict.get("Order")["Val"]]
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=15)

    oref_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=6,
        price=1001,
        side="Buy",
        trader=ruser_a,
        tforce="GTT",
        expireInSecs=60,
    )
    orders = marketsTrading.EBusGetAllEvents(ebus)
    ordId = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=ruser_a,
        size=6,
        price=1001,
        side="Buy",
        status="Active",
        ordRef=oref_1,
        tforce="GTT",
        ordtype="Limit",
        ebusOrdList=orders,
    )
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    print(pubKey)
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=578)
    bal = accountsMod.GetPartyAccountBal(context, context, ruser, "General", context["AssetID"])
    print(bal)
    ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=3,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        pegRef="bestOfferPrice",
        pegOffset=1,
    )
    ruser_b = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser_b, good_wallet_pass())
    print(pubKey)
    astsMod.deposit_asset(context, trader_id=ruser_b, pubKey=pubKey, asset_id=context["AssetID"], amount=100000)
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=3,
        price=1002,
        side="Sell",
        trader=ruser_b,
        tforce="GTC",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=ruser_a,
        orderId=ordId,
        price=1002,
    )
    # time.sleep(2)
    maccbal = int(accountsMod.GetPartyAccountBal(context, context, ruser, "Margin", context["AssetID"]))
    print(maccbal)
    gaccbal = int(accountsMod.GetPartyAccountBal(context, context, ruser, "General", context["AssetID"]))
    print(gaccbal)

    # assert ordersMod.find_and_verify_order_event(context,market=context["MarketID"],
    #                           trader=ruser_a,
    #                           size=2,
    #                           price=1000,
    #                           side='Buy',
    #                           status='Active',
    #                           ordRef=ord_ref_1,
    #                           tforce='GTT',
    #                           ordtype='Limit'
    #                           ) is not None

    # ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(context,market=context["MarketID"],
    #                                size=19,
    #                                price=100, side='Sell',
    #                                trader=ruser,
    #                                tforce='GTT',
    #                                expireInSecs=120)
    # assert ordersMod.find_and_verify_order_event(context,market=context["MarketID"],
    #                           trader=ruser_a,
    #                           size=19,
    #                           price=100,
    #                           status='Rejected',
    #                           side='Sell',
    #                           ordRef=ord_ref_1,
    #                           tforce='GTT',
    #                           ordtype='Limit',
    #                           reason='InsufficientFeeFunds'
    #                           ) is not None


# @pytest.mark.marg
# def test_PartiallyFilledGFNMargin(find_and_verify_order_event,
#                                  limit_order_submit,
#                                  marketsTrading.AssertMarkPrice, GetMarkPrice):
#     """
#     User submits a GFN order.
#     Order is PartiallyFilled with another order.
#     """
#     logging.info("Step1. Submit Limit Order of type GFN")
#     ordersMod.limit_order_submit(context,market=context["MarketID"],
#                        size=1,
#                        price=215000,
#                        side='Buy',
#                        trader=context["traders"][3],
#                        tforce='GFN')
#     logging.info("Step2. Check order received on stream")
#     # assert ordersMod.find_and_verify_order_event(context,market=context["MarketID"],
#     #                           trader=context["traders"][1],
#     #                           size=5,
#     #                           price=11500,
#     #                           status='Active',
#     #                           ordRef=ord_ref,
#     #                           tforce='GFN',
#     #                           ordtype='Limit') is not None
#
#     ordersMod.limit_order_submit(context,market=context["MarketID"],
#                        size=1,
#                        price=220000,
#                        side='Sell',
#                        trader=context["traders"][4],
#                        tforce='GFN')
#     #time.sleep(2)


@pytest.mark.parametrize(
    "order_param",
    (
        [
            [2000000000000, "Buy", 9, "GTC", "bestBidPrice", "bestStaticBidPrice"],
            [
                4000000000,
                "Sell",
                9,
                "GTC",
                "bestOfferPrice",
                "bestStaticOfferPrice",
            ],
            [20000000, "Buy", 9, "GTC", "midPrice", "staticMidPrice"],
        ]
    ),
    indirect=True,
)
def test_MarginCheckFailOnActivePeggedOrder(
    limit_order_submit,
    pegged_order_submit,
    find_and_verify_order_event,
    get_market_data,
    grpc_stub_trd_data,
    order_param,
    EndAuctionBidAsk,
    EBusGetAllEvents,
):
    """
    Trader submits both bestBid/Offer and midPrice Pegged orders.
    Orders are Rejected as the margin check fails.
    """
    ordersMod.EndAuctionBidAsk(context, context["MarketID"])
    ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[5]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            addon = 5000
        elif order_param[4] == "bestOfferPrice":
            addon = -5000
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=20,
            price=100000 - addon,
            side=order_param[1],
            trader=context["traders"][1],
            tforce="GTC",
        )
        if order_param[4] == "midPrice":
            ordersMod.limit_order_submit(
                context,
                market=context["MarketID"],
                size=20,
                price=100000 + addon,
                side="Sell",
                trader=context["traders"][2],
                tforce="GTC",
            )

        # #time.sleep(3)
        ref = int(marketsTrading.get_market_data(context["MarketID"], marketData=order_param[5]))
        print(ref)
    if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
        pegOff = round(ref * (-0.5))
    elif order_param[4] == "bestOfferPrice":
        pegOff = round(ref * 0.5)

    evtBusTypeList = [conftest.busEventTypeDict.get("Order")["Val"]]
    ebus_ord = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=15)

    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=order_param[2],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=pegOff,
    )

    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)

    assert ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=order_param[2],
        size=order_param[0],
        status="Rejected",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        reason="MarginCheckFailed",
        pegOrdRef=order_param[4],
        pegOrdOff=pegOff,
        ebusOrdList=ordEvts,
    )


@pytest.mark.parametrize(
    "order_param",
    (
        [20, "Buy", 9, "GTC", "midPrice", -1200000],
        [60, "Buy", 9, "GTC", "bestBidPrice", -1200000],
    ),
    indirect=True,
)
def test_NoMarginOnParkedPeggedOrder(
    limit_order_submit,
    pegged_order_submit,
    find_and_verify_order_event,
    order_param,
    get_market_data,
    GetPartyAccountBal,
    cancel_order,
    Verify_Order,
    EndAuctionBidAsk,
    grpc_stub_trd_data,
    EBusGetAllEvents,
):
    """
    Trader submits bestBid/Offer/mid Price Pegged orders.
    Orders are Parked.
    There is no Margin being taken.
    """

    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    ordersMod.EndAuctionBidAsk(context, context["MarketID"])

    ebus_ord = utils.scan_events(grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15)

    oref, oid = ordersMod.pegged_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=order_param[2],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )

    ordEvts = marketsTrading.EBusGetAllEvents(ebus_ord)

    ordersMod.find_and_verify_order_event(
        context,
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
        ebusOrdList=ordEvts,
    )
    # time.sleep(3)
    assert accountsMod.GetPartyAccountBal(context, order_param[2], "Margin", context["AssetID"]) == "0"


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/2878")
def test_PosCloseNoCollateral(
    wallet_create_auth,
    grpc_stub_trd_data,
    DepositAsset,
    find_and_verify_order_event,
    GetPartyPosition,
    limit_order_submit,
    GetPartyAccountBal,
    market_order_submit,
):
    """
    Trader has position that he wants to close.
    Trader does not have sufficient funds in the margin
    or general account.
    Trader should be able to close the position.
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_wallet_pass())
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(context, trader_id=ruser, pubKey=pubKey, asset_id=context["AssetID"], amount=17000)
    ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=2500,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=ruser,
            size=10,
            price=2500,
            status="Active",
            ordRef=ord_ref_1,
            tforce="GTC",
            ordtype="Limit",
        )
        is not None
    )
    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=2500,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][1],
            size=10,
            price=2500,
            status="Filled",
            ordRef=oref,
            tforce="GTC",
            ordtype="Limit",
        )
        is not None
    )
    ov = int(marketsTrading.GetPartyPosition(context, trader=ruser, posFld="openVolume"))
    assert ov == 10, f"Expected Open Vol: {ov}"
    print(ov)
    # time.sleep(3)
    ord_ref_1 = ordersMod.market_order_submit(
        context, market=context["MarketID"], size=ov, side="Sell", trader=ruser, tforce="IOC"
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=ruser,
            size=ov,
            status="Filled",
            ordRef=ord_ref_1,
            tforce="IOC",
            ordtype="Market",
        )
        is not None
    )
    # time.sleep(2)
    ov = int(marketsTrading.GetPartyPosition(context, trader=ruser, posFld="openVolume"))
    assert ov == 0, f"Expected Open Vol: {ov}"


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2531")
@pytest.mark.full
def test_margin_fees_change(context, market):
    """
    Checks that the margin account of one trader is affected by changing price on a market.
    A future improvement of this test would check that the values are updated appropriately.
    """
    asset = context["AssetID"]

    # as we are asserting balances we need to have sterline parties so create new ones
    traders = marketsTrading.traders(context, count=4, deposit=True, new_trader_set=True, trader_type="margin_test")

    start_balances = accountsMod.get_balances([traders[0]], type="Margin", asset=asset, market=market)  # 1520))
    logging.info(f"Balance is {start_balances}")
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=market,
        size=10,
        price=960,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=market,
        size=10,
        price=960,
        side="Sell",
        trader=traders[1],
        tforce="GTC",
    )

    new_balance = accountsMod.wait_for_balance_not(
        start_balances[0], trader=traders[0], type="Margin", asset=asset, market=market
    )
    logging.info(f"Balance is {new_balance}")
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=market,
        size=10,
        price=930,
        side="Buy",
        trader=traders[2],
        tforce="GTC",
    )
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(
        context,
        market=market,
        size=10,
        price=930,
        side="Sell",
        trader=traders[3],
        tforce="GTC",
    )
    new_balance = accountsMod.wait_for_balance_not(
        new_balance, trader=traders[0], type="Margin", asset=asset, market=market, wait=10
    )
    logging.info(f"Balance is {new_balance}")


def get_item(response, path):
    for item in path:
        response = response[item]
    return response


@pytest.mark.parametrize(
    "risk_param_name, datanode_risk_path, new_value",
    [
        ("rmodp_sgm", ["tradableInstrument", "logNormalRiskModel", "params", "sigma"], 0.001),
        ("rmodp_mu", ["tradableInstrument", "logNormalRiskModel", "params", "mu"], 0.000001),
        ("rmod_tau", ["tradableInstrument", "logNormalRiskModel", "tau"], 0.00022815423226100844),
    ],
)
@pytest.mark.market_updates
@pytest.mark.full
def test_margins_recalculated_if_risk_factors_updated(context, risk_param_name, datanode_risk_path, new_value):
    """0010-MARG-001
    If risk factors have been updated, the margin levels for all market participants are recalculated.
    Verify that an enacted market change proposal that doubles the risk model
    volatility sigma leads to increased margin requirement for all parties. (0028-GOVE-035)
    """

    def get_item(response, path):
        for item in path:
            response = response[item]
        return response

    asset = context["AssetID"]

    # Get the Market
    context["valid_proposer_traders"] = [x[0] for x in context["valid_proposer"]]
    proposer = context["valid_proposer_traders"][0]
    market = Market(context, proposer)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    # using 2 traders so that to test for all market participants
    market_details = marketsTrading.get_market(marketId=market.id)

    # risk factor param that we will change in order to trigger margin level recalculation
    orig_risk_param = get_item(market_details, datanode_risk_path)
    traders = marketsTrading.traders(context, 20)

    tr1 = traders[0]
    tr2 = traders[1]

    # orders and trade to trigger first margin account balance
    order_profile_dict = [
        {"market": market.id, "size": 5, "price": 1000, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market.id, "size": 5, "price": 1000, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    orders = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.wait_for_trade(market.id, orders[0][1], orders[1][1])

    utils.pause_until_new_epoch()

    initial_margin_account_trader1 = accountsMod.get_balances([tr1], type="Margin", asset=asset, market=market.id)[0]
    initial_margin_account_trader2 = accountsMod.get_balances([tr2], type="Margin", asset=asset, market=market.id)[0]
    initial_general_account_trader1 = accountsMod.get_balances([tr1], type="General", asset=asset)[0]
    initial_general_account_trader2 = accountsMod.get_balances([tr2], type="General", asset=asset)[0]

    logging.info(f"Margin balance for initial {initial_margin_account_trader1=}")
    logging.info(f"Margin balance for initial {initial_margin_account_trader2=}")

    # update market and check new trigger is added
    updated_market = governMod.UpdateMarket(context, market.id, proposer, **{risk_param_name: new_value})
    updated_market.propose(proposer)
    marketsTrading.wait_for_market_details_update(market.id, datanode_risk_path, new_value)
    logging.info(f"Updated {risk_param_name}  - after risk factor update - {new_value=}")

    updated_margin_account_trader1 = accountsMod.wait_for_balance_not(
        initial_margin_account_trader1, tr1, type="Margin", asset=asset, market=market.id, wait=60
    )
    updated_margin_account_trader2 = accountsMod.wait_for_balance_not(
        initial_margin_account_trader2, tr2, type="Margin", asset=asset, market=market.id, wait=60
    )
    # ensure general account has been reduced
    reduced_general_account_trader1 = accountsMod.get_balances([tr1], type="General", asset=asset)[0]
    reduced_general_account_trader2 = accountsMod.get_balances([tr2], type="General", asset=asset)[0]

    logging.info(f"Margin balance for updated {updated_margin_account_trader1=}")
    logging.info(f"Margin balance for updated {updated_margin_account_trader2=}")

    assert (
        updated_margin_account_trader1 > initial_margin_account_trader1
    ), f"Failed to update margin levels for participant {tr1}"
    assert (
        updated_margin_account_trader2 > initial_margin_account_trader2
    ), f"Failed to update margin levels for participant {tr2}"
    assert (
        reduced_general_account_trader1 < initial_general_account_trader1
    ), f"Failed to update general levels for participant {tr1}"
    assert (
        reduced_general_account_trader2 < initial_general_account_trader2
    ), f"Failed to update general levels for participant {tr2}"


@pytest.mark.skip(reason="https://github.com/vegaprotocol/system-tests/issues/2531")
@pytest.mark.full
def test_api_returns_margin_levels(context):
    """For each market and each party which has either orders or positions on the market,
    the API provides the 4 margin levels. 0019-MCAL-009
    """
    (tr1, tr2) = marketsTrading.traders(
        context,
        count=2,
        deposit=True,
        deposit_amount=10000,
        update_balance=True,
        new_trader_set=True,
        trader_type="unique",
    )
    market = context["MarketID"]

    # orders and trade to trigger first margin account balance
    order_profile_dict = [
        {"market": market, "size": 5, "price": 1000, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market, "size": 5, "price": 1000, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]
    orders = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    marketsTrading.wait_for_trade(market, orders[0][1], orders[1][1])

    margins_1 = marketsTrading.get_margin_levels(market=market, pubkey=context["pubkeys"][tr1])["marginLevels"][
        "edges"
    ][0]["node"]
    margins_2 = marketsTrading.get_margin_levels(market=market, pubkey=context["pubkeys"][tr2])["marginLevels"][
        "edges"
    ][0]["node"]

    for key in ["maintenanceMargin", "searchLevel", "initialMargin", "collateralReleaseLevel"]:
        assert key in margins_1
        assert key in margins_2


@pytest.mark.market_updates
@pytest.mark.full
def test_margins_after_scaling_factors_updated(context, asset, traders, trader, proposer):
    """
    Whenever the market.margin.scalingFactors network parameter is updated via governance,
    when margin calculations are next triggered and margin balances re-evaluated for any party,
    the new scaling factors are applied (there is no need to recalculate margins on an update)
    (0010-MARG-018)
    """
    # Ensure this case gets a clean market, with guaranteed no outstanding margin, etc...
    market_id = governMod.market(context, create_new=True)
    margin_account_type = "Margin"

    # Get the Market
    context["valid_proposer_traders"] = [x[0] for x in context["valid_proposer"]]

    # Fetch original scaling factors that are in place before the test is run
    market_details = marketsTrading.get_market(marketId=market_id)
    search_level = get_item(market_details, ["tradableInstrument", "marginCalculator", "scalingFactors", "searchLevel"])
    initial_margin = get_item(
        market_details, ["tradableInstrument", "marginCalculator", "scalingFactors", "initialMargin"]
    )
    collateral_release = get_item(
        market_details, ["tradableInstrument", "marginCalculator", "scalingFactors", "collateralRelease"]
    )

    # The expected margin differences are calculated based on the scaling factors set below
    # so make sure they are set before we start
    governMod.param_change(
        context,
        keyChange="market.margin.scalingFactors",
        valChange=f'{{ "search_level": 1.1, "initial_margin": \
            1.2, "collateral_release": 1.4 }}',
    )

    # Create a margin balance first using two orders and two traders
    tr1 = traders[0]
    tr2 = traders[1]
    tr3 = traders[2]
    tr4 = traders[3]

    expected_margin_diff_trader1 = 375770703726352200000
    expected_margin_diff_trader2 = 391797215350043460000

    margin_balances = accountsMod.get_balances(
        [tr1, tr2, tr3, tr4], type=margin_account_type, asset=asset, market=market_id
    )

    # Get the initial margin balance for the traders as in a full test run
    # this is not guaranteed to be zero
    initial_margin_account_trader1 = margin_balances[0]
    initial_margin_account_trader2 = margin_balances[1]
    initial_margin_account_trader3 = margin_balances[2]
    initial_margin_account_trader4 = margin_balances[3]

    initial_orders = [
        {"market": market_id, "size": 5, "price": 1000, "side": "Buy", "trader": tr1, "tforce": "GTC"},
        {"market": market_id, "size": 5, "price": 1000, "side": "Sell", "trader": tr2, "tforce": "GTC"},
    ]

    orders = utils.submit_to_pool(context, limit_order_submit, initial_orders)
    marketsTrading.wait_for_trade(market_id, orders[0][1], orders[1][1])

    # Check that the margin balances have changed by the expected amounts
    accountsMod.check_account_balances(
        [tr1, tr2],
        [initial_margin_account_trader1, initial_margin_account_trader2],
        [expected_margin_diff_trader1, expected_margin_diff_trader2],
        wait=60,
        type="Margin",
        asset=asset,
        market=market_id,
    )

    # change the scaling factor to something extreme

    multiplier = 10
    new_search_level = search_level * multiplier
    new_initial_margin = initial_margin * multiplier
    new_collateral_release = collateral_release * multiplier

    governMod.param_change(
        context,
        keyChange="market.margin.scalingFactors",
        valChange=f'{{ "search_level": {new_search_level}, "initial_margin": \
            {new_initial_margin}, "collateral_release": {new_collateral_release} }}',
    )

    # Check the balances again and make sure they haven't changed for trader1 and trader2
    accountsMod.check_account_balances(
        [tr1, tr2],
        [initial_margin_account_trader1, initial_margin_account_trader2],
        [expected_margin_diff_trader1, expected_margin_diff_trader2],
        wait=60,
        type="Margin",
        asset=asset,
        market=market_id,
    )

    new_orders = [
        {"market": market_id, "size": 5, "price": 1000, "side": "Buy", "trader": tr3, "tforce": "GTC"},
        {"market": market_id, "size": 5, "price": 1000, "side": "Sell", "trader": tr4, "tforce": "GTC"},
    ]

    # Submit orders for trader3 and trader4 which should now apply the new scaling factors
    orders = utils.submit_to_pool(context, limit_order_submit, new_orders)
    marketsTrading.wait_for_trade(market_id, orders[0][1], orders[1][1])

    # The new margins should reflect the new scaling factors
    accountsMod.check_account_balances(
        [tr3, tr4],
        [initial_margin_account_trader3, initial_margin_account_trader4],
        [expected_margin_diff_trader1 * multiplier, expected_margin_diff_trader2 * multiplier],
        wait=60,
        type="Margin",
        asset=asset,
        market=market_id,
    )

    # reset the scaling factors to the original values before the test was run so that
    # we don't break anyone else's test
    governMod.param_change(
        context,
        keyChange="market.margin.scalingFactors",
        valChange=f'{{ "search_level": {search_level}, "initial_margin": \
            {initial_margin}, "collateral_release": {collateral_release} }}',
    )


@pytest.mark.full
@pytest.mark.margin
def test_margin_changes_if_slippage_fraction_changes(context, proposer):
    """
    0019-MCAL-013
    If the market.maxSlippageFraction is updated via governance then it will be used at the next margin evaluation
    i.e. at the first mark price update following the parameter update.
    """

    buySideProvider, sellSideProvider, party = marketsTrading.traders(
        context, count=3, trader_type="MCAL", new_trader_set=True
    )

    _market1 = governMod.Market(context, proposer=proposer, quadratic_slippage_factor=0.25, linear_slippage_factor=0.25)
    _market1.propose(proposer, state="Enacted")

    pre_order_margin_party_m1 = accountsMod.get_balances([party], type="Margin", market=_market1.id)[0]

    trades_profile_dict = [
        # create some trades for market 1
        {"market": _market1.id, "size": 10, "price": 149, "side": "Buy", "trader": buySideProvider, "tforce": "GTC"},
        {"market": _market1.id, "size": 1, "price": 150, "side": "Buy", "trader": buySideProvider, "tforce": "GTC"},
        {"market": _market1.id, "size": 1, "price": 159, "side": "Buy", "trader": buySideProvider, "tforce": "GTC"},
        {"market": _market1.id, "size": 1, "price": 159, "side": "Sell", "trader": party, "tforce": "GTC"},
        {"market": _market1.id, "size": 1, "price": 1000, "side": "Buy", "trader": sellSideProvider, "tforce": "GTC"},
        {"market": _market1.id, "size": 10, "price": 1001, "side": "Sell", "trader": sellSideProvider, "tforce": "GTC"},
    ]
    results = ordersMod.submit_limit_orders_to_pool(trades_profile_dict)
    marketsTrading.wait_for_market_data_update(_market1.id, param="markPrice", exp_value=str(57950000))
    post_orders_margin_party_m1 = accountsMod.get_balances([party], type="Margin", market=_market1.id)[0]

    _update = governMod.UpdateMarket(
        context, _market1.id, proposer, quadratic_slippage_factor=100, linear_slippage_factor=100
    )
    _update.propose(proposer)

    # need to wait until at least markPriceUpdateMaximumFrequency is exceeded (5s on full) to reach the margin evaluation time
    post_update_margin_bal_party = accountsMod.wait_for_balances_to_equal(
        [party], [386155297259070037014], "Margin", market=_market1.id
    )[0]
    assert (
        post_update_margin_bal_party > pre_order_margin_party_m1
    ), f"Post slippage update margin is expected to increase"

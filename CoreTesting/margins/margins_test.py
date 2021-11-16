import asyncio
import pytest
import time
from CoreTesting import conftest
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from concurrent.futures import ThreadPoolExecutor
import json
from google.protobuf.json_format import MessageToJson

_executor = ThreadPoolExecutor(20)


def pytest_configure(context):
    context["AssetID_Enacted"] = (None,)
    context["MrktID_Enacted"] = (None,)
    context["MrktID_1_Enacted"] = (None,)
    pytest.ProposalID_Enacted = (None,)
    pytest.Mfee = (None,)
    pytest.Lfee = (None,)
    pytest.Ifee = None


@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()


global mdstream


@pytest.mark.asyncio
@pytest.fixture(scope="module", autouse=True)
async def createWallets_topUpAccounts(

        grpc_stub_trd,
        wallet_create_auth,
        Limit_Order_Submit,
        NewAsset,
        NewMarket,
        grpc_stub_trd_data,
        DepositAsset,
        EndOpenAuction,
        EndAuction,
        GetMarketData,
        context
):
    global mdstream

    liqProvDict = dict()
    liqProvDict["commitment"] = 25000000
    liqProvDict["fee"] = "0.0001"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -10],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 10],
    ]
    # Enacted Market
    context["MrktID_Enacted"] = await NewMarket(
        proposer=context["traders"][0],
        voter=context["traders"][1],
        assetId=context["AssetID_Enacted"],
        liqProv=liqProvDict,
    )

    # Enacted Market 1
    context["MrktID_1_Enacted"] = await NewMarket(
        proposer=context["traders"][1],
        voter=context["traders"][2],
        assetId=context["AssetID_Enacted"],
        liqProv=liqProvDict,
    )
    EndOpenAuction(context["MrktID_Enacted"])
    EndAuction(context["MrktID_Enacted"], traders="", bestBid=1, bestAsk=2000000)
    # Limit_Order_Submit(market=context["MrktID_Enacted"],
    #                    size=1,
    #                    price=800,
    #                    side='Sell',
    #                    trader=users[1],
    #                    tforce='GTC')
    # Limit_Order_Submit(market=context["MrktID_Enacted"],
    #                    size=1,
    #                    price=2600,
    #                    side='Buy',
    #                    trader=users[0],
    #                    tforce='GTC')
    mdstream = await asyncio.get_event_loop().run_in_executor(
        _executor, conftest.mdata_sub, context["MrktID_Enacted"], grpc_stub_trd_data
    )


def test_NoMarginAcctsIfNoOrders(grpc_stub_trd_data, context):
    """
    Tests that the newly created accounts do not
    have Margin accounts if no orders.
    """
    for pubKey in context["walletsPubKeys"]:
        request = trd.PartyAccountsRequest(party_id=pubKey)
        response = grpc_stub_trd_data.PartyAccounts(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            i = 0
            for i in range(0, len(jsons["accounts"])):
                print(jsons["accounts"])
                assert jsons["accounts"][i]["owner"] == pubKey
                assert "asset" in jsons["accounts"][i]
                assert "type" in jsons["accounts"][i]
                assert (
                        jsons["accounts"][i]["type"]
                        != conftest.accTypeDict.get("Margin")["Name"]
                ), "There should be no Margin account if no orders placed"
        else:
            assert False


def test_MarginLevels(grpc_stub_trd_data, context):
    """
    Tests that margin levels are empty for the
    newly created accounts if no orders.
    """
    for pubKey in context["walletsPubKeys"]:
        request = trd.MarginLevelsRequest(party_id=pubKey)
        response = grpc_stub_trd_data.MarginLevels(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            assert jsons["marginLevels"] == []
        else:
            assert False


@pytest.mark.asyncio
async def test_ReleaseMarginOnZeroPosSubmit(
        wallet_create_auth,
        grpc_stub_trd_data,
        DepositAsset,
        CheckOrderOnStream,
        GetPartyPosition,
        Limit_Order_Submit,
        EBusGetAllEvents,
        WaitUpdatePartyAccountBal,
        GetPartyAccountBal,
        GetMarketData,
        EndOpenAuction,
        EndAuction,
        context
):
    """
    Trader has position of +20.
    Trader Submits an order which trades and brings the
    position to 0.
    Margin acc balance should be 0.
    """
    EndAuction(context["MrktID_Enacted"], traders='', bestBid=1, bestAsk=2000000)

    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
    )

    evtBusTypeList = [conftest.busEventTypeDict.get("Order")["Val"]]
    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, context, tmout=5
    )

    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=1,
        price=1410000,
        side="Sell",
        trader=ruser,
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    # assert CheckOrderOnStream(
    #     market=context["MrktID_Enacted"],
    #     trader=ruser,
    #     size=1,
    #     price=1410000,
    #     status="Active",
    #     ordRef=ord_ref_1,
    #     tforce="GTC",
    #     ordtype="Limit",
    #     ebusOrdList=ordEvts
    # )

    oref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=1,
        price=1410000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, context, tmout=10
    )
    ordEvts = EBusGetAllEvents(ebus_ord)

    # assert (
    #     CheckOrderOnStream(
    #         market=context["MrktID_Enacted"],
    #         trader=context["traders"][1],
    #         size=1,
    #         price=1410000,
    #         status="Active",
    #         ordRef=oref,
    #         tforce="GTC",
    #         ordtype="Limit",
    #         ebusOrdList=ordEvts,
    #     )
    #     is not None
    # )

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, context, tmout=10
    )

    oref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=1,
        side="Sell",
        trader=ruser,
        price=1410000,
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=ruser,
                ordRef=oref,
                size=1,
                status="Active",
                tforce="GTC",
                ordtype="Limit",
                ebusOrdList=ordEvts
            )
            is not None
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=1,
        price=1410000,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )
    WaitUpdatePartyAccountBal(
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=0
    )
    WaitUpdatePartyAccountBal(
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=100011280
    )
    assert GetPartyPosition(trader=ruser, posFld="openVolume") == "0"


@pytest.mark.asyncio
async def test_ReleaseMarginOnZeroPosAmend(
        wallet_create_auth,
        grpc_stub_trd_data,
        DepositAsset,
        CheckOrderOnStream,
        GetPartyPosition,
        Limit_Order_Submit,
        GetPartyAccountBal,
        WaitUpdatePartyAccountBal,
        EBusGetAllEvents,
        Amend_Order,
        EndAuction,
        context
):
    """
    Trader has position of +20.
    Trader Amends an order which trades and brings the
    position to 0.
    Margin acc balance should be 0.
    """

    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000000
    )

    evtBusTypeList = [conftest.busEventTypeDict.get("Order")["Val"]]
    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, context, tmout=15
    )

    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        price=25,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=ruser,
                size=19,
                price=25,
                status="Active",
                ordRef=ord_ref_1,
                tforce="GTC",
                ordtype="Limit",
                ebusOrdList=ordEvts
            )
            is not None
    )

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, context, tmout=15
    )

    oref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        price=25,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][1],
                size=19,
                price=25,
                status="Filled",
                ordRef=oref,
                tforce="GTC",
                ordtype="Limit",
                ebusOrdList=ordEvts,
            )
            is not None
    )

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, context, tmout=15
    )

    oref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        side="Sell",
        trader=ruser,
        price=300,
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=ruser,
        ordRef=oref,
        size=19,
        status="Active",
        tforce="GTC",
        ordtype="Limit",
        ebusOrdList=ordEvts
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=19,
        price=200,
        side="Buy",
        trader=context["traders"][1],
        tforce="GTC",
    )
    Amend_Order(market=context["MrktID_Enacted"], trader=ruser, orderId=ordId, price=200)
    EndAuction(context["MrktID_Enacted"])

    ppos = int(GetPartyPosition(trader=ruser, posFld="openVolume"))
    i = 0
    while ppos != 0:
        # time.sleep(2)
        i += 1
        ppos = int(GetPartyPosition(trader=ruser, posFld="openVolume"))
        if i > 15:
            assert False, f"Position: {ppos}, Exp: 0"
    WaitUpdatePartyAccountBal(
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=0
    )


@pytest.mark.asyncio
async def test_MarginCheckFailOnExistingPos(
        wallet_create_auth,
        grpc_stub_trd_data,
        DepositAsset,
        CheckOrderOnStream,
        WaitUpdatePartyAccountBal,
        GetPartyPosition,
        Limit_Order_Submit,
        GetPartyAccountBal,
        Market_Order_Submit,
        EBusGetAllEvents,
        context
):
    """
    Trader has position.
    Trader Submits an order which fails due to
    margin check failure.
    Margin acc balance remain the same.
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    print(pubKey)
    context["walletsPubKeys"][ruser] = pubKey
    DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=10000000
    )

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], context, tmout=15
    )

    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=1,
        price=141000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=ruser,
        size=1,
        price=141000,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
        ebusOrdList=ordEvts
    )

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], context, tmout=15
    )

    oref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=1,
        price=141000,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][1],
        size=1,
        price=141000,
        status="Filled",
        ordRef=oref,
        tforce="GTC",
        ordtype="Limit",
        ebusOrdList=ordEvts,
    )
    maccbal = int(GetPartyAccountBal(ruser, "Margin", context["AssetID_Enacted"]))
    gaccbal = int(GetPartyAccountBal(ruser, "General", context["AssetID_Enacted"]))

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], context, tmout=15
    )

    oref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=10000000,
        side="Sell",
        trader=ruser,
        price=141000000,
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=ruser,
                ordRef=oref,
                size=10000000,
                status="Rejected",
                tforce="GTC",
                ordtype="Limit",
                reason="MarginCheckFailed",
                ebusOrdList=ordEvts
            )
            is not None
    )
    # assert GetSubStreamAcc(accs, context["AssetID_Enacted"], 'Margin', 0), \
    #     "Margin acc bal not set to 0"
    # #time.sleep(2)
    # ov = GetPartyPosition(trader=ruser, posFld='openVolume')
    # print(ov)
    WaitUpdatePartyAccountBal(
        party=ruser, accType="Margin", assetId=context["AssetID_Enacted"], expbal=maccbal
    )
    WaitUpdatePartyAccountBal(
        party=ruser, accType="General", assetId=context["AssetID_Enacted"], expbal=gaccbal
    )


@pytest.mark.skip
@pytest.mark.asyncio
async def test_MarginLev_PartFillGTC(
        grpc_stub_trd_data,
        CheckOrderOnStream,
        Limit_Order_Submit,
        CheckSubMarginLevels,
        AssertMarkPrice,
        EndAuction,
        EBusGetAllEvents,
        GetPartyAccountBal,
        DepositAsset,
        wallet_create_auth,
        context
):
    """
    Tests that on PartiallyFilled(Active) order
    margin is being recalculated.
    """
    # EndAuction(context["MrktID_Enacted"], traders)
    # mlevs = await asyncio.get_event_loop().run_in_executor(
    #     _executor,
    #     conftest.marginlevs_sub,
    #     context["MrktID_Enacted"],
    #     context["walletsPubKeys"][traders[3]],
    #     grpc_stub_trd_data,
    # )

    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    print(pubKey)
    context["walletsPubKeys"][ruser] = pubKey
    DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000
    )

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=4,
        price=100000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=ruser,
                size=4,
                price=100000,
                status="Active",
                ordRef=ord_ref_1,
                tforce="GTC",
                ordtype="Limit",
                ebusOrdList=ordEvts
            )
            is not None
    )

    maccbal_bef = int(GetPartyAccountBal(ruser, "Margin", context["AssetID_Enacted"]))
    gaccbal_bef = int(GetPartyAccountBal(ruser, "General", context["AssetID_Enacted"]))

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=3,
        price=100000,
        side="Sell",
        trader=ruser,
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][3],
                size=4,
                price=100000,
                status="Active",
                ordRef=ord_ref_1,
                tforce="GTC",
                remaining=1,
                ordtype="Limit",
                ebusOrdList=ordEvts
            )
            is not None
    )
    maccbal_aft = int(GetPartyAccountBal(ruser, "Margin", context["AssetID_Enacted"]))
    gaccbal_aft = int(GetPartyAccountBal(ruser, "General", context["AssetID_Enacted"]))
    # #time.sleep(2)
    AssertMarkPrice(context["MrktID_Enacted"], "100000")
    # CheckSubMarginLevels(
    #     mlevs,
    #     asset=context["AssetID_Enacted"],
    #     maintMargin=221050,
    #     initMargin=265260,
    #     searchLev=243155,
    #     collRelLev=309470,
    # )


@pytest.mark.asyncio
async def test_RemainOne_PartFill_IOC(
        Market_Order_Submit,
        grpc_stub_trd_data,
        grpc_stub_trd,
        CheckOrderOnStream,
        GetPartyAccountBal,
        CheckSubMarginLevels,
        EBusGetAllEvents,
        Limit_Order_Submit,
        GetOrdersByMarket,
        Cancel_Order,
        GetOrdersByParty,
        GetMarketData,
        EndAuction,
        ProvideLiquidity,
        CancelAllOrders,
        context
):
    """
    Tests that on PartiallyFilled IOC order
    margin is being recalculated.
    """

    CancelAllOrders(context["traders"], context["traders"][8])

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    bestAsk = int(GetMarketData(context["MrktID_Enacted"])['marketData']['bestOfferPrice'])
    reset_ord = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=100,
        price=bestAsk - 1,
        side="Sell",
        trader=context["traders"][7],
        tforce="GTC",
    )

    lord_ref1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=500,
        price=bestAsk - 1,
        side="Buy",
        trader=context["traders"][8],
        tforce="IOC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][8],
                ordRef=lord_ref1,
                size=500,
                status="PartiallyFilled",
                remaining=400,
                tforce="IOC",
                ordtype="Limit",
                ebusOrdList=ordEvts
            )
            is not None
    )

    request = trd.MarginLevelsSubscribeRequest(market_id=context["MrktID_Enacted"],
                                               party_id=context["walletsPubKeys"][context["traders"][8]])
    response = grpc_stub_trd_data.MarginLevels(request)
    mlevs_after = json.loads(MessageToJson(response, including_default_value_fields=True))

    CheckSubMarginLevels(
        mlevs_after["marginLevels"][0],
        asset=context["AssetID_Enacted"],
        maintMargin=210525485,
        initMargin=252630582,
        searchLev=231578033,
        collRelLev=294735679,
    )
    assert GetPartyAccountBal(context["traders"][8], 'Margin',
                              context["AssetID_Enacted"]) == '25262836'


@pytest.mark.asyncio
async def test_ReleaseMarginWashGTC(
        Limit_Order_Submit,
        CheckOrderOnStream,
        Get_Order_ByRef,
        grpc_stub_trd_data,
        CheckSubMarginLevels,
        GetPartyAccountBal,
        Cancel_Order,
        Verify_Order,
        EBusGetAllEvents,
        CheckMarketData,
        context
):
    """
    Trader submits both Buy and Sell order
    which create a Wash Trade.
    Second Sell order is Stopped.
    Trader cancels Buy order and margin is released.
    """

    margin_before = GetPartyAccountBal(context["traders"][7], "Margin", context["AssetID_Enacted"])
    margin_before = margin_before or 0
    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=10,
        price=38,
        side="Buy",
        trader=context["traders"][7],
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][7],
        size=10,
        price=38,
        status="Active",
        ordRef=ord_ref_1,
        tforce="GTC",
        ordtype="Limit",
        ebusOrdList=ordEvts
    )

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ord_ref_2 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=10,
        price=38,
        side="Sell",
        trader=context["traders"][7],
        tforce="GTT",
        expireInSecs=120,
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][7],
                size=10,
                price=38,
                status="Stopped",
                ordRef=ord_ref_2,
                tforce="GTT",
                ordtype="Limit",
                ebusOrdList=ordEvts
            )
            is not None
    )
    order = Get_Order_ByRef(ord_ref_2)
    Verify_Order(
        order,
        marketId=context["MrktID_Enacted"],
        partyId=context["traders"][7],
        size="10",
        price="38",
        remaining="10",
        tif="GTT",
        status="Stopped",
        side="Sell",
        reason="SelfTrading",
        kind="Limit",
    )

    # pre_cancel_margin = GetPartyAccountBal(traders[7], "Margin", context["AssetID_Enacted"])

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    Cancel_Order(market=context["MrktID_Enacted"], trader=context["traders"][7], orderId=ordId)
    ordEvts = EBusGetAllEvents(ebus_ord)
    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                size=10,
                price=38,
                side="Buy",
                status='Cancelled',
                trader=context["traders"][7],
                tforce="GTC",
                ebusOrdList=ordEvts,
                ordRef=ord_ref_1
            )
            is not None
    )
    # time.sleep(2)

    assert GetPartyAccountBal(context["traders"][7], "Margin", context["AssetID_Enacted"]) == margin_before


@pytest.mark.skip
@pytest.mark.asyncio
async def test_MultiMarketTradeMargin(
        grpc_stub_trd_data,
        CheckOrderOnStream,
        Limit_Order_Submit,
        CheckSubMarginLevels,
        EndLiqMonAuct,
        EBusGetAllEvents,
        context
):
    """
    Tests that margin is correctly updated when
    trader is trading across different markets.
    """
    EndLiqMonAuct(context["MrktID_Enacted"])
    EndLiqMonAuct(context["MrktID_1_Enacted"])

    mlevs_1 = await asyncio.get_event_loop().run_in_executor(
        _executor,
        conftest.marginlevs_sub,
        context["MrktID_1_Enacted"],
        context["walletsPubKeys"][context["traders"][8]],
        grpc_stub_trd_data,
    )

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=4,
        price=1000,
        side="Buy",
        trader=context["traders"][8],
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][8],
                size=4,
                price=1000,
                status="Active",
                ordRef=ord_ref_1,
                tforce="GTC",
                ordtype="Limit",
                ebusOrdList=ordEvts
            )
            is not None
    )

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ord_ref_2 = Limit_Order_Submit(
        market=context["MrktID_1_Enacted"],
        size=1,
        price=1300000,
        side="Sell",
        trader=context["traders"][8],
        tforce="GTC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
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
                ebusOrdList=ordEvts
            )
            is not None
    )
    # time.sleep(2)
    # AssertMarkPrice(context["MrktID_Enacted"], '100000')
    # CheckSubMarginLevels(mlevs, asset=context["AssetID_Enacted"],
    #                      maintMargin=43,
    #                      initMargin=51,
    #                      searchLev=47,
    #                      collRelLev=60)
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=4,
        price=1000,
        side="Sell",
        trader=context["traders"][6],
        tforce="GTC",
    )
    CheckSubMarginLevels(
        mlevs_1,
        asset=context["AssetID_Enacted"],
        maintMargin=43,
        initMargin=51,
        searchLev=47,
        collRelLev=60,
    )


async def test_StoppedFOK_NonMatch(Market_Order_Submit, CheckOrderOnStream, grpc_stub_trd_data, EBusGetAllEvents,
                                   context):
    """
    User submits FOK Market order which is not matched
    immediately. Order is Stopped.
    """

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ord_ref = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=50,
        side="Buy",
        trader=context["traders"][0],
        tforce="FOK",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][0],
                ordRef=ord_ref,
                size=50,
                status="Stopped",
                tforce="FOK",
                ordtype="Market",
                ebusOrdList=ordEvts
            )
            is not None
    )


async def test_RejectedFOK_MarginCheckFail(Market_Order_Submit, grpc_stub_trd_data, EBusGetAllEvents,
                                           CheckOrderOnStream, context):
    """
    User submits FOK Market order which is too big in size.
    Margin check fails and order is Rejected.
    """

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ord_ref = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=2500000000,
        side="Buy",
        trader=context["traders"][0],
        tforce="FOK",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][0],
                ordRef=ord_ref,
                size=2500000000,
                status="Rejected",
                tforce="FOK",
                ordtype="Market",
                reason="MarginCheckFailed",
                ebusOrdList=ordEvts
            )
            is not None
    )


@pytest.mark.asyncio
async def test_FilledFOKOrder(
        Market_Order_Submit,
        Limit_Order_Submit,
        grpc_stub_trd_data,
        CheckOrderOnStream,
        AssertPositions,
        CheckSubMarginLevels,
        CheckMrktDataStream,
        GetPartyAccountBal,
        EBusGetAllEvents,
        context
):
    """
    User submits FOK Market order which is matched
    immediately. Order is Filled.
    Trader position is updated and markPrice.
    """
    global mdstream
    # mlevs = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     conftest.marginlevs_sub,
    #                     context["MrktID_Enacted"],
    #                     context["walletsPubKeys"][traders[5]],
    #                     grpc_stub_trd_data)
    pos_sub_1 = await asyncio.get_event_loop().run_in_executor(
        _executor,
        conftest.party_positions_sub,
        context["walletsPubKeys"][context["traders"][5]],
        grpc_stub_trd_data,
    )

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        price=10000,
        side="Buy",
        trader=context["traders"][5],
        tforce="GTC",
    )
    # CheckSubMarginLevels(mlevs, asset=context["AssetID_Enacted"],
    #                      initMargin=31578)
    ord_ref = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        side="Sell",
        trader=context["traders"][2],
        tforce="FOK",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][2],
                ordRef=ord_ref,
                size=5,
                status="Filled",
                tforce="FOK",
                ordtype="Market",
                ebusOrdList=ordEvts
            )
            is not None
    )
    AssertPositions(
        pos_sub_1,
        partyId=context["traders"][5],
        openVol=5,
        avgEntryPrc=10000,
    )
    # CheckMrktDataStream(mdstream, markPrice=100, openInt=9)


async def test_StoppedFOK_MatchPartially(
        Market_Order_Submit, Limit_Order_Submit, CheckOrderOnStream, GetMarketData, EBusGetAllEvents,
        grpc_stub_trd_data, context
):
    """
    User submits FOK Market order which is matched
    partially by another order. Order is Stopped.
    """
    mpriceBef = int(GetMarketData(context["MrktID_Enacted"], marketData="markPrice"))

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=15,
        price=11000,
        side="Buy",
        trader=context["traders"][5],
        tforce="GTC",
    )
    ord_ref = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=800,
        side="Sell",
        trader=context["traders"][3],
        tforce="FOK",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][3],
                ordRef=ord_ref,
                size=800,
                status="Stopped",
                tforce="FOK",
                ordtype="Market",
                ebusOrdList=ordEvts
            )
            is not None
    )
    mpriceAft = int(GetMarketData(context["MrktID_Enacted"], marketData="markPrice"))
    assert mpriceBef == mpriceAft, "markPrice"
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=15,
        price=11000,
        side="Sell",
        trader=context["traders"][4],
        tforce="GTC",
    )
    # time.sleep(2)
    # AssertMarkPrice(context["MrktID_Enacted"], '10000')


@pytest.mark.skip("no longer needed")
def test_StoppedIOC_NonMatch(CheckOrderOnStream, Market_Order_Submit, GetMarketData, context):
    """
    User submits IOC Market order which is not matched
    by another order. Order is Stopped.
    """
    mpriceBef = int(GetMarketData(context["MrktID_Enacted"], marketData="markPrice"))

    ord_ref = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=100,
        side="Sell",
        trader=context["traders"][2],
        tforce="IOC",
    )
    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][2],
                ordRef=ord_ref,
                size=100,
                status="Stopped",
                tforce="IOC",
                ordtype="Market",
            )
            is not None
    )
    mpriceAft = int(GetMarketData(context["MrktID_Enacted"], marketData="markPrice"))
    assert mpriceBef == mpriceAft, "markPrice"
    # AssertMarkPrice(context["MrktID_Enacted"], '10000')


@pytest.mark.skip(reason='market order IOC')
@pytest.mark.asyncio
async def test_IOC_PartialFill(
        CheckOrderOnStream, Limit_Order_Submit, DepositAsset, Market_Order_Submit, GetMarketData, grpc_stub_trd_data,
        EBusGetAllEvents, context
):
    """
    User submits IOC Market order which is partially matched
    by another order. Order is Partially filled.
    markPrice is updated.
    """

    mpriceBef = int(GetMarketData(context["MrktID_Enacted"], marketData="markPrice"))
    bestAsk = int(GetMarketData(context["MrktID_Enacted"])['marketData']['bestOfferPrice'])

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    # DepositAsset(
    #     partyId=traders[3], pubKey=context["walletsPubKeys"][traders[3]], assetId=context["AssetID_Enacted"], amount=100000000
    # )
    # DepositAsset(
    #     partyId=traders[4], pubKey=context["walletsPubKeys"][traders[4]], assetId=context["AssetID_Enacted"], amount=10000000000
    # )
    reset_ord = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=100,
        price=bestAsk - 1,
        side="Sell",
        trader=context["traders"][7],
        tforce="GTC",
    )

    ord_ref1 = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=300,
        side="Sell",
        trader=context["traders"][3],
        tforce="IOC",
    )

    ord_ref2 = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=100,
        side="Buy",
        trader=context["traders"][4],
        tforce="IOC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][3],
                ordRef=ord_ref1,
                size=300,
                remaining=200,
                status="PartiallyFilled",
                tforce="IOC",
                ordtype="Market",
                ebusOrdList=ordEvts
            )
            is not None
    )
    mpriceAft = int(GetMarketData(context["MrktID_Enacted"], marketData="markPrice"))
    assert mpriceBef != mpriceAft, "markPrice"

    # conftest.orders[context["traders"][1]].append(ord_ref)
    # AssertMarkPrice(context["MrktID_Enacted"], '100')


async def test_RejectedIOC_MarginCheckFail(
        CheckMarketData, CheckOrderOnStream, Market_Order_Submit, GetMarketData, EndAuction, grpc_stub_trd_data,
        EBusGetAllEvents, context
):
    """
    User submits IOC Market order which is Rejected
    as it fails Margin check. markPrice is not updated.
    """
    EndAuction(context["MrktID_Enacted"])
    CheckMarketData(marketId=context["MrktID_Enacted"], state="Continuous")
    mpriceBef = int(GetMarketData(context["MrktID_Enacted"], marketData="markPrice"))

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    ord_ref = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=100000000000,
        side="Buy",
        trader=context["traders"][1],
        tforce="IOC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][1],
                ordRef=ord_ref,
                size=100000000000,
                status="Rejected",
                tforce="IOC",
                ordtype="Market",
                reason="MarginCheckFailed",
                ebusOrdList=ordEvts
            )
            is not None
    )
    mpriceAft = int(GetMarketData(context["MrktID_Enacted"], marketData="markPrice"))
    assert mpriceBef == mpriceAft, "markPrice"


@pytest.mark.asyncio
async def test_FilledIOCOrder(
        CheckOrderOnStream,
        Limit_Order_Submit,
        Market_Order_Submit,
        AssertMarkPrice,
        grpc_stub_trd_data,
        EBusGetAllEvents,
        GetMarketData,
        context
):
    """
    User submits IOC Market order which is matched
    immediately. Order is immediately Filled.
    """

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )
    bestAsk = int(GetMarketData(context["MrktID_Enacted"])['marketData']['bestOfferPrice'])

    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        price=bestAsk - 1,
        side="Sell",
        trader=context["traders"][5],
        tforce="GTC",
    )

    ord_ref = Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        side="Buy",
        trader=context["traders"][2],
        tforce="IOC",
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=context["traders"][2],
                side="Buy",
                status="Filled",
                tforce="IOC",
                ordtype="Market",
                ordRef=ord_ref,
                size=5,
                ebusOrdList=ordEvts
            )
            is not None
    )
    # time.sleep(3)
    AssertMarkPrice(context["MrktID_Enacted"], "199999")


@pytest.mark.asyncio
async def test_InsuffMarginUnParkedPegged(
        Limit_Order_Submit,
        Pegged_Order_Submit,
        CheckOrderOnStream,
        GetMarketData,
        GetPartyAccountBal,
        Market_Order_Submit,
        grpc_stub_trd_data,
        DepositAsset,
        wallet_create_auth,
        Cancel_Order,
        Verify_Order,
        EBusGetAllEvents,
        context
):
    """
    Trader submits both Buy and Sell Pegged orders.
    Orders are Parked and no margin is taken.
    Another set of orders are placed and orders become Active.
    User does not have sufficient funds for the margin.
    """

    bestAsk = int(GetMarketData(context["MrktID_Enacted"])['marketData']['bestOfferPrice'])

    Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=1,
        side="Buy",
        trader=context["traders"][2],
        tforce="IOC",
    )
    Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=1,
        side="Sell",
        trader=context["traders"][1],
        tforce="IOC",
    )

    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    print(pubKey)
    context["walletsPubKeys"][ruser] = pubKey
    DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=1000
    )

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    oref = Pegged_Order_Submit(
        market=context["MrktID_Enacted"],
        size=20000,
        side="Buy",
        trader=ruser,
        tforce="GTC",
        pegRef="bestBidPrice",
        pegOffset=-10,
    )

    oref2 = Pegged_Order_Submit(
        market=context["MrktID_Enacted"],
        size=20000,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        pegRef="bestOfferPrice",
        pegOffset=10,
    )

    orders = EBusGetAllEvents(ebus_ord)

    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
                trader=ruser,
                size=20000,
                status="Parked",
                ordRef=oref,
                tforce="GTC",
                ordtype="Limit",
                pegOrdRef="bestBidPrice",
                pegOrdOff=-10,
                ebusOrdList=orders
            )
            is not None
    )
    maccbal_bef = int(GetPartyAccountBal(ruser, "Margin", context["AssetID_Enacted"]))
    gaccbal_bef = int(GetPartyAccountBal(ruser, "General", context["AssetID_Enacted"]))

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        price=920000,
        side="Buy",
        trader=context["traders"][5],
        tforce="GTC"
    )

    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=5,
        side="Sell",
        price=930000,
        trader=context["traders"][0],
        tforce="GTC"
    )
    Market_Order_Submit(
        market=context["MrktID_Enacted"],
        size=1,
        side="Sell",
        trader=context["traders"][4],
        tforce="IOC",
    )

    orders = EBusGetAllEvents(ebus_ord)

    assert CheckOrderOnStream(
        market=context["MrktID_Enacted"],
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
        ebusOrdList=orders
    )
    # #time.sleep(3)
    maccbal = int(GetPartyAccountBal(ruser, "Margin", context["AssetID_Enacted"]))
    gaccbal = int(GetPartyAccountBal(ruser, "General", context["AssetID_Enacted"]))
    assert maccbal_bef == maccbal, "Margin acc. bal. should be the same"
    assert gaccbal_bef == gaccbal, "General acc. bal. should be the same"


@pytest.mark.skip
async def test_ActivePeggedMargin(
        CheckOrderOnStream,
        DepositAsset,
        Amend_Order,
        GetPartyAccountBal,
        Pegged_Order_Submit,
        wallet_create_auth,
        Limit_Order_Submit,
        grpc_stub_trd_data,
        EBusGetAllEvents,
        context
):
    """
    Margin is correctly updated on the Active Pegged
    order.
    """

    ruser_a = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_a, conftest.good_pass)
    DepositAsset(
        partyId=ruser_a, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000
    )

    evtBusTypeList = [conftest.busEventTypeDict.get("Order")["Val"]]
    ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, tmout=15)

    oref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=6,
        price=1001,
        side="Buy",
        trader=ruser_a,
        tforce="GTT",
        expireInSecs=60,
    )
    orders = EBusGetAllEvents(ebus)
    ordId = CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=ruser_a,
        size=6,
        price=1001,
        side="Buy",
        status="Active",
        ordRef=oref_1,
        tforce="GTT",
        ordtype="Limit",
        ebusOrdList=orders
    )
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    print(pubKey)
    DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=578
    )
    bal = GetPartyAccountBal(ruser, "General", context["AssetID_Enacted"])
    print(bal)
    Pegged_Order_Submit(
        market=context["MrktID_Enacted"],
        size=3,
        side="Sell",
        trader=ruser,
        tforce="GTC",
        pegRef="bestOfferPrice",
        pegOffset=1,
    )
    ruser_b = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser_b, conftest.good_pass)
    print(pubKey)
    DepositAsset(
        partyId=ruser_b, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=100000
    )
    Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=3,
        price=1002,
        side="Sell",
        trader=ruser_b,
        tforce="GTC",
    )
    Amend_Order(
        market=context["MrktID_Enacted"],
        trader=ruser_a,
        orderId=ordId,
        price=1002,
    )
    # time.sleep(2)
    maccbal = int(GetPartyAccountBal(ruser, "Margin", context["AssetID_Enacted"]))
    print(maccbal)
    gaccbal = int(GetPartyAccountBal(ruser, "General", context["AssetID_Enacted"]))
    print(gaccbal)

    # assert CheckOrderOnStream(market=context["MrktID_Enacted"],
    #                           trader=ruser_a,
    #                           size=2,
    #                           price=1000,
    #                           side='Buy',
    #                           status='Active',
    #                           ordRef=ord_ref_1,
    #                           tforce='GTT',
    #                           ordtype='Limit'
    #                           ) is not None

    # ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
    #                                size=19,
    #                                price=100, side='Sell',
    #                                trader=ruser,
    #                                tforce='GTT',
    #                                expireInSecs=120)
    # assert CheckOrderOnStream(market=context["MrktID_Enacted"],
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
# def test_PartiallyFilledGFNMargin(CheckOrderOnStream,
#                                  Limit_Order_Submit,
#                                  AssertMarkPrice, GetMarkPrice):
#     """
#     User submits a GFN order.
#     Order is PartiallyFilled with another order.
#     """
#     LOGGER.info("Step1. Submit Limit Order of type GFN")
#     Limit_Order_Submit(market=context["MrktID_Enacted"],
#                        size=1,
#                        price=215000,
#                        side='Buy',
#                        trader=context["traders"][3],
#                        tforce='GFN')
#     LOGGER.info("Step2. Check order received on stream")
#     # assert CheckOrderOnStream(market=context["MrktID_Enacted"],
#     #                           trader=context["traders"][1],
#     #                           size=5,
#     #                           price=11500,
#     #                           status='Active',
#     #                           ordRef=ord_ref,
#     #                           tforce='GFN',
#     #                           ordtype='Limit') is not None
#
#     Limit_Order_Submit(market=context["MrktID_Enacted"],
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
@pytest.mark.asyncio
async def test_MarginCheckFailOnActivePeggedOrder(
        Limit_Order_Submit,
        Pegged_Order_Submit,
        CheckOrderOnStream,
        GetMarketData,
        grpc_stub_trd_data,
        order_param,
        EndAuction,
        EBusGetAllEvents,
        context
):
    """
    Trader submits both bestBid/Offer and midPrice Pegged orders.
    Orders are Rejected as the margin check fails.
    """
    EndAuction(context["MrktID_Enacted"])
    ref = int(GetMarketData(context["MrktID_Enacted"], marketData=order_param[5]))
    if ref < 20:
        if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
            addon = 5000
        elif order_param[4] == "bestOfferPrice":
            addon = -5000
        Limit_Order_Submit(
            market=context["MrktID_Enacted"],
            size=20,
            price=100000 - addon,
            side=order_param[1],
            trader=context["traders"][2],
            tforce="GTC",
        )
        if order_param[4] == "midPrice":
            Limit_Order_Submit(
                market=context["MrktID_Enacted"],
                size=20,
                price=100000 + addon,
                side="Sell",
                trader=context["traders"][2],
                tforce="GTC",
            )

        # #time.sleep(3)
        ref = int(GetMarketData(context["MrktID_Enacted"], marketData=order_param[5]))
        print(ref)
    if order_param[4] == "midPrice" or order_param[4] == "bestBidPrice":
        pegOff = round(ref * (-0.5))
    elif order_param[4] == "bestOfferPrice":
        pegOff = round(ref * 0.5)

    evtBusTypeList = [conftest.busEventTypeDict.get("Order")["Val"]]
    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15
    )

    oref = Pegged_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=pegOff,
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    assert CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        status="Rejected",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        reason="MarginCheckFailed",
        pegOrdRef=order_param[4],
        pegOrdOff=pegOff,
        ebusOrdList=ordEvts
    )


@pytest.mark.parametrize(
    "order_param",
    (
            [20, "Buy", 9, "GTC", "midPrice", -1200000],
            [60, "Buy", 9, "GTC", "bestBidPrice", -1200000],
    ),
    indirect=True,
)
@pytest.mark.asyncio
async def test_NoMarginOnParkedPeggedOrder(
        Limit_Order_Submit,
        Pegged_Order_Submit,
        CheckOrderOnStream,
        order_param,
        GetMarketData,
        GetPartyAccountBal,
        Cancel_Order,
        Verify_Order,
        EndAuction,
        grpc_stub_trd_data,
        EBusGetAllEvents,
        context
):
    """
    Trader submits bestBid/Offer/mid Price Pegged orders.
    Orders are Parked.
    There is no Margin being taken.
    """

    expireAt = None
    if order_param[3] == "GTT":
        expireAt = 60
    EndAuction(context["MrktID_Enacted"])

    ebus_ord = conftest.events_bus_sub(
        grpc_stub_trd_data, [conftest.busEventTypeDict.get("Order")["Val"]], tmout=15
    )

    oref = Pegged_Order_Submit(
        market=context["MrktID_Enacted"],
        size=order_param[0],
        side=order_param[1],
        trader=context["traders"][order_param[2]],
        tforce=order_param[3],
        pegRef=order_param[4],
        pegOffset=order_param[5],
        expireInSecs=expireAt,
    )

    ordEvts = EBusGetAllEvents(ebus_ord)

    CheckOrderOnStream(
        market=context["MrktID_Enacted"],
        trader=context["traders"][order_param[2]],
        size=order_param[0],
        price=0,
        side=order_param[1],
        status="Parked",
        ordRef=oref,
        tforce=order_param[3],
        ordtype="Limit",
        pegOrdRef=order_param[4],
        pegOrdOff=order_param[5],
        ebusOrdList=ordEvts
    )
    # time.sleep(3)
    assert GetPartyAccountBal(order_param[2], "Margin", context["AssetID_Enacted"]) == "0"


@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/2878")
@pytest.mark.asyncio
async def test_PosCloseNoCollateral(
        wallet_create_auth,
        grpc_stub_trd_data,
        DepositAsset,
        CheckOrderOnStream,
        GetPartyPosition,
        Limit_Order_Submit,
        GetPartyAccountBal,
        Market_Order_Submit,
        context
):
    """
    Trader has position that he wants to close.
    Trader does not have sufficient funds in the margin
    or general account.
    Trader should be able to close the position.
    """
    ruser = await conftest.stringRand(10)
    pubKey = wallet_create_auth(ruser, conftest.good_pass)
    context["walletsPubKeys"][ruser] = pubKey
    DepositAsset(
        partyId=ruser, pubKey=pubKey, assetId=context["AssetID_Enacted"], amount=17000
    )
    ord_ref_1 = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=10,
        price=2500,
        side="Buy",
        trader=ruser,
        tforce="GTC",
    )
    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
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
    oref = Limit_Order_Submit(
        market=context["MrktID_Enacted"],
        size=10,
        price=2500,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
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
    ov = int(GetPartyPosition(trader=ruser, posFld="openVolume"))
    assert ov == 10, f"Expected Open Vol: {ov}"
    print(ov)
    # time.sleep(3)
    ord_ref_1 = Market_Order_Submit(
        market=context["MrktID_Enacted"], size=ov, side="Sell", trader=ruser, tforce="IOC"
    )
    assert (
            CheckOrderOnStream(
                market=context["MrktID_Enacted"],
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
    ov = int(GetPartyPosition(trader=ruser, posFld="openVolume"))
    assert ov == 0, f"Expected Open Vol: {ov}"

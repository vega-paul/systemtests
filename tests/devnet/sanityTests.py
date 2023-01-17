import pytest
from tests import conftest
from settings import get_base_url
from concurrent.futures import ThreadPoolExecutor
import asyncio
import time
import random

from data_node.api.v2 import trading_data_pb2 as trd_v2
from modules.apiMod.apiMod import get_api

api = get_api()
_executor = ThreadPoolExecutor(200)

traders = [
    "djordje",
    "tamlyn1",
    "tamlyn2",
    "tamlyn3",
    "tamlyn4",
    "tamlyn5",
    "tamlyn6",
    "tamlyn7",
    "tamlyn8",
    "tamlyn9",
]

conftest.ENV = "stagnet"
good_pass = None


pytest.fixture(scope="session", autouse=True)


def sanity_tests_session_setup():
    global good_pass
    # This fixture can only run after the URLs are available. Many tests use the module-level-defined param.
    # TODO: Rework so that they grab it a more sensible way.
    good_pass = get_base_url["walletpass"]


def pytest_namespace():
    return {"AssetID": None, "MarketID": None}


@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd_v2.ObserveGovernanceRequest(partyID=pubKey)
    return api.grpc_stub_trd_data_v2.ObserveGovernance(pprop_sub_req, timeout=120)


def proposal_votes_sub(pId, grpc_stub_trd_data):
    votes_sub_req = trd_v2.ObserveVotesRequest(proposalID=pId)
    return api.grpc_stub_trd_data_v2.ObserveVotes(votes_sub_req, timeout=20)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd_v2.ObservePartyVotesRequest(partyID=pubKey)
    return api.grpc_stub_trd_data_vt.ObserveVotes(votes_sub_req, timeout=10)


@pytest.fixture(scope="module", autouse=True)
async def createWallets_topUpAccounts(
    grpc_stub_trd,
    wallet_create_auth,
    NewAsset,
    NewMarket,
    GetNetworkParams,
    DepositAsset,
    GetERC20AssetId,
):
    for trader in traders:
        pubKey = walletsMod.wallet_create_auth(trader, good_pass)
        context["pubkeys"][trader] = pubKey
        # astsMod.DepositAsset(context,partyId=trader,
        #              pubKey=pubKey,
        #              assetId='VOTE',
        #              amount=100)
        print(trader, "- ", pubKey)
    context["AssetID"] = GetERC20AssetId("tBTC")
    resp = GetNetworkParams()
    print(resp)

    # governMod.NewAsset(context,traders[0], traders[1])
    # for trader in traders:
    #     pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
    #     astsMod.DepositAsset(context,partyId=trader,
    #                  pubKey=pubKey,
    #                  assetId=context["AssetID"],
    #                  amount=10000000)

    # context["MarketID"] = governMod.propose_new_market(context,
    #     proposer=traders[0], voter=traders[0], closeTimeOffset=601,
    #     enactTimeOffset=1201, state='Passed',
    #     assetId=context["AssetID"], ebustmout=615)


@pytest.mark.skip(reason="sanity")
@pytest.mark.staging
def test_NewMarketProposal(
    wallet_create_auth,
    GetRandomBuiltInAssetId,
    DepositAsset,
    prepare_submit_new_market_proposal,
    rest_sign_submit_tnx,
    subscribe_proposals,
    prepare_submit_vote,
    GetERC20AssetId,
    get_proposal_by_ref,
):
    """
    Submits, votes and enacts new market proposal via Rest/GraphQL
    """
    assetId = GetERC20AssetId("tBTC")
    ref = utils.stringRand(15)
    pubKey = walletsMod.wallet_create_auth("tamlyn1", "123")
    context["pubkeys"][ref] = pubKey

    prepare_submit_new_market_proposal(ref, pubKey, assetId, cmtAmnt, fee, sells, buys)
    time.sleep(3)
    r = get_proposal_by_ref(ref)
    assert r.json()["data"]["proposal"]["state"] == "Open"
    pid = r.json()["data"]["proposal"]["id"]
    prepare_submit_vote(ref, "Yes", pubKey, pid)
    subscribe_proposals()
    time.sleep(3)
    r = get_proposal_by_ref(ref)
    assert r.json()["data"]["proposal"]["state"] == "Passed"


@pytest.mark.skip(reason="sanity")
def test_LimitGTCAboveMark(
    find_and_verify_order_event,
    limit_order_submit,
    GetMarkPrice,
):
    mprice = marketsTrading.GetMarkPrice(context["MarketID"])
    print(mprice)
    newPrice = int(mprice) + int("1".ljust(len(mprice), "0"))
    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        price=newPrice,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    assert ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        size=5,
        price=newPrice,
        status="Active",
        ordRef=oref,
        tforce="GTC",
        ordtype="Limit",
    )


"""
Trader submits Limit GTC order below the mark Price.
Order is received on the stream.
"""


@pytest.mark.skip(reason="sanity")
def test_LimitGTCBelowMark(
    find_and_verify_order_event,
    limit_order_submit,
    GetMarkPrice,
):
    mprice = marketsTrading.GetMarkPrice(context["MarketID"])
    print(mprice)
    newPrice = int(mprice) - int("1".ljust(len(mprice), "0"))
    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=5,
        price=newPrice,
        side="Sell",
        trader=context["traders"][1],
        tforce="GTC",
    )
    assert ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][1],
        size=5,
        price=newPrice,
        status="Active",
        ordRef=oref,
        tforce="GTC",
        ordtype="Limit",
    )


"""
User submits IOC and FOK Market order.
"""


@pytest.mark.skip
@pytest.mark.parametrize(
    "order_param",
    ([2, "Buy", traders[4], "FOK"], [1, "Sell", traders[3], "FOK"]),
    indirect=True,
)
def test_MarketOrderSubmissions(market_order_submit, order_param):
    ordersMod.market_order_submit(
        context,
        market=context["MarketID"],
        size=order_param[0],
        side=order_param[1],
        trader=order_param[2],
        tforce=order_param[3],
    )


"""
Trader submits Buy GTC order.
The order's price is being amended below markPrice.
Result: Order has a new Price
"""


@pytest.mark.skip(reason="sanity")
def test_PriceOrderAmendment(
    find_and_verify_order_event,
    limit_order_submit,
    amend_order,
    get_order_by_id,
    Verify_Order,
    GetMarkPrice,
):
    mprice = marketsTrading.GetMarkPrice(context["MarketID"])
    print(mprice)
    newPrice = int(mprice) - int("1".ljust(len(mprice), "0"))
    amendPrice = int(mprice) - int("2".ljust(len(mprice), "0"))
    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=newPrice,
        side="Buy",
        trader=context["traders"][0],
        tforce="GTC",
    )
    ord_id = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        size=1,
        price=newPrice,
        status="Active",
        ordRef=oref,
        tforce="GTC",
        ordtype="Limit",
    )
    ordersMod.amend_order(
        context,
        market=context["MarketID"],
        trader=context["traders"][0],
        orderId=ord_id,
        price=amendPrice,
    )
    assert (
        ordersMod.find_and_verify_order_event(
            context,
            market=context["MarketID"],
            trader=context["traders"][0],
            size=1,
            price=amendPrice,
            ordRef=oref,
            tforce="GTC",
            ordtype="Limit",
            amendVer="2",
        )
        is not None
    )
    order = ordersMod.get_order_by_id(ord_id)
    ordersMod.Verify_Order(
        context,
        order,
        id=ord_id,
        marketId=context["MarketID"],
        partyId=traders[0],
        size="1",
        price=str(amendPrice),
        tif="GTC",
        side="Buy",
        kind="Limit",
    )


"""
Trader submits Buy GTT order below Mark.
The order is then Cancelled.
Result: Order has a status of Cancelled
"""


@pytest.mark.skip(reason="sanity")
def test_OrderCancellation(find_and_verify_order_event, limit_order_submit, cancel_order, GetMarkPrice):
    mprice = marketsTrading.GetMarkPrice(context["MarketID"])
    print(mprice)
    newPrice = int(mprice) - int("1".ljust(len(mprice), "0"))
    oref, oid = ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=1,
        price=newPrice,
        side="Buy",
        trader=context["traders"][4],
        tforce="GTT",
        expireInSecs=120,
    )
    ordId = ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][4],
        size=1,
        price=newPrice,
        status="Active",
        ordRef=oref,
        tforce="GTT",
        ordtype="Limit",
    )
    ordersMod.cancel_order(context, market=context["MarketID"], trader=context["traders"][4], orderId=ordId)
    assert ordersMod.find_and_verify_order_event(
        context,
        market=context["MarketID"],
        trader=context["traders"][4],
        size=1,
        price=newPrice,
        status="Cancelled",
        ordRef=oref,
        tforce="GTT",
        ordtype="Limit",
    )


@pytest.mark.skip(reason="sanity")
@pytest.mark.open
async def test_OpenAuction_Orders(limit_order_submit, pegged_order_submit):
    """
    Orders during the Opening Auctions that have
    uncrossed generate the trades
    """
    start = time.time()
    while time.time() - start <= 360:
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(1, 6),
            price=random.randint(4000, 13000),
            side="Buy",
            trader=context["traders"][0],
            tforce="GFA",
        )
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(1, 6),
            side="Sell",
            price=random.randint(1000, 15000),
            trader=context["traders"][1],
            tforce="GFA",
        )

        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(10, 50),
            price=random.randint(1000, 1500),
            side="Buy",
            trader=context["traders"][0],
            tforce="GFA",
        )
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(10, 50),
            price=random.randint(4000, 5000),
            side="Buy",
            trader=context["traders"][3],
            tforce="GFA",
        )
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(10, 50),
            price=random.randint(2000, 3000),
            side="Sell",
            trader=context["traders"][2],
            tforce="GFA",
        )
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(100, 500),
            price=random.randint(1500, 2000),
            side="Sell",
            trader=context["traders"][4],
            tforce="GFA",
        )
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(10, 50),
            price=random.randint(2000, 3000),
            side="Buy",
            trader=context["traders"][2],
            tforce="GFA",
        )
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(10, 50),
            price=random.randint(1000, 1500),
            side="Sell",
            trader=context["traders"][3],
            tforce="GFA",
        )
        ordersMod.pegged_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(10, 50),
            side="Buy",
            trader=context["traders"][0],
            tforce="GTC",
            pegRef="bestBidPrice",
            pegOffset=random.randint(1000, 1500) * -1,
        )
        ordersMod.pegged_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(10, 50),
            side="Sell",
            trader=context["traders"][1],
            tforce="GTC",
            pegRef="bestOfferPrice",
            pegOffset=random.randint(1000, 1500),
        )
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(10, 50),
            price=random.randint(4000, 8000),
            side="Sell",
            trader=context["traders"][6],
            tforce="GFA",
        )
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(10, 50),
            price=random.randint(2000, 11000),
            side="Buy",
            trader=context["traders"][7],
            tforce="GFA",
        )
        ordersMod.limit_order_submit(
            context,
            market=context["MarketID"],
            size=random.randint(10, 50),
            price=random.randint(5000, 10000),
            side="Buy",
            trader=context["traders"][8],
            tforce="GFA",
        )
        time.sleep(0.5)
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=random.randint(1000, 5000),
        side="Buy",
        price=random.randint(1000, 15000),
        trader=context["traders"][0],
        tforce="GFN",
    )
    ordersMod.limit_order_submit(
        context,
        market=context["MarketID"],
        size=random.randint(1000, 5000),
        side="Sell",
        price=random.randint(1000, 15000),
        trader=context["traders"][1],
        tforce="GFN",
    )


@pytest.mark.skip(reason="sanity")
@pytest.mark.stag
def test_PeggedSubmit(grpc_stub_trd_data, limit_order_submit, pegged_order_submit):
    context["pubkeys"]["djordje"] = "d9ede99f10f21cf4b438391c8410aedd034839fd040bba049da6e74ef5d33acf"
    for i in range(25):
        ordersMod.limit_order_submit(
            context,
            market="1F0BB6EB5703B099",
            size=random.randint(500, 1050),
            price=random.randint(4100, 4200),
            side="Buy",
            trader="djordje",
            tforce="GFN",
        )

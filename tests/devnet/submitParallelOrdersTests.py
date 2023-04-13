import time
import pytest
import asyncio
from tests import conftest
from vega.api.v1 import core as trd
from concurrent.futures import ThreadPoolExecutor

MarketID = "VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67"

traders_batch_1 = ["p_tt1", "p_tt2", "p_tta", "p_ttb"]
traders_batch_2 = ["p_tt3", "p_tt4", "p_ttc", "p_ttd"]
traders_batch_3 = ["p_tt5", "p_tt6", "p_tte", "p_ttf"]
traders_batch_4 = ["p_tt7", "p_tt8", "p_ttg", "p_tth"]
traders_batch_5 = ["p_tt9", "p_tt10", "p_ttj", "p_ttk"]
traders_batch_6 = ["p_tt11", "p_tt12", "p_ttl", "p_ttm"]
traders_batch_7 = ["p_tt13", "p_tt14", "p_ttn", "p_tto"]
traders_batch_8 = ["p_tt15", "p_tt16", "p_ttp", "p_ttq"]

_executor = ThreadPoolExecutor(200)


def pytest_namespace():
    return {"VUSD_ID": None}


# @pytest.fixture(scope='module')
# def event_loop():
#     loop = asyncio.get_event_loop()
#     yield loop
#     loop.close()


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd_v2.ObserveGovernanceRequest(partyID=pubKey)
    return api.grpc_stub_trd_data_v2.ObserveGovernance(pprop_sub_req, timeout=70)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd_v2.ObserveVotesRequest(partyID=pubKey)
    return api.grpc_stub_trd_data_v2.ObserveVotes(votes_sub_req, timeout=10)


@pytest.fixture(scope="module")
def setup_Wallets(grpc_stub_trd, wallet_create_auth, DepositAsset, CheckMarketData):
    def _setup_Wallet(traders):
        for trader in traders:
            pubKey = walletsMod.wallet_create_auth(trader, good_pass)
            context["pubkeys"][trader] = pubKey
            astsMod.deposit_asset(context, trader_id=trader, pubKey=pubKey, asset_id=pytest.VUSD_ID, amount=10000000)
            conftest.orders[trader] = []
            print(trader, " - ", pubKey)

    return _setup_Wallet
    # yield
    # CheckMarketData(marketId=MarketID,
    #                 markPrice=17,
    #                 openInterest=147)


@pytest.fixture(scope="module")
def submitVerifyLimitOrder(limit_order_submit, find_and_verify_order_event, get_order_by_id, Verify_Order):
    def _subVerLimOrd(order_batch):
        for i in range(len(order_batch)):
            expSec = None
            if order_batch[i][4] == "GTT":
                expSec = 120
            ord_ref, ord_id = ordersMod.limit_order_submit(
                context,
                market=MarketID,
                size=order_batch[i][0],
                price=order_batch[i][1],
                side=order_batch[i][2],
                trader=order_batch[i][3],
                tforce=order_batch[i][4],
                expireInSecs=expSec,
            )
            ord_id = ordersMod.find_and_verify_order_event(
                context,
                market=MarketID,
                trader=order_batch[i][3],
                size=order_batch[i][0],
                price=order_batch[i][1],
                # status='Active',
                ordRef=ord_ref,
                tforce=order_batch[i][4],
                ordtype="Limit",
            )
            order = ordersMod.get_order_by_id(ord_id)
            ordersMod.Verify_Order(
                context,
                order,
                id=ord_id,
                marketId=MarketID,
                partyId=order_batch[i][3],
                size=str(order_batch[i][0]),
                price=str(order_batch[i][1]),
                tif=order_batch[i][4],
                side=order_batch[i][2],
                kind="Limit",
            )

    return _subVerLimOrd
    # yield
    # print(conftest.orders)
    # print([(x, y) for x, y in conftest.orders.items() if y != []])
    # assert len([(x, y) for x, y in conftest.orders.items() if y != []]) == 1


@pytest.fixture(scope="module")
def submitVerifyMarketOrder(market_order_submit, find_and_verify_order_event, get_order_by_id, Verify_Order):
    def _subVerMrktOrd(order_batch):
        for i in range(len(order_batch)):
            ord_ref, ord_id = ordersMod.market_order_submit(
                context,
                market=MarketID,
                size=order_batch[i][0],
                side=order_batch[i][1],
                trader=order_batch[i][2],
                tforce=order_batch[i][3],
            )
            ord_id = ordersMod.find_and_verify_order_event(
                context,
                market=MarketID,
                trader=order_batch[i][2],
                size=order_batch[i][0],
                ordRef=ord_ref,
                tforce=order_batch[i][3],
                ordtype="Market",
            )
            order = ordersMod.get_order_by_id(ord_id)
            ordersMod.Verify_Order(
                context,
                order,
                id=ord_id,
                marketId=MarketID,
                partyId=order_batch[i][2],
                size=str(order_batch[i][0]),
                tif=order_batch[i][3],
                side=order_batch[i][1],
                kind="Market",
            )

    return _subVerMrktOrd


orders_batch_1 = [
    [20, 12, "Buy", traders_batch_1[0], "GTC"],
    [3, 11, "Buy", traders_batch_1[1], "GTC"],
    [10, 15, "Sell", traders_batch_1[2], "GTC"],
    [12, 20, "Sell", traders_batch_1[3], "GTC"],
    [10, 15, "Buy", traders_batch_1[0], "GTC"],
    [4, 12, "Buy", traders_batch_1[1], "GTC"],
    [12, 17, "Sell", traders_batch_1[2], "GTC"],
    [10, 18, "Sell", traders_batch_1[3], "GTC"],
]


def test_GTCOrders(limit_order_submit, setup_Wallets, submitVerifyLimitOrder):
    """
    GTC Orders submission in parallel
    with other orders.
    """
    setup_Wallets(traders=traders_batch_1)
    submitVerifyLimitOrder(orders_batch_1)


orders_batch_2 = [
    [15, 25, "Buy", traders_batch_2[0], "GTT"],
    [9, 20, "Buy", traders_batch_2[1], "GTT"],
    [10, 26, "Sell", traders_batch_2[2], "GTT"],
    [12, 27, "Sell", traders_batch_2[3], "GTT"],
    [6, 21, "Buy", traders_batch_2[1], "GTT"],
    [12, 22, "Sell", traders_batch_2[2], "GTT"],
    [13, 24, "Sell", traders_batch_2[3], "GTT"],
]


def test_GTTOrder(setup_Wallets, submitVerifyLimitOrder):
    """
    GTT Order submission in parallel.
    """
    setup_Wallets(traders=traders_batch_2)
    submitVerifyLimitOrder(orders_batch_2)


orders_batch_3 = [
    [25, "Buy", traders_batch_3[0], "FOK"],
    [15, "Sell", traders_batch_3[1], "FOK"],
    [19, "Buy", traders_batch_3[2], "FOK"],
    [18, "Sell", traders_batch_3[3], "FOK"],
    [19, "Buy", traders_batch_3[0], "FOK"],
    [20, "Sell", traders_batch_3[1], "FOK"],
    [21, "Buy", traders_batch_3[2], "FOK"],
    [10, "Sell", traders_batch_3[3], "FOK"],
]


def test_FOKOrder(setup_Wallets, submitVerifyMarketOrder):
    """
    FOK Order submission in parallel.
    """
    setup_Wallets(traders=traders_batch_3)
    submitVerifyMarketOrder(orders_batch_3)


orders_batch_4 = [
    [20, "Sell", traders_batch_4[0], "IOC"],
    [15, "Buy", traders_batch_4[1], "IOC"],
    [17, "Sell", traders_batch_4[2], "IOC"],
    [16, "Buy", traders_batch_4[3], "IOC"],
    [12, "Sell", traders_batch_4[0], "IOC"],
    [13, "Buy", traders_batch_4[1], "IOC"],
    [10, "Sell", traders_batch_4[2], "IOC"],
    [12, "Buy", traders_batch_4[3], "IOC"],
]


def test_IOCOrder(setup_Wallets, submitVerifyMarketOrder):
    """
    IOC Order submission in parallel.
    """
    setup_Wallets(traders=traders_batch_4)
    submitVerifyMarketOrder(orders_batch_4)


orders_batch_5 = [
    [20, "Buy", traders_batch_5[0], "FOK"],
    [15, "Buy", traders_batch_5[1], "IOC"],
    [10, "Buy", traders_batch_5[2], "FOK"],
    [12, "Sell", traders_batch_5[3], "IOC"],
    [5, "Buy", traders_batch_5[0], "FOK"],
    [8, "Buy", traders_batch_5[1], "IOC"],
    [7, "Buy", traders_batch_5[2], "FOK"],
    [22, "Sell", traders_batch_5[3], "IOC"],
]


def test_MixMarket(setup_Wallets, submitVerifyMarketOrder):
    """
    Mixed Market Order submission in parallel.
    """
    setup_Wallets(traders=traders_batch_5)
    submitVerifyMarketOrder(orders_batch_5)


orders_batch_6 = [
    [2, 15, "Sell", traders_batch_6[0], "IOC"],
    [6, 17, "Buy", traders_batch_6[1], "GTC"],
    [2, 15, "Sell", traders_batch_6[2], "FOK"],
    [8, 12, "Buy", traders_batch_6[3], "FOK"],
    [6, 15, "Sell", traders_batch_6[0], "IOC"],
    [13, 17, "Buy", traders_batch_6[1], "GTC"],
    [14, 15, "Sell", traders_batch_6[2], "FOK"],
    [22, 12, "Buy", traders_batch_6[3], "FOK"],
]


def test_MixLimit(setup_Wallets, submitVerifyLimitOrder):
    """
    Mixed Limit Order submission in parallel.
    """
    setup_Wallets(traders=traders_batch_6)
    submitVerifyLimitOrder(orders_batch_6)


orders_batch_7 = [
    [2, 20, "Sell", traders_batch_7[0], "GTC"],
    [6, 2, "Buy", traders_batch_7[1], "GTC"],
    [2, 21, "Sell", traders_batch_7[2], "GTC"],
    [8, 4, "Buy", traders_batch_7[3], "GTC"],
    [6, 20, "Sell", traders_batch_7[0], "GTC"],
    [4, 2, "Buy", traders_batch_7[1], "GTC"],
    [3, 20, "Sell", traders_batch_7[2], "GTC"],
    [1, 3, "Buy", traders_batch_7[3], "GTC"],
]


def test_Amendments(
    limit_order_submit,
    setup_Wallets,
    amend_order,
    find_and_verify_order_event,
    get_order_by_id,
    Verify_Order,
):
    setup_Wallets(traders=traders_batch_7)
    order_batch = orders_batch_7
    for i in range(len(order_batch)):
        ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
            context,
            market=MarketID,
            size=order_batch[i][0],
            price=order_batch[i][1],
            side=order_batch[i][2],
            trader=order_batch[i][3],
            tforce=order_batch[i][4],
        )
        ord_id = ordersMod.find_and_verify_order_event(
            context,
            market=MarketID,
            trader=order_batch[i][3],
            size=order_batch[i][0],
            price=order_batch[i][1],
            status="Active",
            ordRef=ord_ref_1,
            tforce=order_batch[i][4],
            ordtype="Limit",
        )
        ordersMod.amend_order(
            context,
            market=MarketID,
            trader=order_batch[i][3],
            orderId=ord_id,
            sizeDelta=2,
        )
        time.sleep(5)
        order = ordersMod.get_order_by_id(ord_id)
        ordersMod.Verify_Order(
            context,
            order,
            id=ord_id,
            marketId=MarketID,
            partyId=order_batch[i][3],
            size=str(order_batch[i][0] + 2),
            price=str(order_batch[i][1]),
            remaining=str(order_batch[i][0] + 2),
            tif=order_batch[i][4],
            status="Active",
            side=order_batch[i][2],
            kind="Limit",
        )


orders_batch_8 = [
    [15, 5, "Buy", traders_batch_8[0], "GTT"],
    [9, 6, "Buy", traders_batch_8[1], "GTT"],
    [10, 29, "Sell", traders_batch_8[2], "GTT"],
    [12, 27, "Sell", traders_batch_8[3], "GTT"],
    [6, 4, "Buy", traders_batch_8[1], "GTT"],
    [15, 21, "Sell", traders_batch_8[2], "GTT"],
    [19, 24, "Sell", traders_batch_8[3], "GTT"],
]


def test_Cancellations(
    limit_order_submit,
    setup_Wallets,
    amend_order,
    find_and_verify_order_event,
    get_order_by_id,
    cancel_order,
):
    """
    Cancel Order submission in parallel.
    """
    setup_Wallets(traders=traders_batch_8)
    order_batch = orders_batch_8
    for i in range(len(order_batch)):
        ord_ref_1, ord_id_1 = ordersMod.limit_order_submit(
            context,
            market=MarketID,
            size=order_batch[i][0],
            price=order_batch[i][1],
            side=order_batch[i][2],
            trader=order_batch[i][3],
            tforce=order_batch[i][4],
            expireInSecs=120,
        )
        ordId = ordersMod.find_and_verify_order_event(
            context,
            market=MarketID,
            trader=order_batch[i][3],
            size=order_batch[i][0],
            price=order_batch[i][1],
            status="Active",
            ordRef=ord_ref_1,
            tforce=order_batch[i][4],
            ordtype="Limit",
        )
        time.sleep(2)
        ordersMod.cancel_order(context, market=MarketID, trader=order_batch[i][3], orderId=ordId)
        time.sleep(3)


async def test_EnactBuiltInAsset(
    wallet_create_auth,
    grpc_stub_trd_data,
    NewBuiltInAsset_Proposal_Chain_Submission,
    SubmitVoteForProposal,
    DepositAsset,
    NewMarket_Proposal_Chain_Submission,
    CheckFinalProposalState,
    FindProposalVoteOnStream,
):
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    context["pubkeys"][ruser] = pubKey
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=100,
    )
    ref = utils.stringRand(15)
    print(ref)
    sym = "GTK"
    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=ruser,
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name="George Token",
        sym=sym,
        totalSupply="100000000000",
        decimals=5,
        maxDeposit=100000000,
    )

    prop_id = None

    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor, party_votes_sub, context["pubkeys"][ruser], grpc_stub_trd_data
    )
    assert SubmitVoteForProposal(None, trader=ruser, propID=prop_id, voteYN="Y")
    assert FindProposalVoteOnStream(vstrm, trader=ruser, propID=prop_id, voteYN="Y")


async def test_NewMarketProposal_Enacted(
    wallet_create_auth,
    CheckVoteForProposalId,
    CheckFinalProposalState,
    DepositAsset,
    SubmitVoteForProposal,
    NewMarket_Proposal_Chain_Submission,
    FindProposalVoteOnStream,
    grpc_stub_trd_data,
):
    """
    Votes Yes on an Open New Market Proposal.
    Proposal is Enacted
    """
    ruser = utils.stringRand(10)
    pubKey = walletsMod.wallet_create_auth(ruser, good_pass)
    print(pubKey)
    astsMod.deposit_asset(
        context,
        trader_id=ruser,
        pubKey=pubKey,
        asset_id="d1984e3d365faa05bcafbe41f50f90e3663ee7c0da22bb1e24b164e9532691b2",
        amount=1000,
    )
    ref = utils.stringRand(15)
    print(ref)
    new_market_submission(
        trader=ruser,
        ref=ref,
        tickSize=1,
        closeTimeOffSec=7,
        enactTimeOffSec=7,
        validTimeOffSec=1,
        ins_code="CRYPTO:GBPUSD/NOV20",
        ins_name="NOV 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="USD",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5,
    )
    prop_id = None
    vstrm = await asyncio.get_event_loop().run_in_executor(
        _executor, party_votes_sub, context["pubkeys"][ruser], grpc_stub_trd_data
    )
    assert SubmitVoteForProposal(None, trader=ruser, propID=prop_id, voteYN="Y")
    assert FindProposalVoteOnStream(vstrm, trader=ruser, propID=prop_id, voteYN="Y") is True
    assert CheckFinalProposalState(ref=ref, state="Enacted", partyId=ruser) is not None

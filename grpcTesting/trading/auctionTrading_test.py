import pytest
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from grpcTesting import conftest
from proto.api import trading as trd

from proto import (
    events_pb2 as events
)

global evtsBusStrm
global mdstream
_executor = ThreadPoolExecutor(2)
traders = []
for n in range(5):
    traders.append(conftest.stringRand(10))


def pytest_configure():
    pytest.AssetID_Declined = None
    pytest.AssetID_Open = None
    pytest.AssetID_Passed = None
    pytest.AssetID_Rejected = None


def get_test_asset_id(state):
    if state == 'Declined':
        return pytest.AssetID_Declined
    if state == 'Open':
        return pytest.AssetID_Open
    if state == 'Passed':
        return pytest.AssetID_Passed
    if state == 'Rejected':
        pytest.AssetID_Rejected
    return None


def pytest_namespace():
    return {'AssetID_Enacted': None,
            'MarketID_Enacted': None,
            'ProposalID_Enacted': None
            }


def trades_subscribe_req(marketId, pubKey, grpc_stub_trd_data):
    trd_sub_req = trd.TradesSubscribeRequest(
        marketID=marketId, partyID=pubKey)
    return grpc_stub_trd_data.TradesSubscribe(
        trd_sub_req, timeout=120)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=10)


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def setup_BuiltIn_Asset_Market_Proposal(
        rp_logger, CheckMrktDataStream,
        DepositAsset, grpc_stub_trd_data,
        NewBuiltInAsset_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        wallet_create_auth, GetIdAssertProposal,
        NewMarket_Proposal_Chain_Submission,
        CheckFinalProposalState,
        Vote_Registered_Proposal
):
    global evtsBusStrm
    global mdstream
    auctDuration = 120
    for trader in traders[:3]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        print(trader, "- ", pubKey)
    # ENACTED Asset
    ref = conftest.stringRand(15)
    print(ref)
    sym = 'GTK'
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.party_proposals_sub,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=traders[0],
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name='George Token',
        sym=sym,
        totalSupply='100000000000',
        decimals=5,
        maxDeposit=100000000
    )

    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId=traders[0])

    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys[traders[1]],
                         grpc_stub_trd_data)

    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[1],
                                          propID=prop_id,
                                          voteYN='Y')

    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[1],
                                    propID=prop_id,
                                    voteYN='Y')

    asset_id = GetIdAssertProposal(stream=pprops,
                                   ref=ref,
                                   state='Enacted',
                                   partyId=traders[0])
    print(asset_id)
    pytest.AssetID_Enacted = asset_id
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=100000)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.party_proposals_sub,
                        conftest.walletsPubKeys[traders[1]],
                        grpc_stub_trd_data)
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        trader=traders[1],
        ref=ref,
        tickSize=1,
        closeTimeOffSec=6,
        enactTimeOffSec=6,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-12-30T22:59:59Z',
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1, dec=5,
        openAuctDur=auctDuration
    )
    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId=traders[1])

    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys[traders[2]],
                         grpc_stub_trd_data)

    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[2],
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[2],
                                    propID=prop_id,
                                    voteYN='Y')
    # time.sleep(2)
    # GetIdAssertProposal(stream=pprops,
    #                     ref=ref,
    #                     state='Passed',
    #                     partyId=traders[0])

    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId=traders[1]) is not None
    pytest.MarketID_Enacted = prop_id
    pytest.ProposalID_Enacted = prop_id
    mdstream = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.mdata_sub,
                        prop_id,
                        grpc_stub_trd_data)
    CheckMrktDataStream(mdstream, markPrice=1,
                        mrktStatus='Auction',
                        auctDur=auctDuration)
    # CheckMrktDataStream(mdstream, markPrice=1,
    #                     mrktStatus='OpenAuction',
    #                     auctDur=auctDuration)

    evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_ALL]
    evtsBusStrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.events_bus_sub,
                        grpc_stub_trd_data,
                        evtBusTypeList,
                        pytest.MarketID_Enacted
                        )


@pytest.mark.parametrize("param_req", ['IOC',
                                       'FOK'
                                       ],
                         indirect=True)
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2306")
def test_LimitOrderTypesNotAllowed(param_req,
                                   Limit_Order_Submit,
                                   CheckOrderOnStream,
                                   GetMarkPrice):
    """
    Submit Limit order types which are not allowed during
    the Auction.
    """
    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    print(mprice)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=int(mprice) * 10000,
                              side='Buy',
                              trader=traders[0],
                              tforce=param_req)
    CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        price=int(mprice) * 10000,
        size=5,
        side='Buy',
        status='Rejected',
        tforce=param_req,
        ordtype='Limit')


@pytest.mark.skip(reason="WIP")
def test_NoMarketOrderDuringAuction(Market_Order_Submit,
                                    Verify_Order, Get_Order_ByRef):
    """
    Submitting Market order during an
    Auction period is not allowed.
    """
    oref = Market_Order_Submit(market=pytest.MarketID_Enacted,
                               size=25,
                               side='Sell',
                               trader=traders[0],
                               tforce='FOK')
    time.sleep(5)
    order = Get_Order_ByRef(oref)
    print(order)
    Verify_Order(order,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[0],
                 size='25',
                 remaining='25',
                 tif='FOK',
                 status='Rejected',
                 side='Sell',
                 kind='Market')


@pytest.mark.asyncio
async def test_SubmitGFN_ContTrading(
        CheckOrderOnStream,
        Limit_Order_Submit,
        GetMarkPrice,
):
    """
    Submits GFN orders during Auctions trading.
    Orders are Rejected.
    """
    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    ord_ref = Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=5, side='Sell',
        price=int(mprice) * 10000,
        trader=traders[1],
        tforce='GFN')
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[1],
        ordRef=ord_ref,
        size=5,
        side='Sell',
        status='Rejected',
        reason='GFNDuringAuction',
        tforce='GFN',
        ordtype='Limit') is not None


@pytest.mark.asyncio
async def test_Amend_GFA_SizePrice(Amend_Order,
                                   CheckOrderOnStream,
                                   Limit_Order_Submit,
                                   GetMarkPrice):
    """
    Amends size and price of the GFA order.
    """

    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=6,
                              price=int(mprice) * 12000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=6,
        side='Buy',
        status='Active',
        tforce='GFA',
        ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=int(mprice) * 5000,
                sizeDelta=-3
                )
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        price=5000,
        size=3,
        side='Buy',
        status='Active',
        tforce='GFA',
        ordtype='Limit') is not None


@pytest.mark.asyncio
async def test_Amend_GFA_ZeroSize(Amend_Order,
                                  CheckOrderOnStream,
                                  Limit_Order_Submit,
                                  GetMarkPrice):
    """
    Amends size of the GFA order to 0.
    Order should be Cancelled.
    """

    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=int(mprice) * 10000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Active',
        tforce='GFA',
        ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                sizeDelta=-5
                )
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Cancelled',
        tforce='GFA',
        ordtype='Limit') is not None


@pytest.mark.asyncio
async def test_Amend_GFA_NegSize(Amend_Order,
                                 CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 GetMarkPrice):
    """
    Amends size of the GFA order to less than original
    size.
    Order should be Cancelled.
    """

    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=int(mprice) * 10000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Active',
        tforce='GFA',
        ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                sizeDelta=-10
                )
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Cancelled',
        tforce='GFA',
        ordtype='Limit') is not None


@pytest.mark.asyncio
async def test_Amend_GTC_to_GFA(Amend_Order,
                                CheckOrderOnStream,
                                Verify_Order, Limit_Order_Submit,
                                Get_Order_ById, GetMarkPrice):
    """
    User attempts to amends GTC order to GFA order.
    Order cannot be amended.
    """

    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=int(mprice) * 8000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GTC')
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Active',
        tforce='GTC',
        ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                timeInForce='GFA'
                )
    # CheckOrderOnStream(
    #     market=pytest.MarketID_Enacted,
    #     trader=traders[0],
    #     ordRef=oref,
    #     size=5,
    #     side='Buy',
    #     price=str(int(mprice) * 8000),
    #     reason='NoAmendGFAorGFN',
    #     status='Active',
    #     tforce='GTC',
    #     ordtype='Limit')
    time.sleep(2)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[0],
                 size='5',
                 price=str(int(mprice) * 8000),
                 remaining='5',
                 tif='GTC',
                 status='Active',
                 side='Buy',
                 kind='Limit')


@pytest.mark.asyncio
async def test_Amend_GTT_to_GFA(Amend_Order,
                                CheckOrderOnStream,
                                Verify_Order, Limit_Order_Submit,
                                Get_Order_ById, GetMarkPrice):
    """
    User attempts to amends GTT order to GFA order.
    Order cannot be amended.
    """

    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=5,
                              price=int(mprice) * 9000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GTT',
                              expireInSecs=120)
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Active',
        tforce='GTT',
        ordtype='Limit')
    time.sleep(2)
    Amend_Order(market=pytest.MarketID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                timeInForce='GFA'
                )
    # assert CheckOrderOnStream(
    #     market=pytest.MarketID_Enacted,
    #     trader=traders[0],
    #     ordRef=oref,
    #     size=5,
    #     price=str(int(mprice) * 9000),
    #     side='Buy',
    #     reason='NoAmendGFAorGFN',
    #     status='Active',
    #     tforce='GTT',
    #     ordtype='Limit') is not None
    time.sleep(2)
    order = Get_Order_ById(ord_id)
    Verify_Order(order, id=ord_id,
                 marketId=pytest.MarketID_Enacted,
                 partyId=traders[0],
                 size='5',
                 price=str(int(mprice) * 9000),
                 remaining='5',
                 tif='GTT',
                 status='Active',
                 side='Buy',
                 kind='Limit')


def test_Cancel_GFAOrder(CheckOrderOnStream, Limit_Order_Submit,
                         Cancel_Order):
    """
    User Submits a GFA order.
    Order is Active before being Cancelled.
    Order status is set to Cancelled.
    """
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=10,
                                   price=4000, side='Sell',
                                   trader=traders[0],
                                   tforce='GFA')
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=traders[0],
                               size=10,
                               price=4000, status='Active',
                               ordRef=ord_ref_1,
                               tforce='GFA',
                               ordtype='Limit')
    assert isinstance(ordId, str)
    time.sleep(2)
    Cancel_Order(market=pytest.MarketID_Enacted,
                 trader=traders[0], orderId=ordId)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=10,
                              price=4000, status='Cancelled',
                              ordRef=ord_ref_1,
                              tforce='GFA',
                              ordtype='Limit') == ordId


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2306")
def test_SubmitIncorrectTiFs(
        CheckOrderOnStream,
        Market_Order_Submit
):
    """
    Submits Market
    FOK/IOC orders during Auction trading.
    Orders are Rejected as the trading mode
    is in Auction.
    """
    oref = Market_Order_Submit(market=pytest.MarketID_Enacted,
                               size=5,
                               side='Buy',
                               trader=traders[0],
                               tforce='FOK')
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Rejected',
        tforce='FOK',
        ordtype='Market') is not None

    oref = Market_Order_Submit(market=pytest.MarketID_Enacted,
                               size=5,
                               side='Buy',
                               trader=traders[0],
                               tforce='IOC')
    assert CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[0],
        ordRef=oref,
        size=5,
        side='Buy',
        status='Rejected',
        tforce='IOC',
        ordtype='Market') is not None


# def test_MarginCheck(CheckOrderOnStream, Limit_Order_Submit,
#                          Cancel_Order):
#     """
#     User Submits a GFA order.
#     Order is Active before being Cancelled.
#     Order status is set to Cancelled.
#     """
#     ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted, size=10,
#                                    price=4000, side='Sell',
#                                    trader=traders[0],
#                                    tforce='GFA')
#     ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
#                                trader=traders[0],
#                                size=10,
#                                price=4000, status='Active',
#                                ordRef=ord_ref_1,
#                                tforce='GFA',
#                                ordtype='Limit')
#     assert isinstance(ordId, str)


@pytest.mark.asyncio
async def test_OpenAuction_Trade(grpc_stub_trd_data, CheckTrade,
                                 CheckOrderOnStream,
                                 Limit_Order_Submit,
                                 EventsDataStream, GetMarkPrice,
                                 CheckMrktDataStream,
                                 CheckMarketAcctBal,
                                 GetInfraAccountBal, GetOrdersByMarket):
    """
    First trade for the Opening Auction
    """
    global mdstream
    global evtsBusStrm
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        trades_subscribe_req,
                        pytest.MarketID_Enacted,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    mprice = GetMarkPrice(marketId=pytest.MarketID_Enacted)
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=int(mprice) * 10000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GFA')
    ord_ref = Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=5, side='Sell',
        price=int(mprice) * 10000,
        trader=traders[1],
        tforce='GFA')
    ord_id = CheckOrderOnStream(
        market=pytest.MarketID_Enacted,
        trader=traders[1],
        ordRef=ord_ref,
        size=5,
        side='Sell',
        status='Active',
        tforce='GFA',
        ordtype='Limit')

    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=5,
                       price=int(mprice) * 10000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GFA')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=5, side='Sell',
        price=int(mprice) + 10000,
        trader=traders[1],
        tforce='GFA')
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=4, price=int(mprice) * 3000,
                                   side='Buy',
                                   trader=traders[2],
                                   tforce='GFA',
                                   )
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[2],
                              size=4,
                              price=int(mprice) * 3000,
                              status='Active',
                              ordRef=ord_ref_1,
                              tforce='GFA',
                              ordtype='Limit') is not None
    assert ord_id is not None
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=3, price=int(mprice) * 3000,
                              side='Sell',
                              trader=traders[3],
                              tforce='GFA')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[3],
                              size=3,
                              price=int(mprice) * 3000,
                              status='Active',
                              remaining=3,
                              ordRef=oref,
                              tforce='GFA',
                              ordtype='Limit') is not None
    assert CheckMrktDataStream(mdstream, markPrice=1,
                               mrktStatus='Auction') is True
    # assert CheckMrktDataStream(mdstream, markPrice=1,
    #                            mrktStatus='OpenAuction') is True
    assert CheckMrktDataStream(mdstream, markPrice=10000,
                               mrktStatus='Continuous') is True
    # pytest.set_trace()
    assert CheckTrade(
        tstrm, sOrdId=ord_id, buyer=traders[0],
        seller=traders[1],
        price=10000, size=2) is True
    m_orders = GetOrdersByMarket(pytest.MarketID_Enacted)
    if not m_orders:
        assert False, "Expected orders but got none for: {}".format(
            pytest.MarketID_Enacted)
    for i in range(0, len(m_orders['orders'])):
        if 'timeInForce' in m_orders['orders'][i]:
            if m_orders['orders'][i]['timeInForce'] == \
                    conftest.statusDict.get('GFA'):
                if m_orders['orders'][i]['status'] != \
                        conftest.statusDict.get(
                            'Cancelled') or \
                        m_orders['orders'][i]['status'] != \
                        conftest.statusDict.get('Filled'):
                    assert False, "GFA order not Cancelled/Filled: {}".format(
                        m_orders['orders'][i]
                    )
    # EventsDataStream(evtsBusStrm)
    # CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
    #                    acctype='Insurance',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance='0')
    # assert GetInfraAccountBal(pytest.AssetID_Enacted) == '0'
    # CheckMarketAcctBal(marketId=pytest.MarketID_Enacted,
    #                    acctype='Liquidity',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance='0')

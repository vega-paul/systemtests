import pytest
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from CoreTesting import conftest
from proto.api import trading as trd

global evtsBusStrm
global mdstream
global mdstream_auct_no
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
async def setup_BuiltIn_Asset_AuctionMarkets(
        rp_logger, NewMarket, CheckMrktDataStream,
        DepositAsset, grpc_stub_trd_data,
        EBusMarketAccounts, NewAsset, Limit_Order_Submit,
        wallet_create_auth, CheckOrderOnStream,
        CheckMarketData,

):
    for trader in traders[:3]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=100)
        print(trader, "- ", pubKey)
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=100000000)
    pytest.MarketID_Enacted = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, sgm=2.0, openAuctDur=10,
        horizon=[5, 10], probability=[0.95, 0.99], auctExt=[6, 8])
    oref = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                              size=1,
                              price=100000,
                              side='Buy',
                              trader=traders[0],
                              tforce='GFA')
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader=traders[0],
                              size=1,
                              price=100000,
                              status='Active',
                              ordRef=oref,
                              tforce='GFA',
                              ordtype='Limit') is not None
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100000,
        trader=traders[1],
        tforce='GFA')
    time.sleep(11)
    CheckMarketData(marketId=pytest.MarketID_Enacted, state='Continuous')
    # to be removed once #2664 fixed
    Limit_Order_Submit(market=pytest.MarketID_Enacted,
                       size=1,
                       price=100000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=100000,
        trader=traders[1],
        tforce='GTC')


@pytest.mark.asyncio
async def test_TriggerBreachNonPersistentOrder(
        grpc_stub_trd_data,
        CheckOrderOnStream,
        Limit_Order_Submit,
        NewMarket, GetMarkPrice,
        CheckMarketData, EBusMarketAccounts,
        GetFeeFactorForMarket,
):
    """
    Auction is extended as the trigger has been hit.
    """
    time.sleep(1)
    oref = Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Sell',
        price=99844,
        trader=traders[1],
        tforce='GTC')
    ordId = CheckOrderOnStream(market=pytest.MarketID_Enacted,
                               trader=traders[1],
                               size=1,
                               price=99844,
                               status='Active',
                               ordRef=oref,
                               tforce='GTC',
                               ordtype='Limit')
    Limit_Order_Submit(
        market=pytest.MarketID_Enacted, size=1, side='Buy',
        price=99844,
        trader=traders[0],
        tforce='FOK')

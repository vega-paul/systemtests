import pytest
from grpcTesting import conftest
from proto.api import trading as trd
from proto import vega
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor

vt_req = trd.VegaTimeResponse()
global MarketID
MarketID = None
_executor = ThreadPoolExecutor(2)


def pytest_namespace():
    return {'VUSD_ID': None}


traders = ['tt_1', 'tt_2', 'tt_7',
           'tt_8', 'tt_9', 'tt_10',
           'tt_11', 'tt_12', 'tt_13',
           'tt_14', 'tt_16']


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                FindAssetId,
                                DepositAsset,
                                GetActiveNetworkOrder):
    pytest.VUSD_ID = FindAssetId('VUSD')
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        # req = trd.NotifyTraderAccountRequest(
        #     notif=vega.NotifyTraderAccount(traderID=token, amount=10000000)
        # )
        # response = grpc_stub_trd.NotifyTraderAccount(req)
        # assert (str(response).rstrip('\n') == "submitted: true")
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=10000000)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.VUSD_ID,
                     amount=10000000)
        print(trader, "- ", pubKey)
    pubKey = wallet_create_auth('tt_3', conftest.good_pass)
    # req = trd.NotifyTraderAccountRequest(
    #     notif=vega.NotifyTraderAccount(traderID=token, amount=10000000)
    # )
    # response = grpc_stub_trd.NotifyTraderAccount(req)
    # assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_3'] = pubKey
    DepositAsset(partyId='tt_3',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=10000000)
    DepositAsset(partyId='tt_3',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=10000000)
    pubKey = wallet_create_auth('tt_4', conftest.good_pass)
    # req = trd.NotifyTraderAccountRequest(
    #     notif=vega.NotifyTraderAccount(traderID=token, amount=500000)
    # )
    # response = grpc_stub_trd.NotifyTraderAccount(req)
    # assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_4'] = pubKey
    DepositAsset(partyId='tt_4',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=500000)
    DepositAsset(partyId='tt_4',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=500000)

    pubKey = wallet_create_auth('tt_5', conftest.good_pass)
    # req = trd.NotifyTraderAccountRequest(
    #     # notif=vega.NotifyTraderAccount(traderID=token, amount=1000)
    #     notif=vega.NotifyTraderAccount(traderID=token, amount=100)
    # )
    # response = grpc_stub_trd.NotifyTraderAccount(req)
    # assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_5'] = pubKey
    DepositAsset(partyId='tt_5',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=100)
    DepositAsset(partyId='tt_5',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100)

    pubKey = wallet_create_auth('tt_15', conftest.good_pass)
    # req = trd.NotifyTraderAccountRequest(
    #     # notif=vega.NotifyTraderAccount(traderID=token, amount=1000)
    #     notif=vega.NotifyTraderAccount(traderID=token, amount=100)
    # )
    # response = grpc_stub_trd.NotifyTraderAccount(req)
    # assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_15'] = pubKey
    DepositAsset(partyId='tt_15',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=100)
    DepositAsset(partyId='tt_15',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100)
    pubKey = wallet_create_auth('tt_6', conftest.good_pass)
    # req = trd.NotifyTraderAccountRequest(
    #     notif=vega.NotifyTraderAccount(traderID=token, amount=100000000)
    # )
    # response = grpc_stub_trd.NotifyTraderAccount(req)
    # assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_6'] = pubKey
    DepositAsset(partyId='tt_6',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=100000000)
    DepositAsset(partyId='tt_6',
                 pubKey=pubKey,
                 assetId=pytest.VUSD_ID,
                 amount=100000000)
    for trder in conftest.walletsPubKeys:
        print(trder, "- ", conftest.walletsPubKeys[trder])
    yield
    assert GetActiveNetworkOrder() is None


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope='module')
def party_prop_sub(grpc_stub_trd_data):
    def _party_prop(pKey):
        pprop_sub_req = trd.ObservePartyProposalsRequest(
            partyID=pKey)
        return grpc_stub_trd_data.ObservePartyProposals(
            pprop_sub_req, timeout=40)

    return _party_prop


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=120)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=5)


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def create_Test_Proposals(
        NewMarket_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        Vote_Registered_Proposal,
        GetIdAssertProposal,
        CheckFinalProposalState,
        grpc_stub_trd_data
):
    # ENACTED
    ref = conftest.stringRand(15)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['tt_1'],
                        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader='tt_1',
        ref=ref,
        tickSize=1,
        closeTimeOffSec=7,
        enactTimeOffSec=7,
        validTimeOffSec=1,
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        f_maturity='2020-08-30T22:59:59Z',
        f_asset=pytest.VUSD_ID,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )

    prop_id = GetIdAssertProposal(stream=pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='tt_1')
    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys['tt_2'],
                         grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(None, trader='tt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    assert Vote_Registered_Proposal(vstrm,
                                    trader='tt_2',
                                    propID=prop_id,
                                    voteYN='Y')
    # assert GetIdAssertProposal(stream=pprops,
    #                            ref=ref,
    #                            state='Passed',
    #                            partyId='tt_1') is not None
    time.sleep(7)
    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId='pt_1') is not None
    conftest.trades.MarketID = prop_id


'''
GTC order is matched with another GTC order.
'''


def test_TradeGTC_ToGTC(grpc_stub_trd_data, CheckOrderOnStream,
                        Limit_Order_Submit,
                        CheckTradeByOrderId):
    conftest.trades.test_TradeGTC_ToGTC(grpc_stub_trd_data,
                                        CheckOrderOnStream,
                                        Limit_Order_Submit,
                                        CheckTradeByOrderId)


'''
GTT order is matched with another GTT order
'''


def test_TradeGTT_ToGTT(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId):
    conftest.trades.test_TradeGTT_ToGTT(grpc_stub_trd_data,
                                        Limit_Order_Submit,
                                        CheckOrderOnStream,
                                        CheckTradeByOrderId)


'''
GTC order is matched with another IOC order
'''


def test_TradeGTC_ToIOC(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        Market_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId):
    conftest.trades.test_TradeGTC_ToIOC(grpc_stub_trd_data,
                                        Limit_Order_Submit,
                                        Market_Order_Submit,
                                        CheckOrderOnStream,
                                        CheckTradeByOrderId)


'''
GTC order is matched with another FOK order
'''


def test_TradeGTC_ToFOK(grpc_stub_trd_data,
                        Market_Order_Submit,
                        CheckOrderOnStream,
                        Limit_Order_Submit,
                        CheckTradeByOrderId):
    conftest.trades.test_TradeGTC_ToFOK(grpc_stub_trd_data,
                                        Market_Order_Submit,
                                        CheckOrderOnStream,
                                        Limit_Order_Submit,
                                        CheckTradeByOrderId)


'''
Check trades from the parties that traded in previous
tests.
'''


def test_TradesByParty(grpc_stub_trd_data):
    conftest.trades.test_TradesByParty(grpc_stub_trd_data)


'''
Check positions of the parties that
traded in previous tests.
'''


def test_PositionsByParty(grpc_stub_trd_data):
    conftest.trades.test_PositionsByParty(grpc_stub_trd_data)


'''
Generate trades that will close out trader tt_5
'''


def test_CloseOutTraderBuyOrders(Limit_Order_Submit,
                                 Market_Order_Submit,
                                 CheckTransfers,
                                 CheckTradesForParty,
                                 CheckPositionsForParty,
                                 CheckTraderAcctBal,
                                 AssertMarkPrice,
                                 AssertLastTrade,
                                 CheckMarketAcctBal,
                                 CheckNetworkOrder):
    conftest.trades.test_CloseOutTraderBuyOrders(Limit_Order_Submit,
                                                 Market_Order_Submit,
                                                 CheckTransfers,
                                                 CheckTradesForParty,
                                                 CheckPositionsForParty,
                                                 CheckTraderAcctBal,
                                                 AssertMarkPrice,
                                                 AssertLastTrade,
                                                 CheckMarketAcctBal,
                                                 CheckNetworkOrder)


def test_CloseOutTraderSellOrders(Limit_Order_Submit,
                                  Market_Order_Submit,
                                  CheckTransfers,
                                  CheckTradesForParty,
                                  CheckPositionsForParty,
                                  CheckTraderAcctBal,
                                  AssertMarkPrice,
                                  AssertLastTrade,
                                  CheckMarketAcctBal,
                                  CheckNetworkOrder):
    conftest.trades.test_CloseOutTraderSellOrders(Limit_Order_Submit,
                                                  Market_Order_Submit,
                                                  CheckTransfers,
                                                  CheckTradesForParty,
                                                  CheckPositionsForParty,
                                                  CheckTraderAcctBal,
                                                  AssertMarkPrice,
                                                  AssertLastTrade,
                                                  CheckMarketAcctBal,
                                                  CheckNetworkOrder)


'''
Check trades for the market.
'''


def test_TradesByMarket(grpc_stub_trd_data):
    conftest.trades.test_TradesByMarket(grpc_stub_trd_data)


'''
GTT trade is matched with an IOC trade
'''


def test_TradeGTT_ToIOC(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId,
                        AssertMarkPrice):
    conftest.trades.test_TradeGTT_ToIOC(grpc_stub_trd_data,
                                        Limit_Order_Submit,
                                        CheckOrderOnStream,
                                        CheckTradeByOrderId,
                                        AssertMarkPrice)


'''
GTT trade is matched with an FOK trade
'''


def test_TradeGTT_ToFOK(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId,
                        Market_Order_Submit,
                        AssertMarkPrice):
    conftest.trades.test_TradeGTT_ToFOK(grpc_stub_trd_data,
                                        Limit_Order_Submit,
                                        CheckOrderOnStream,
                                        CheckTradeByOrderId,
                                        Market_Order_Submit,
                                        AssertMarkPrice)


def test_NoTradeGTC_ToStopped(grpc_stub_trd_data,
                              Market_Order_Submit,
                              CheckOrderOnStream,
                              Limit_Order_Submit,
                              GetMarkPrice,
                              CheckTradeByOrderId):
    conftest.trades.test_NoTradeGTC_ToStopped(grpc_stub_trd_data,
                                              Market_Order_Submit,
                                              CheckOrderOnStream,
                                              Limit_Order_Submit,
                                              GetMarkPrice,
                                              CheckTradeByOrderId)

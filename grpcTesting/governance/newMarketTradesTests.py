import json
import pytest
import time
from google.protobuf.json_format import MessageToJson
from grpc import conftest
from proto import vega
from proto.api import trading as trd
import asyncio
from concurrent.futures import ThreadPoolExecutor

vt_req = trd.VegaTimeResponse()
global MarketID
MarketID = None
_executor = ThreadPoolExecutor(2)


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                traders=['tt_1', 'tt_2', 'tt_7']):
    for trader in traders:
        token = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega.NotifyTraderAccount(traderID=token, amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert (str(response).rstrip('\n') == "submitted: true")
        conftest.walletsPubKeys[trader] = token
        print(trader, "- ", token)
    token = wallet_create_auth('tt_3', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=token, amount=10000000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_3'] = token

    token = wallet_create_auth('tt_4', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=token, amount=500000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_4'] = token

    token = wallet_create_auth('tt_5', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=token, amount=1000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_5'] = token

    token = wallet_create_auth('tt_6', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega.NotifyTraderAccount(traderID=token, amount=100000000)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['tt_6'] = token
    for trder in conftest.walletsPubKeys:
        print(trder, "- ", conftest.walletsPubKeys[trder])


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=120)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=20)


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def create_Test_Proposals(
        NewMarket_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        GetIdAssertProposal,
        grpc_stub_trd_data
):
    # ENACTED
    ref = conftest.stringRand(15)
    mrktId = conftest.stringRand(25)
    print(ref)
    pprops = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_proposals_sub,
                        conftest.walletsPubKeys['tt_1'],
                        grpc_stub_trd_data)
    NewMarket_Proposal_Chain_Submission(
        trader='tt_1',
        ref=ref,
        marketId=mrktId,
        tickSize=1,
        closeTimeOffSec=5,
        enactTimeOffSec=5,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Open',
                                  partyId='tt_1')
    vstrm = await asyncio.get_event_loop() \
        .run_in_executor(_executor,
                         party_votes_sub,
                         conftest.walletsPubKeys['tt_2'],
                         grpc_stub_trd_data)
    assert Vote_Proposal_Chain_Submission(vstrm, trader='tt_2',
                                          propID=prop_id,
                                          voteYN='Y')
    prop_id = GetIdAssertProposal(pprops,
                                  ref=ref,
                                  state='Enacted',
                                  partyId='tt_1')

    global MarketID
    MarketID = prop_id


'''
GTC order is matched with another GTC order.
'''


def test_TradeGTC_ToGTC(grpc_stub_trd_data, CheckOrderOnStream,
                        Limit_Order_Submit,
                        CheckTradeByOrderId):
    Limit_Order_Submit(market=MarketID,
                       size=19,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTC')

    ord_ref = Limit_Order_Submit(market=MarketID,
                                 size=19,
                                 price=100,
                                 side='Sell',
                                 trader='tt_2',
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=MarketID,
                                trader='tt_2', size=19,
                                price=100,
                                status='Filled',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')

    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='19'
    )


'''
GTT order is matched with another GTT order
'''


def test_TradeGTT_ToGTT(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId):
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref = Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side='Sell',
        trader='tt_2',
        tforce='GTT',
        expireInSecs=120)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status='Filled',
        tforce='GTT',
        ordtype='Limit')
    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )


'''
GTC order is matched with another IOC order
'''


def test_TradeGTC_ToIOC(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        Market_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId):
    Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side='Buy',
        trader='tt_1',
        tforce='GTC')
    ord_ref = Market_Order_Submit(market=MarketID,
                                  size=50,
                                  side='Sell',
                                  trader='tt_2',
                                  tforce='IOC')
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status='Filled',
        tforce='IOC',
        ordtype='Market')
    assert isinstance(ord_id, str)

    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )


'''
GTC order is matched with another FOK order
'''


def test_TradeGTC_ToFOK(grpc_stub_trd_data,
                        Market_Order_Submit,
                        CheckOrderOnStream,
                        Limit_Order_Submit,
                        CheckTradeByOrderId):
    Limit_Order_Submit(market=MarketID,
                       size=20,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTC')
    ord_ref = Market_Order_Submit(
        market=MarketID, size=20, side='Sell',
        trader='tt_2',
        tforce='FOK')
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref, size=20,
        status='Filled',
        tforce='FOK',
        ordtype='Market')
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='20'
    )


'''
Check trades from the parties that traded in previous
tests.
'''


def test_TradesByParty(grpc_stub_trd_data):
    request = trd.TradesByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_1'])
    response = grpc_stub_trd_data.TradesByParty(request)
    tt_1_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    request = trd.TradesByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_2'])
    response = grpc_stub_trd_data.TradesByParty(request)
    tt_2_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    assert (len(tt_1_jsons['trades']) == len(tt_2_jsons['trades']))


'''
Check positions of the parties that
traded in previous tests.
'''


def test_PositionsByParty(grpc_stub_trd_data):
    request = trd.PositionsByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_1'])
    response = grpc_stub_trd_data.PositionsByParty(request)
    tt_1_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    request = trd.PositionsByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_2'])
    response = grpc_stub_trd_data.PositionsByParty(request)
    tt_2_jsons = json.loads(MessageToJson(response,
                                          including_default_value_fields=True))
    assert (abs(int(tt_1_jsons['positions'][0]['openVolume']))
            == abs(int(tt_2_jsons['positions'][0]['openVolume'])))
    assert (abs(int(tt_1_jsons['positions'][0]['unrealisedPNL']))
            == abs(int(tt_2_jsons['positions'][0]['unrealisedPNL'])))
    assert (abs(int(tt_1_jsons['positions'][0]['realisedPNL']))
            == abs(int(tt_2_jsons['positions'][0]['realisedPNL'])))
    assert (int(tt_1_jsons['positions'][0]['averageEntryPrice'])
            == int(tt_2_jsons['positions'][0]['averageEntryPrice']))


'''
Generate trades that will close out trader tt_5
'''


def test_CloseOutTradeGen(Limit_Order_Submit,
                          Market_Order_Submit,
                          CheckTransfers):
    for i in range(0, 50):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Buy',
                           trader='tt_4',
                           tforce='GTC')
    for i in range(0, 50):
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Buy',
                           trader='tt_5',
                           tforce='GTC')
        Limit_Order_Submit(market=MarketID,
                           size=2,
                           price=150,
                           side='Sell',
                           trader='tt_6',
                           tforce='GTC')
        # time.sleep(0.5)
    Limit_Order_Submit(market=MarketID,
                       size=25,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTC')
    Market_Order_Submit(market=MarketID,
                        size=25,
                        side='Sell',
                        trader='tt_2',
                        tforce='FOK')

    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTT',
                       expireInSecs=120)
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Sell',
                       trader='tt_2',
                       tforce='GTT',
                       expireInSecs=120)
    # CheckTransfers()
    time.sleep(20)


'''
Check trades for the market.
'''


def test_TradesByMarket(grpc_stub_trd_data):
    request = trd.TradesByMarketRequest(marketID=MarketID)
    response = grpc_stub_trd_data.TradesByMarket(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (len(jsons['trades']) > 0)


def test_CheckClosedOutTraderPositionsBalance(grpc_stub_trd_data,
                                              CheckMarketAcctBal,
                                              AssertMarkPrice,
                                              AssertLastTrade):
    request = trd.TradesByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_1'])
    response = grpc_stub_trd_data.TradesByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    print(jsons)
    # assert (len(jsons['trades']) == 6)

    net_ords_cnt = 0
    for i in range(0, len(jsons['trades'])):
        if jsons['trades'][i]['seller'] == 'network':
            net_ords_cnt += 1
            assert \
                jsons['trades'][i]['type'] \
                == conftest.tradeTypeStrD.get('CloseOutGood')
    assert net_ords_cnt == 2, "Network Close Out Good trades mismatch"

    request = trd.PositionsByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_5'])
    response = grpc_stub_trd_data.PositionsByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    assert (abs(int(jsons['positions'][0]['openVolume'])) == 0)
    assert (abs(int(jsons['positions'][0]['unrealisedPNL'])) == 0)
    # rem com
    assert int(jsons['positions'][0]['realisedPNL']) == -1000
    assert (int(jsons['positions'][0]['averageEntryPrice']) == 0)

    request = trd.OrdersByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_5'])
    response = grpc_stub_trd_data.OrdersByParty(request)
    jsons = json.loads(
        MessageToJson(
            response, including_default_value_fields=True))
    net_ords_cnt = 0
    print(jsons)
    for i in range(0, len(jsons['orders'])):
        if jsons['orders'][i]['type'] == \
                conftest.orderTypeStrD.get('Network'):
            net_ords_cnt += 1
            assert \
                jsons['orders'][i]['side'] \
                == conftest.sideStrD.get('Sell')
            assert \
                jsons['orders'][i]['status'] \
                == conftest.statusStrD.get('Filled')
            assert jsons['orders'][i]['reference'] \
                .startswith('distressed')
            assert \
                jsons['orders'][i]['timeInForce'] \
                == conftest.tifStrD.get('FOK')
            assert jsons['orders'][i]['remaining'] == '0'
    assert net_ords_cnt == 1, "Network Close Out Bad Orders mismatch"

    request = trd.TradesByPartyRequest(
        partyID=conftest.walletsPubKeys['tt_5'])
    response = grpc_stub_trd_data.TradesByParty(request)
    jsons = json.loads(MessageToJson(response,
                                     including_default_value_fields=True))
    net_ords_cnt = 0
    for i in range(0, len(jsons['trades'])):
        if jsons['trades'][i]['buyer'] == 'network':
            net_ords_cnt += 1
            assert \
                jsons['trades'][i]['type'] \
                == conftest.tradeTypeStrD.get('CloseOutBad')
    assert net_ords_cnt == 1, "Network Close Out Bad trades mismatch"

    request = trd.PartyAccountsRequest(
        partyID=conftest.walletsPubKeys['tt_5'])
    response = grpc_stub_trd_data.PartyAccounts(request)
    if response:
        jsons = json.loads(MessageToJson(response,
                                         including_default_value_fields=True))
        i = 0
        for i in range(0, len(jsons['accounts'])):
            assert (jsons['accounts'][i]['owner'] ==
                    conftest.walletsPubKeys['tt_5'])
            if jsons['accounts'][i]['asset'] == 'VUSD':
                assert jsons['accounts'][i]['balance'] == '0', \
                    "Balance not 0 for: %s" % jsons['accounts'][i]['asset']
    else:
        assert False
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Insurance',
                       asset='VUSD',
                       balance='1000')
    AssertMarkPrice(MarketID, '150')
    AssertLastTrade(marketId=MarketID,
                    price='100',
                    buyer='network',
                    seller='tt_5',
                    size='75')


'''
GTT trade is matched with an IOC trade
'''


def test_TradeGTT_ToIOC(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId):
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref = Limit_Order_Submit(
        market=MarketID,
        size=50,
        price=100,
        side='Sell',
        trader='tt_2',
        tforce='GTT',
        expireInSecs=120)
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status='Filled',
        tforce='GTT',
        ordtype='Limit')
    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )


'''
GTT trade is matched with an FOK trade
'''


def test_TradeGTT_ToFOK(grpc_stub_trd_data,
                        Limit_Order_Submit,
                        CheckOrderOnStream,
                        CheckTradeByOrderId,
                        Market_Order_Submit):
    Limit_Order_Submit(market=MarketID,
                       size=50,
                       price=100,
                       side='Buy',
                       trader='tt_1',
                       tforce='GTT',
                       expireInSecs=120)
    ord_ref = Market_Order_Submit(
        market=MarketID,
        size=50,
        side='Sell',
        trader='tt_2',
        tforce='FOK')
    ord_id = CheckOrderOnStream(
        market=MarketID,
        trader='tt_2',
        ordRef=ord_ref,
        size=50,
        status='Filled',
        tforce='FOK',
        ordtype='Market')
    assert ord_id is not None
    CheckTradeByOrderId(
        direction='sell',
        orderId=ord_id,
        buyer='tt_1',
        seller='tt_2',
        price='100',
        size='50'
    )

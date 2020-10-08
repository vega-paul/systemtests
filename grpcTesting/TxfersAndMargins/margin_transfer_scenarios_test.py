import asyncio
import pytest
from grpcTesting import conftest
from proto.api import trading as trd
from concurrent.futures import ThreadPoolExecutor
vt_req = trd.VegaTimeResponse()

_executor = ThreadPoolExecutor(20)


def pytest_namespace():
    return {'AssetID_Enacted': None,
            'MrktID_Enacted': None,
            'MrktID_1_Enacted': None,
            'ProposalID_Enacted': None,
            'Mfee': None,
            'Lfee': None,
            'Ifee': None
            }


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def party_proposals_sub(pubKey, grpc_stub_trd_data):
    pprop_sub_req = trd.ObservePartyProposalsRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyProposals(
        pprop_sub_req, timeout=180)


def party_votes_sub(pubKey, grpc_stub_trd_data):
    votes_sub_req = trd.ObservePartyVotesRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.ObservePartyVotes(
        votes_sub_req, timeout=10)


def marginlevs_sub(market, pubKey, grpc_stub_trd_data):
    margins_sub_req = trd.MarginLevelsSubscribeRequest(
        marketID=market, partyID=pubKey)

    return grpc_stub_trd_data.MarginLevelsSubscribe(
        margins_sub_req, timeout=15)


def acct_sub(market, pubKey, asset, accttype, grpc_stub_trd_data):
    accounts_sub_req = trd.AccountsSubscribeRequest(
        marketID=market, partyID=pubKey, asset=asset)
    accounts_sub_req.type = conftest.accTypeDict.get(accttype)
    return grpc_stub_trd_data.AccountsSubscribe(
        accounts_sub_req, timeout=300)


def party_positions_sub(pubKey, grpc_stub_trd_data):
    ppos_req = trd.PositionsSubscribeRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.PositionsSubscribe(
        ppos_req, timeout=10)


def mdata_sub(marketId, grpc_stub_trd_data):
    mdata_sub_req = trd.MarketsDataSubscribeRequest(
        marketID=marketId)
    return grpc_stub_trd_data.MarketsDataSubscribe(
        mdata_sub_req, timeout=120)


traders = []
for n in range(3):
    traders.append(conftest.stringRand(10))

global m_acc_sub
global g_acc_sub
global mainTrader


class Accounts(object):
    def __init__(self):
        self.genBal = 0
        self.marginBal = 0


class Margins(object):
    def __init__(self):
        self.initMarg = 0
        self.collRel = 0
        self.srchLev = 0
        self.maintMarg = 0


class Trader(object):
    def __init__(self, pkey):
        self.pubKey = pkey
        self.accounts = Accounts()
        self.margins = Margins()

    def setGenAccount(self, bal):
        self.accounts.genBal = bal

    def setMargAccount(self, bal):
        self.accounts.marginBal = bal

    def getGenAccount(self):
        return self.accounts.genBal

    def getMargAccount(self):
        return self.accounts.marginBal

    def setInitMarg(self, imarg):
        self.margins.initMarg = imarg

    def getInitMarg(self):
        return self.margins.initMarg

    def setCollRel(self, crel):
        self.margins.collRel = crel

    def getCollRel(self):
        return self.margins.collRel

    def setMaintMarg(self, mmarg):
        self.margins.maintMarg = mmarg

    def getMaintMarg(self):
        return self.margins.maintMarg

    def setSrchLev(self, slev):
        self.margins.srchLev = slev

    def getSrchLev(self):
        return self.margins.srchLev


@pytest.mark.asyncio
@pytest.fixture(scope='module', autouse=True)
async def setup_SlippageTraders(
        rp_logger, grpc_stub_trd,
        GetIdAssertProposal, wallet_create_auth,
        NewBuiltInAsset_Proposal_Chain_Submission,
        grpc_stub_trd_data, DepositAsset,
        Vote_Proposal_Chain_Submission,
        Limit_Order_Submit, CheckFinalProposalState,
        GetMarkPrice, Vote_Registered_Proposal,
        NewMarket_Proposal_Chain_Submission):
    global m_acc_sub
    global g_acc_sub
    global mainTrader
    for trader in traders:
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
                        party_proposals_sub,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    rp_logger.info("Step1. Propose New Builtin Asset - GTK")
    NewBuiltInAsset_Proposal_Chain_Submission(
        trader=traders[0],
        ref=ref,
        closeTimeOffSec=30,
        enactTimeOffSec=35,
        validTimeOffSec=20,
        name='George Token',
        sym=sym,
        totalSupply='10000000000000',
        decimals=5,
        maxDeposit=100000000000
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
    rp_logger.info("Step2. Vote Y on proposed Asset - GTK")
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[1],
                                          propID=prop_id,
                                          voteYN='Y')
    rp_logger.info("Step3. Vote another Y on proposed Asset - GTK")
    assert Vote_Registered_Proposal(vstrm,
                                    trader=traders[1],
                                    propID=prop_id,
                                    voteYN='Y')
    rp_logger.info("Step4. Check Asset Enacted after voting closed")
    asset_id = GetIdAssertProposal(stream=pprops,
                                   ref=ref,
                                   state='Enacted',
                                   partyId=traders[0])
    print(asset_id)
    pytest.AssetID_Enacted = asset_id

    # Enacted Market
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        trader=traders[0],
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
        rmod_ravp=0.001,
        rmod_tau=0.00011407711613050400,
        rmodp_r=0.016,
        rmodp_sgm=2.5,
        rmodp_mu=0, dec=5
    )
    prop_id = GetIdAssertProposal(
        stream=pprops,
        ref=ref,
        state='Open',
        partyId=traders[0])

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
    assert CheckFinalProposalState(ref=ref,
                                   state='Enacted',
                                   partyId=traders[0]) is not None
    pytest.MrktID_Enacted = prop_id
    pytest.ProposalID_Enacted = prop_id
    m_acc_sub = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        acct_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[2]],
                        pytest.AssetID_Enacted,
                        'Margin',
                        grpc_stub_trd_data)
    g_acc_sub = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        acct_sub,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[2]],
                        pytest.AssetID_Enacted,
                        'General',
                        grpc_stub_trd_data)
    # evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_ALL]
    # evtsBusStrm = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     conftest.events_bus_sub,
    #                     grpc_stub_trd_data,
    #                     evtBusTypeList
    #                     # pytest.MrktID_Enacted
    #                     )
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        print(trader, ' - ', pubKey)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=1000000000)
    mainTrader = Trader(conftest.walletsPubKeys[traders[2]])
    mainTrader.setGenAccount(1000000000)
    # transferStrm = await asyncio.get_event_loop(). \
    #     run_in_executor(_executor,
    #                     conftest.transfers_subscribe_req,
    #                     grpc_stub_trd_data)
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
    print(mprice)
    mprice = 10000000
    # for i in range(5):
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=1,
                       price=mprice + 500000, side='Sell',
                       trader=traders[0],
                       tforce='GTC')
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=1,
                       price=mprice - 500000, side='Buy',
                       trader=traders[1],
                       tforce='GTC')


orders_batch_1 = [[1, 10000000, 'Buy', traders[0], 'GTC'],
                  [1, 10000000, 'Sell', traders[2], 'GTC']
                  ]
acc_bals = {'general': 995688721,
            'margin': 4311279}
# margin_calcs = {'init': 4311279,
#                 'maint': 1437093,
#                 'search': 2874186,
#                 'coll': 5748372}


def test_Scenario1(GetSubStreamAcc, Limit_Order_Submit):
    return True
    # global mainTrader
    # global m_acc_sub
    # global g_acc_sub
    # order_batch = orders_batch_1
    # for i in range(len(order_batch)):
    #     Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                        size=order_batch[i][0],
    #                        price=order_batch[i][1],
    #                        side=order_batch[i][2],
    #                        trader=order_batch[i][3],
    #                        tforce=order_batch[i][4])
    # # mainTrader.setInitMarg(margin_calcs.get('init'))
    # # mainTrader.setMaintMarg(margin_calcs.get('maint'))
    # # mainTrader.setSrchLev(margin_calcs.get('search'))
    # # mainTrader.setCollRel(margin_calcs.get('coll'))
    # # Limit_Order_Submit(market=pytest.MrktID_Enacted,
    # #                    size=1,
    # #                    price=10000000, side='Buy',
    # #                    trader=traders[0],
    # #                    tforce='GTC')
    # # Limit_Order_Submit(market=pytest.MrktID_Enacted,
    # #                    size=1,
    # #                    price=10000000, side='Sell',
    # #                    trader=traders[2],
    # #                    tforce='GTC')
    # assert GetSubStreamAcc(m_acc_sub, pytest.AssetID_Enacted,
    #                        'Margin', acc_bals.get('margin')), \
    #     "Margin acc bal not set to: {}".format(acc_bals.get('margin'))
    # assert GetSubStreamAcc(g_acc_sub, pytest.AssetID_Enacted,
    #                        'General', acc_bals.get('general')), \
    #     "General acc bal not set to: {}".format(acc_bals.get('general'))
    # mainTrader.setGenAccount(acc_bals.get('general'))
    # mainTrader.setMargAccount(acc_bals.get('margin'))

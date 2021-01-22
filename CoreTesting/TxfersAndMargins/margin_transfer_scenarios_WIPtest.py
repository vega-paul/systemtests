import asyncio
import pytest
import time
from CoreTesting import conftest
from proto.api import trading as trd
from concurrent.futures import ThreadPoolExecutor
from proto import events_pb2 as events

_executor = ThreadPoolExecutor(20)


def pytest_namespace():
    return {'AssetID_Enacted': None,
            'MrktID_Enacted': None,
            'MrktID_1_Enacted': None,
            'ProposalID_Enacted': None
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

global evtBusTypeList
global ebus
global mainTrader
global ord_id
global ord_id_1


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
        rp_logger, grpc_stub_trd, NewAsset,
        GetIdAssertProposal, NewMarket, wallet_create_auth,
        NewBuiltInAsset_Proposal_Chain_Submission,
        grpc_stub_trd_data, DepositAsset,
        Vote_Proposal_Chain_Submission, CheckOrderOnStream,
        Limit_Order_Submit, CheckFinalProposalState,
        GetMarkPrice, Vote_Registered_Proposal,
        NewMarket_Proposal_Chain_Submission):
    global evtBusTypeList
    global mainTrader
    global ebus
    global ord_id
    global ord_id_1
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        print(trader, "- ", pubKey)

    # ENACTED Asset
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1],
                                            maxDep=1000000000)

    # Enacted Market
    pytest.MrktID_Enacted = await NewMarket(
        proposer=traders[0], voter=traders[1],
        assetId=pytest.AssetID_Enacted, ravp=0.001,
        sgm=2.5, mu=0)
    # NewMarket_Proposal_Chain_Submission(
    #     trader=traders[0],
    #     ref=ref,
    #     tickSize=1,
    #     closeTimeOffSec=6,
    #     enactTimeOffSec=6,
    #     validTimeOffSec=1,
    #     ins_code='CRYPTO:GBPUSD/AUG20',
    #     ins_name='Aug 2020 GBP vs USD future',
    #     ins_base='GBP',
    #     ins_quote='USD',
    #     f_maturity='2020-12-30T22:59:59Z',
    #     f_asset=pytest.AssetID_Enacted,
    #     rmod_ravp=0.001,
    #     rmod_tau=0.00011407711613050400,
    #     rmodp_r=0.016,
    #     rmodp_sgm=2.5,
    #     rmodp_mu=0, dec=5
    # )
    evtBusTypeList = [events.BusEventType.BUS_EVENT_TYPE_TRANSFER_RESPONSES,
                      events.BusEventType.BUS_EVENT_TYPE_SETTLE_POSITION,
                      conftest.busEventTypeDict.get('Trade')['Val'],
                      events.BusEventType.BUS_EVENT_TYPE_ACCOUNT,
                      events.BusEventType.BUS_EVENT_TYPE_MARGIN_LEVELS]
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
    mprice = GetMarkPrice(pytest.MrktID_Enacted)
    print(mprice)
    mprice = 10000000
    # for i in range(5):
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=15)
    oref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                              size=1,
                              price=mprice + 500000, side='Sell',
                              trader=traders[0],
                              tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[0],
                                ordRef=oref, size=1,
                                status='Active',
                                tforce='GTC',
                                ordtype='Limit'
                                )
    oref_1 = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                size=1,
                                price=mprice - 500000, side='Buy',
                                trader=traders[1],
                                tforce='GTC')
    ord_id_1 = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                  trader=traders[1],
                                  ordRef=oref_1, size=1,
                                  status='Active',
                                  tforce='GTC',
                                  ordtype='Limit'
                                  )


orders_batch_1 = [[1, 10000000, 'Buy', traders[0], 'GTC'],
                  [1, 10000000, 'Sell', traders[2], 'GTC']
                  ]
acc_bals_1 = {'general': 995688721,
              'margin': 4311279}


# margin_calcs = {'init': 4311279,
#                 'maint': 1437093,
#                 'search': 2874186,
#                 'coll': 5748372}

@pytest.mark.asyncio
async def test_Scenario1(EBusGetAllEvents, GetAccBalListFromEBus,
                         Limit_Order_Submit):
    global mainTrader
    global evtBusTypeList
    global ebus
    # ebus = await conftest.events_bus_sub(
    #     grpc_stub_trd_data, evtBusTypeList)
    order_batch = orders_batch_1
    for i in range(len(order_batch)):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_batch[i][0],
                           price=order_batch[i][1],
                           side=order_batch[i][2],
                           trader=order_batch[i][3],
                           tforce=order_batch[i][4])
    # mainTrader.setInitMarg(margin_calcs.get('init'))
    # mainTrader.setMaintMarg(margin_calcs.get('maint'))
    # mainTrader.setSrchLev(margin_calcs.get('search'))
    # mainTrader.setCollRel(margin_calcs.get('coll'))
    # Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                    size=1,
    #                    price=10000000, side='Buy',
    #                    trader=traders[0],
    #                    tforce='GTC')
    # Limit_Order_Submit(market=pytest.MrktID_Enacted,
    #                    size=1,
    #                    price=10000000, side='Sell',
    #                    trader=traders[2],
    #                    tforce='GTC')
    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    balList = GetAccBalListFromEBus(allEvents, asset=pytest.AssetID_Enacted,
                                    accType='General',
                                    owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_1.get('general') in balList, \
        "General account balance of: {} not found " \
        "in the event bus".format(
            acc_bals_1.get('general'))
    balList = GetAccBalListFromEBus(
        allEvents, marketId=pytest.MrktID_Enacted,
        asset=pytest.AssetID_Enacted,
        accType='Margin',
        owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_1.get('margin') in balList, \
        "Margin account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_1.get('margin'))
    # print(allEvents)
    # mainTrader.setGenAccount(acc_bals_1.get('general'))
    # mainTrader.setMargAccount(acc_bals_1.get('margin'))


orders_batch_2 = [[1, 12000000, 'Buy', traders[1], 'GTC'],
                  [1, 12000000, 'Sell', traders[0], 'GTC']
                  ]

acc_bals_2 = {'general': 993126467,
              'margin before': 4873533,
              'margin after': 2311279}
txfers_2 = {'margin low': 2562254,
            'mtm loss': 2000000}


# @pytest.mark.skip
@pytest.mark.asyncio
async def test_Scenario2(EBusGetAllEvents, Amend_Order, GetTxfrBalListFromEBus,
                         grpc_stub_trd_data, GetAccBalListFromEBus,
                         Limit_Order_Submit):
    global mainTrader
    global evtBusTypeList
    global ebus
    global ord_id
    global ord_id_1
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=12500000)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id_1,
                price=11500000)
    time.sleep(3)
    order_batch = orders_batch_2
    for i in range(len(order_batch)):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_batch[i][0],
                           price=order_batch[i][1],
                           side=order_batch[i][2],
                           trader=order_batch[i][3],
                           tforce=order_batch[i][4])

    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    balList = GetAccBalListFromEBus(allEvents, asset=pytest.AssetID_Enacted,
                                    accType='General',
                                    owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_2.get('general') in balList, \
        "General account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_2.get('general'))
    balList = GetAccBalListFromEBus(
        allEvents, marketId=pytest.MrktID_Enacted,
        asset=pytest.AssetID_Enacted,
        accType='Margin',
        owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_2.get('margin before') in balList, \
        "Margin account balance before MTM of: {} not found" \
        "in the event bus".format(
            acc_bals_2.get('margin before'))
    assert acc_bals_2.get('margin after') in balList, \
        "Margin account balance after MTM of: {} not found" \
        "in the event bus".format(
            acc_bals_2.get('margin after'))
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[2]],
        toAcct=conftest.walletsPubKeys[traders[2]])
    print(txfrList)
    m_low_txfrs = [x[1] for x in txfrList if x[0] ==
                   conftest.txferTypeDict.get('MarginLow')['Name']]
    assert txfers_2.get('margin low') in m_low_txfrs, \
        "Low Margin transfer of: {} not found" \
        "in the event bus".format(
            txfers_2.get('margin low'))
    mtm_loss_txfrs = [x[1] for x in txfrList if x[0] ==
                      conftest.txferTypeDict.get('MtMLoss')['Name']]
    assert txfers_2.get('mtm loss') in mtm_loss_txfrs, \
        "MTM Loss transfer of: {} not found " \
        "in the event bus".format(
            txfers_2.get('mtm loss'))
    # print(allEvents)
    # mainTrader.setGenAccount(acc_bals_2.get('general'))
    # mainTrader.setMargAccount(acc_bals_2.get('margin'))


orders_batch_3 = [[1, 14000000, 'Buy', traders[1], 'GTC'],
                  [1, 14000000, 'Sell', traders[0], 'GTC']
                  ]

acc_bals_3 = {'general': 990564210,
              'margin before': 2873533,
              'margin after': 5435790}
txfers_3 = {'margin low': 2562257,
            'mtm loss': 2000000}


@pytest.mark.asyncio
async def test_Scenario3(EBusGetAllEvents, Amend_Order, GetTxfrBalListFromEBus,
                         grpc_stub_trd_data, GetAccBalListFromEBus,
                         Limit_Order_Submit):
    global mainTrader
    global evtBusTypeList
    global ebus
    global ord_id
    global ord_id_1
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=14500000)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id_1,
                price=13500000)
    time.sleep(3)
    order_batch = orders_batch_3
    for i in range(len(order_batch)):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_batch[i][0],
                           price=order_batch[i][1],
                           side=order_batch[i][2],
                           trader=order_batch[i][3],
                           tforce=order_batch[i][4])

    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    balList = GetAccBalListFromEBus(allEvents, asset=pytest.AssetID_Enacted,
                                    accType='General',
                                    owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_3.get('general') in balList, \
        "General account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_3.get('general'))
    balList = GetAccBalListFromEBus(
        allEvents, marketId=pytest.MrktID_Enacted,
        asset=pytest.AssetID_Enacted,
        accType='Margin',
        owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_3.get('margin before') in balList, \
        "Margin account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_3.get('margin before'))
    assert acc_bals_3.get('margin after') in balList, \
        "Margin account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_3.get('margin after'))
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[2]],
        toAcct=conftest.walletsPubKeys[traders[2]])
    m_low_txfrs = [x[1] for x in txfrList if x[0] ==
                   conftest.txferTypeDict.get('MarginLow')['Name']]
    assert txfers_3.get('margin low') in m_low_txfrs, \
        "Low Margin transfer of: {} not found" \
        "in the event bus".format(
            txfers_3.get('margin low'))
    mtm_loss_txfrs = [x[1] for x in txfrList if x[0] ==
                      conftest.txferTypeDict.get('MtMLoss')['Name']]
    assert txfers_3.get('mtm loss') in mtm_loss_txfrs, \
        "MTM Loss transfer of: {} not found" \
        "in the event bus".format(
            txfers_3.get('mtm loss'))
    # print(allEvents)
    # mainTrader.setGenAccount(acc_bals_3.get('general'))
    # mainTrader.setMargAccount(acc_bals_3.get('margin final'))


orders_batch_4 = [[1, 16000000, 'Buy', traders[1], 'GTC'],
                  [1, 16000000, 'Sell', traders[0], 'GTC']
                  ]

acc_bals_4 = {'general': 988001956,
              'margin before': 3435790,
              'margin after': 5998044}
txfers_4 = {'margin low': 2562254,
            'mtm loss': 2000000}


@pytest.mark.asyncio
async def test_Scenario4(EBusGetAllEvents, Amend_Order, GetTxfrBalListFromEBus,
                         grpc_stub_trd_data, GetAccBalListFromEBus,
                         Limit_Order_Submit):
    global mainTrader
    global evtBusTypeList
    global ebus
    global ord_id
    global ord_id_1
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=16500000)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id_1,
                price=15500000)
    order_batch = orders_batch_4
    for i in range(len(order_batch)):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_batch[i][0],
                           price=order_batch[i][1],
                           side=order_batch[i][2],
                           trader=order_batch[i][3],
                           tforce=order_batch[i][4])

    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    balList = GetAccBalListFromEBus(allEvents, asset=pytest.AssetID_Enacted,
                                    accType='General',
                                    owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_4.get('general') in balList, \
        "General account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_4.get('general'))
    balList = GetAccBalListFromEBus(
        allEvents, marketId=pytest.MrktID_Enacted,
        asset=pytest.AssetID_Enacted,
        accType='Margin',
        owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_4.get('margin before') in balList, \
        "Margin account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_4.get('margin before'))
    assert acc_bals_4.get('margin after') in balList, \
        "Margin account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_4.get('margin after'))
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[2]],
        toAcct=conftest.walletsPubKeys[traders[2]])
    m_low_txfrs = [x[1] for x in txfrList if x[0] ==
                   conftest.txferTypeDict.get('MarginLow')['Name']]
    assert txfers_4.get('margin low') in m_low_txfrs, \
        "Low Margin transfer of: {} not found" \
        "in the event bus".format(
            txfers_4.get('margin low'))
    mtm_loss_txfrs = [x[1] for x in txfrList if x[0] ==
                      conftest.txferTypeDict.get('MtMLoss')['Name']]
    assert txfers_4.get('mtm loss') in mtm_loss_txfrs, \
        "MTM Loss transfer of: {} not found" \
        "in the event bus".format(
            txfers_4.get('mtm loss'))
    # print(allEvents)
    # mainTrader.setGenAccount(acc_bals_4.get('general'))
    # mainTrader.setMargAccount(acc_bals_4.get('margin final'))


orders_batch_5 = [[1, 18000000, 'Buy', traders[1], 'GTC'],
                  [1, 18000000, 'Sell', traders[0], 'GTC']
                  ]

acc_bals_5 = {'general': 985439699,
              'margin before': 3998044,
              'margin after': 6560301}
txfers_5 = {'margin low': 2562257,
            'mtm loss': 2000000}


@pytest.mark.asyncio
async def test_Scenario5(EBusGetAllEvents, Amend_Order, GetTxfrBalListFromEBus,
                         grpc_stub_trd_data, GetAccBalListFromEBus,
                         Limit_Order_Submit):
    global mainTrader
    global evtBusTypeList
    global ebus
    global ord_id
    global ord_id_1
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=18500000)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id_1,
                price=17500000)
    order_batch = orders_batch_5
    for i in range(len(order_batch)):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_batch[i][0],
                           price=order_batch[i][1],
                           side=order_batch[i][2],
                           trader=order_batch[i][3],
                           tforce=order_batch[i][4])

    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    balList = GetAccBalListFromEBus(allEvents, asset=pytest.AssetID_Enacted,
                                    accType='General',
                                    owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_5.get('general') in balList, \
        "General account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_5.get('general'))
    balList = GetAccBalListFromEBus(
        allEvents, marketId=pytest.MrktID_Enacted,
        asset=pytest.AssetID_Enacted,
        accType='Margin',
        owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_5.get('margin before') in balList, \
        "Margin account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_5.get('margin before'))
    assert acc_bals_5.get('margin after') in balList, \
        "Margin account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_5.get('margin after'))
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[2]],
        toAcct=conftest.walletsPubKeys[traders[2]])
    m_low_txfrs = [x[1] for x in txfrList if x[0] ==
                   conftest.txferTypeDict.get('MarginLow')['Name']]
    assert txfers_5.get('margin low') in m_low_txfrs, \
        "Low Margin transfer of: {} not found" \
        "in the event bus".format(
            txfers_5.get('margin low'))
    mtm_loss_txfrs = [x[1] for x in txfrList if x[0] ==
                      conftest.txferTypeDict.get('MtMLoss')['Name']]
    assert txfers_5.get('mtm loss') in mtm_loss_txfrs, \
        "MTM Loss transfer of: {} not found" \
        "in the event bus".format(
            txfers_5.get('mtm loss'))
    # print(allEvents)
    # mainTrader.setGenAccount(acc_bals_5.get('general'))
    # mainTrader.setMargAccount(acc_bals_5.get('margin final'))


orders_batch_6 = [[1, 18000000, 'Buy', traders[1], 'GTC'],
                  [1, 18000000, 'Sell', traders[0], 'GTC']
                  ]

acc_bals_6 = {'general': 985439699,
              'margin before': 3998044,
              'margin after': 6560301}
txfers_6 = {'margin low': 2562257}


@pytest.mark.asyncio
async def test_Scenario6(EBusGetAllEvents, Amend_Order, GetTxfrBalListFromEBus,
                         grpc_stub_trd_data, GetAccBalListFromEBus,
                         Limit_Order_Submit):
    global mainTrader
    global evtBusTypeList
    global ebus
    global ord_id
    global ord_id_1
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=18500000)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id_1,
                price=17500000)
    time.sleep(5)
    order_batch = orders_batch_6
    for i in range(len(order_batch)):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_batch[i][0],
                           price=order_batch[i][1],
                           side=order_batch[i][2],
                           trader=order_batch[i][3],
                           tforce=order_batch[i][4])

    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    assert "No events" in GetAccBalListFromEBus(
        allEvents, asset=pytest.AssetID_Enacted,
        accType='General',
        owner=conftest.walletsPubKeys[traders[2]])
    assert "No events" in GetAccBalListFromEBus(
        allEvents, marketId=pytest.MrktID_Enacted,
        asset=pytest.AssetID_Enacted,
        accType='Margin',
        owner=conftest.walletsPubKeys[traders[2]])
    assert "No events" in GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[2]],
        toAcct=conftest.walletsPubKeys[traders[2]])
    # print(allEvents)
    # mainTrader.setGenAccount(acc_bals_6.get('general'))
    # mainTrader.setMargAccount(acc_bals_6.get('margin final'))


orders_batch_7 = [[1, 14000000, 'Buy', traders[0], 'GTC'],
                  [1, 14000000, 'Sell', traders[1], 'GTC']
                  ]

acc_bals_7 = {'general': 990564210,
              'margin after': 10560301}
txfers_7 = {'margin high': 5124511,
            'mtm win': 4000000}


@pytest.mark.asyncio
async def test_Scenario7(EBusGetAllEvents, Amend_Order, GetTxfrBalListFromEBus,
                         grpc_stub_trd_data, GetAccBalListFromEBus,
                         Limit_Order_Submit):
    global mainTrader
    global evtBusTypeList
    global ebus
    global ord_id
    global ord_id_1
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id_1,
                price=13500000)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=14500000)
    time.sleep(5)
    order_batch = orders_batch_7
    for i in range(len(order_batch)):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_batch[i][0],
                           price=order_batch[i][1],
                           side=order_batch[i][2],
                           trader=order_batch[i][3],
                           tforce=order_batch[i][4])

    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    balList = GetAccBalListFromEBus(allEvents, asset=pytest.AssetID_Enacted,
                                    accType='General',
                                    owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_7.get('general') in balList, \
        "General account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_7.get('general'))
    balList = GetAccBalListFromEBus(
        allEvents, marketId=pytest.MrktID_Enacted,
        asset=pytest.AssetID_Enacted,
        accType='Margin',
        owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_7.get('margin after') in balList, \
        "Margin account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_7.get('margin after'))
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[2]],
        toAcct=conftest.walletsPubKeys[traders[2]])
    m_low_txfrs = [x[1] for x in txfrList if x[0] ==
                   conftest.txferTypeDict.get('MarginHigh')['Name']]
    assert txfers_7.get('margin high') in m_low_txfrs, \
        "High Margin transfer of: {} not found" \
        "in the event bus".format(
            txfers_7.get('margin high'))
    mtm_win_txfrs = [x[1] for x in txfrList if x[0] ==
                     conftest.txferTypeDict.get('MtMWin')['Name']]
    assert txfers_7.get('mtm win') in mtm_win_txfrs, \
        "MTM Win transfer of: {} not found" \
        "in the event bus".format(
            txfers_7.get('mtm win'))
    # print(allEvents)
    # mainTrader.setGenAccount(acc_bals_7.get('general'))
    # mainTrader.setMargAccount(acc_bals_7.get('margin final'))


orders_batch_8 = [[1, 12000000, 'Buy', traders[0], 'GTC'],
                  [1, 12000000, 'Sell', traders[1], 'GTC']
                  ]

acc_bals_8 = {'general': 993126467,
              'margin before': 7435790,
              'margin after': 4873533}
txfers_8 = {'margin high': 2562257,
            'mtm win': 2000000}


@pytest.mark.asyncio
async def test_Scenario8(EBusGetAllEvents, Amend_Order, GetTxfrBalListFromEBus,
                         grpc_stub_trd_data, GetAccBalListFromEBus,
                         Limit_Order_Submit):
    global mainTrader
    global evtBusTypeList
    global ebus
    global ord_id
    global ord_id_1
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id_1,
                price=11500000)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=12500000)
    time.sleep(5)
    order_batch = orders_batch_8
    for i in range(len(order_batch)):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_batch[i][0],
                           price=order_batch[i][1],
                           side=order_batch[i][2],
                           trader=order_batch[i][3],
                           tforce=order_batch[i][4])

    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    balList = GetAccBalListFromEBus(allEvents, asset=pytest.AssetID_Enacted,
                                    accType='General',
                                    owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_8.get('general') in balList, \
        "General account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_8.get('general'))
    balList = GetAccBalListFromEBus(
        allEvents, marketId=pytest.MrktID_Enacted,
        asset=pytest.AssetID_Enacted,
        accType='Margin',
        owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_8.get('margin before') in balList, \
        "Margin account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_8.get('margin before'))
    assert acc_bals_8.get('margin after') in balList, \
        "Margin account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_8.get('margin after'))
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[2]],
        toAcct=conftest.walletsPubKeys[traders[2]])
    m_low_txfrs = [x[1] for x in txfrList if x[0] ==
                   conftest.txferTypeDict.get('MarginHigh')['Name']]
    assert txfers_8.get('margin high') in m_low_txfrs, \
        "High Margin transfer of: {} not found" \
        "in the event bus".format(
            txfers_8.get('margin high'))
    mtm_win_txfrs = [x[1] for x in txfrList if x[0] ==
                     conftest.txferTypeDict.get('MtMWin')['Name']]
    assert txfers_8.get('mtm win') in mtm_win_txfrs, \
        "MTM Win transfer of: {} not found" \
        "in the event bus".format(
            txfers_8.get('mtm win'))


orders_batch_9 = [[1, 11000000, 'Buy', traders[0], 'GTC'],
                  [1, 11000000, 'Sell', traders[1], 'GTC']
                  ]

acc_bals_9 = {
    'margin before': 5873533}
txfers_9 = {'mtm win': 1000000}


@pytest.mark.asyncio
async def test_Scenario9(EBusGetAllEvents, Amend_Order, GetTxfrBalListFromEBus,
                         grpc_stub_trd_data, GetAccBalListFromEBus,
                         Limit_Order_Submit):
    global mainTrader
    global evtBusTypeList
    global ebus
    global ord_id
    global ord_id_1
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id_1,
                price=10500000)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=11500000)
    time.sleep(5)
    order_batch = orders_batch_9
    for i in range(len(order_batch)):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_batch[i][0],
                           price=order_batch[i][1],
                           side=order_batch[i][2],
                           trader=order_batch[i][3],
                           tforce=order_batch[i][4])

    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    # balList = GetAccBalListFromEBus(allEvents, asset=pytest.AssetID_Enacted,
    #                                 accType='General',
    #                                 owner=conftest.walletsPubKeys[traders[2]])
    # print(balList)
    # assert acc_bals_9.get('general') in balList, \
    #     "General account balance of: {} not found" \
    #     "in the event bus".format(
    #         acc_bals_9.get('general'))
    balList = GetAccBalListFromEBus(
        allEvents, marketId=pytest.MrktID_Enacted,
        asset=pytest.AssetID_Enacted,
        accType='Margin',
        owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_9.get('margin before') in balList, \
        "Margin account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_9.get('margin before'))
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[2]],
        toAcct=conftest.walletsPubKeys[traders[2]])
    mtm_win_txfrs = [x[1] for x in txfrList if x[0] ==
                     conftest.txferTypeDict.get('MtMWin')['Name']]
    assert txfers_9.get('mtm win') in mtm_win_txfrs, \
        "MTM Win transfer of: {} not found" \
        "in the event bus".format(
            txfers_9.get('mtm win'))


orders_batch_10 = [[1, 10000000, 'Buy', traders[0], 'GTC'],
                   [1, 10000000, 'Sell', traders[1], 'GTC']
                   ]

acc_bals_10 = {'general': 993126467,
               'margin before': 6873533,
               }
txfers_10 = {'mtm win': 1000000}


@pytest.mark.asyncio
async def test_Scenario10(EBusGetAllEvents, Amend_Order,
                          grpc_stub_trd_data, GetAccBalListFromEBus,
                          Limit_Order_Submit, GetTxfrBalListFromEBus):
    global mainTrader
    global evtBusTypeList
    global ebus
    global ord_id
    global ord_id_1
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[1],
                orderId=ord_id_1,
                price=9500000)
    Amend_Order(market=pytest.MrktID_Enacted,
                trader=traders[0],
                orderId=ord_id,
                price=10500000)
    time.sleep(5)
    order_batch = orders_batch_10
    for i in range(len(order_batch)):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_batch[i][0],
                           price=order_batch[i][1],
                           side=order_batch[i][2],
                           trader=order_batch[i][3],
                           tforce=order_batch[i][4])

    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    balList = GetAccBalListFromEBus(
        allEvents, marketId=pytest.MrktID_Enacted,
        asset=pytest.AssetID_Enacted,
        accType='Margin',
        owner=conftest.walletsPubKeys[traders[2]])
    assert acc_bals_10.get('margin before') in balList, \
        "Margin account balance of: {} not found" \
        "in the event bus".format(
            acc_bals_10.get('margin before'))
    txfrList = GetTxfrBalListFromEBus(
        allEvents,
        fromAcct=conftest.walletsPubKeys[traders[2]],
        toAcct=conftest.walletsPubKeys[traders[2]])
    mtm_win_txfrs = [x[1] for x in txfrList if x[0] ==
                     conftest.txferTypeDict.get('MtMWin')['Name']]
    assert txfers_10.get('mtm win') in mtm_win_txfrs, \
        "MTM Win transfer of: {} not found" \
        "in the event bus".format(
            txfers_10.get('mtm win'))


orders_batch_11 = [[1, 10000000, 'Buy', traders[2], 'GTC'],
                   [1, 10000000, 'Sell', traders[1], 'GTC']
                   ]

acc_bals_11 = {'general': 993126467,
               'margin before': 6873533,
               'margin after': 4873533}
txfers_11 = {'mtm win': 1000000}


@pytest.mark.asyncio
async def test_Scenario11(EBusGetAllEvents, Amend_Order,
                          grpc_stub_trd_data, GetAccBalListFromEBus,
                          Limit_Order_Submit, GetTxfrBalListFromEBus):
    global mainTrader
    global evtBusTypeList
    global ebus
    global ord_id
    global ord_id_1
    ebus = await conftest.events_bus_sub(
        grpc_stub_trd_data, evtBusTypeList, tmout=20)
    # Amend_Order(market=pytest.MrktID_Enacted,
    #             trader=traders[1],
    #             orderId=ord_id_1,
    #             price=9500000)
    # Amend_Order(market=pytest.MrktID_Enacted,
    #             trader=traders[0],
    #             orderId=ord_id,
    #             price=10500000)
    time.sleep(5)
    order_batch = orders_batch_11
    for i in range(len(order_batch)):
        Limit_Order_Submit(market=pytest.MrktID_Enacted,
                           size=order_batch[i][0],
                           price=order_batch[i][1],
                           side=order_batch[i][2],
                           trader=order_batch[i][3],
                           tforce=order_batch[i][4])

    allEvents = EBusGetAllEvents(ebus)
    print(allEvents)
    # balList = GetAccBalListFromEBus(
    #     allEvents, marketId=pytest.MrktID_Enacted,
    #     asset=pytest.AssetID_Enacted,
    #     accType='Margin',
    #     owner=conftest.walletsPubKeys[traders[2]])
    # assert acc_bals_11.get('margin before') in balList, \
    #     "Margin account balance of: {} not found" \
    #     "in the event bus".format(
    #         acc_bals_11.get('margin before'))
    # assert acc_bals_11.get('margin after') in balList, \
    #     "Margin account balance of: {} not found" \
    #     "in the event bus".format(
    #         acc_bals_10.get('margin after'))

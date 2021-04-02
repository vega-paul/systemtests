import asyncio
import pytest
import sys
import os
from CoreTesting import conftest
from CoreTesting import conftest as coreConftest


def pytest_configure():
    pytest.AssetID_Enacted = None,
    pytest.MrktID_Enacted = None


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


global traders

scenario_csv = 'margins_txfers_with_fees.csv'


@pytest.mark.asyncio
@pytest.fixture(scope='module', autouse=True)
async def ScenarioSetup(
        NewAsset, wallet_create_auth, CheckMarketData,
        NewMarket, CheckOrderOnStream, ReadTestCSVFile,
        NewBuiltInAsset_Proposal_Chain_Submission,
        grpc_stub_trd_data, DepositAsset, EBusCheckAuctionEnd,
        Limit_Order_Submit, Vote_Proposal_Chain_Submission):
    global traders
    traders = []
    dir_path = os.path.dirname(os.path.realpath(__file__))
    testScenList = ReadTestCSVFile(dir_path + '/' + scenario_csv)
    traders = [x for x in testScenList[0] if 'Trader' in x]
    if not traders:
        print("Scenario must have traders...Exiting")
        sys.exit(1)
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1],
                                            maxDep=10000000000)

    step = testScenList[0].get('Step')
    if 'Fund' in step:
        for trader in traders:
            act = testScenList[0].get(trader)
            if 'Deposit' in act and pytest.AssetID_Enacted:
                amount = int("".join(filter(
                    lambda d: str.isdigit(d) or
                              d == '.', act)))
                pubKey = wallet_create_auth(trader, conftest.good_pass)
                conftest.walletsPubKeys[trader] = pubKey
                DepositAsset(partyId=trader,
                             pubKey=pubKey,
                             assetId=pytest.AssetID_Enacted,
                             amount=amount)
    # Enacted Market
    liqProvDict = dict()
    liqProvDict['provider'] = traders[0]
    liqProvDict['commitment'] = 59000000
    liqProvDict['fee'] = '0.3'
    liqProvDict['bshape'] = [[2, 'bestBidPrice', -100],
                             ]
    liqProvDict['shape'] = [[13, 'bestOfferPrice', 100],
                            ]
    pytest.MrktID_Enacted = await NewMarket(
        proposer=traders[0], voter=traders[1],
        enactTimeOffset=35, state='Passed',
        assetId=pytest.AssetID_Enacted, ravp=0.001,
        sgm=2.5, mu=0, liqProv=liqProvDict)


@pytest.mark.skip
@pytest.mark.asyncio
async def test_Margin_Transfers_Fees_Scenario_1(
        ReadTestCSVFile,
        grpc_stub_trd_data,
        OrderPlacement, EBusCheckAuctionEnd,
        ValidateAccsTxfersViaEbus):
    evtBusTypeList = \
        [coreConftest.busEventTypeDict.get('Txfer')['Val'],
         coreConftest.busEventTypeDict.get('PositionSettle')['Val'],
         coreConftest.busEventTypeDict.get('Trade')['Val'],
         coreConftest.busEventTypeDict.get('Account')['Val'],
         coreConftest.busEventTypeDict.get('MarginLevs')['Val']]
    dir_path = os.path.dirname(os.path.realpath(__file__))
    testScenList = ReadTestCSVFile(dir_path + '/' + scenario_csv)
    tlist = [x for x in testScenList[0] if 'Trader' in x]
    tradOrdDict = dict()
    for trader in tlist:
        tradOrdDict.setdefault(trader, None)
    eBusAuct = await coreConftest.events_bus_sub(
        grpc_stub_trd_data,
        [coreConftest.busEventTypeDict.get('Auction')['Val']])
    for testItem in testScenList[1:]:
        print("running step:", testItem.get('Step'))
        if 'Wait Auction End' in testItem.get('Step'):
            assert EBusCheckAuctionEnd(
                eBusAuct, marketId=pytest.MrktID_Enacted) is True
        elif 'Slippage' in testItem['Step']:
            stepReorder = {k: v for k, v in testItem.items() if k in traders
                           and
                           testItem[k] != '' and testItem[k][0].isdigit()}
            if stepReorder:
                testItem = {k: stepReorder[k] for k in sorted(
                    stepReorder, key=stepReorder.get)}
            for trader, val in testItem.items():
                if trader in traders and val != '':
                    print("running trader step: ", trader, testItem[trader])
                    ordDet = testItem[trader].split()
                    ordId = OrderPlacement(ordDet[0], ordDet[1], trader,
                                           pytest.MrktID_Enacted,
                                           tradOrdDict[trader],
                                           slippage=True)
                    if ordId:
                        tradOrdDict[trader] = ordId
        else:
            for trader in traders:
                eBusMon = await coreConftest.events_bus_sub(
                    grpc_stub_trd_data, evtBusTypeList, tmout=35)
                if trader in testItem and testItem[trader] != '':
                    print("running trader step: ",
                          trader, testItem[trader])
                    ordDet = testItem[trader].split()
                    ordId = OrderPlacement(ordDet[0], ordDet[1], trader,
                                           pytest.MrktID_Enacted,
                                           tradOrdDict[trader]
                                           )
                    if ordId:
                        tradOrdDict[trader] = ordId
            ValidateAccsTxfersViaEbus(eBusMon,
                                      marketId=pytest.MrktID_Enacted,
                                      assetId=pytest.AssetID_Enacted,
                                      expected=testItem)

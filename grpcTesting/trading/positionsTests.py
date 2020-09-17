import pytest
import asyncio
import string
import random
import time
import math
from grpcTesting.modules.walletMod import walletsMod as Wallet
from concurrent.futures import ThreadPoolExecutor
from google.protobuf.empty_pb2 import Empty
from grpcTesting import conftest
from proto.api import trading as trd

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'

_executor = ThreadPoolExecutor(20)


def pytest_namespace():
    return {'VUSD_ID': None,
            'Mfee': None,
            'Lfee': None,
            'Ifee': None}


global infraFeeAccBal
global liqFeeAccBal
global transferStrm

traders = []
for n in range(12):
    traders.append(''.join(random.SystemRandom().choice(
        string.ascii_uppercase + string.digits)
                           for _ in range(10)))


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


def party_positions_sub(pubKey, grpc_stub_trd_data):
    ppos_req = trd.PositionsSubscribeRequest(
        partyID=pubKey)
    return grpc_stub_trd_data.PositionsSubscribe(
        ppos_req, timeout=10)


def transfers_subscribe_req(grpc_stub_trd_data):
    return grpc_stub_trd_data.TransferResponsesSubscribe(
        Empty(), timeout=90)


def trades_subscribe_req(marketId, pubKey, grpc_stub_trd_data):
    trd_sub_req = trd.TradesSubscribeRequest(
        marketID=marketId, partyID=pubKey)
    return grpc_stub_trd_data.TradesSubscribe(
        trd_sub_req, timeout=5)


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(grpc_stub_trd_data, grpc_stub_trd,
                                      wallet_create_auth,
                                      GetAccBalance,
                                      GetFeeFactorForMarket,
                                      DepositAsset,
                                      FindAssetId,
                                      GenNewWalletKey):
    global infraFeeAccBal
    global liqFeeAccBal
    global transferStrm
    infraFeeAccBal = 0
    liqFeeAccBal = 0
    pytest.VUSD_ID = FindAssetId('VUSD')
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = GetFeeFactorForMarket(MarketID)
    print(pytest.Mfee, pytest.Lfee, pytest.Ifee)
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(pubKey)
        if exist_key.json()["key"].get('tainted'):
            print("Tainted key for trader: ", trader,
                  pubKey)
            newpubKey = GenNewWalletKey(trader)
            DepositAsset(partyId=trader,
                         pubKey=newpubKey,
                         assetId=pytest.VUSD_ID,
                         amount=1000000)
        else:
            conftest.walletsPubKeys[trader] = pubKey
            DepositAsset(partyId=trader,
                         pubKey=pubKey,
                         assetId=pytest.VUSD_ID,
                         amount=10000000)
        print(trader, " - ", conftest.walletsPubKeys[trader])


@pytest.mark.parametrize(
    'order_param',
    ([[19, 10, 'Buy', traders[0], 'GTC',
       19, 10, 'Sell', traders[1], 'GTC',
       19, 12, 'Buy', traders[2], 'GTC',
       19, 12, 'Sell', traders[3], 'GTC',
       38, -38]]),
    indirect=True
)
@pytest.mark.asyncio
async def test_FullyFilled(grpc_stub_trd_data,
                           Limit_Order_Submit,
                           order_param,
                           CheckMarketData, CheckMarketAcctBal,
                           AssertPositions, GetInfraAccountBal):
    pos_sub_1 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_positions_sub,
                        conftest.walletsPubKeys[order_param[3]],
                        grpc_stub_trd_data)
    pos_sub_2 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_positions_sub,
                        conftest.walletsPubKeys[order_param[8]],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])

    Limit_Order_Submit(market=MarketID,
                       size=order_param[5],
                       price=order_param[6],
                       side=order_param[7],
                       trader=order_param[8],
                       tforce=order_param[9])
    AssertPositions(pos_sub_1,
                    partyId=order_param[3],
                    openVol=order_param[0],
                    avgEntryPrc=order_param[1],
                    realisedPnL=0,
                    unrealisedPnL=0)
    AssertPositions(pos_sub_2,
                    partyId=order_param[8],
                    openVol=-int(order_param[5]),
                    avgEntryPrc=order_param[6],
                    realisedPnL=0,
                    unrealisedPnL=0)
    Limit_Order_Submit(market=MarketID,
                       size=order_param[10],
                       price=order_param[11],
                       side=order_param[12],
                       trader=order_param[13],
                       tforce=order_param[14])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[15],
                       price=order_param[16],
                       side=order_param[17],
                       trader=order_param[18],
                       tforce=order_param[19])
    AssertPositions(pos_sub_1,
                    partyId=order_param[3],
                    openVol=order_param[0],
                    avgEntryPrc=order_param[1],
                    realisedPnL=0,
                    unrealisedPnL=order_param[20])
    AssertPositions(pos_sub_2,
                    partyId=order_param[8],
                    openVol=-int(order_param[5]),
                    avgEntryPrc=order_param[6],
                    realisedPnL=0,
                    unrealisedPnL=order_param[21])
    CheckMarketData(marketId=MarketID,
                    markPrice=12,
                    openInterest=38)
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(2), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(2, infrBal)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Liquidity',
                       asset=pytest.VUSD_ID,
                       balance='2')


@pytest.mark.parametrize(
    'order_param',
    ([[10, 15, 'Buy', traders[4], 'GTC',
       10, 'Sell', traders[5], 'IOC',
       15, 20, 'Buy', traders[6], 'GTC',
       20, 20, 'Sell', traders[7], 'GTC',
       10, 25, 'Buy', traders[6], 'GTC',
       10, 20, 'Sell', traders[4], 'GTC',
       5, 15, 50, 50, 25, 21, 0, 100,
       5, 'Buy', traders[5], 'IOC',
       ]]),
    indirect=True
)
@pytest.mark.asyncio
async def test_PartialFills(grpc_stub_trd_data,
                            Limit_Order_Submit,
                            order_param,
                            Market_Order_Submit,
                            CheckMarketData, CheckMarketAcctBal,
                            GetInfraAccountBal, AssertPositions):
    pos_sub_1 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_positions_sub,
                        conftest.walletsPubKeys[order_param[3]],
                        grpc_stub_trd_data)
    pos_sub_2 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_positions_sub,
                        conftest.walletsPubKeys[order_param[12]],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Market_Order_Submit(market=MarketID,
                        size=order_param[5],
                        side=order_param[6],
                        trader=order_param[7],
                        tforce=order_param[8])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[9],
                       price=order_param[10],
                       side=order_param[11],
                       trader=order_param[12],
                       tforce=order_param[13])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[14],
                       price=order_param[15],
                       side=order_param[16],
                       trader=order_param[17],
                       tforce=order_param[18])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[19],
                       price=order_param[20],
                       side=order_param[21],
                       trader=order_param[22],
                       tforce=order_param[23])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[24],
                       price=order_param[25],
                       side=order_param[26],
                       trader=order_param[27],
                       tforce=order_param[28])
    AssertPositions(pos_sub_1,
                    partyId=order_param[3],
                    openVol=order_param[29],
                    avgEntryPrc=order_param[30],
                    realisedPnL=order_param[31],
                    unrealisedPnL=order_param[32])
    AssertPositions(pos_sub_2,
                    partyId=order_param[12],
                    openVol=order_param[33],
                    avgEntryPrc=order_param[34],
                    realisedPnL=order_param[35],
                    unrealisedPnL=order_param[36])
    CheckMarketData(marketId=MarketID,
                    markPrice=25,
                    openInterest=68)
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(6), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(6, infrBal)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Liquidity',
                       asset=pytest.VUSD_ID,
                       balance='6')
    Market_Order_Submit(market=MarketID,
                        size=order_param[37],
                        side=order_param[38],
                        trader=order_param[39],
                        tforce=order_param[40])
    CheckMarketData(marketId=MarketID,
                    markPrice=20,
                    openInterest=63)


@pytest.mark.parametrize(
    'order_param',
    ([[10, 15, 'Buy', traders[8], 'GTC',
       10, 'Sell', traders[8], 'IOC',
       15, 20, 'Buy', traders[8], 'GTC',
       20, 20, 'Sell', traders[8], 'GTC',
       10, 25, 'Buy', traders[8], 'GTC',
       10, 20, 'Sell', traders[8], 'GTC'
       ]]),
    indirect=True
)
@pytest.mark.asyncio
async def test_MultiWashTrades(grpc_stub_trd_data,
                               Limit_Order_Submit,
                               order_param,
                               CheckPositionsForParty, Market_Order_Submit,
                               CheckMarketData, CheckMarketAcctBal,
                               GetInfraAccountBal, AssertPositions):
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Market_Order_Submit(market=MarketID,
                        size=order_param[5],
                        side=order_param[6],
                        trader=order_param[7],
                        tforce=order_param[8])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[9],
                       price=order_param[10],
                       side=order_param[11],
                       trader=order_param[12],
                       tforce=order_param[13])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[14],
                       price=order_param[15],
                       side=order_param[16],
                       trader=order_param[17],
                       tforce=order_param[18])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[19],
                       price=order_param[20],
                       side=order_param[21],
                       trader=order_param[22],
                       tforce=order_param[23])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[24],
                       price=order_param[25],
                       side=order_param[26],
                       trader=order_param[27],
                       tforce=order_param[28])
    CheckMarketData(marketId=MarketID,
                    markPrice=20,
                    openInterest=63)
    CheckPositionsForParty(
        order_param[3], openVolume=0, unrealisedPNL=0,
        realisedPNL=0, averageEntryPrice=0)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(7), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(7, infrBal)
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Liquidity',
                       asset=pytest.VUSD_ID,
                       balance='7')


@pytest.mark.parametrize(
    'order_param',
    ([[10, 10000, 'Buy', traders[9], 'GTC',
       10, 'Sell', traders[10], 'IOC',
       15, 11000, 'Buy', traders[10], 'GTC',
       20, 11000, 'Sell', traders[9], 'GTC',
       10, 12000, 'Buy', traders[11], 'GTC',
       10, 12000, 'Sell', traders[10], 'GTC',
       15, 12000, 'Sell', traders[9], 'GTC',
       10, 12000, 'Buy', traders[10], 'GTC'
       ]]),
    indirect=True
)
@pytest.mark.asyncio
async def test_CheckMakeRecFees(grpc_stub_trd_data,
                                CheckOrderOnStream,
                                Limit_Order_Submit,
                                CheckTrade,
                                Market_Order_Submit, CheckMarketAcctBal,
                                order_param, GetInfraAccountBal,
                                CheckBalTransfers, CheckTradeByOrderId):
    """
    Check transfer fees for the Recv and Maker.
    Check fees credited/debited to
    General and Margin accounts.
    """
    global infraFeeAccBal
    global liqFeeAccBal
    global transferStrm
    transferStrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        transfers_subscribe_req,
                        grpc_stub_trd_data)
    smkrFee = math.ceil(float(pytest.Mfee * order_param[1] * order_param[0]))
    # sinfraFee = \
    # math.ceil(float(pytest.Ifee * order_param[1] * order_param[0]))
    # sliqFee = float(pytest.Lfee * order_param[1] * order_param[0])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[0],
                       price=order_param[1],
                       side=order_param[2],
                       trader=order_param[3],
                       tforce=order_param[4])
    Market_Order_Submit(market=MarketID,
                        size=order_param[5],
                        side=order_param[6],
                        trader=order_param[7],
                        tforce=order_param[8])
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='Maker', bal=smkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='General', bal=smkrFee)
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(57), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(57, infrBal)
    smkrFee = math.ceil(float(pytest.Mfee * order_param[9] * order_param[10]))
    Limit_Order_Submit(market=MarketID,
                       size=order_param[9],
                       price=order_param[10],
                       side=order_param[11],
                       trader=order_param[12],
                       tforce=order_param[13])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[14],
                       price=order_param[15],
                       side=order_param[16],
                       trader=order_param[17],
                       tforce=order_param[18])
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='Maker', bal=smkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='General', bal=smkrFee)
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(140), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(140, infrBal)
    bmkrFee = math.ceil(
        float(pytest.Mfee * order_param[19] * order_param[10]) / 2)
    Limit_Order_Submit(market=MarketID,
                       size=order_param[19],
                       price=order_param[20],
                       side=order_param[21],
                       trader=order_param[22],
                       tforce=order_param[23])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[24],
                       price=order_param[25],
                       side=order_param[26],
                       trader=order_param[27],
                       tforce=order_param[28])
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='Maker', bal=bmkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='General', bal=bmkrFee)
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(198), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(198, infrBal)
    smkrFee = math.ceil(
        float(pytest.Mfee * order_param[19] * order_param[30]) / 2)
    Limit_Order_Submit(market=MarketID,
                       size=order_param[29],
                       price=order_param[30],
                       side=order_param[31],
                       trader=order_param[32],
                       tforce=order_param[33])
    Limit_Order_Submit(market=MarketID,
                       size=order_param[34],
                       price=order_param[35],
                       side=order_param[36],
                       trader=order_param[37],
                       tforce=order_param[38])
    assert CheckBalTransfers(transferStrm, txfrRef='PayMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='Maker', bal=smkrFee)
    assert CheckBalTransfers(transferStrm, txfrRef='RecMakerFee',
                             asset=pytest.VUSD_ID,
                             accType='General', bal=smkrFee)
    time.sleep(3)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(198), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(198, infrBal)

import pytest
import asyncio
import string
import random
from grpcTesting.modules.walletMod import walletsMod as Wallet
from concurrent.futures import ThreadPoolExecutor

from grpcTesting import conftest
from proto.api import trading as trd

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'

_executor = ThreadPoolExecutor(20)

traders = []
for n in range(8):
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


def pytest_namespace():
    return {'VUSD_ID': None}


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                GetAccBalance,
                                DepositAsset,
                                FindAssetId,
                                GenNewWalletKey):
    pytest.VUSD_ID = FindAssetId('VUSD')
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


@pytest.mark.must_pass_dev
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
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(2), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(2, infrBal)
    # waiting for fix in #2122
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
       5, 15, 50, 50, 25, 21, 0, 100
       ]]),
    indirect=True
)
@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/2123")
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
    # CheckMarketData(marketId=MarketID,
    #                 markPrice=25,
    #                 openInterest=73)
    infrBal = GetInfraAccountBal(pytest.VUSD_ID)
    assert infrBal == str(6), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(6, infrBal)
    # waiting for fix in #2122
    CheckMarketAcctBal(marketId=MarketID,
                       acctype='Liquidity',
                       asset=pytest.VUSD_ID,
                       balance='6')

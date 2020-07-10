import pytest
import asyncio
from grpcTesting.modules.walletMod import walletsMod as Wallet
from concurrent.futures import ThreadPoolExecutor

from grpcTesting import conftest
from proto import (
    vega
)
from proto.api import trading as trd

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'

_executor = ThreadPoolExecutor(20)
tradersTokenBal = {}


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


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                GetAccBalance,
                                GenNewKeyAddFunds,
                                traders=['pos_1',
                                         'pos_2',
                                         'pos_3',
                                         'pos_4',
                                         'pos_5',
                                         'pos_6']):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(pubKey)
        if exist_key.json()["key"].get('tainted'):
            print("Tainted key for trader: ", trader,
                  pubKey)
            GenNewKeyAddFunds(trader, 10000000)
        else:
            req = trd.NotifyTraderAccountRequest(
                notif=vega.NotifyTraderAccount(
                    traderID=pubKey, amount=1000000000)
            )
            response = grpc_stub_trd.NotifyTraderAccount(req)
            assert response.submitted
            conftest.walletsPubKeys[trader] = pubKey
        print(trader, " - ", conftest.walletsPubKeys[trader])


@pytest.mark.asyncio
async def test_FillGTC_ToGTC(grpc_stub_trd_data,
                             Limit_Order_Submit,
                             AssertPositions):
    pos_sub_1 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_positions_sub,
                        conftest.walletsPubKeys['pos_1'],
                        grpc_stub_trd_data)
    pos_sub_2 = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        party_positions_sub,
                        conftest.walletsPubKeys['pos_2'],
                        grpc_stub_trd_data)

    Limit_Order_Submit(market=MarketID,
                       size=19,
                       price=10,
                       side='Buy',
                       trader='pos_1',
                       tforce='GTC')

    Limit_Order_Submit(market=MarketID,
                       size=19,
                       price=10,
                       side='Sell',
                       trader='pos_2',
                       tforce='GTC')
    AssertPositions(pos_sub_1,
                    partyId='pos_1',
                    openVol=19,
                    avgEntryPrc=10,
                    realisedPnL=0,
                    unrealisedPnL=0)
    AssertPositions(pos_sub_2,
                    partyId='pos_2',
                    openVol=-19,
                    avgEntryPrc=10,
                    realisedPnL=0,
                    unrealisedPnL=0)
    Limit_Order_Submit(market=MarketID,
                       size=19,
                       price=11,
                       side='Buy',
                       trader='pos_3',
                       tforce='GTC')
    Limit_Order_Submit(market=MarketID,
                       size=19,
                       price=11,
                       side='Sell',
                       trader='pos_4',
                       tforce='GTC')
    AssertPositions(pos_sub_1,
                    partyId='pos_1',
                    openVol=19,
                    avgEntryPrc=10,
                    realisedPnL=0,
                    unrealisedPnL=19)
    AssertPositions(pos_sub_2,
                    partyId='pos_2',
                    openVol=-19,
                    avgEntryPrc=10,
                    realisedPnL=0,
                    unrealisedPnL=-19)

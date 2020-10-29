import pytest
import asyncio
from CoreTesting import conftest
from proto.api import trading as trd
from concurrent.futures import ThreadPoolExecutor

_executor = ThreadPoolExecutor(2)

vt_req = trd.VegaTimeResponse()
pytest.MrktID_Enacted = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS67'


def pytest_namespace():
    return {'AssetID_Enacted': None,
            'MrktID_Enacted': None,
            'MrktID_1_Enacted': None,
            }


global mdstrm
traders = []
for n in range(8):
    traders.append(conftest.stringRand(10))


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def createWallets_topUpAccounts(
        rp_logger, grpc_stub_trd,
        wallet_create_auth, NewAsset, WithdrawAsset,
        NewMarket, Vote_Proposal_Chain_Submission,
        grpc_stub_trd_data, Vote_Registered_Proposal, DepositAsset,
        CheckFinalProposalState, NewMarket_Proposal_Chain_Submission):
    for trader in traders[:3]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        print(trader, "- ", pubKey)
        # ENACTED Asset
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    # Enacted Market
    pytest.MrktID_Enacted = await NewMarket(
        proposer=traders[0], voter=traders[1],
        assetId=pytest.AssetID_Enacted, openAuctDur=1)
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=10000000)
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        conftest.walletsPubKeys[trader] = pubKey
        WithdrawAsset(trader=trader,
                      assetId=pytest.AssetID_Enacted,
                      amount=1000)


def test_CheckDepositsForParties(GetDepositsForParty):
    for trader in traders[3:]:
        deposits = GetDepositsForParty(trader)
        if not deposits:
            assert False, \
                "Expected deposits but found none for pubkey: {}".format(
                    conftest.walletsPubKeys[trader])
        else:
            assert len(deposits) == 1

            assert deposits['deposits'][0]['asset'] == pytest.AssetID_Enacted
            assert deposits['deposits'][0]['amount'] == '10000000'


# TO DO: verify expiry and withdrawn fields

def test_CheckWithdrawalsForParties(GetWithdrawalsForParty):
    for trader in traders[3:]:
        wdrawals = GetWithdrawalsForParty(trader)
        if not wdrawals:
            assert False, \
                "Expected withdrawals but found none for pubkey: {}".format(
                    conftest.walletsPubKeys[trader])
        else:
            assert len(wdrawals) == 1
            assert wdrawals['withdrawals'][0]['asset'] == \
                   pytest.AssetID_Enacted
            assert wdrawals['withdrawals'][0]['amount'] == '1000'


def test_GetNetworkParameters(GetNetworkParams):
    resp = GetNetworkParams()
    assert len(resp['networkParameters']) > 0

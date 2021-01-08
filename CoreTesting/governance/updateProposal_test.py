import pytest
import asyncio
import time
from CoreTesting.modules.walletMod import walletsMod as Wallet
from concurrent.futures import ThreadPoolExecutor

from CoreTesting import conftest


def pytest_configure():
    pytest.MarketID_Enacted = None,
    pytest.MarketID_Declined = None,
    pytest.MarketID_Open = None,
    pytest.ProposalID_Enacted = None,
    pytest.ProposalID_Declined = None,
    pytest.ProposalID_Open = None,
    pytest.MarketID_Passed = None,
    pytest.ProposalID_Passed = None,
    pytest.MarketID_Rejected = None,
    pytest.ProposalID_Rejected = None,
    pytest.AssetID_Enacted = None


voters = set()
global testpropMarkets
testpropMarkets = {}
tradersTokenBal = {}
_executor = ThreadPoolExecutor(200)

traders = []
for n in range(3):
    traders.append(conftest.stringRand(10))


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                GetAccBalance,
                                GenNewWalletKey,
                                DepositAsset):
    wcli = Wallet.WalletClient(conftest.ENVS[conftest.ENV]["walletserver"])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        r = wcli.login(trader, conftest.good_pass)
        assert r.status_code == 200
        exist_key = wcli.getkey(pubKey)
        if exist_key.json()["key"].get('tainted'):
            print("Tainted key for trader: ", trader,
                  pubKey)
            pubKey = GenNewWalletKey(trader)
            DepositAsset(partyId=trader,
                         pubKey=pubKey,
                         assetId='VOTE',
                         amount=1000)

        else:
            conftest.walletsPubKeys[trader] = pubKey
            DepositAsset(partyId=trader,
                         pubKey=pubKey,
                         assetId='VOTE',
                         amount=1000)
        tradersTokenBal[pubKey] = GetAccBalance(
            market="!", trader=trader, asset="VOTE"
        )

        print(trader, " - ", conftest.walletsPubKeys[trader])
    pubKey = wallet_create_auth('nfg_1', conftest.good_pass)
    conftest.walletsPubKeys['nfg_1'] = pubKey
    DepositAsset(partyId='nfg_1',
                 pubKey=pubKey,
                 assetId='VOTE',
                 amount=0)
    print('nfg_1', " - ", pubKey)
    tradersTokenBal[pubKey] = GetAccBalance(
        market="!", trader='nfg_1', asset="VOTE"
    )
    print(tradersTokenBal)


@pytest.fixture(scope='module')
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def create_Test_Proposals(grpc_stub_trd_data,
                                NewAsset, NewMarket,
                                NewMarket_Proposal_Chain_Submission,
                                Vote_Proposal_Chain_Submission,
                                GetIdAssertProposal,
                                CheckFinalProposalState,
                                Vote_Registered_Proposal
                                ):
    """
    Setup 3 NewMarket Proposals in State: OPEN, DECLINED
    and ENACTED
    """
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    # # OPEN
    # pytest.MarketID_Open = await NewMarket(
    #     proposer=traders[0], voter=traders[1], closeTimeOffset=500000,
    #     enactTimeOffset=860000,
    #     assetId=pytest.AssetID_Enacted, state='Open', openAuctDur=1)
    # pytest.ProposalID_Open = pytest.MarketID_Open
    # # ENACTED
    # pytest.MarketID_Enacted = await NewMarket(
    #     proposer=traders[0], voter=traders[1],
    #     assetId=pytest.AssetID_Enacted, openAuctDur=1)
    # pytest.ProposalID_Enacted = pytest.MarketID_Enacted
    #
    # # DECLINED
    # pytest.MarketID_Declined = await NewMarket(
    #     proposer=traders[0], voter=traders[1], voteVal='N',
    #     assetId=pytest.AssetID_Enacted, state='Declined', openAuctDur=1)
    # pytest.ProposalID_Declined = pytest.MarketID_Declined
    # # PASSED
    # pytest.MarketID_Passed = await NewMarket(
    #     proposer=traders[0], voter=traders[1],
    #     enactTimeOffset=50000, state='Passed',
    #     assetId=pytest.AssetID_Enacted, openAuctDur=1)
    # pytest.ProposalID_Passed = pytest.MarketID_Passed
    # # REJECTED
    # #  pytest.MarketID_Rejected = await NewMarket(
    # #      proposer='nfg_1', voter='nfg_1', state='Rejected',
    # #      assetId=pytest.AssetID_Enacted, openAuctDur=1)
    # #  pytest.ProposalID_Rejected = pytest.MarketID_Rejected
    # global testpropMarkets
    # testpropMarkets = {
    #     'Declined': pytest.MarketID_Declined,
    #     'Open': pytest.MarketID_Open,
    #     'Passed': pytest.MarketID_Passed}
    # #  'Rejected': pytest.MarketID_Rejected}


@pytest.mark.asyncio
async def test_UpdateNetParam_InfraFee(rp_logger,
                                       CheckNetworkParam,
                                       UpdateNetworkParam
                                       ):
    """
    Update of the Network Parameter Infrastructure Fees.
    Update is voted with a single Yes vote and Enacted.
    """
    rp_logger.info("Step1. Submit proposal for the "
                   "update of the Network Parameter")
    await UpdateNetworkParam(proposer=traders[0], voter=traders[1],
                             keyChange="market.fee.factors.infrastructureFee",
                             valChange="0.02")
    time.sleep(3)
    rp_logger.info("Step2. Check that network param has been updated")
    CheckNetworkParam('market.fee.factors.infrastructureFee', '0.02')

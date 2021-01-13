import pytest
import asyncio
import time
import math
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
                                DepositAsset,
                                GetIdAssertProposal,
                                CheckFinalProposalState,
                                wallet_create_auth,
                                Vote_Registered_Proposal
                                ):
    """
    Setup 3 NewMarket Proposals in State: OPEN, DECLINED
    and ENACTED
    """
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    # Enacted Market
    pytest.MrktID_Enacted = await NewMarket(
        proposer=traders[1], voter=traders[2],
        assetId=pytest.AssetID_Enacted, openAuctDur=1)
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=100000000)


@pytest.mark.asyncio
async def test_UpdateNetParam_InfraFee(rp_logger,
                                       CheckNetworkParam,
                                       UpdateNetworkParam,
                                       Limit_Order_Submit,
                                       grpc_stub_trd_data,
                                       CheckOrderOnStream,
                                       CheckTrade, GetInfraAccountBal,
                                       GetFeeFactorForMarket,
                                       CheckMarketAcctBal
                                       ):
    """
    Update of the Network Parameter Infrastructure Fees.
    Update is voted with a single Yes vote and Enacted.
    """
    rp_logger.info("Step1. Submit proposal for the "
                   "update of the Network Parameter")
    await UpdateNetworkParam(proposer=traders[0], voter=traders[1],
                             enactTimeOffset=7, closeTimeOffset=7,
                             valTimeOffset=6,
                             keyChange="market.fee.factors.infrastructureFee",
                             valChange="0.002")
    time.sleep(3)
    rp_logger.info("Step2. Check that network param has been updated")
    CheckNetworkParam('market.fee.factors.infrastructureFee', '0.002')
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = \
        GetFeeFactorForMarket(pytest.MrktID_Enacted)
    print(pytest.Mfee, pytest.Lfee, pytest.Ifee)
    smkrFee = math.ceil(float(pytest.Mfee * 5000 * 15))
    sinfraFee = math.ceil(float(0.002 * 5000 * 15))
    sliqFee = math.ceil(float(pytest.Lfee * 5000 * 15))
    tstrm = await asyncio.get_event_loop(). \
        run_in_executor(_executor,
                        conftest.trades_subscribe_req,
                        pytest.MrktID_Enacted,
                        conftest.walletsPubKeys[traders[0]],
                        grpc_stub_trd_data)
    Limit_Order_Submit(market=pytest.MrktID_Enacted,
                       size=15,
                       price=5000,
                       side='Buy',
                       trader=traders[0],
                       tforce='GTC')

    ord_ref = Limit_Order_Submit(market=pytest.MrktID_Enacted,
                                 size=15,
                                 price=5000,
                                 side='Sell',
                                 trader=traders[1],
                                 tforce='GTC')
    ord_id = CheckOrderOnStream(market=pytest.MrktID_Enacted,
                                trader=traders[1], size=15,
                                price=5000,
                                status='Filled',
                                ordRef=ord_ref,
                                tforce='GTC',
                                ordtype='Limit')
    assert ord_id is not None
    assert CheckTrade(
        tstrm, sOrdId=ord_id, buyer=traders[0],
        seller=traders[1],
        price=5000, size=15, smkrFee=smkrFee,
        sinfraFee=sinfraFee,
        sliqFee=sliqFee) is True
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert infrBal == str(int(sinfraFee)), \
        "InfrafeeAcc Bal. expected: {} Got: {}".format(infrBal, sinfraFee)
    CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
                       acctype='Liquidity',
                       asset=pytest.AssetID_Enacted,
                       balance=sliqFee)
    await UpdateNetworkParam(proposer=traders[0], voter=traders[1],
                             keyChange="market.fee.factors.infrastructureFee",
                             valChange="0.001")


@pytest.mark.asyncio
async def test_UpdateNetParam_ScalingFactor(rp_logger,
                                            CheckNetworkParam,
                                            UpdateNetworkParam
                                            ):
    """
    Update of the Network Parameter ScalingFactors.
    Update is voted with a single Yes vote and Enacted.
    """
    rp_logger.info("Step1. Submit proposal for the "
                   "update of the Network Parameter")
    await UpdateNetworkParam(
        proposer=traders[0], voter=traders[1],
        keyChange="market.margin.scalingFactors",
        valChange="{\"searchLevel\": 1.5, \"initialMargin\": 1.7, "
                  "\"collateralRelease\": 2}")
    time.sleep(3)
    rp_logger.info("Step2. Check that network param has been updated")
    CheckNetworkParam('market.margin.scalingFactors',
                      '{\"searchLevel\": 1.5, \"initialMargin\": 1.7, '
                      '\"collateralRelease\": 2}')
    await UpdateNetworkParam(
        proposer=traders[0], voter=traders[1],
        keyChange="market.margin.scalingFactors",
        valChange="{\"searchLevel\": 1.1, \"initialMargin\": 1.2, "
                  "\"collateralRelease\": 1.4}")
    CheckNetworkParam('market.margin.scalingFactors',
                      '{\"searchLevel\": 1.1, \"initialMargin\": 1.2, '
                      '\"collateralRelease\": 1.4}')


@pytest.mark.asyncio
async def test_UpdateNetParam_TimeBasedParam(rp_logger,
                                             CheckNetworkParam,
                                             UpdateNetworkParam
                                             ):
    rp_logger.info("Step1. Submit proposal for the "
                   "update of the Network Parameter")
    await UpdateNetworkParam(
        proposer=traders[0], voter=traders[1],
        keyChange="governance.proposal.updateMarket.maxEnact",
        valChange="100s")
    time.sleep(3)
    rp_logger.info("Step2. Check that network param has been updated")
    CheckNetworkParam("governance.proposal.updateMarket.maxEnact",
                      "100s")
    await UpdateNetworkParam(
        proposer=traders[0], voter=traders[1],
        keyChange="governance.proposal.updateMarket.maxEnact",
        valChange="8760h0m0s")
    CheckNetworkParam("governance.proposal.updateMarket.maxEnact",
                      "8760h0m0s")


@pytest.mark.asyncio
async def test_UpdateNetParam_NoVote(rp_logger,
                                     CheckNetworkParam,
                                     UpdateNetworkParam
                                     ):
    rp_logger.info("Step1. Submit proposal for the "
                   "update of the Network Parameter")
    await UpdateNetworkParam(
        proposer=traders[0], voter=traders[1],
        voteVal='N', state='Declined',
        keyChange="governance.proposal.updateMarket.maxEnact",
        valChange="100s")
    time.sleep(3)
    rp_logger.info("Step2. Check that network param has not been updated")
    CheckNetworkParam("governance.proposal.updateMarket.maxEnact",
                      "8760h0m0s")


@pytest.mark.asyncio
async def test_UpdateNetParam_2Simultaneous(
        rp_logger,
        CheckNetworkParam,
        UpdateNetworkParam,
        Vote_Proposal_Chain_Submission):
    """
    Opens multiple proposals to update the same network param.
    Both proposals have been voted with the Yes vote.
    """
    rp_logger.info("Step1. Submit proposal for the "
                   "update of the Network Parameter")
    prop_id = await UpdateNetworkParam(
        proposer=traders[0], voter=traders[1],
        state='Open',
        keyChange="governance.proposal.updateNetParam.requiredMajority",
        valChange="0.55")
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[1],
                                          propID=prop_id,
                                          voteYN='Y')
    print(prop_id)
    p_id = await UpdateNetworkParam(
        proposer=traders[0], voter=traders[1],
        state='Open',
        keyChange="governance.proposal.updateNetParam.requiredMajority",
        valChange="0.66")
    print(p_id)
    assert Vote_Proposal_Chain_Submission(None,
                                          trader=traders[1],
                                          propID=p_id,
                                          voteYN='Y')
    time.sleep(15)
    rp_logger.info("Step2. Check that network param has not been updated")
    CheckNetworkParam("governance.proposal.updateNetParam.requiredMajority",
                      "0.66")

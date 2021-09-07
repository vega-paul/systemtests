import pytest
import asyncio
import time
import math
from concurrent.futures import ThreadPoolExecutor
from CoreTesting import conftest


def pytest_configure():
    pytest.MarketID_Enacted = (None,)
    pytest.MarketID_Declined = (None,)
    pytest.MarketID_Open = (None,)
    pytest.ProposalID_Enacted = (None,)
    pytest.ProposalID_Declined = (None,)
    pytest.ProposalID_Open = (None,)
    pytest.MarketID_Passed = (None,)
    pytest.ProposalID_Passed = (None,)
    pytest.MarketID_Rejected = (None,)
    pytest.ProposalID_Rejected = (None,)
    pytest.AssetID_Enacted = None


voters = set()
global testpropMarkets
testpropMarkets = {}
tradersTokenBal = {}
_executor = ThreadPoolExecutor(200)

traders = []
for n in range(3):
    traders.append(conftest.stringRand(10))


@pytest.fixture(scope="module", autouse=True)
def createWallets_topUpAccounts(
        grpc_stub_trd, wallet_create_auth, GetAccBalance, GenNewWalletKey, DepositAsset
):
    # tradersDict = {}
    # for trader in traders:
    #     pubKey = wallet_create_auth(trader, conftest.good_pass)
    #     tradersDict[trader] = pubKey
    # DepositAsset(tDict=tradersDict, assetId="VOTE", amount=1000)
    return


@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.get_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="module", autouse=True)
@pytest.mark.asyncio
async def create_Test_Proposals(
        grpc_stub_trd_data,
        NewAsset,
        NewMarket,
        CheckMarketData,
        NewMarket_Proposal_Chain_Submission,
        Vote_Proposal_Chain_Submission,
        DepositAsset,
        EndOpenAuction,
        CheckFinalProposalState,
        wallet_create_auth,
        Limit_Order_Submit,
        Vote_Registered_Proposal,
        EndAuction,
):
    """
    Setup 3 NewMarket Proposals in State: OPEN, DECLINED
    and ENACTED
    """
    
    for sh in pytest.stake_holders:
        conftest.walletsPubKeys[sh] = pytest.stake_holder_keys[sh]

    pytest.AssetID_Enacted = await NewAsset(pytest.stake_holders[0], pytest.stake_holders[1])
    tradersDict = {}
    for trader in traders:
        if trader not in tradersDict:
            pubKey = wallet_create_auth(trader, conftest.good_pass)
            tradersDict[trader] = pubKey
    DepositAsset(tDict=tradersDict, assetId=pytest.AssetID_Enacted, amount=100000000)
    liqProvDict = dict()
    liqProvDict["commitment"] = 2500
    liqProvDict["fee"] = "0.3"
    liqProvDict["bshape"] = [
        [2, "bestBidPrice", -10],
    ]
    liqProvDict["shape"] = [
        [13, "bestOfferPrice", 10],
    ]
    # Enacted Market
    pytest.MrktID_Enacted = await NewMarket(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        assetId=pytest.AssetID_Enacted,
        liqProv=liqProvDict,
    )
    EndOpenAuction(pytest.MrktID_Enacted, traders)
    EndAuction(pytest.MrktID_Enacted, traders)


@pytest.mark.asyncio
async def test_UpdateNetParam_InfraFee(
        rp_logger,
        CheckNetworkParam,
        UpdateNetworkParam,
        Limit_Order_Submit,
        grpc_stub_trd_data,
        CheckOrderOnStream,
        CheckTrade,
        GetInfraAccountBal,
        GetFeeFactorForMarket,
        CheckMarketAcctBal,
        GetMarketAcctBal,
):
    """
    Update of the Network Parameter Infrastructure Fees.
    Update is voted with a single Yes vote and Enacted.
    """
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        keyChange="market.fee.factors.infrastructureFee",
        valChange="0.001",
    )
    rp_logger.info("Step1. Submit proposal for the " "update of the Network Parameter")
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        enactTimeOffset=7,
        closeTimeOffset=7,
        valTimeOffset=6,
        keyChange="market.fee.factors.infrastructureFee",
        valChange="0.0011",
    )
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        enactTimeOffset=7,
        closeTimeOffset=7,
        valTimeOffset=6,
        keyChange="market.liquidity.providers.fee.distributionTimeStep",
        valChange="1h",
    )
    time.sleep(3)
    rp_logger.info("Step2. Check that network param has been updated")
    CheckNetworkParam("market.fee.factors.infrastructureFee", "0.0011")
    (pytest.Mfee, pytest.Lfee, pytest.Ifee) = GetFeeFactorForMarket(
        pytest.MrktID_Enacted
    )
    liqFeeAccBal = GetMarketAcctBal(
        marketId=pytest.MrktID_Enacted,
        acctype="Liquidity",
        asset=pytest.AssetID_Enacted,
    )
    # print(pytest.Mfee, pytest.Lfee, pytest.Ifee)
    smkrFee = math.ceil(float(pytest.Mfee * 5000 * 15))
    sinfraFee = math.ceil(float(0.0011 * 5000 * 15))
    sliqFee = math.ceil(float(pytest.Lfee * 5000 * 15))
    infrBalBeg = GetInfraAccountBal(pytest.AssetID_Enacted)
    tstrm = await asyncio.get_event_loop().run_in_executor(
        _executor,
        conftest.trades_subscribe_req,
        pytest.MrktID_Enacted,
        conftest.walletsPubKeys[pytest.stake_holders[0]],
        grpc_stub_trd_data,
    )
    Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=15,
        price=5000,
        side="Buy",
        trader=pytest.stake_holders[0],
        tforce="GTC",
    )

    ord_ref = Limit_Order_Submit(
        market=pytest.MrktID_Enacted,
        size=15,
        price=5000,
        side="Sell",
        trader=pytest.stake_holders[1],
        tforce="GTC",
    )
    ord_id = CheckOrderOnStream(
        market=pytest.MrktID_Enacted,
        trader=pytest.stake_holders[1],
        size=15,
        price=5000,
        status="Filled",
        ordRef=ord_ref,
        tforce="GTC",
        ordtype="Limit",
        side="Sell"
    )
    assert ord_id is not None
    assert (
            CheckTrade(
                tstrm,
                sOrdId=ord_id,
                buyer=pytest.stake_holders[0],
                seller=pytest.stake_holders[1],
                price=5000,
                size=15,
                smkrFee=smkrFee,
                sinfraFee=sinfraFee,
                sliqFee=sliqFee,
            )
            is True
    )
    time.sleep(5)
    infrBal = GetInfraAccountBal(pytest.AssetID_Enacted)
    assert (
            infrBal == sinfraFee + infrBalBeg
    ), "InfrafeeAcc Bal. expected: {} Got: {}".format(infrBal, infrBalBeg)
    currliqbal = GetMarketAcctBal(
        marketId=pytest.MrktID_Enacted,
        acctype="Liquidity",
        asset=pytest.AssetID_Enacted,
    )
    assert currliqbal == (
            liqFeeAccBal + sliqFee
    ), "LiqfeeAcc Bal. expected: {} Got: {}".format(
        (liqFeeAccBal + sliqFee), currliqbal
    )
    # CheckMarketAcctBal(marketId=pytest.MrktID_Enacted,
    #                    acctype='Liquidity',
    #                    asset=pytest.AssetID_Enacted,
    #                    balance=0)
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        keyChange="market.fee.factors.infrastructureFee",
        valChange="0.001",
    )
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        enactTimeOffset=7,
        closeTimeOffset=7,
        valTimeOffset=6,
        keyChange="market.liquidity.providers.fee.distributionTimeStep",
        valChange="0s",
    )


@pytest.mark.asyncio
async def test_UpdateNetParam_ScalingFactor(
        rp_logger, CheckNetworkParam, UpdateNetworkParam
):
    """
    Update of the Network Parameter ScalingFactors.
    Update is voted with a single Yes vote and Enacted.
    """
    rp_logger.info("Step1. Submit proposal for the " "update of the Network Parameter")
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        keyChange="market.margin.scalingFactors",
        valChange='{"search_level": 1.5, "initial_margin": 1.7, '
                  '"collateral_release": 2}',
    )
    time.sleep(3)
    rp_logger.info("Step2. Check that network param has been updated")
    CheckNetworkParam(
        "market.margin.scalingFactors",
        '{"search_level": 1.5, "initial_margin": 1.7, ' '"collateral_release": 2}',
    )
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        keyChange="market.margin.scalingFactors",
        valChange='{"search_level": 1.1, "initial_margin": 1.2, '
                  '"collateral_release": 1.4}',
    )
    CheckNetworkParam(
        "market.margin.scalingFactors",
        '{"search_level": 1.1, "initial_margin": 1.2, ' '"collateral_release": 1.4}',
    )


@pytest.mark.asyncio
async def test_UpdateNetParam_TimeBasedParam(
        rp_logger, CheckNetworkParam, UpdateNetworkParam
):
    rp_logger.info("Step1. Submit proposal for the " "update of the Network Parameter")
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        keyChange="governance.proposal.updateMarket.maxEnact",
        valChange="100s",
    )
    time.sleep(3)
    rp_logger.info("Step2. Check that network param has been updated")
    CheckNetworkParam("governance.proposal.updateMarket.maxEnact", "100s")
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        keyChange="governance.proposal.updateMarket.maxEnact",
        valChange="8760h0m0s",
    )
    CheckNetworkParam("governance.proposal.updateMarket.maxEnact", "8760h0m0s")


@pytest.mark.asyncio
async def test_UpdateNetParam_NoVote(rp_logger, CheckNetworkParam, UpdateNetworkParam):
    rp_logger.info("Step1. Submit proposal for the " "update of the Network Parameter")
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        voteVal="N",
        state="Declined",
        keyChange="governance.proposal.updateMarket.maxEnact",
        valChange="100s",
    )
    time.sleep(3)
    rp_logger.info("Step2. Check that network param has not been updated")
    CheckNetworkParam("governance.proposal.updateMarket.maxEnact", "8760h0m0s")


@pytest.mark.asyncio
async def test_UpdateNetParam_2Simultaneous(
        rp_logger, CheckNetworkParam, UpdateNetworkParam, Vote_Proposal_Chain_Submission
):
    """
    Opens multiple proposals to update the same network param.
    Both proposals have been voted with the Yes vote.
    """
    rp_logger.info("Step1. Submit proposal for the " "update of the Network Parameter")
    prop_id = await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        state="Passed",
        keyChange="governance.proposal.updateNetParam.requiredMajority",
        valChange="0.55",
    )
    assert Vote_Proposal_Chain_Submission(
        None, trader=pytest.stake_holders[1], propID=prop_id, voteYN="Y"
    )
    p_id = await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        state="Passed",
        keyChange="governance.proposal.updateNetParam.requiredMajority",
        valChange="0.66",
    )
    assert Vote_Proposal_Chain_Submission(
        None, trader=pytest.stake_holders[1], propID=p_id, voteYN="Y"
    )
    time.sleep(15)
    rp_logger.info("Step2. Check that network param has not been updated")
    CheckNetworkParam("governance.proposal.updateNetParam.requiredMajority", "0.66")


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2823")
@pytest.mark.asyncio
async def test_UpdateMaxAuctionDuration(
        UpdateNetworkParam,
        EBusGetAllEvents,
        Limit_Order_Submit,
        Exception_NewMarket_Proposal,
        NewMarket,
        GetMarkPrice,
        EBusCheckAuctionEnd,
        CheckMarketData,
        CheckNetworkParam,
        grpc_stub_trd_data,
):
    """
    Max Opening Auction duration network param is updated
    during an Opening Auction
    """
    newMarketId = await NewMarket(
        proposer=pytest.stake_holders[1],
        voter=pytest.stake_holders[1],
        assetId=pytest.AssetID_Enacted,
        openAuctDur=30,
    )
    CheckMarketData(marketId=newMarketId, state="OpenAuction")
    evtBusTypeList = [conftest.busEventTypeDict.get("Auction")["Val"]]
    ebus = await conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, tmout=30)
    for i in range(5):
        Limit_Order_Submit(
            market=newMarketId,
            size=5,
            price=2000,
            side="Buy",
            trader=pytest.stake_holders[0],
            tforce="GFA",
        )
        Limit_Order_Submit(
            market=newMarketId,
            size=5,
            price=2000,
            side="Sell",
            trader=pytest.stake_holders[1],
            tforce="GFA",
        )
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        keyChange="market.auction.maximumDuration",
        valChange="20s",
    )
    time.sleep(3)
    CheckNetworkParam("market.auction.maximumDuration", "20s")

    Exception_NewMarket_Proposal(
        trader=pytest.stake_holders[0],
        errMsg={'errors': {'proposal_submission.terms.change.new_market.changes.instrument.product.future.maturity': [
            'must be a RFC3339 date']}},
        ref=conftest.stringRand(15),
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="BTC",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=pytest.AssetID_Enacted,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5,
        openAuctDur=30,
    )
    # assert EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    auct_evts = EBusGetAllEvents(ebus)
    # print(auct_evts)
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        keyChange="market.auction.maximumDuration",
        valChange="168h0m0s",
    )
    time.sleep(3)
    CheckNetworkParam("market.auction.maximumDuration", "168h0m0s")
    auctList = [
        (x.auction.start, x.auction.end)
        for x in auct_evts
        if hasattr(x, "auction")
           and x.auction.market_id == newMarketId
           and x.auction.trigger == conftest.auctionTriggerDict.get("Opening")["Val"]
    ]
    assert int((auctList[0][1] - auctList[0][0]) / 1000000000) < 25
    CheckMarketData(marketId=newMarketId, state="Continuous")


@pytest.mark.asyncio
async def test_UpdateEpochDuration(
        UpdateNetworkParam,
        EBusGetAllEvents,
        CheckNetworkParam,
        grpc_stub_trd_data,
):
    """
    Epoc length network param is updated
    Check on chain events
    """
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        keyChange="validators.epoch.length",
        valChange="1m",
    )

    # epoch should be defaulting to 1m on zero-genesis.json
    CheckNetworkParam('validators.epoch.length', '1m')

    evtBusTypeList = [
        conftest.busEventTypeDict.get("EpochUpdate")["Val"],
        # conftest.busEventTypeDict.get("NetworkParam")["Val"]
    ]
    ebus = await conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList)

    valChange = "10s"
    prop_id = await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        keyChange="validators.epoch.length",
        valChange=valChange,
    )
    time.sleep(20)

    events = EBusGetAllEvents(ebus)

    CheckNetworkParam("validators.epoch.length", "10s")

    # check network param change in events
    found_param_event = False
    found_first_epoch_event = False
    for event in events:
        if event.network_parameter.key is not '':
            if found_param_event:
                assert False, 'multiple event.network_parameter.key == "validators.epoch.length"'
            assert event.network_parameter.key == "validators.epoch.length"
            assert event.network_parameter.value == valChange
            found_param_event = True
        if event.epoch_event.seq != '':
            print(event.epoch_event)
            if event.epoch_event.end_time >= 0:
                assert event.epoch_event.end_time > event.epoch_event.start_time
                assert event.epoch_event.expire_time <= event.epoch_event.end_time

    # Set back to standard 1m
    await UpdateNetworkParam(
        proposer=pytest.stake_holders[0],
        voter=pytest.stake_holders[1],
        keyChange="validators.epoch.length",
        valChange="1m",
    )
    time.sleep(20)
    CheckNetworkParam("validators.epoch.length", "1m")
    return

#
# @pytest.mark.asyncio
# async def test_ExceptionUpdateEpochDuration(
#         UpdateNetworkParam,
#         EBusGetAllEvents,
#         CheckNetworkParam,
#         grpc_stub_trd_data,
# ):
#     """
#     reset Epoc length network param back to 1m
#     Check on chain events
#     """
#
#     await UpdateNetworkParam(
#         proposer=pytest.stake_holders[0],
#         voter=pytest.stake_holders[1],
#         keyChange="validators.epoch.length",
#         valChange="1m",
#     )
#     time.sleep(10)
#
#     # epoch should be defaulting to 1m on zero-genesis.json
#     CheckNetworkParam('validators.epoch.length', '1m')
#
#     evtBusTypeList = [
#         conftest.busEventTypeDict.get("EpochUpdate")["Val"],
#         # conftest.busEventTypeDict.get("NetworkParam")["Val"]
#     ]
#     ebus = await conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList)
#
#     valChange = "0"
#     prop_id = await UpdateNetworkParam(
#         proposer=pytest.stake_holders[0],
#         voter=pytest.stake_holders[1],
#         keyChange="validators.epoch.length",
#         valChange=valChange,
#     )
#
#     events = EBusGetAllEvents(ebus)
#
#     check = CheckNetworkParam("validators.epoch.length", "10s")
#     return
#

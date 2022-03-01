import calendar
import math
from types import SimpleNamespace

import grpc
import json
import pytest
import asyncio
import time
import requests
import pytz
import datetime
import logging
from google.protobuf.empty_pb2 import Empty
from google.protobuf.json_format import MessageToJson
from modules.walletMod import walletsMod
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.apiMod import apiMod
from modules.smartContractsMod import stakingMod
from modules.marketTrad import marketsTrading
from modules import *
from tests import conftest
from settings import *
from modules import exceptionHandler
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
import vegaapiclient.generated.vega.events.v1 as events
from modules.utils import utils


# def pytest_configure():
#     context["MarketID_Enacted"] = (None,)
#     pytest.MarketID_Declined = (None,)
#     pytest.MarketID_Open = (None,)
#     pytest.ProposalID_Enacted = (None,)
#     pytest.ProposalID_Declined = (None,)
#     context["ProposalID_Open"] = (None,)
#     pytest.MarketID_Passed = (None,)
#     pytest.ProposalID_Passed = (None,)
#     pytest.MarketID_Rejected = (None,)
#     pytest.ProposalID_Rejected = (None,)
#     context["AssetID_Enacted"] = None


liqProvDict = {}
liqProvDict["commitment"] = "26000"
liqProvDict["fee"] = "0.01"
liqProvDict["bshape"] = [[2, "bestBidPrice", -5]]
liqProvDict["shape"] = [[13, "bestOfferPrice", 5]]


voters = set()
global testpropMarkets
testpropMarkets = {}
tradersTokenBal = {}
# _executor = ThreadPoolExecutor(200)

traders = []
for n in range(3):
    ref = utils.stringRand(10)
    traders.append(ref)


@pytest.fixture(scope="module", autouse=True)
def createWallets_topUpAccounts(
context
):
    # tradersDict = {}
    # for trader in traders:
    #     pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
    #     tradersDict[trader] = pubKey
    # astsMod.DepositAsset(context,tDict=tradersDict, assetId="VOTE", amount=1000)
    return




@pytest.fixture(scope="module", autouse=True)
def create_Test_Proposals(
context
):
    """
    Setup 3 NewMarket Proposals in State: OPEN, DECLINED
    and ENACTED
    """

    context["AssetID_Enacted"] = governMod.NewAsset(context,context["valid_proposer_voter"][0], context["valid_proposer_voter"][1])
    tradersDict = {}
    for trader in traders:
        if trader not in tradersDict:
            pubKey  = walletsMod.wallet_create_auth(trader, good_pass)
            tradersDict[trader] = pubKey
    astsMod.DepositAsset(context,tDict=tradersDict, assetId=context["AssetID_Enacted"], amount=100000000)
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
    context["MarketID_Enacted"] = governMod.propose_new_market(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        assetId=context["AssetID_Enacted"],
        liqProv=liqProvDict,
    )
    ordersMod.EndAuctionPriceAndLiquidity(context,context["MarketID_Enacted"], traders)
    ordersMod.EndAuctionBidAsk(context,context["MarketID_Enacted"], traders)



def test_UpdateNetParam_InfraFee(
context
):
    """
    Update of the Network Parameter Infrastructure Fees.
    Update is voted with a single Yes vote and Enacted.
    """
    logging.info("Step1. Submit proposal for the update of the Network Parameter")
    governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        enactTimeOffset=7,
        closeTimeOffset=7,
        valTimeOffset=6,
        keyChange="market.fee.factors.infrastructureFee",
        valChange="0.0011",
    )
    governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        enactTimeOffset=7,
        closeTimeOffset=7,
        valTimeOffset=6,
        keyChange="market.liquidity.providers.fee.distributionTimeStep",
        valChange="1h",
    )
    logging.info("Step2. Check that network param has been updated")
    governMod.CheckNetworkParam("market.fee.factors.infrastructureFee", "0.0011")
    utils.pause_until_new_epoch()
    (_Mfee, _Lfee, _Ifee) = marketsTrading.GetFeeFactorForMarket(
        context["MarketID_Enacted"]
    )
    liqFeeAccBal  = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    # print(pytest.Mfee, pytest.Lfee, pytest.Ifee)
    smkrFee = math.ceil(float(_Mfee * 5000 * 15))
    sinfraFee = math.ceil(float(0.0011 * 5000 * 15))
    sliqFee = math.ceil(float(_Lfee * 5000 * 15))
    infrBalBeg = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])

    tstrm = conftest.trades_subscribe_req(marketId=context["MarketID_Enacted"],
                                          pubKey=context["pubkeys"][context["valid_proposer_voter"][0]])

    ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=15,
        price=5000,
        side="Buy",
        trader=context["valid_proposer_voter"][0],
        tforce="GTC",
    )

    ord_ref, ord_id = ordersMod.Limit_Order_Submit(context,
        market=context["MarketID_Enacted"],
        size=15,
        price=5000,
        side="Sell",
        trader=context["valid_proposer_voter"][1],
        tforce="GTC",
    )
    ord_id = ordersMod.CheckOrderOnStream(context,
        market=context["MarketID_Enacted"],
        trader=context["valid_proposer_voter"][1],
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
            marketsTrading.CheckTrade(
                tstrm,
                sOrdId=ord_id,
                buyer=context["valid_proposer_voter"][0],
                seller=context["valid_proposer_voter"][1],
                price=5000,
                size=15,
                smkrFee=smkrFee,
                sinfraFee=sinfraFee,
                sliqFee=sliqFee,
            )
            is True
    )
    infrBal = accountsMod.GetInfraAccountBal(context["AssetID_Enacted"])
    assert (
            infrBal == sinfraFee + infrBalBeg
    ), "InfrafeeAcc Bal. expected: {} Got: {}".format(infrBal, infrBalBeg)
    currliqbal  = accountsMod.GetMarketAcctBal(
        marketId=context["MarketID_Enacted"],
        acctype="Liquidity",
        asset=context["AssetID_Enacted"],
    )
    assert currliqbal == (
            liqFeeAccBal + sliqFee
    ), "LiqfeeAcc Bal. expected: {} Got: {}".format(
        (liqFeeAccBal + sliqFee), currliqbal
    )
    # CheckMarketAcctBal(marketId=context["MarketID_Enacted"],
    #                    acctype='Liquidity',
    #                    asset=context["AssetID_Enacted"],
    #                    balance=0)
    governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        keyChange="market.fee.factors.infrastructureFee",
        valChange="0.001",
    )
    governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        enactTimeOffset=7,
        closeTimeOffset=7,
        valTimeOffset=6,
        keyChange="market.liquidity.providers.fee.distributionTimeStep",
        valChange="0s",
    )



def test_UpdateNetParam_ScalingFactor(
context
):
    """
    Update of the Network Parameter ScalingFactors.
    Update is voted with a single Yes vote and Enacted.
    """
    logging.info("Step1. Submit proposal for the " "update of the Network Parameter")
    governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        keyChange="market.margin.scalingFactors",
        valChange='{"search_level": 1.5, "initial_margin": 1.7, '
                  '"collateral_release": 2}',
    )
    logging.info("Step2. Check that network param has been updated")
    governMod.CheckNetworkParam(
        "market.margin.scalingFactors",
        '{"search_level": 1.5, "initial_margin": 1.7, ' '"collateral_release": 2}',
    )
    utils.pause_until_new_epoch()
    governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        keyChange="market.margin.scalingFactors",
        valChange='{"search_level": 1.1, "initial_margin": 1.2, '
                  '"collateral_release": 1.4}',
    )
    governMod.CheckNetworkParam(
        "market.margin.scalingFactors",
        '{"search_level": 1.1, "initial_margin": 1.2, ' '"collateral_release": 1.4}',
    )



def test_UpdateNetParam_TimeBasedParam(
context
):
    logging.info("Step1. Submit proposal for the " "update of the Network Parameter")
    governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        keyChange="governance.proposal.updateMarket.maxEnact",
        valChange="100s",
    )
    logging.info("Step2. Check that network param has been updated")
    governMod.CheckNetworkParam("governance.proposal.updateMarket.maxEnact", "100s")
    utils.pause_until_new_epoch()
    governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        keyChange="governance.proposal.updateMarket.maxEnact",
        valChange="8760h0m0s",
    )
    governMod.CheckNetworkParam("governance.proposal.updateMarket.maxEnact", "8760h0m0s")



def test_UpdateNetParam_NoVote(context):
    logging.info("Step1. Submit proposal for the " "update of the Network Parameter")
    governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        voteVal="N",
        state="Declined",
        keyChange="governance.proposal.updateMarket.maxEnact",
        valChange="100s",
    )
    logging.info("Step2. Check that network param has not been updated")
    governMod.CheckNetworkParam("governance.proposal.updateMarket.maxEnact", "8760h0m0s")



def test_UpdateNetParam_2Simultaneous(
context
):
    """
    Opens multiple proposals to update the same network param.
    Both proposals have been voted with the Yes vote.
    Proposal is expected to fail
    """
    logging.info("Step1. Submit proposal for the " "update of the Network Parameter")
    ref = utils.stringRand(10)
    ref2 = utils.stringRand(10)
    tm = calendar.timegm(time.gmtime())
    governMod.UpdateNetworkParam_Chain_Submission(
        context,
        trader=context["valid_proposer_voter"][0],
        ref=ref,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        key="governance.proposal.updateNetParam.requiredMajority",
        val="0.55",
    )
    governMod.UpdateNetworkParam_Chain_Submission(
        context,
        trader=context["valid_proposer_voter"][0],
        ref=ref2,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        key="governance.proposal.updateNetParam.requiredMajority",
        val="0.55",
    )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm+10)
    prop_id2 = governMod.GetNewMarketIdFromPropStream(context, ref=ref2, state="Open", tmout=tm+10)
    assert governMod.SubmitVoteForProposal(
        None, trader=context["valid_proposer_voter"][1], propID=prop_id, voteYN="Y"
    )
    assert governMod.SubmitVoteForProposal(
        None, trader=context["valid_proposer_voter"][1], propID=prop_id2, voteYN="Y"
    )
    utils.pause_until_new_epoch()
    logging.info("Step2. Check that network param has not been updated")
    governMod.CheckNetworkParam("governance.proposal.updateNetParam.requiredMajority", "0.66")


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/2823")
def test_UpdateMaxAuctionDuration(
context
):
    """
    Max Opening Auction duration network param is updated
    during an Opening Auction
    """
    tm = calendar.timegm(time.gmtime())
    prop_id = governMod.propose_new_market(context,
        proposer=ref,
        voter=traders[1],
        enactTimeOffset=22,
        assetId=context["AssetID_Enacted"],
        state="Open",
        liqProv=liqProvDict,
    )
    marketsTrading.CheckMarketData(marketId=prop_id, state="OpenAuction")
    evtBusTypeList = [conftest.busEventTypeDict.get("Auction")["Val"]]
    ebus = utils.scan_events(grpc_stub_trd_data, evtBusTypeList, tmout=30)
    for i in range(5):
        ordersMod.Limit_Order_Submit(context,
            market=prop_id,
            size=5,
            price=2000,
            side="Buy",
            trader=context["valid_proposer_voter"][0],
            tforce="GFA",
        )
        ordersMod.Limit_Order_Submit(context,
            market=prop_id,
            size=5,
            price=2000,
            side="Sell",
            trader=context["valid_proposer_voter"][1],
            tforce="GFA",
        )
    governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        keyChange="market.auction.maximumDuration",
        valChange="20s",
    )
    time.sleep(3)
    governMod.CheckNetworkParam("market.auction.maximumDuration", "20s")
    tm = calendar.timegm(time.gmtime())
    governMod.Exception_NewMarket_Proposal(
        context,
        trader=context["valid_proposer_voter"][0],
        errDict={'errors': {'proposal_submission.terms.change.new_market.changes.instrument.product.future.maturity': [
            'must be a RFC3339 date']}},
        ref=utils.stringRand(15),
        tickSize=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=860000,
        validTimeOffSec=1,
        ins_code="CRYPTO:GBPUSD/AUG20",
        ins_name="Aug 2020 GBP vs USD future",
        ins_base="GBP",
        ins_quote="BTC",
        f_maturity="2021-12-30T22:59:59Z",
        f_asset=context["AssetID_Enacted"],
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    prop_id = governMod.GetNewMarketIdFromPropStream(context, ref=ref, state="Open", tmout=tm+500000)
    # assert marketsTrading.EBusCheckAuctionEnd(ebus, marketId=newMarketId) is True
    auct_evts = marketsTrading.EBusGetAllEvents(ebus)
    # print(auct_evts)
    governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        keyChange="market.auction.maximumDuration",
        valChange="168h0m0s",
    )
    utils.pause_until_new_epoch()
    governMod.CheckNetworkParam("market.auction.maximumDuration", "168h0m0s")
    auctList = [
        (x.auction.start, x.auction.end)
        for x in auct_evts
        if hasattr(x, "auction")
           and x.auction.market_id == prop_id
           and x.auction.trigger == conftest.auctionTriggerDict.get("Opening")["Val"]
    ]
    assert int((auctList[0][1] - auctList[0][0]) / 1000000000) < 25
    marketsTrading.CheckMarketData(marketId=prop_id, state="Continuous")



def test_UpdateEpochDuration(
context
):
    """
    Epoc length network param is updated
    Check on chain events
    """
    # epoch should be defaulting to 1m on zero-genesis.json
    assert governMod.CheckNetworkParam('validators.epoch.length', '5s')
    current_block = apiMod.get_api_statistics().statistics.block_height
    valChange = "10s"
    prop_id = governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        keyChange="validators.epoch.length",
        valChange=valChange,
    )
    governMod.CheckNetworkParam("validators.epoch.length", "10s")
    utils.pause_until_new_epoch()
    e_list = utils.scan_events(busEventTypeDict.get("EpochUpdate")["Name"])
    event = utils.scan_events(e_list,
                                  rows_reqd=1,
                                  extra = current_block
                                  )

    assert len(event) == 1, f"Unable to get epoch row from events"
    epoch_obj = json.loads(event, object_hook=lambda d: SimpleNamespace(**d))
    # check network param change in events
    if event.epoch_event.end_time >= 0:
        assert event.epoch_event.end_time > event.epoch_event.start_time
        assert event.epoch_event.expire_time <= event.epoch_event.end_time

    # Set back to standard 1m
    governMod.UpdateNetworkParam(context,
        proposer=context["valid_proposer_voter"][0],
        voter=context["valid_proposer_voter"][1],
        keyChange="validators.epoch.length",
        valChange="5s",
    )
    governMod.CheckNetworkParam("validators.epoch.length", "5s")
    utils.pause_until_new_epoch()

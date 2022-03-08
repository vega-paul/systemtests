import json
import math

import pytest

from modules.acctsMod import accountsMod
from modules.apiMod.apiMod import return_network_param
from modules.govMod import governMod
from modules import *
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from settings import *
from modules.utils import utils
from managers import layer
from decorators import *
from modules.govMod.governMod import NetworkParam, Genesis
from multiprocessing.pool import ThreadPool
prep_data = layer.Prep_data()
network_params = Genesis()


@timefunc
@pytest.fixture(autouse=True, scope='module')
def proposals_setup(context):
    """
    When calculating the participation rate of an auction,
    the participation rate of the votes takes in to account
    the total supply of the governance asset
    0028-GOVE-018
    """

    prep_data.traders(context, 3, trader_type='np_traders', deposit=True, asset_to_deposit='asset_np_proposals_enacted')
    prep_data.market(context, prefix='market_np_proposals', asset_to_use='asset_np_proposals_enacted')
    vote_token = governMod.token_threshold(type='market')
    stake_holder_profiles = [
        ('threshold_proposer', 1, vote_token)]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context['threshold_proposer_traders'] = [x[0] for x in context['threshold_proposer']]


@pytest.mark.full
@pytest.mark.networkparam_changes
def test_UpdateNetParam_InfraFee(
context
):
    """
    Update of the Network Parameter Infrastructure Fees.
    Update is voted with a single Yes vote and Enacted.
    """
    logging.info("Step1. Submit proposal for the update of the Network Parameter")
    proposer = context['threshold_proposer_traders'][0]

    proposal = NetworkParam(context, keyChange='market.fee.factors.infrastructureFee', valChange='0.0011')
    outcome = proposal.propose(proposer)
    utils.pause_until_new_epoch()

    (_Mfee, _Lfee, _Ifee) = marketsTrading.GetFeeFactorForMarket(
        context['market_np_proposals_Enacted']
    )
    liqFeeAccBal  = accountsMod.GetMarketAcctBal(
        marketId=context['market_np_proposals_Enacted'],
        acctype="Liquidity",
        asset=context["asset_np_proposals_enacted"],
    )

    fee_factors = {'maker_fee': network_params.market_fee_factors_makerFee,
                   'infrastructure_fee': network_params.market_fee_factors_infrastructureFee,
                   'liquidity_fee': network_params.market_liquidity_maximumLiquidityFeeFactorLevel}

    smkrFee = math.ceil(float(_Mfee * 950 * 5))
    sinfraFee = math.ceil(float(_Ifee * 950 * 5))
    sliqFee = math.ceil(float(_Lfee * 950 * 5))
    infrBalBeg = accountsMod.GetInfraAccountBal(context["asset_np_proposals_enacted"])

    ref, passive_id = ordersMod.Limit_Order_Submit(context,
        market=context['market_np_proposals_Enacted'],
        size=5,
        price=950,
        side="Buy",
        trader=context["np_traders"][0],
        tforce="GTC",
    )

    ref, aggressive_id = ordersMod.Limit_Order_Submit(context,
        market=context['market_np_proposals_Enacted'],
        size=5,
        price=950,
        side="Sell",
        trader=context["np_traders"][1],
        tforce="GTC",
    )

    tstrm = utils.scan_events(busEventTypeDict.get("Trade")["Name"],
                              search_list=[passive_id, aggressive_id])

    assert (
            marketsTrading.CheckTrade(
                context,
                tstrm,
                sOrdId=aggressive_id,
                buyer=context["np_traders"][0],
                seller=context["np_traders"][1],
                price=950,
                size=5,
                smkrFee=smkrFee,
                sinfraFee=sinfraFee,
                sliqFee=sliqFee,
            )
            is True
    )
    infrBal = accountsMod.GetInfraAccountBal(context["asset_np_proposals_enacted"])
    assert (
            infrBal == sinfraFee + infrBalBeg
    ), "InfrafeeAcc Bal. expected: {} Got: {}".format(infrBal, infrBalBeg)
    # currliqbal  = accountsMod.GetMarketAcctBal(
    #     marketId=context['market_np_proposals_Enacted'],
    #     acctype="Liquidity",
    #     asset=context["asset_np_proposals_enacted"],
    # )
    # assert currliqbal == (
    #         liqFeeAccBal + sliqFee
    # ), "LiqfeeAcc Bal. expected: {} Got: {}".format(
    #     (liqFeeAccBal + sliqFee), currliqbal
    # )
    proposal = NetworkParam(context, keyChange='market.fee.factors.infrastructureFee', valChange=network_params.market_fee_factors_infrastructureFee)
    outcome = proposal.propose(proposer)
    utils.pause_until_new_epoch()



def test_UpdateNetParam_ScalingFactor(
context
):
    """
    Update of the Network Parameter ScalingFactors.
    Update is voted with a single Yes vote and Enacted.
    """
    logging.info("Step1. Submit proposal for the " "update of the Network Parameter")
    governMod.UpdateNetworkParam(context,
        proposer=context["np_traders"][0],
        voter=context["np_traders"][1],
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
        proposer=context["np_traders"][0],
        voter=context["np_traders"][1],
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
        proposer=context["np_traders"][0],
        voter=context["np_traders"][1],
        keyChange="governance.proposal.updateMarket.maxEnact",
        valChange="100s",
    )
    logging.info("Step2. Check that network param has been updated")
    governMod.CheckNetworkParam("governance.proposal.updateMarket.maxEnact", "100s")
    utils.pause_until_new_epoch()
    governMod.UpdateNetworkParam(context,
        proposer=context["np_traders"][0],
        voter=context["np_traders"][1],
        keyChange="governance.proposal.updateMarket.maxEnact",
        valChange="8760h0m0s",
    )
    governMod.CheckNetworkParam("governance.proposal.updateMarket.maxEnact", "8760h0m0s")



def test_UpdateNetParam_NoVote(context):
    logging.info("Step1. Submit proposal for the " "update of the Network Parameter")
    governMod.UpdateNetworkParam(context,
        proposer=context["np_traders"][0],
        voter=context["np_traders"][1],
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
        trader=context["np_traders"][0],
        ref=ref,
        closeTimeOffSec=10,
        enactTimeOffSec=12,
        validTimeOffSec=0,
        key="governance.proposal.updateNetParam.requiredMajority",
        val="0.55",
    )
    governMod.UpdateNetworkParam_Chain_Submission(
        context,
        trader=context["np_traders"][0],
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
        None, trader=context["np_traders"][1], propID=prop_id, voteYN="Y"
    )
    assert governMod.SubmitVoteForProposal(
        None, trader=context["np_traders"][1], propID=prop_id2, voteYN="Y"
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
    prop_id = governMod.NewMarket(context,
        proposer=ref,
        voter=traders[1],
        enactTimeOffset=22,
        assetId=context["asset_np_proposals_enacted"],
        state="Open",
        liqProv=liqProvDict,
    )
    marketsTrading.CheckMarketData(marketId=prop_id, state="OpenAuction")
    evtBusTypeList = [conftest.busEventTypeDict.get("Auction")["Val"]]
    ebus = utils.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, tmout=30)
    for i in range(5):
        ordersMod.Limit_Order_Submit(context,
            market=prop_id,
            size=5,
            price=2000,
            side="Buy",
            trader=context["np_traders"][0],
            tforce="GFA",
        )
        ordersMod.Limit_Order_Submit(context,
            market=prop_id,
            size=5,
            price=2000,
            side="Sell",
            trader=context["np_traders"][1],
            tforce="GFA",
        )
    governMod.UpdateNetworkParam(context,
        proposer=context["np_traders"][0],
        voter=context["np_traders"][1],
        keyChange="market.auction.maximumDuration",
        valChange="20s",
    )
    time.sleep(3)
    governMod.CheckNetworkParam("market.auction.maximumDuration", "20s")
    tm = calendar.timegm(time.gmtime())
    governMod.Exception_NewMarket_Proposal(
        context,
        trader=context["np_traders"][0],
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
        f_asset=context["asset_np_proposals_enacted"],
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
        proposer=context["np_traders"][0],
        voter=context["np_traders"][1],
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
    governMod.CheckNetworkParam('validators.epoch.length', '5s')
    current_block = apiMod.get_api_statistics().statistics.block_height
    valChange = "10s"
    prop_id = governMod.UpdateNetworkParam(context,
        proposer=context["np_traders"][0],
        voter=context["np_traders"][1],
        keyChange="validators.epoch.length",
        valChange=valChange,
    )
    governMod.CheckNetworkParam("validators.epoch.length", "10s")
    utils.pause_until_new_epoch()
    e_list = utils.events_bus_sub(busEventTypeDict.get("EpochUpdate")["Name"])
    event = utils.events_bus_sub(e_list,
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
        proposer=context["np_traders"][0],
        voter=context["np_traders"][1],
        keyChange="validators.epoch.length",
        valChange="5s",
    )
    governMod.CheckNetworkParam("validators.epoch.length", "5s")
    utils.pause_until_new_epoch()

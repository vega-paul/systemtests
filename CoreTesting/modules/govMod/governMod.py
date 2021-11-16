import asyncio
import calendar
from datetime import datetime
import queue
import sys
import grpc
import json
import pytest
import random
import time
import datetime
import pytz
from enum import Enum
from _pytest.outcomes import Failed
from vegaapiclient.generated.vega import (
    governance as gov,
    markets as mrkt,
    vega,
    assets,
)
from vegaapiclient.generated.vega.commands.v1 import commands as cmd
import vegaapiclient.generated.vega.oracles.v1 as oracles

from google.protobuf.json_format import MessageToJson
from google.protobuf.json_format import MessageToDict
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from CoreTesting import conftest, exceptionHandler
from concurrent.futures import ThreadPoolExecutor

_executor = ThreadPoolExecutor(20)

import logging

LOGGER = logging.getLogger(__name__)


def logger(fn):
    from functools import wraps
    import inspect
    @wraps(fn)
    def wrapper(*args, **kwargs):
        log = logging.getLogger(fn.__name__)
        log.info('About to run %s' % fn.__name__)

        out = fn(*args, **kwargs)

        log.info('Done running %s' % fn.__name__)
        # Return the return value
        return out

    return wrapper


@pytest.fixture(scope="module")
def NewMarket(
        NewMarket_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        grpc_stub_trd_data,
        CheckFinalProposalState,
        ProvideLiquidity,
        propstate,
        SubmitVoteForProposal,
        context
):
    @pytest.mark.asyncio
    async def _NewMarket(
            proposer,
            voter,
            assetId=None,
            closeTimeOffset=10,
            enactTimeOffset=12,
            validTimeOffset=0,
            ravp=0.001,
            r=0.016,
            sgm=1.5,
            mu=0,
            voteVal="Y",
            state="Enacted",
            horizon=None,
            probability=None,
            auctExt=None,
            ebustmout=None,
            maturity=None,
            liqProv=None,
    ):
        if liqProv is None:
            assert False, "LP must be submitted with proposal"
        evtBusTypeListProposal = [
            conftest.busEventTypeDict.get("Proposal")["Val"]]
        if ebustmout:
            ebus = conftest.events_bus_sub(
                grpc_stub_trd_data, evtBusTypeListProposal, context, tmout=ebustmout
            )
        else:
            ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeListProposal, context)

        ref = await conftest.stringRand(15)
        if maturity is None:
            fmt = "%Y-%m-%dT%H:%M:%SZ"
            now = datetime.datetime.now()
            t = now + datetime.timedelta(seconds=(86400 * 90))
            maturity = datetime.datetime.strftime(t, fmt)

        party = context["walletsPubKeys"][proposer]

        prop_retry = 0
        while prop_retry < conftest.max_prop_retry:

            if ebustmout:
                ebus = conftest.events_bus_sub(
                    grpc_stub_trd_data, evtBusTypeListProposal, context, tmout=ebustmout
                )
            else:
                ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeListProposal, context)

            LOGGER.info(f"Party {party} proposing a new market {ref} at state {propstate(state)}")
            prop_id = await NewMarket_Proposal_Chain_Submission(
                trader=proposer,
                ref=ref,
                tickSize=1,
                closeTimeOffSec=closeTimeOffset,
                enactTimeOffSec=enactTimeOffset,
                validTimeOffSec=validTimeOffset,
                ins_code="CRYPTO:VEGA CORE SYS TEST",
                ins_name="Futures System-Tests Market",
                ins_base="GBP",
                ins_quote="USD",
                f_maturity=maturity,
                f_asset=assetId,
                rmod_ravp=ravp,
                rmod_tau=0.00011407711613050422,
                rmodp_r=r,
                rmodp_sgm=sgm,
                rmodp_mu=mu,
                dec=5,
                horizon=horizon,
                probability=probability,
                auctExt=auctExt,
                cmt_amnt=liqProv.get("commitment"),
                lpfee=liqProv.get("fee"),
                lp_sells=liqProv.get("shape"),
                lp_buys=liqProv.get("bshape"),
                ebus=ebus,
            )

            prop_id = await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state='Open')
            LOGGER.info(f"Proposal Id = {prop_id}")

            if state == "Rejected" or state == "Open":
                break

            if prop_id is None:
                time.sleep(1)
                prop_retry += 1
            else:
                break

        if state == "Rejected" or state == "Open":
            return prop_id

        if voter is None:
            return prop_id

        # Required state is now Enacted / Passed

        found_vote = await SubmitVoteForProposal(
            trader=voter, propID=prop_id, voteYN=voteVal, context=context
        )
        assert found_vote

        end_state_prop_id = await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state=state)
        LOGGER.info(f"Proposal Id = {end_state_prop_id}")


        # LOGGER.info("{} Market with Id: {}".format(state, prop_id))
        # ebus.cancel()
        return prop_id

    return _NewMarket


@pytest.fixture(scope="module")
def NewAsset(
        grpc_stub_trd_data,
        NewBuiltInAsset_Proposal_Chain_Submission,
        GetNewMarketIdFromPropStream,
        SubmitVoteForProposal,
        FindProposalVoteOnStream,
        propstate,
        context):
    async def _NewAsset(
            proposer,
            voter,
            closeTimeOffset=14,
            enactTimeOffset=16,
            voteVal="Y",
            state="Enacted",
            maxDep=100000000,
            log=False
    ):
        now = datetime.datetime.now()
        # ENACTED Asset
        ref = await conftest.stringRand(15)

        LOGGER.info("NEWASSET Proposer %s proposing new asset at state %s %s" % (
            context["walletsPubKeys"][proposer], propstate(state), ref))
        sym = "GTK"
        evtBusTypeList = [
            conftest.busEventTypeDict.get("Proposal")["Val"],
        ]

        prop_retry = 0
        while prop_retry < conftest.max_prop_retry:

            ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context, tmout=30)
            LOGGER.info('Party %s proposing new asset ref %s' % (proposer, ref))

            await NewBuiltInAsset_Proposal_Chain_Submission(
                trader=proposer,
                ref=ref,
                closeTimeOffSec=closeTimeOffset,
                enactTimeOffSec=enactTimeOffset,
                validTimeOffSec=10,
                name="My New Asset",
                sym=sym,
                totalSupply="100000000000",
                decimals=5,
                maxDeposit=maxDep,
            )

            prop_id = await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Open")
            LOGGER.info(f"Proposal Id = {prop_id}")
            if prop_id is None:
                time.sleep(1)
                prop_retry += 1
            else:
                break

        if prop_id is None:
            return None

        if state == "Open":
            return prop_id

        assert await SubmitVoteForProposal(
            trader=voter, propID=prop_id, voteYN=voteVal, context=context
        )
        try:
            if pytest.debug == "Y":
                LOGGER.info('here')
        except:
            pass
        assert (
                await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state=state) is not None
        ), "Asset proposal: {} not {}".format(prop_id, state)
        #
        # found_errors = GetBusErrStream(ebuserrs)

        LOGGER.info("{} Asset: {}".format(state, prop_id))
        ebus.cancel()
        return prop_id

    return _NewAsset


@pytest.fixture(scope="module")
def UpdateNetworkParam(
        UpdateNetworkParam_Chain_Submission,
        GetNewMarketIdFromPropStream,
        grpc_stub_trd_data,
        SubmitVoteForProposal,
        FindProposalVoteOnStream,
        CheckFinalProposalState,
        context
):
    @pytest.mark.asyncio
    async def _UpdateNetworkParam(
            proposer,
            voter,
            closeTimeOffset=6,
            enactTimeOffset=8,
            valTimeOffset=0,
            voteVal="Y",
            state="Enacted",
            keyChange=None,
            valChange=None,
    ):
        evtBusTypeList = [
            conftest.busEventTypeDict.get("Proposal")["Val"],
            conftest.busEventTypeDict.get("Vote")["Val"],
            conftest.busEventTypeDict.get("NetworkParam")["Val"]
        ]
        ebus = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context)
        ref = await conftest.stringRand(15)
        LOGGER.info(f"{proposer} submits Network Param Proposal to reach {state}")
        await UpdateNetworkParam_Chain_Submission(
            trader=proposer,
            ref=ref,
            closeTimeOffSec=closeTimeOffset,
            enactTimeOffSec=enactTimeOffset,
            validTimeOffSec=valTimeOffset,
            key=keyChange,
            val=valChange,
        )
        if state == "Rejected":
            prop_id = await GetNewMarketIdFromPropStream(
                stream=ebus, ref=ref, state="Rejected"
            )
            return prop_id
        prop_id = await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state="Open")
        if not prop_id:
            LOGGER.info(f"Cant locate proposal {prop_id} on stream")
            return

        LOGGER.info(f"Located proposal {prop_id} on stream")

        if state == "Open":
            return prop_id

        assert await SubmitVoteForProposal(
            trader=voter, propID=prop_id, voteYN=voteVal, context=context
        )

        assert FindProposalVoteOnStream(
            ebus, trader=voter, propID=prop_id, voteYN=voteVal
        )
        assert (
            await GetNewMarketIdFromPropStream(stream=ebus, ref=ref, state=state) is not None,
            f"Proposal at state {state} not found"
        )

        LOGGER.info(f"Proposal {prop_id} now at {state}")
        # ebus.cancel()
        return prop_id

    return _UpdateNetworkParam


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def NewMarket_Proposal_Chain_Submission(
        grpc_stub_trd, grpc_stub_trd_data, wallet_sign_submit_txn_v2, LiqProOrderShapes, GetNewMarketIdFromPropStream,
        context
):
    async def _NewMarket_Proposal_Chain_Submission(
            trader,
            ref,
            tickSize,
            closeTimeOffSec,
            enactTimeOffSec,
            validTimeOffSec,
            ins_code,
            ins_name,
            ins_base,
            ins_quote,
            f_maturity,
            f_asset,
            rmod_ravp,
            rmod_tau,
            rmodp_r,
            rmodp_sgm,
            rmodp_mu,
            dec,
            product="Future",
            tmode="Continuous",
            horizon=None,
            probability=None,
            auctExt=None,
            cmt_amnt=None,
            lpfee=None,
            lp_sells=None,
            lp_buys=None,
            ebus=None,
            reqd_state=None
    ):
        tags = []
        pmTrigs = []
        pmParams = None
        if horizon and probability and auctExt:
            assert len(horizon) == len(probability) == len(auctExt)
            for i, _ in enumerate(horizon):
                pmTrigs.extend(
                    [
                        mrkt.PriceMonitoringTrigger(
                            horizon=horizon[i],
                            probability=probability[i],
                            auction_extension=auctExt[i],
                        )
                    ]
                )
            pmParams = mrkt.PriceMonitoringParameters(triggers=pmTrigs)
        tags.extend(["asset_class:fx/crypto", "product:futures"])
        if product == "Future":
            cond = oracles.spec.Condition(
                value="100", operator=conftest.oracleCondOper.get("Equals")["Val"]
            )
            fltr = oracles.spec.Filter(
                key=oracles.spec.PropertyKey(), conditions=[cond]
            )
            fltr.key.name = "price.BTC.value"
            fltr.key.type = conftest.oraclePropKeyType.get("Integer")["Val"]
            fltrs = [fltr]
            if ref is None:
                ref = "0x123456"
            orclSpecForSettlementPrice = oracles.spec.OracleSpecConfiguration(
                pub_keys=[context["walletsPubKeys"][trader]], filters=fltrs
            )
            cond2 = oracles.spec.Condition(
                value="True", operator=conftest.oracleCondOper.get("Equals")["Val"]
            )
            fltr2 = oracles.spec.Filter(
                key=oracles.spec.PropertyKey(), conditions=[cond2]
            )
            fltr2.key.name = "trading.termination"
            fltr2.key.type = conftest.oraclePropKeyType.get("Boolean")["Val"]
            fltrs2 = [fltr2]
            orclSpecForTradingTermination = oracles.spec.OracleSpecConfiguration(
                pub_keys=[context["walletsPubKeys"][trader]], filters=fltrs2
            )
            bindings = mrkt.OracleSpecToFutureBinding()
            bindings.settlement_price_property = "price.BTC.value"
            bindings.trading_termination_property = "trading.termination"
            fut = gov.FutureProduct(
                maturity=f_maturity,
                settlement_asset=f_asset,
                quote_name=ins_quote,
                oracle_spec_binding=bindings,
                oracle_spec_for_settlement_price=orclSpecForSettlementPrice,
                oracle_spec_for_trading_termination=orclSpecForTradingTermination
            )
        else:
            fut = None
        if tmode == "Continuous":
            trdm = mrkt.ContinuousTrading(tick_size=str(tickSize))
        else:
            trdm = None
        LOGGER.debug("Building submission...ref %s" % ref)
        submission = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
                enactment_timestamp=calendar.timegm(time.gmtime())
                                    + enactTimeOffSec,
                validation_timestamp=calendar.timegm(time.gmtime())
                                     + validTimeOffSec,
                new_market=gov.NewMarket(
                    changes=gov.NewMarketConfiguration(
                        instrument=gov.InstrumentConfiguration(
                            code=ins_code,  # 'CRYPTO:GBPUSD/AUG20',
                            name=ins_name,
                            # ins_name,  # 'Aug 2020 GBP vs USD future',
                            # baseName=ins_base,  # 'GBP',
                            # 'USD',
                            future=fut,
                        ),  # 'VUSD',
                        log_normal=mrkt.LogNormalRiskModel(
                            risk_aversion_parameter=rmod_ravp,
                            # 0.01,
                            tau=rmod_tau,
                            # 0.00011407711613050422,
                            params=mrkt.LogNormalModelParams(
                                r=rmodp_r,  # 0.016,
                                sigma=rmodp_sgm,  # 0.09,
                                mu=rmodp_mu,
                            ),
                        ),  # 0.1
                        decimal_places=dec,  # 5,
                        metadata=tags,
                        continuous=trdm,
                        price_monitoring_parameters=pmParams,
                    ),
                    liquidity_commitment=gov.NewMarketCommitment(
                        commitment_amount=str(cmt_amnt),
                        fee=lpfee,
                        sells=LiqProOrderShapes(lp_sells),
                        buys=LiqProOrderShapes(lp_buys),
                        reference=ref,
                    ),
                ),
            )
        )

        if ref:
            submission.reference = ref
        req = {
            'proposalSubmission': MessageToDict(submission, including_default_value_fields=True),
        }
        wallet_response = wallet_sign_submit_txn_v2(trader, req)
        LOGGER.info("Market proposal signed and submitted %s" % wallet_response)

    return _NewMarket_Proposal_Chain_Submission


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def FailPrepareNewMarket(Exception_NewMarket_Proposal):
    async def _FailNewMarket(
            proposer,
            errmsg=None,
            assetId=None,
            closeTimeOffset=12,
            enactTimeOffset=14,
            validTimeOffset=0,
            ravp=0.001,
            r=0.016,
            sgm=1.5,
            mu=0,
            horizon=None,
            probability=None,
            auctExt=None,
            maturity=None,
            liqProv=None,
    ):
        ref = await conftest.stringRand(15)
        LOGGER.info(ref)
        await Exception_NewMarket_Proposal(
            trader=proposer,
            errDict=errmsg,
            ref=ref,
            tickSize=1,
            closeTimeOffSec=closeTimeOffset,
            enactTimeOffSec=enactTimeOffset,
            validTimeOffSec=validTimeOffset,
            ins_code="CRYPTO:GBPUSD/AUG20",
            ins_name="Aug 2020 GBP vs USD future",
            ins_base="GBP",
            ins_quote="USD",
            f_maturity=maturity,
            f_asset=assetId,
            rmod_ravp=ravp,
            rmod_tau=0.00011407711613050422,
            rmodp_r=r,
            rmodp_sgm=sgm,
            rmodp_mu=mu,
            dec=5,
            cmt_amnt=liqProv.get("commitment"),
            lpfee=liqProv.get("fee"),
            lp_sells=liqProv.get("shape"),
            lp_buys=liqProv.get("bshape"),
            setMaturity=True,
        )

    return _FailNewMarket


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def Exception_NewMarket_Proposal(
        grpc_stub_trd, wallet_sign_submit_txn_v2, grpc_stub_trd_data, LiqProOrderShapes
):
    async def _Exception_NewMarket_Proposal(
            errDict,
            trader,
            ref,
            tickSize,
            closeTimeOffSec,
            enactTimeOffSec,
            validTimeOffSec,
            ins_code,
            ins_name,
            ins_base,
            ins_quote,
            f_maturity,
            f_asset,
            rmod_ravp,
            rmod_tau,
            rmodp_r,
            rmodp_sgm,
            rmodp_mu,
            dec,
            orclCondition=[("100", "Equals")],
            orclFilter=[("price.BTC.value", "String")],
            orclPubKeys="0x1234567",
            orclSettlePriceProp=None,
            horizon=None,
            probability=None,
            auctExt=None,
            cmt_amnt=None,
            lpfee=None,
            lp_sells=None,
            lp_buys=None,
            setMaturity=False,
    ):
        pmTrigs = []
        pmParams = None
        if horizon and probability and auctExt:
            assert len(horizon) == len(probability) == len(auctExt)
            for i, _ in enumerate(horizon):
                pmTrigs.extend(
                    [
                        mrkt.PriceMonitoringTrigger(
                            horizon=horizon[i],
                            probability=probability[i],
                            auction_extension=auctExt[i],
                        )
                    ]
                )
            pmParams = mrkt.PriceMonitoringParameters(triggers=pmTrigs)
        tags = []
        tags.extend(["asset_class:fx/crypto", "product:futures"])
        if setMaturity:
            fmt = "%Y-%m-%dT%H:%M:%SZ"
            now = pytz.utc.localize(datetime.datetime.utcnow())
            t = now + datetime.timedelta(seconds=600)
            f_maturity = datetime.datetime.strftime(t, fmt)
        if f_maturity:
            if orclCondition:
                condList = []
                for (val, oper) in orclCondition:
                    cond = oracles.spec.Condition(
                        value=val, operator=conftest.oracleCondOper.get(oper)["Val"]
                    )
                    condList.append(cond)
            fltrs = None
            orclSpec = None
            if orclFilter:
                fList = []
                for (name, tpe) in orclFilter:
                    fltr = oracles.spec.Filter(
                        key=oracles.spec.PropertyKey(), conditions=condList
                    )
                    fltr.key.name = name
                    fltr.key.type = conftest.oraclePropKeyType.get(tpe)["Val"]
                    fList.append(fltr)
                fltrs = fList

            orclSpecForSettlementPrice = oracles.spec.OracleSpecConfiguration(
                pub_keys=[ref], filters=fltrs
            )
            cond2 = oracles.spec.Condition(
                value="True", operator=conftest.oracleCondOper.get("Equals")["Val"]
            )
            fltr2 = oracles.spec.Filter(
                key=oracles.spec.PropertyKey(), conditions=[cond2]
            )
            fltr2.key.name = "trading.termination"
            fltr2.key.type = conftest.oraclePropKeyType.get("Boolean")["Val"]
            fltrs2 = [fltr2]
            orclSpecForTradingTermination = oracles.spec.OracleSpecConfiguration(
                pub_keys=[ref], filters=fltrs2
            )
            bindings = mrkt.OracleSpecToFutureBinding()
            if orclSettlePriceProp is None:
                orclSettlePriceProp = "price.BTC.value"
            bindings.settlement_price_property = orclSettlePriceProp
            bindings.trading_termination_property = "trading.termination"
            fut = gov.FutureProduct(
                maturity=f_maturity,
                settlement_asset=f_asset,
                quote_name=ins_quote,
                oracle_spec_binding=bindings,
                oracle_spec_for_settlement_price=orclSpecForSettlementPrice,
                oracle_spec_for_trading_termination=orclSpecForTradingTermination
            )

        else:
            fut = None
        if tickSize:
            mode = mrkt.ContinuousTrading(tick_size=str(tickSize))
        else:
            mode = None
        submission = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
                enactment_timestamp=calendar.timegm(time.gmtime())
                                    + enactTimeOffSec,
                validation_timestamp=calendar.timegm(time.gmtime())
                                     + validTimeOffSec,
                new_market=gov.NewMarket(
                    changes=gov.NewMarketConfiguration(
                        instrument=gov.InstrumentConfiguration(
                            code=ins_code,  # 'CRYPTO:GBPUSD/AUG20',
                            name=ins_name,  # 'Aug 2020 GBP vs USD future',
                            future=fut,
                        ),
                        log_normal=mrkt.LogNormalRiskModel(
                            risk_aversion_parameter=rmod_ravp,
                            # 0.01,
                            tau=rmod_tau,
                            # 0.00011407711613050422,
                            params=mrkt.LogNormalModelParams(
                                r=rmodp_r,  # 0.016,
                                sigma=rmodp_sgm,  # 0.09,
                                mu=rmodp_mu,
                            ),
                        ),  # 0.1
                        decimal_places=dec,  # 5,
                        metadata=tags,
                        continuous=mode,
                        price_monitoring_parameters=pmParams,
                    ),
                    liquidity_commitment=gov.NewMarketCommitment(
                        commitment_amount=cmt_amnt,
                        fee=lpfee,
                        sells=LiqProOrderShapes(lp_sells),
                        buys=LiqProOrderShapes(lp_buys),
                        reference=ref,
                    ),
                ),
            )
        )

        if ref:
            submission.reference = ref
        # try:
        # with pytest.raises(ValueError) as e_info:
        try:
            req = {
                'proposalSubmission': MessageToDict(submission),
            }
            sign_response = wallet_sign_submit_txn_v2(trader, req)
            LOGGER.info(sign_response)
        except grpc.RpcError as e:
            if (
                    e.code() == grpc.StatusCode.INTERNAL
                    or e.code() == grpc.StatusCode.INVALID_ARGUMENT
            ):
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        # except Exception as e:
        #         raise e
        assert errDict == sign_response
        # except Failed as exc:
        #     pass # suppress Failed: DID NOT RAISE <class 'ValueError'>

    return _Exception_NewMarket_Proposal


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def UpdateNetworkParam_Chain_Submission(
        grpc_stub_trd,
        grpc_stub_trd_data,
        wallet_sign_submit_txn_v2,
):
    async def _NetworkParameter_Chain_Submission(
            trader, ref, closeTimeOffSec, enactTimeOffSec, validTimeOffSec, key, val
    ):
        LOGGER.info("UPDATENETWORKPARAM")
        if validTimeOffSec >= closeTimeOffSec:
            sys.exit("validTimeOffSec >= closeTimeOffSec")
        submission = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
                enactment_timestamp=calendar.timegm(time.gmtime())
                                    + enactTimeOffSec,
                validation_timestamp=calendar.timegm(time.gmtime())
                                     + validTimeOffSec,
                update_network_parameter=gov.UpdateNetworkParameter(
                    changes=vega.NetworkParameter(key=key, value=val)
                ),
            )
        )

        if ref:
            submission.reference = ref
        try:
            req = {
                'proposalSubmission': MessageToDict(submission, including_default_value_fields=True)
            }
            err = wallet_sign_submit_txn_v2(trader, req)
            LOGGER.info("Vote signed and submitted %s" % err)
        except grpc.RpcError as e:
            if (
                    e.code() == grpc.StatusCode.INTERNAL
                    or e.code() == grpc.StatusCode.INVALID_ARGUMENT
            ):
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e

    return _NetworkParameter_Chain_Submission


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def SubmitVoteForProposal(
        grpc_stub_trd,
        grpc_stub_trd_data,
        wallet_sign_submit_txn_v2,
        CheckVoteForProposalId,
        FindProposalVoteOnStream,
        context
):
    async def _SubmitVoteForProposal(trader, propID, voteYN, context):

        if voteYN.lower() == "y":
            voteVal = conftest.proposalVoteDict.get("Yes")["Val"]
        elif voteYN.lower() == "n":
            voteVal = conftest.proposalVoteDict.get("No")["Val"]
        else:
            voteVal = conftest.proposalVoteDict.get("Unspecified")["Val"]

        evtBusTypeList = [
            conftest.busEventTypeDict.get("Vote")["Val"],
        ]

        vote_retry = 0
        while vote_retry < conftest.max_vote_retry:
            vstrm = conftest.events_bus_sub(grpc_stub_trd_data, evtBusTypeList, context, tmout=10)

            LOGGER.info(f"Test vote submit trx try:{vote_retry}")
            submission = cmd.VoteSubmission(value=voteVal, proposal_id=propID)
            req = {
                'voteSubmission': MessageToDict(submission, including_default_value_fields=True)
            }
            wallet_response = wallet_sign_submit_txn_v2(trader, req)
            LOGGER.info(f"Submitted vote {voteYN} for prop {propID} {trader} {wallet_response}")
            if vstrm is None:
                return True
            time.sleep(3)
            found_vote = FindProposalVoteOnStream(
                vstream=vstrm, trader=trader, propID=propID, voteYN=voteYN
            )
            if found_vote:
                return True
            vote_retry += 1
        assert False, f"Unable to locate vote on event bus after {vote_retry} retries for {propID} {voteVal}"

    return _SubmitVoteForProposal


@pytest.fixture(scope="module")
def FindProposalVoteOnStream(
        grpc_stub_trd, grpc_stub_trd_data, CheckVoteForProposalId, context
):
    def _FindProposalVoteOnStream(vstream, trader, propID, voteYN):

        if voteYN.lower() == "y":
            voteVal = conftest.proposalVoteDict.get("Yes")["Val"]
        elif voteYN.lower() == "n":
            voteVal = conftest.proposalVoteDict.get("No")["Val"]
        else:
            voteVal = conftest.proposalVoteDict.get("Unspecified")["Val"]
        LOGGER.info(f"Check stream for {trader} vote {propID} {voteYN}")

        # try:

        start = time.time()
        found_vote = False
        while not found_vote:
            elapsed = time.time() - start
            if elapsed > conftest.max_wait:
                break

            try:
                for vote in vstream:
                    evts = vote.events

                    # print('Vote Events are: ', evts)
                    for event in evts:
                        if event.vote.party_id == context["walletsPubKeys"][trader]:
                            if (
                                    event.vote.proposal_id == propID
                                    and event.vote.value == voteVal
                            ):
                                assert event.vote.timestamp != ""
                                LOGGER.info("---------------->Found vote event %s %s" % (propID, voteYN))
                                found_vote = True
                                break
                    if found_vote:
                        break
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
                    break
        if found_vote:
            return True
        else:
            return False

    return _FindProposalVoteOnStream


@pytest.fixture(scope="module")
def Exception_Vote_Proposal(grpc_stub_trd, context):
    def _Exception_Vote_Proposal(errMsg, trader, propID, voteYN):
        # voteVal = None
        if voteYN.lower() == "y":
            voteVal = conftest.proposalVoteDict.get("Yes")["Val"]
        elif voteYN.lower() == "n":
            voteVal = conftest.proposalVoteDict.get("No")["Val"]
        else:
            voteVal = conftest.proposalVoteDict.get("Unspecified")["Val"]
        request = trd.PrepareVoteRequest(
            vote=gov.Vote(
                value=voteVal,
                party_id=context["walletsPubKeys"][trader],
                proposal_id=propID,
            )
        )
        try:
            with pytest.raises(ValueError) as e_info:
                try:
                    grpc_stub_trd.PrepareVote(request)
                except grpc.RpcError as e:
                    if e.code() == grpc.StatusCode.INTERNAL:
                        exceptionHandler.get_status_metadata(e)
                    else:
                        raise e
                except Exception as e:
                    raise e
            assert errMsg in str(e_info.value)
        except Failed as exc:
            pass

    return _Exception_Vote_Proposal


@pytest.fixture(scope="module")
def CheckVoteForProposalId(grpc_stub_trd_data, context):
    def _CheckVoteForProposalId(trader, propId, vote):
        req = trd.GetProposalByIDRequest(proposal_id=propId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
        # LOGGER.info("Check vote proposal json is: ", jsons)
        voteCheck = False
        # LOGGER.info(vote)
        vl = jsons["data"][vote]
        # LOGGER.info(vl)
        if vl:
            for j in range(0, len(jsons["data"][vote])):
                if (
                        jsons["data"][vote][j]["partyId"] == context["walletsPubKeys"][trader]
                        and jsons["data"][vote][j]["proposalId"] == propId
                        and jsons["data"][vote][j]["value"]
                        == conftest.proposalVoteDict.get(vote.upper())["Name"]
                ):
                    voteCheck = True
        return voteCheck

    return _CheckVoteForProposalId


@pytest.fixture(scope="module")
def GetVoteCountForProposalId(grpc_stub_trd_data, context):
    def _GetVoteCountForProposalId(propId, vote, partyId=None):
        req = trd.GetProposalByIDRequest(proposal_id=propId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
        # LOGGER.info("json is: ", jsons)
        voteCount = 0
        vl = jsons["data"][vote]
        # LOGGER.info(vl)
        if vl:
            for j in range(0, len(jsons["data"][vote])):
                if partyId:
                    if (
                            jsons["data"][vote][j]["partyId"]
                            == context["walletsPubKeys"][partyId]
                            and jsons["data"][vote][j]["value"]
                            == conftest.proposalVoteDict.get(vote.upper())["Name"]
                    ):
                        voteCount += 1
                else:
                    voteCount += 1
        return voteCount

    return _GetVoteCountForProposalId


@pytest.fixture(scope="module")
def GetVoteCountForParty(grpc_stub_trd_data):
    def _GetVoteCountForParty(propId, party, vote):
        req = trd.GetProposalByIDRequest(proposal_id=propId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
        # LOGGER.info("json is: ", jsons)
        voteCount = 0
        vl = jsons["data"][vote]
        # LOGGER.info(vl)
        if vl:
            for j in range(0, len(jsons["data"][vote])):
                voteCount += 1
        return voteCount

    return _GetVoteCountForParty


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def GetNewMarketIdFromPropStream(grpc_stub_trd_data, propstate):
    async def _GetNewMarketIdFromPropStream(stream=None, ref=None, state=None, wait_override=None):
        start = time.time()
        LOGGER.debug(f"state={state}")
        search_state = conftest.proposalStateDict.get(state)["Val"]

        # if wait_override is not None:
        #     max_wait = wait_override
        # else:
        #     max_wait = conftest.max_wait
        # while True:
        #     elapsed = time.time() - start
        #     if elapsed > max_wait:
        #         break
        #     LOGGER.debug("%s secs elapsed" % (time.time() - start))
        try:
            for pprop in stream:
                LOGGER.info('New proposal streamed Event is: %s' % pprop)
                evts = pprop.events
                LOGGER.debug('New proposal Event contains: %s' % evts)
                for event in evts:
                    LOGGER.debug(f"event ref {event.proposal.reference} search ref {ref}")
                    LOGGER.info(f"event state {propstate(event.proposal.state)} search state {propstate(search_state)}")
                    if event.proposal.reference == ref:
                        if event.proposal.state == 5 and search_state != 5:
                            assert False, f"Proposal {event.proposal.reference} unexpectedly Declined"
                        if search_state is not None and event.proposal.state != search_state:
                            continue
                        LOGGER.info('---------------->Found matching proposal in event')
                        return event.proposal.id
        except grpc.RpcError as e:
            if (
                    e.code() == grpc.StatusCode.INTERNAL
                    or e.code() == grpc.StatusCode.INVALID_ARGUMENT
            ):
                LOGGER.debug(
                    f"Not found on event bus - proposal ref: {ref}," f" state: {state}"
                )
                exceptionHandler.get_status_metadata(e)

            else:
                return None
        except Exception as e:
            return None
        return None
        # try:
        #     for event in events.events:
        #         LOGGER.debug("Found %s %s" % (event.proposal.reference, event.proposal.state))
        #         if event.proposal.reference == ref:
        #             if event.proposal.state == search_state:
        #                 LOGGER.debug(event)
        #                 LOGGER.info("Proposal event found at state %s for ref %s" %
        #                             (propstate(event.proposal.state), event.proposal.reference))
        #                 return event.proposal.id
        # except:
        #     time.sleep(1)
        #     continue
        # time.sleep(1)

    return _GetNewMarketIdFromPropStream


@pytest.fixture(scope="module")
def GetBusErrStream(grpc_stub_trd_data):
    def _GetBusErrStream(estream=None):
        LOGGER.info("Reading for Err Stream...")
        start = time.time()
        while time.time() - start < conftest.max_wait:
            try:
                for eprop in estream:
                    eevts = eprop.events
                    for eevent in eevts:
                        LOGGER.info('error event %s' % eevent)

            except grpc.RpcError as e:
                LOGGER.info("End of Error Stream")

    return _GetBusErrStream


@pytest.fixture(scope="module")
def GetProposalByRef(grpc_stub_trd_data, context):
    def _GetProposalByRef(ref=None, state=None, partyId=None):
        req = trd.GetProposalByReferenceRequest(reference=ref)
        try:
            resp = grpc_stub_trd_data.GetProposalByReference(req)
            jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
            # LOGGER.info(jsons)
        except grpc.RpcError as e:
            LOGGER.info(str(e))
            assert False, str(e)
        if ref:
            assert jsons["data"]["proposal"]["reference"] == ref
        if state:
            assert (
                    jsons["data"]["proposal"]["state"]
                    == conftest.proposalStateDict.get(state)["Name"]
            )
        assert jsons["data"]["proposal"]["ID"] != ""
        if partyId and partyId in context["walletsPubKeys"]:
            assert (
                    jsons["data"]["proposal"]["party_id"]
                    == context["walletsPubKeys"][partyId]
            )
            return jsons["data"]["proposal"]["id"]
        return None

    return _GetProposalByRef


@pytest.fixture(scope="module")
def CheckFinalProposalState(grpc_stub_trd_data, context):
    def _CheckFinalProposalState(
            ref, state, propId=None, partyId=None, rejectReason=None
    ):
        start = time.time()
        while time.time() - start < conftest.max_wait:
            try:
                if propId:
                    req = trd.GetProposalByIDRequest(proposal_id=propId)
                    resp = grpc_stub_trd_data.GetProposalByID(req)
                    jsons = json.loads(
                        MessageToJson(resp, including_default_value_fields=True)
                    )
                    # LOGGER.info(jsons)
                    assert jsons["data"]["proposal"]["id"] == propId
                    if rejectReason:
                        assert (
                                jsons["data"]["proposal"]["reason"]
                                == conftest.proposalErrDict.get(rejectReason)["Name"]
                        ), propId
                    assert (
                            jsons["data"]["proposal"]["state"]
                            == conftest.proposalStateDict.get(state)["Name"]
                    )
                    return True
                else:
                    req = trd.GetProposalByReferenceRequest(reference=ref)
                    resp = grpc_stub_trd_data.GetProposalByReference(req)
                    jsons = json.loads(
                        MessageToJson(resp, including_default_value_fields=True)
                    )
                    # LOGGER.info(jsons)
                    # if ref:
                    assert jsons["data"]["proposal"]["reference"] == ref
                    assert jsons["data"]["proposal"]["id"] != ""
                    # if state:
                    if partyId and partyId in context["walletsPubKeys"]:
                        assert (
                                jsons["data"]["proposal"]["partyId"]
                                == context["walletsPubKeys"][partyId]
                        )
                    if rejectReason:
                        assert (
                                jsons["data"]["proposal"]["reason"]
                                == conftest.proposalErrDict.get(rejectReason)["Name"]
                        )

                    if (
                            jsons["data"]["proposal"]["state"]
                            == conftest.proposalStateDict.get(state)["Name"]
                    ):
                        return jsons["data"]["proposal"]["id"]
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    # exceptionHandler.get_status_metadata(e)
                    LOGGER.info("Core - Internal error...Retry")
                time.sleep(5)
        return None

    return _CheckFinalProposalState


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def NewBuiltInAsset_Proposal_Chain_Submission(
        grpc_stub_trd,
        grpc_stub_trd_data,
        wallet_sign_submit_txn_v2,
):
    async def _NewAsset_Proposal_Chain_Submission(
            trader,
            ref,
            closeTimeOffSec,
            enactTimeOffSec,
            validTimeOffSec,
            name,
            sym,
            totalSupply,
            decimals,
            maxDeposit,
    ):
        submission = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
                enactment_timestamp=calendar.timegm(time.gmtime())
                                    + enactTimeOffSec,
                validation_timestamp=calendar.timegm(time.gmtime())
                                     + validTimeOffSec,
                new_asset=gov.NewAsset(
                    changes=assets.AssetDetails(
                        name=name,
                        symbol=sym,
                        total_supply=totalSupply,
                        decimals=decimals,
                        min_lp_stake="1",
                        builtin_asset=assets.BuiltinAsset(
                            max_faucet_amount_mint=str(maxDeposit),
                        )
                    )
                ),
            )
        )

        if ref:
            submission.reference = ref

        req = {
            'proposalSubmission': MessageToDict(submission, including_default_value_fields=True)
        }

        # if trader not in context["walletsPubKeys"]:
        #     trader = random.choice(list(context["walletsPubKeys"].keys()))
        err = wallet_sign_submit_txn_v2(trader, req)
        LOGGER.info(f"New asset proposal {ref} submitted {req} with {err}")

    return _NewAsset_Proposal_Chain_Submission


@pytest.mark.asyncio
@pytest.fixture(scope="module")
def NewERC20Asset_Proposal_Chain_Submission(
        grpc_stub_trd,
        grpc_stub_trd_data,
        wallet_sign_submit_txn_v2,
):
    async def _NewAsset_Proposal_Chain_Submission(
            trader,
            ref,
            closeTimeOffSec,
            enactTimeOffSec,
            validTimeOffSec,
            name,
            sym,
            totalSupply,
            decimals,
            maxDeposit,
            context
    ):
        submission = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
                enactment_timestamp=calendar.timegm(time.gmtime())
                                    + enactTimeOffSec,
                validation_timestamp=calendar.timegm(time.gmtime())
                                     + validTimeOffSec,
                new_asset=gov.NewAsset(
                    changes=assets.AssetSource(erc20=assets.ERC20(contract=""))
                ),
            )
        )

        if ref:
            submission.reference = ref

        req = {
            'proposalSubmission': MessageToDict(submission, including_default_value_fields=True)
        }

        if trader not in context["walletsPubKeys"]:
            trader = random.choice(list(context["walletsPubKeys"].keys()))

        wallet_sign_submit_txn_v2(trader, req)
        LOGGER.info("New ERC20 asset proposal signed and submitted")

    return _NewAsset_Proposal_Chain_Submission


@pytest.fixture(scope="module")
def Exception_NewBuiltInAsset_Proposal(
        grpc_stub_trd,
        grpc_stub_trd_data,
):
    def _ExceptionNewAsset_Proposal(
            trader=None,
            ref=None,
            errMsg=None,
            closeTimeOffSec=None,
            enactTimeOffSec=None,
            validTimeOffSec=None,
            name=None,
            sym=None,
            totalSupply=None,
            decimals=None,
            maxDeposit=None,
    ):
        submission = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
                enactment_timestamp=calendar.timegm(time.gmtime())
                                    + enactTimeOffSec,
                validation_timestamp=calendar.timegm(time.gmtime())
                                     + validTimeOffSec,
                new_asset=gov.NewAsset(
                    changes=assets.AssetDetails(builtin_asset=assets.BuiltinAsset())
                ),
            )
        )

        if name:
            submission.terms.new_asset.changes.name = name
        if sym:
            submission.terms.new_asset.changes.symbol = sym
        if totalSupply:
            submission.terms.new_asset.changes.total_supply = (
                totalSupply
            )
        if decimals:
            try:
                submission.terms.new_asset.changes.decimals = (
                    decimals
                )
            except ValueError:
                pass
        if maxDeposit:
            submission.terms.new_asset.changes.builtin_asset.max_faucet_amount_mint = str(
                maxDeposit
            )
        if ref:
            submission.reference = ref

        req = {
            'proposalSubmission': MessageToDict(submission, including_default_value_fields=True)
        }
        try:
            with pytest.raises(ValueError) as e_info:
                try:
                    grpc_stub_trd.SubmitTransaction(req)
                except grpc.RpcError as e:
                    if e.code() == grpc.StatusCode.INTERNAL:
                        exceptionHandler.get_status_metadata(e)
                    else:
                        raise e
                except Exception as e:
                    raise e
            assert errMsg in str(e_info.value)
        except Failed as exc:
            pass

    return _ExceptionNewAsset_Proposal


@pytest.fixture(scope="module")
def GetNetworkParams(grpc_stub_trd_data):
    def _GetNetworkParams():
        req = trd.NetworkParametersRequest()
        resp = grpc_stub_trd_data.NetworkParameters(req)
        jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
        return jsons

    return _GetNetworkParams


@pytest.fixture(scope="module")
def CheckNetworkParam(GetNetworkParams):
    def _CheckNetworkParam(key, val):
        resp = GetNetworkParams()
        paramVal = [x["value"] for x in resp["networkParameters"] if x["key"] == key]
        assert len(paramVal) > 0, f"Network param not found: {key}"
        assert val == paramVal[0]

    return _CheckNetworkParam


@pytest.fixture(scope="module")
def NoProposalByRef(grpc_stub_trd_data):
    """
    Checks that there is no proposal created for the
    reference
    """

    def _GetProposalByRef(ref):
        LOGGER.info("Checking no proposal created for ref %s" % ref)
        time.sleep(4)
        req = trd.GetProposalByReferenceRequest(reference=ref)
        try:
            with pytest.raises(ValueError) as e_info:
                try:
                    grpc_stub_trd_data.GetProposalByReference(req)
                except grpc.RpcError as e:
                    if e.code() == grpc.StatusCode.INTERNAL:
                        exceptionHandler.get_status_metadata(e)
                    else:
                        raise e
                except Exception as e:
                    raise e
            assert "proposal not found" in str(e_info.value)
            LOGGER.info("%s" % str(e_info.value))
        except Failed as exc:
            pass

    return _GetProposalByRef

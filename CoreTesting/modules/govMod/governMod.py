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
from types import SimpleNamespace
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
            maturity=None,
            liqProv=None,
    ):
        if liqProv is None:
            assert False, "LP must be submitted with proposal"

        if maturity is None:
            fmt = "%Y-%m-%dT%H:%M:%SZ"
            t = datetime.datetime.now() + datetime.timedelta(seconds=(86400 * 90))
            maturity = datetime.datetime.strftime(t, fmt)

        party = context["walletsPubKeys"][proposer]

        prop_retry = 0
        while prop_retry <= conftest.max_prop_retry:

            prop_retry += 1

            now = time.time()
            vote_closure_time = now + closeTimeOffset
            enactment_time = now + enactTimeOffset
            ref = conftest.stringRand(15)

            LOGGER.info(f"Party {party} proposing a new market {ref} at state {propstate(state)} - retry {prop_retry}")

            submission_success = await NewMarket_Proposal_Chain_Submission(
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

            )

            if not submission_success:
                continue

            ebus = conftest.events_bus_sub(conftest.busEventTypeDict.get("Proposal")["Name"],
                                           context=context,
                                           ref=ref,
                                           tmout=vote_closure_time,
                                           state='STATE_OPEN')
            if len(ebus) == 0:
                continue
            else:
                prop_id = json.loads(ebus[0])['proposal'].get('id')
                LOGGER.info(f"Proposal Id = {prop_id}")

            if state == "Rejected" or state == "Open":
                return prop_id

            if voter is None:
                return prop_id

            # Required state is now Enacted / Passed

            found_vote = await SubmitVoteForProposal(
                trader=voter,
                propID=prop_id,
                voteYN=voteVal,
                context=context,
                vote_closure_time=vote_closure_time
            )
            if not found_vote:
                continue

            ebus = conftest.events_bus_sub(conftest.busEventTypeDict.get("Proposal")["Name"],
                                           context=context,
                                           ref=ref,
                                           tmout=enactment_time + 10,
                                           state=conftest.proposalStateDict[state].get("Name"),
                                           prop=prop_id)
            if len(ebus) == 0:
                continue
            else:
                assert len(ebus) == 1, f"Unable to continue with proposal without one event"
            end_state_prop_id = json.loads(ebus[0])['proposal'].get('id')
            LOGGER.info("Found {} Market: {}".format(state, prop_id))
            return end_state_prop_id
        assert False, f"Unable to process proposal trx after {conftest.max_prop_retry} retries"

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
            closeTimeOffset=10,
            enactTimeOffset=12,
            voteVal="Y",
            state="Enacted",
            maxDep=100000000,
            log=False
    ):

        party = context["walletsPubKeys"][proposer]

        prop_retry = 0
        prop_id = None
        while prop_retry <= conftest.max_prop_retry:

            prop_retry += 1

            now = time.time()
            vote_closure_time = now + closeTimeOffset
            enactment_time = now + enactTimeOffset
            ref = conftest.stringRand(15)

            LOGGER.info(f"Party {party} proposing a new asset {ref} at state {propstate(state)} - retry {prop_retry}")

            submission_success = await NewBuiltInAsset_Proposal_Chain_Submission(
                trader=proposer,
                ref=ref,
                closeTimeOffSec=closeTimeOffset,
                enactTimeOffSec=enactTimeOffset,
                validTimeOffSec=5,
                name="My New Asset",
                sym="GTK",
                totalSupply="100000000000",
                decimals=5,
                maxDeposit=maxDep,
            )

            if not submission_success:
                continue

            ebus = conftest.events_bus_sub(conftest.busEventTypeDict.get("Proposal")["Name"],
                                           context=context,
                                           tmout=vote_closure_time,
                                           ref=ref,
                                           state='STATE_OPEN')
            if len(ebus) == 0:
                continue
            else:
                prop_id = json.loads(ebus[0])['proposal'].get('id')
                LOGGER.info(f"Proposal Id = {prop_id}")

            if prop_id is None:
                return None

            if state == "Open":
                return prop_id

            found_vote = await SubmitVoteForProposal(
                trader=voter,
                propID=prop_id,
                voteYN=voteVal,
                context=context,
                vote_closure_time=vote_closure_time
            )

            if not found_vote:
                continue

            end_state = conftest.proposalStateDict[state].get("Name")
            LOGGER.info(f"Search for event containing final proposal state {end_state}")
            ebus = conftest.events_bus_sub(conftest.busEventTypeDict.get("Proposal")["Name"],
                                           context=context,
                                           tmout=enactment_time + 10,
                                           ref=ref,
                                           state=end_state)
            if len(ebus) == 0:
                continue
            else:
                assert len(ebus) == 1, f"Unable to continue with proposal without one event"
            prop_id = json.loads(ebus[0])['proposal'].get('id')
            LOGGER.info("Found {} Asset: {}".format(state, prop_id))
            return prop_id
        assert False, f"Unable to process proposal trx after {conftest.max_prop_retry} retries"
    return _NewAsset


@pytest.fixture(scope="module")
def UpdateNetworkParam(
        UpdateNetworkParam_Chain_Submission,
        GetNewMarketIdFromPropStream,
        grpc_stub_trd_data,
        SubmitVoteForProposal,
        FindProposalVoteOnStream,
        CheckFinalProposalState,
        get_api_statistics,
        propstate,
        context
):
    @pytest.mark.asyncio
    async def _UpdateNetworkParam(
            proposer,
            voter,
            closeTimeOffset=10,
            enactTimeOffset=12,
            valTimeOffset=0,
            voteVal="Y",
            state="Enacted",
            keyChange=None,
            valChange=None,
    ):

        party = context["walletsPubKeys"][proposer]

        prop_retry = 0
        prop_id = None
        while prop_retry <= conftest.max_prop_retry:

            prop_retry += 1

            now = time.time()
            vote_closure_time = now + closeTimeOffset
            enactment_time = now + enactTimeOffset
            ref = conftest.stringRand(15)

            LOGGER.info(f"Party {party} proposing a new asset {ref} at state {propstate(state)} - retry {prop_retry}")

            submission_success = await UpdateNetworkParam_Chain_Submission(
                trader=proposer,
                ref=ref,
                closeTimeOffSec=closeTimeOffset,
                enactTimeOffSec=enactTimeOffset,
                validTimeOffSec=valTimeOffset,
                key=keyChange,
                val=valChange,
            )

            if not submission_success:
                continue

            ebus = conftest.events_bus_sub(conftest.busEventTypeDict.get("Proposal")["Name"],
                                           context=context,
                                           tmout=vote_closure_time,
                                           ref=ref,
                                           state='STATE_OPEN')

            if len(ebus) == 0:
                continue
            else:
                prop_id = json.loads(ebus[0])['proposal'].get('id')
                LOGGER.info(f"Proposal Id = {prop_id}")

            if prop_id is None:
                return None

            if state == "Rejected" or state == "Open" or voter is None:
                return prop_id

            LOGGER.info(f"time left to find vote {vote_closure_time - time.time()}")
            found_vote = await SubmitVoteForProposal(
                trader=voter,
                propID=prop_id,
                voteYN=voteVal,
                context=context,
                vote_closure_time=vote_closure_time
            )

            if found_vote:
                # wait extended as delay between passed and enacted
                ebus = conftest.events_bus_sub(conftest.busEventTypeDict.get("Proposal")["Name"],
                                               context=context,
                                               tmout=enactment_time + 10,
                                               ref=ref,
                                               state=conftest.proposalStateDict[state].get("Name"))
                if len(ebus) == 0:
                    continue
                else:
                    assert len(ebus) == 1, f"Unable to continue with proposal without one event"
                prop_id = json.loads(ebus[0])['proposal'].get('id')
                LOGGER.info("Found {} Asset: {}".format(state, prop_id))
                return prop_id
        assert False, f"Unable to process proposal trx after {conftest.max_prop_retry} retries"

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
        if "txHash" not in wallet_response:
            return False
        else:
            return True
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
        ref = conftest.stringRand(15)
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
            LOGGER.info(f"proposalSubmission signed and submitted {err}")
            if "txHash" not in err:
                return False
            else:
                return True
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
    async def _SubmitVoteForProposal(trader, propID, voteYN, context, vote_closure_time):

        if voteYN.lower() == "y":
            voteVal = conftest.proposalVoteDict.get("Yes")["Val"]
        elif voteYN.lower() == "n":
            voteVal = conftest.proposalVoteDict.get("No")["Val"]
        else:
            voteVal = conftest.proposalVoteDict.get("Unspecified")["Val"]

        submission = cmd.VoteSubmission(value=voteVal, proposal_id=propID)
        req = {
            'voteSubmission': MessageToDict(submission, including_default_value_fields=True)
        }

        wallet_response = wallet_sign_submit_txn_v2(trader, req)
        LOGGER.info(f"Submitted vote {voteYN} for prop {propID} {trader} {wallet_response}")
        if not wallet_response:
            return False
        vstrm = conftest.events_bus_sub(conftest.busEventTypeDict.get("Vote")["Name"],
                                        context=context,
                                        tmout=vote_closure_time,
                                        prop=propID)
        if len(vstrm) > 0:
            found_vote = FindProposalVoteOnStream(
                vstream=vstrm,
                trader=trader,
                propID=propID,
                voteYN=voteYN
            )
        else:
            found_vote = False
        LOGGER.info(f"Found proposal vote on event stream is {found_vote}")
        return found_vote

    return _SubmitVoteForProposal


@pytest.fixture(scope="module")
def FindProposalVoteOnStream(
        grpc_stub_trd, grpc_stub_trd_data, CheckVoteForProposalId, context
):
    def _FindProposalVoteOnStream(vstream, trader, propID, voteYN):
        if voteYN.lower() == "y":
            voteVal = conftest.proposalVoteDict.get("Yes")["Name"]
        elif voteYN.lower() == "n":
            voteVal = conftest.proposalVoteDict.get("No")["Name"]
        else:
            voteVal = conftest.proposalVoteDict.get("Unspecified")["Name"]
        found_vote = False
        for event_str in vstream:
            event = json.loads(event_str, object_hook=lambda d: SimpleNamespace(**d))
            if event.vote.partyId == context["walletsPubKeys"][trader]:
                if (
                        event.vote.proposalId == propID
                        and event.vote.value == voteVal
                ):
                    assert event.vote.timestamp != ""
                    LOGGER.info("Found vote event %s %s" % (propID, voteYN))
                    found_vote = True
                    break
        return found_vote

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
    async def _GetNewMarketIdFromPropStream(stream=None, state=None):
        LOGGER.debug(f"state={state}")
        search_state = conftest.proposalStateDict.get(state)["Name"]

        for event_str in stream:
            event = json.loads(event_str, object_hook=lambda d: SimpleNamespace(**d))
            LOGGER.info(f"Event state found {event.proposal.state} search state required {search_state}")
            # if event.proposal.state == 5 and search_state != 5:
            #     assert False, f"Proposal {event.proposal.reference} unexpectedly Declined"
            if search_state is not None and event.proposal.state != search_state:
                continue
            LOGGER.info(f'Found proposal {event.proposal.id} {event.proposal.state}')
            return event.proposal.id

        return None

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
        err = wallet_sign_submit_txn_v2(trader, req)
        LOGGER.info(f"New asset proposal {ref} submitted {req} with {err}")
        if "txHash" not in err:
            return False
        else:
            return True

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

import calendar
import datetime
import grpc
import logging
import pytz
import random
from _pytest.outcomes import Failed
from concurrent.futures import ThreadPoolExecutor
from google.protobuf.json_format import MessageToDict
from google.protobuf.json_format import MessageToJson
from google.protobuf.json_format import Parse
from types import SimpleNamespace

from conftest import *
from modules import *
from modules import exceptionHandler
from modules.apiMod import apiMod
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import *
from tests import conftest
from vegaapiclient.generated.vega import (
    markets as mrkt,
    vega,
    assets,
)
from vegaapiclient.generated.vega.commands.v1 import commands as cmd
from vegaapiclient.generated.vega.commands.v1 import oracles as orcl


def NewMarket(
        context,
        proposer,
        voter,
        assetId=None,
        closeTimeOffset=6,
        enactTimeOffset=8,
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
        oracle=None,
):
    if liqProv is None:
        assert False, "LP must be submitted with proposal"

    if maturity is None:
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        t = datetime.datetime.now() + datetime.timedelta(seconds=(86400 * 90))
        maturity = datetime.datetime.strftime(t, fmt)

    party = context["walletsPubKeys"][proposer]

    prop_retry = 0
    while prop_retry <= max_prop_retry:

        prop_retry += 1

        now = time.time()
        vote_closure_time = now + closeTimeOffset
        enactment_time = now + enactTimeOffset
        ref = utils.stringRand(15)

        logging.info(
            f"PROPOSING NEW MARKET Party {party} {ref} at state {utils.propstate(state)} - retry {prop_retry}")

        submission_success = NewMarket_Proposal_Chain_Submission(
            context=context,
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
            oracle=oracle,

        )

        if not submission_success:
            continue

        ebus = utils.events_bus_sub(busEventTypeDict.get("Proposal")["Name"],
                                       search_list=[],
                                       ref=ref,
                                       tmout=vote_closure_time,
                                       state='STATE_OPEN')
        if len(ebus) == 0:
            continue
        else:
            prop_id = json.loads(ebus[0])['proposal'].get('id')
            logging.info(f"Proposal Id = {prop_id}")

        if state == "Rejected" or state == "Open":
            return prop_id

        if voter is None:
            return prop_id

        # Required state is now Enacted / Passed

        found_vote = SubmitVoteForProposal(
            trader=voter,
            propID=prop_id,
            voteYN=voteVal,
            context=context,
            vote_closure_time=vote_closure_time
        )
        if not found_vote:
            continue

        ebus = utils.events_bus_sub(busEventTypeDict.get("Proposal")["Name"],
                                       search_list=[],
                                       ref=ref,
                                       tmout=enactment_time + 10,
                                       state=utils.proposalStateDict[state].get("Name"),
                                       prop=prop_id)
        if len(ebus) == 0:
            continue
        else:
            assert len(ebus) == 1, f"Unable to continue with proposal without one event"
        end_state_prop_id = json.loads(ebus[0])['proposal'].get('id')
        logging.info("Found {} Market: {}".format(state, prop_id))
        return end_state_prop_id
    assert False, f"Unable to process proposal trx after {max_prop_retry} retries"


def NewAsset(context,
             proposer,
             voter,
             closeTimeOffset=8,
             enactTimeOffset=10,
             voteVal="Y",
             state="Enacted",
             maxDep=100000000,
             name="My New Asset",
             submit_only=False
             ):
    party = context["walletsPubKeys"][proposer]

    prop_retry = 0
    prop_id = None
    while prop_retry <= max_prop_retry:

        prop_retry += 1

        now = time.time()
        vote_closure_time = now + closeTimeOffset
        enactment_time = now + enactTimeOffset
        ref = utils.stringRand(15)

        logging.info(f"PROPOSING NEW ASSET Party {ref} {party} at state {utils.propstate(state)} submit_only={submit_only} - retry {prop_retry}")

        submission_success = NewBuiltInAsset_Proposal_Chain_Submission(
            context=context,
            trader=proposer,
            ref=ref,
            closeTimeOffSec=closeTimeOffset,
            enactTimeOffSec=enactTimeOffset,
            validTimeOffSec=5,
            name=name,
            sym="GTK",
            totalSupply="100000000000",
            decimals=5,
            maxDeposit=maxDep,
        )

        if not submission_success:
            continue

        if submit_only:
            logging.info(f"NewAsset 'submission only' required - returning")
            return

        ebus = utils.events_bus_sub(busEventTypeDict.get("Proposal")["Name"],
                                       search_list=[],
                                       tmout=vote_closure_time,
                                       ref=ref,
                                       state='STATE_OPEN')
        if len(ebus) == 0:
            continue
        else:
            prop_id = json.loads(ebus[0])['proposal'].get('id')
            logging.info(f"Proposal Id = {prop_id}")

        if prop_id is None:
            return None

        if state == "Open":
            return prop_id

        found_vote = SubmitVoteForProposal(
            trader=voter,
            propID=prop_id,
            voteYN=voteVal,
            context=context,
            vote_closure_time=vote_closure_time
        )

        if not found_vote:
            continue

        end_state = utils.proposalStateDict[state].get("Name")
        logging.info(f"Search for event containing final proposal state {end_state}")
        ebus = utils.events_bus_sub(busEventTypeDict.get("Proposal")["Name"],
                                       search_list=[],
                                       tmout=enactment_time + 10,
                                       ref=ref,
                                       state=end_state)
        if len(ebus) == 0:
            continue
        else:
            assert len(ebus) == 1, f"Unable to continue with proposal without one event"
        prop_id = json.loads(ebus[0])['proposal'].get('id')
        logging.info("Found {} Asset: {}".format(state, prop_id))
        return prop_id
    assert False, f"Unable to process proposal trx after {max_prop_retry} retries"


def UpdateNetworkParam(
        context,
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
    while prop_retry <= max_prop_retry:

        prop_retry += 1

        now = time.time()
        vote_closure_time = now + closeTimeOffset
        enactment_time = now + enactTimeOffset
        ref = utils.stringRand(15)

        logging.info(f"PROPOSING NETWORK PARAM CHANGE Party {party} {ref} at state {utils.propstate(state)} - retry {prop_retry}")

        submission_success = UpdateNetworkParam_Chain_Submission(
            context=context,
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

        ebus = utils.events_bus_sub(busEventTypeDict.get("Proposal")["Name"],
                                       search_list=[],
                                       tmout=vote_closure_time,
                                       ref=ref,
                                       state='STATE_OPEN')

        if len(ebus) == 0:
            continue
        else:
            prop_id = json.loads(ebus[0])['proposal'].get('id')
            logging.info(f"Proposal Id = {prop_id}")

        if prop_id is None:
            return None

        if state == "Rejected" or state == "Open" or voter is None:
            return prop_id

        logging.info(f"time left to find vote {vote_closure_time - time.time()}")
        found_vote = SubmitVoteForProposal(
            trader=voter,
            propID=prop_id,
            voteYN=voteVal,
            context=context,
            vote_closure_time=vote_closure_time
        )

        if found_vote:
            # wait extended as delay between passed and enacted
            ebus = utils.events_bus_sub(busEventTypeDict.get("Proposal")["Name"],
                                           search_list=[],
                                           tmout=enactment_time + 10,
                                           ref=ref,
                                           state=utils.proposalStateDict[state].get("Name"))
            if len(ebus) == 0:
                continue
            else:
                assert len(ebus) == 1, f"Unable to continue with proposal without one event"
            prop_id = json.loads(ebus[0])['proposal'].get('id')
            logging.info("Found {} Asset: {}".format(state, prop_id))
            return prop_id
    assert False, f"Unable to process proposal trx after {max_prop_retry} retries"


def NewMarket_Proposal_Chain_Submission(
        context,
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
        reqd_state=None,
        oracle=None,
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
        if ref is None:
            ref = "0x123456"
        fut = CreateFuture(context, f_asset, f_maturity, ins_quote, trader, oracle)
    else:
        fut = None
    if tmode == "Continuous":
        trdm = mrkt.ContinuousTrading(tick_size=str(tickSize))
    else:
        trdm = None
    logging.debug("Building submission...ref %s" % ref)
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
                    sells=ordersMod.LiqProOrderShapes(lp_sells),
                    buys=ordersMod.LiqProOrderShapes(lp_buys),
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
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"New market proposal {ref} submitted {req} with {wallet_response}")

    if "txHash" not in wallet_response:
        return False
    else:
        return True


class Oracle():

    def __init__(self,
                 context,
                 public_key,
                 settlement_key_name="price.BTC.value",
                 settlement_condition="Equals",
                 settlement_value="100",
                 termination_key_name="trading.termination",
                 termination_value="True",
                 ):
        self.context = context
        self.public_key = public_key
        self.settlement_key_name = settlement_key_name
        self.settlement_condition = settlement_condition
        self.settlement_value = settlement_value
        self.termination_key_name = termination_key_name
        self.termination_value = termination_value

    @property
    def settlement_spec(self):
        return CreateOracleSpecForSettPrice(self.context,
                                            self.public_key,
                                            self.settlement_key_name,
                                            self.settlement_condition,
                                            self.settlement_value,
                                            )

    @property
    def termination_spec(self):
        return CreateOracleSpecforTradingTerm(self.context,
                                              self.public_key,
                                              self.termination_key_name,
                                              self.termination_value,
                                              )

    @property
    def spec_binding(self):
        bindings = mrkt.OracleSpecToFutureBinding()
        bindings.settlement_price_property = self.settlement_key_name
        bindings.trading_termination_property = self.termination_key_name
        return bindings

    def send_message(self, message):
        payload = bytes(json.dumps(message), 'utf-8')
        msg = orcl.OracleDataSubmission(
            source="ORACLE_SOURCE_JSON",
            payload=payload,
        )
        req = {
            'oracleDataSubmission': MessageToDict(msg, including_default_value_fields=True)
        }
        logging.info("Sending oracle data message %s" % message)
        resp = walletsMod.wallet_sign_submit_txn_v2(self.context, self.public_key, req)
        logging.info(f"Submission response: {resp}")
        return resp


def CreateOracleSpecforTradingTerm(context,
                                   trader,
                                   termination_key_name="trading.termination",
                                   termination_value="True",
                                   ):
    cond2 = oracles.spec.Condition(
        value=termination_value, operator=oracleCondOper.get("Equals")["Val"]
    )
    fltr = oracles.spec.Filter(
        key=oracles.spec.PropertyKey(), conditions=[cond2]
    )
    fltr.key.name = termination_key_name
    fltr.key.type = oraclePropKeyType.get("Boolean")["Val"]
    fltrs = [fltr]
    orclSpecForTradingTermination = oracles.spec.OracleSpecConfiguration(
        pub_keys=[context["walletsPubKeys"][trader]], filters=fltrs
    )
    return orclSpecForTradingTermination


def CreateOracleSpecForSettPrice(context,
                                 trader,
                                 settlement_key_name="price.BTC.value",
                                 settlement_condition="Equals",
                                 settlement_value="100",
                                 ):
    cond = oracles.spec.Condition(
        value=settlement_value, operator=oracleCondOper.get(settlement_condition)["Val"]
    )
    fltr = oracles.spec.Filter(
        key=oracles.spec.PropertyKey(), conditions=[cond]
    )
    fltr.key.name = settlement_key_name
    fltr.key.type = oraclePropKeyType.get("Integer")["Val"]
    fltrs = [fltr]
    orclSpecForSettlementPrice = oracles.spec.OracleSpecConfiguration(
        pub_keys=[context["walletsPubKeys"][trader]], filters=fltrs
    )
    return orclSpecForSettlementPrice


def CreateFuture(context,
                 f_asset,
                 f_maturity,
                 ins_quote,
                 trader=None,
                 oracle=None,
                 ):
    if not oracle:
        oracle = Oracle(context, trader)
    fut = gov.FutureProduct(
        maturity=f_maturity,
        settlement_asset=f_asset,
        quote_name=ins_quote,
        oracle_spec_binding=oracle.spec_binding,
        oracle_spec_for_settlement_price=oracle.settlement_spec,
        oracle_spec_for_trading_termination=oracle.termination_spec
    )
    return fut


def FailPrepareNewMarket(context,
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
    ref = utils.stringRand(15)
    logging.info(ref)
    Exception_NewMarket_Proposal(
        context,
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



def Exception_NewMarket_Proposal(context,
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
                    value=val, operator=oracleCondOper.get(oper)["Val"]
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
                fltr.key.type = oraclePropKeyType.get(tpe)["Val"]
                fList.append(fltr)
            fltrs = fList

        orclSpecForSettlementPrice = oracles.spec.OracleSpecConfiguration(
            pub_keys=[ref], filters=fltrs
        )
        cond2 = oracles.spec.Condition(
            value="True", operator=oracleCondOper.get("Equals")["Val"]
        )
        fltr2 = oracles.spec.Filter(
            key=oracles.spec.PropertyKey(), conditions=[cond2]
        )
        fltr2.key.name = "trading.termination"
        fltr2.key.type = oraclePropKeyType.get("Boolean")["Val"]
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
                    sells=ordersMod.LiqProOrderShapes(lp_sells),
                    buys=ordersMod.LiqProOrderShapes(lp_buys),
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
        sign_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        logging.info(sign_response)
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


def UpdateNetworkParam_Chain_Submission(
            context, trader, ref, closeTimeOffSec, enactTimeOffSec, validTimeOffSec, key, val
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
        err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        logging.info(f"proposalSubmission signed and submitted {err}")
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


def SubmitVoteForProposal(context, trader, propID, voteYN, locate=True, vote_closure_time=None):
    if voteYN.lower() == "y":
        voteVal = proposalVoteDict.get("Yes")["Val"]
    elif voteYN.lower() == "n":
        voteVal = proposalVoteDict.get("No")["Val"]
    else:
        voteVal = proposalVoteDict.get("Unspecified")["Val"]

    submission = cmd.VoteSubmission(value=voteVal, proposal_id=propID)
    req = {
        'voteSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"Submitted vote {voteYN} for prop {propID} {trader} {wallet_response}")
    assert "txHash" in wallet_response, f"wallet returned {wallet_response}"
    if not locate:
        return True
    if vote_closure_time is None:
        logging.info(f"Locating vote {propID} {voteYN}")
        req = trd.GetProposalByIDRequest(proposal_id=propID)
        resp = grpc_stub_trd_data().GetProposalByID(req)
        jsons = json.loads(
            MessageToJson(resp, including_default_value_fields=True)
        )
        closeOffsetTime = jsons["data"]["proposal"]["closetime"]

    allow_time_for_block_to_return = 2
    vstrm = utils.events_bus_sub(busEventTypeDict.get("Vote")["Name"],
                                    search_list=[],
                                    tmout=vote_closure_time + allow_time_for_block_to_return,
                                    prop=propID)
    assert len(vstrm) > 0, f"Unable to locate vote {propID} {voteYN}"
    logging.info(f"Found proposal vote on event stream {propID} {voteYN}")
    return True


def FindProposalVoteOnStream(context, trader, propID, voteYN):
    if voteYN.lower() == "y":
        voteVal = proposalVoteDict.get("Yes")["Name"]
    elif voteYN.lower() == "n":
        voteVal = proposalVoteDict.get("No")["Name"]
    else:
        voteVal = proposalVoteDict.get("Unspecified")["Name"]
    found_vote = False
    for event_str in vstream:
        event = json.loads(event_str, object_hook=lambda d: SimpleNamespace(**d))
        if event.vote.partyId == context["walletsPubKeys"][trader]:
            if (
                    event.vote.proposalId == propID
                    and event.vote.value == voteVal
            ):
                assert event.vote.timestamp != ""
                logging.info("Found vote event %s %s" % (propID, voteYN))
                found_vote = True
                break
    return found_vote


@pytest.fixture(scope="module")
def Exception_Vote_Proposal(grpc_stub_trd, context):
    def _Exception_Vote_Proposal(errMsg, trader, propID, voteYN):
        # voteVal = None
        if voteYN.lower() == "y":
            voteVal = proposalVoteDict.get("Yes")["Val"]
        elif voteYN.lower() == "n":
            voteVal = proposalVoteDict.get("No")["Val"]
        else:
            voteVal = proposalVoteDict.get("Unspecified")["Val"]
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


def CheckVoteForProposalId(context, trader, propId, vote):
    req = trd.GetProposalByIDRequest(proposal_id=propId)
    resp = grpc_stub_trd_data().GetProposalByID(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    # logging.info("Check vote proposal json is: ", jsons)
    voteCheck = False
    # logging.info(vote)
    vl = jsons["data"][vote]
    # logging.info(vl)
    if vl:
        for j in range(0, len(jsons["data"][vote])):
            if (
                    jsons["data"][vote][j]["partyId"] == context["walletsPubKeys"][trader]
                    and jsons["data"][vote][j]["proposalId"] == propId
                    and jsons["data"][vote][j]["value"]
                    == proposalVoteDict.get(vote.upper())["Name"]
            ):
                voteCheck = True
    return voteCheck


def GetVoteCountForProposalId(context, propId, vote, partyId=None):
    req = trd.GetProposalByIDRequest(proposal_id=propId)
    resp = grpc_stub_trd_data().GetProposalByID(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    # logging.info("json is: ", jsons)
    voteCount = 0
    vl = jsons["data"][vote]
    # logging.info(vl)
    if vl:
        for j in range(0, len(jsons["data"][vote])):
            if partyId:
                if (
                        jsons["data"][vote][j]["partyId"]
                        == context["walletsPubKeys"][partyId]
                        and jsons["data"][vote][j]["value"]
                        == proposalVoteDict.get(vote.upper())["Name"]
                ):
                    voteCount += 1
            else:
                voteCount += 1
    return voteCount


def GetVoteCountForParty(propId, party, vote):
    req = trd.GetProposalByIDRequest(proposal_id=propId)
    resp = grpc_stub_trd_data().GetProposalByID(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    # logging.info("json is: ", jsons)
    voteCount = 0
    vl = jsons["data"][vote]
    # logging.info(vl)
    if vl:
        for j in range(0, len(jsons["data"][vote])):
            voteCount += 1
        return voteCount


def GetNewMarketIdFromPropStream(context, ref=None, state=None, tmout=None, prop=None):
    search_state = utils.proposalStateDict.get(state)["Name"]
    ebus = utils.events_bus_sub(busEventTypeDict.get("Proposal")["Name"],
                                   search_list=[],
                                   ref=ref,
                                   state=utils.proposalStateDict[state].get("Name"),
                                   tmout=tmout + 10)
    assert len(ebus) > 0, f"Unable to find proposal for {ref} {state}"
    prop_id = json.loads(ebus[0])['proposal'].get('id')
    for event_str in ebus:
        event = json.loads(event_str, object_hook=lambda d: SimpleNamespace(**d))
        logging.info(f"Event state found {event.proposal.state} search state required {search_state}")
        # if event.proposal.state == 5 and search_state != 5:
        #     assert False, f"Proposal {event.proposal.reference} unexpectedly Declined"
        if search_state is not None and event.proposal.state != search_state:
            continue
        if ref is not None and event.proposal.reference != ref:
            continue
        logging.info(f'Found proposal {event.proposal.id} {event.proposal.state}')
        return event.proposal.id

    return None



@pytest.fixture(scope="module")
def GetBusErrStream(grpc_stub_trd_data):
    def _GetBusErrStream(estream=None):
        logging.info("Reading for Err Stream...")
        start = time.time()
        while time.time() - start < max_wait:
            try:
                for eprop in estream:
                    eevts = eprop.events
                    for eevent in eevts:
                        logging.info('error event %s' % eevent)

            except grpc.RpcError as e:
                logging.info("End of Error Stream")

    return _GetBusErrStream


@pytest.fixture(scope="module")
def GetProposalByRef(grpc_stub_trd_data, context):
    def _GetProposalByRef(ref=None, state=None, partyId=None):
        req = trd.GetProposalByReferenceRequest(reference=ref)
        try:
            resp = grpc_stub_trd_data().GetProposalByReference(req)
            jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
            # logging.info(jsons)
        except grpc.RpcError as e:
            logging.info(str(e))
            assert False, str(e)
        if ref:
            assert jsons["data"]["proposal"]["reference"] == ref
        if state:
            assert (
                    jsons["data"]["proposal"]["state"]
                    == utils.proposalStateDict.get(state)["Name"]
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


def CheckFinalProposalState(context, ref, state, propId=None, partyId=None, rejectReason=None
    ):
    start = time.time()
    while time.time() - start < max_wait:
        try:
            if propId:
                req = trd.GetProposalByIDRequest(proposal_id=propId)
                resp = grpc_stub_trd_data().GetProposalByID(req)
                jsons = json.loads(
                    MessageToJson(resp, including_default_value_fields=True)
                )
                # logging.info(jsons)
                assert jsons["data"]["proposal"]["id"] == propId
                if rejectReason:
                    assert (
                            jsons["data"]["proposal"]["reason"]
                            == proposalErrDict.get(rejectReason)["Name"]
                    ), propId
                assert (
                        jsons["data"]["proposal"]["state"]
                        == utils.proposalStateDict.get(state)["Name"]
                )
                return True
            else:
                req = trd.GetProposalByReferenceRequest(reference=ref)
                resp = grpc_stub_trd_data().GetProposalByReference(req)
                jsons = json.loads(
                    MessageToJson(resp, including_default_value_fields=True)
                )
                # logging.info(jsons)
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
                            == proposalErrDict.get(rejectReason)["Name"]
                    )

                if (
                        jsons["data"]["proposal"]["state"]
                        == utils.proposalStateDict.get(state)["Name"]
                ):
                    return jsons["data"]["proposal"]["id"]
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                # exceptionHandler.get_status_metadata(e)
                logging.info("Core - Internal error...Retry")
            time.sleep(5)
    return None



def NewBuiltInAsset_Proposal_Chain_Submission(
        context,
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
                    quantum="1",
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
    err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"New asset proposal {ref} submitted {req} with {err}")
    if "txHash" not in err:
        return False
    else:
        return True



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
        logging.info("New ERC20 asset proposal signed and submitted")

    return _NewAsset_Proposal_Chain_Submission


def Exception_NewBuiltInAsset_Proposal(
context, trader=None,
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
    err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"New asset proposal {ref} submitted {req} with {err}")


def CheckNetworkParam(key, val):
    resp = apiMod.GetNetworkParams()
    paramVal = [x["value"] for x in resp["networkParameters"] if x["key"] == key]
    assert len(paramVal) > 0, f"Network param not found: {key}"
    assert val == paramVal[0]


def NoProposalByRef(ref):
    logging.info("Checking no proposal created for ref %s" % ref)
    time.sleep(4)
    req = trd.GetProposalByReferenceRequest(reference=ref)
    try:
        with pytest.raises(ValueError) as e_info:
            try:
                grpc_stub_trd_data().GetProposalByReference(req)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert "proposal not found" in str(e_info.value)
        logging.info("%s" % str(e_info.value))
    except Failed as exc:
        pass


def Vote_Proposal_Chain_Submission(context, vstrm, trader, propID, voteYN):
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
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    if vstrm is None:
        return True
    return Vote_Registered_Proposal(context, vstrm, trader, propID, voteYN)


def Vote_Registered_Proposal(context, vstrm, trader, propID, voteYN):
    if voteYN.lower() == "y":
        voteVal = conftest.proposalVoteDict.get("Yes")["Val"]
    elif voteYN.lower() == "n":
        voteVal = conftest.proposalVoteDict.get("No")["Val"]
    else:
        voteVal = conftest.proposalVoteDict.get("Unspecified")["Val"]
    # start = time.time()
    # while time.time() - start < conftest.max_wait:
    for vote in vstrm:
        evts = vote.events
        # print('Vote Events are: ', evts)
        for event in evts:
            # print("Found vote: ", event)
            if event.vote.party_id == context["walletsPubKeys"][trader]:
                if (
                    event.vote.proposal_id == propID
                    and event.vote.value == voteVal
                ):
                    assert event.vote.timestamp != ""
                    return True
    return False


def NewFreeFormProposal(
        context,
        proposer,
        voter,
        closeTimeOffset=6,
        enactTimeOffset=None,
        valTimeOffset=0,
        voteVal="Y",
        state="Enacted",
        url=None,
        description=None,
        hash=None
):
    party = context["walletsPubKeys"][proposer]

    prop_retry = 0
    prop_id = None
    while prop_retry <= max_prop_retry:

        prop_retry += 1

        now = time.time()
        vote_closure_time = now + closeTimeOffset
        if enactTimeOffset:
            enactment_time = now + enactTimeOffset
        else:
            enactment_time = now
        ref = utils.stringRand(15)

        logging.info(f"PROPOSING NEW FREEFORM GOVERNANCE Proposal Party {party} {ref} at state {utils.propstate(state)} - retry {prop_retry}")

        submission_success = NewFreeFormProposal_Chain_Submission(
            context=context,
            trader=proposer,
            ref=ref,
            closeTimeOffSec=closeTimeOffset,
            enactTimeOffSec=enactTimeOffset,
            validTimeOffSec=valTimeOffset,
            url=url,
            description=description,
            hash=hash
        )
        if submission_success == True:
            logging.info(f"Proposal submission status is {submission_success}")
        else:
            return submission_success

        ebus = utils.events_bus_sub(busEventTypeDict.get("Proposal")["Name"],
                                       search_list=[],
                                       tmout=vote_closure_time,
                                       ref=ref,
                                       state='STATE_OPEN')

        if len(ebus) == 0:
            continue
        else:
            prop_id = json.loads(ebus[0])['proposal'].get('id')
            logging.info(f"Proposal Id = {prop_id}")

        if prop_id is None:
            return None

        if state == "Rejected" or state == "Open" or voter is None:
            return prop_id

        logging.info(f"time left to find vote {vote_closure_time - time.time()}")
        found_vote = SubmitVoteForProposal(
            trader=voter,
            propID=prop_id,
            voteYN=voteVal,
            context=context,
            vote_closure_time=vote_closure_time
        )

        if found_vote:
            # wait extended as delay between passed and enacted
            ebus = utils.events_bus_sub(busEventTypeDict.get("Proposal")["Name"],
                                           search_list=[],
                                           tmout=enactment_time + 10,
                                           ref=ref,
                                           state=utils.proposalStateDict[state].get("Name"))
            if len(ebus) == 0:
                continue
            else:
                assert len(ebus) == 1, f"Unable to continue with proposal without one event"
            prop_id = json.loads(ebus[0])['proposal'].get('id')
            logging.info("Found {} Asset: {}".format(state, prop_id))
            return prop_id
    assert False, f"Unable to process proposal trx after {max_prop_retry} retries"


def NewFreeFormProposal_Chain_Submission(
            context, trader, ref, closeTimeOffSec, enactTimeOffSec, validTimeOffSec, url, description, hash
    ):
    if validTimeOffSec >= closeTimeOffSec:
        sys.exit("validTimeOffSec >= closeTimeOffSec")

    if enactTimeOffSec == None:
        submission = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
                validation_timestamp=calendar.timegm(time.gmtime())
                                     + validTimeOffSec,
                new_freeform=gov.NewFreeform(
                    changes=gov.NewFreeformDetails(url=url, description=description, hash=hash)
                ),
            )
        )
    else:
        submission = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
                validation_timestamp=calendar.timegm(time.gmtime())
                                     + validTimeOffSec,
                enactment_timestamp=calendar.timegm(time.gmtime())
                                    + enactTimeOffSec,
                new_freeform=gov.NewFreeform(
                    changes=gov.NewFreeformDetails(url=url, description=description, hash=hash)
                ),
            )
        )

    if ref:
        submission.reference = ref
    try:
        req = {
            'proposalSubmission': MessageToDict(submission, including_default_value_fields=True)
        }
        err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        logging.info(f"proposalSubmission signed and submitted {err}")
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
        return str(e)


def GetProposalByID(propID=None):
    req = trd.GetProposalByIDRequest(proposal_id=propID)
    try:
        resp = grpc_stub_trd_data().GetProposalByID(req)
        jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
        # logging.info(jsons)
    except grpc.RpcError as e:
        logging.info(str(e))
        assert False, str(e)
    return jsons
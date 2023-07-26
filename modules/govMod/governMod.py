from __future__ import annotations

import ast
import calendar
import datetime
import json
import logging
import math
import sys
import time
from decimal import Decimal
from types import SimpleNamespace
import base64
import mpmath

import grpc
import pytest
from _pytest.outcomes import Failed
from google.protobuf.json_format import MessageToJson, MessageToDict

from vega import (
    governance_pb2 as gov,
    markets_pb2 as mrkt,
    vega_pb2 as vega,
    assets_pb2 as assets,
    data_source_pb2 as data_source,
)
import vega.data.v1.data_pb2 as data
from vega.commands.v1 import commands_pb2 as cmd
from vega.commands.v1 import data_pb2 as orcl
from vega.data.v1 import spec_pb2 as spec

import settings
from decorators import timefunc
from modules import exceptionHandler
from modules.acctsMod import accountsMod
from modules.apiMod.apiMod import get_api
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.vegacapsule.network import Token, ERC20Bridge, StakingBridge
from modules.walletMod import walletsMod
from modules.rewardMod import rewardMod
from settings import (
    get_context,
    get_base_url,
    good_wallet_pass,
    network_params,
    busEventTypeDict,
    proposalVoteDict,
    test_level_param_changes,
    oracleCondOper,
    get_w3,
    max_prop_retry,
    oraclePropKeyType,
    max_wait,
    proposalErrDict,
    USE_CACHE,
    PROPOSAL_BASE_TIME,
)

api = get_api()


def define_price_monitoring_trigger(triggers: list | dict):
    """Trigger dictionary or list of trigger dictionaries containing: horizon, probability, auctionExtension"""
    trigger_list = [triggers] if isinstance(triggers, dict) else triggers
    pmTrigs = []
    pmParams = None
    if trigger_list is not None:
        for trigger in trigger_list:
            if all(key in trigger.keys() for key in ["horizon", "probability", "auctionExtension"]) and all(
                value is not None for value in trigger.values()
            ):
                pmTrigs.extend(
                    [
                        mrkt.PriceMonitoringTrigger(
                            horizon=int(trigger["horizon"]),
                            probability=str(trigger["probability"]),
                            auction_extension=int(trigger["auctionExtension"]),
                        )
                    ]
                )
            pmParams = mrkt.PriceMonitoringParameters(triggers=pmTrigs)
    return pmParams


def define_liquidity_monitoring_params(triggers: dict = None):
    """Trigger dictionary or list of trigger dictionaries containing: timeWindow, scalingFactor, triggeringRatio"""
    if all(x in triggers for x in ["time_window", "scaling_factor"]):
        ts_params = mrkt.TargetStakeParameters(
            time_window=int(triggers["time_window"]), scaling_factor=int(triggers["scaling_factor"])
        )
    else:
        ts_params = mrkt.TargetStakeParameters()

    # dont supply triggering_ratio if class default used - core shoudl use NP
    if "triggering_ratio" in triggers and len(str(triggers["triggering_ratio"])) > 0:
        lmParams = mrkt.LiquidityMonitoringParameters(
            target_stake_parameters=ts_params,
            triggering_ratio=str(triggers["triggering_ratio"]),
            auction_extension=int(triggers["auction_extension"]),
        )
    else:
        # triggering_ratio is only optional param - comes from NP if not supplied
        lmParams = mrkt.LiquidityMonitoringParameters(
            target_stake_parameters=ts_params, auction_extension=int(triggers["auction_extension"])
        )
    return lmParams


class Proposal:
    voter_responses = None
    _needs_validation_timestamp = True

    def __init__(self):
        self.spam_expected = False
        self.keyChange = None
        self.context = None
        self.reset_param = True
        self.tx_error_msg = None
        self.first_state = None
        self.state = None
        self.success = False
        self.wallet_exception = None
        self.wallet_response = None
        self.enacted = False
        self.id = None
        self.error_details = None
        self.ref = None
        self.proposer = None
        self.event = None
        self.rejection_reason = None
        self.declined_reason = None
        self.enactTimeOffset = None
        self.closeTimeOffset = None
        self.enact_time = None
        self.close_time = None
        self.tx_error = None
        self._submission = None
        self.voter_responses = None
        self.vote_wallet_exception = None
        self.event_wait_time = None
        self.exception = None
        self.submit_only = False
        self._market_update_type = None

    @property
    def closing_time(self):
        """Returns the time the proposal is expected to close"""
        # Times expressed in nanoseconds, but expected auction will be rounded to nearest second.
        expected_auction_start = utils.seconds_to_nanoseconds(self.submission.terms.closing_timestamp)
        return expected_auction_start

    @property
    def enactment_time(self):
        """Returns the time the proposal is expected to enact"""
        # Times expressed in nanoseconds, but expected auction will be rounded to nearest second.
        expected_auction_end = utils.seconds_to_nanoseconds(self.submission.terms.enactment_timestamp)
        return expected_auction_end

    @property
    def submission(self):
        if not self._submission:
            self._submission = self.generate_submission()
        return self._submission

    def generate_submission(self):
        raise NotImplementedError("Must implement this function in subclass")

    def propose(
        self,
        proposer,
        voter_profile=None,
        ref=None,
        vote_profile=None,
        state="Enacted",
        confirm_vote=False,
        no_vote=False,
        wallet_exception_expected=False,
        proposal_exception_expected=False,
        vote_wallet_exception=None,
        vote_exception_expected=None,
        submit_only=False,
        market_update_type=None,
        **kwargs,
    ):
        if vote_exception_expected is None:
            vote_exception_expected = {}
        if vote_wallet_exception is None:
            vote_wallet_exception = {}
        assert self.submission is not None
        reqd_state = state
        self.reqd_event_state = (
            utils.proposalStateDict["Open"].get("Name")
            if reqd_state != "Rejected"
            else utils.proposalStateDict[reqd_state].get("Name")
        )

        self.ref = utils.stringRand(10) if ref is None else ref
        self.proposer = proposer
        self.submission.reference = self.ref
        logging.info(
            f"[{type(self).__name__.upper()}] proposal initiated ref={self.ref} proposer={proposer} reqd_state={utils.propstate(reqd_state)}"
        )
        self.save_param_change()

        # Set the expected closure times etc as late before the proposal as possible.
        self.apply_proposal_offsets()

        self.submit_proposal()
        if self.spam_expected:
            return
        if submit_only:
            self.submit_only = True
            return
        self.check_wallet_exception(wallet_exception_expected)
        if self.wallet_exception is not None:
            return self.wallet_exception

        # return the first proposal event for the reference - this return multiple events and may not be state expected
        # for asset proposals we received STATE_WAITING_FOR_NODE_VOTE event so need to ensure we search for starting state
        # and this causes the initial proposal event to take a few more seconds to be emitted in an event
        # The intial event should be available after proposal submitted regardless of proposal status

        if self._needs_validation_timestamp:
            self.event_wait_time = self.proposal_submit_time + 10
        else:
            self.event_wait_time = self.proposal_submit_time + 5

        self.check_event_exception(proposal_exception_expected, event_type="Proposal")
        self.id = self.event.get("proposal").get("id")

        if self.tx_error:
            return  # if tx_error occurs then we must return here
        if self.exception:
            return  # unexpected exception - just return

        # we found event for required ref and state
        # no exception/spam or tx_error
        self.first_state = self.event["proposal"].get("state")

        logging.info(
            f"[{type(self).__name__.upper()}] proposal event ref {self.ref} at {self.reqd_event_state} proposalId {self.id}"
        )

        # if we require a rejected market then return with id and reason
        if self.first_state == "STATE_REJECTED":
            self.rejection_reason = self.event.get("proposal").get("reason")
            self.error_details = self.event.get("proposal").get("errorDetails")
            self.success = True if self.first_state == utils.propstate(reqd_state) else False
        if self.first_state == "STATE_DECLINED":
            self.success = True if self.first_state == utils.propstate(reqd_state) else False
        if reqd_state == "Open" and self.first_state == "STATE_OPEN":
            self.success = True
        if self.success:
            logging.info(
                f"[{type(self).__name__}.upper()] proposal completed at required state {self.reqd_event_state} {self.id}"
            )
            return

        if no_vote:
            return
        if state in ["Enacted", "Passed", "Declined", "Rejected", "Failed"]:
            # move reqd_event_state to end state
            self.reqd_event_state = utils.proposalStateDict[reqd_state].get("Name")
            logging.info(f"Proposal process will continue until required state {self.reqd_event_state} is found")
            self.vote(
                voter_profile,
                vote_profile,
                self.vote_closure_time,
                confirm_vote,
                vote_exception_expected,
                vote_wallet_exception,
            )

            # even if vote tx failed at wallet then we need to get the final proposal event for required state

            time_to_arrive_on_data_node = 5
            if state == "Enacted":
                self.event_wait_time = utils.nanoseconds_to_seconds(self.enactment_time) + time_to_arrive_on_data_node
                # https://github.com/vegaprotocol/vega/issues/8479 can lead to multiple additional block delays.
                self.event_wait_time = self.event_wait_time + 4
            else:
                self.event_wait_time = utils.nanoseconds_to_seconds(self.closing_time) + time_to_arrive_on_data_node

            self.check_event_exception(proposal_exception_expected, event_type="Proposal")
            if self.state == self.reqd_event_state:
                self.success = True
                self.enacted = True if self.state == "STATE_ENACTED" else False

            else:
                error_message = f"Proposal end state {self.state} is not the required state {self.reqd_event_state}- proposal failure"
                logging.info(error_message)
                # Log info about balances, etc, since something went wrong.
                logging.info(f"Logging diagnostics about proposer:")
                self.log_balance(proposer)
                logging.info(f"Logging diagnostics about voter(s):")
                if voter_profile is None:
                    voter_profile = [proposer]
                voter_profile = [voter_profile] if type(voter_profile) != list else voter_profile
                for voter in voter_profile:
                    self.log_balance(voter)
                if proposal_exception_expected:
                    logging.info(error_message)
                else:
                    raise AssertionError(error_message)

        else:
            raise AssertionError(f"Unknown required proposal state supplied {state}")

    def vote(
        self,
        voter_profile=None,
        vote_profile="Y",
        vote_closure_time=0,
        confirm_vote=False,
        vote_exception_expected=None,
        vote_wallet_exception=None,
    ):
        """
        vote_wallet_exception
        True - we expect a vote exception to occur from the core/wallet so return it to caller
        False - default - we do not expect a vote exception so raise error

        vote_exception_expected
        True - we expect a TX Error to occur so return to caller
        False - default - no TX Error expected  - raise error
        """
        if voter_profile is None:
            voter_profile = [self.proposer]

        if vote_wallet_exception is None:
            vote_wallet_exception = {}
        if vote_wallet_exception is bool:
            vote_wallet_exception = {"0": vote_wallet_exception}  # default
        if type(vote_wallet_exception) is not dict:
            raise AssertionError(f"vote_wallet_exception must be supplied as dict")

        if vote_exception_expected is None:
            vote_exception_expected = {}
        if vote_exception_expected is bool:
            vote_exception_expected = {"0": vote_exception_expected}  # default
        if type(vote_exception_expected) is not dict:
            raise AssertionError(f"vote_exception_expected must be supplied as dict")

        if vote_profile is None:
            vote_profile = ["Y"]
        else:
            vote_profile = [vote_profile] if type(vote_profile) != list else vote_profile
        assert len(voter_profile) > 0, f"voter_profile is empty, expecting list of context references of stakeholders"
        voter_profile = [voter_profile] if type(voter_profile) != list else voter_profile
        assert len(voter_profile) == len(
            vote_profile
        ), f"Supplied different length voter profile and vote profile, voters: {len(voter_profile)}, votes: {len(vote_profile)}"
        voter_responses = []
        for idx, vote in enumerate(vote_profile):
            if vote.lower() == "y":
                vote_num = proposalVoteDict.get("Yes")["Val"]
            elif vote.lower() == "n":
                vote_num = proposalVoteDict.get("No")["Val"]
            else:
                vote_num = proposalVoteDict.get("Unspecified")["Val"]

            voter = voter_profile[idx]
            pubkey = self.context["pubkeys"][voter]

            submission = cmd.VoteSubmission(value=vote_num, proposal_id=self.id)
            req = {"voteSubmission": MessageToDict(submission, including_default_value_fields=True)}
            self.wallet_response = walletsMod.wallet_sign_submit_txn_v2(self.context, voter, req)
            voter_responses.append(self.wallet_response)
            self.voter_responses = voter_responses

            logging.info(f"Submitted vote {vote} pubkey {pubkey} prop {self.id} voter {voter} {self.wallet_response}")

            # check if test supplied specific vote index expected failure condition - process it

            wallet_exception = True if str(idx) in vote_wallet_exception else False
            # if no vote exception matrix supplied then expect no exceptions
            self.check_wallet_exception(wallet_exception, caller="Vote")
            if self.wallet_exception is not None:
                return
            if not confirm_vote:
                continue
            vote_search1 = [v["Name"] for v in proposalVoteDict.values() if v["Val"] == vote_num][0]
            vote_search2 = self.wallet_response["txHash"]
            allow_time_for_block_to_return = 10
            # If vote closure time isn't set, assume essentially no timeout.
            # (Still allow for network & data node update).
            if vote_closure_time == 0:
                tmout = time.time() + allow_time_for_block_to_return
            else:
                tmout = vote_closure_time + allow_time_for_block_to_return
            self.event_wait_time = tmout
            event_exception = True if str(idx) in vote_exception_expected else False
            self.check_event_exception(event_exception, event_type="Vote")
            if self.tx_error is not None:
                return
            logging.info(
                f"Found VOTE event from voter {voter} proposal {self.id} containing [{vote_search1},{vote_search2}]"
            )

    def submit_proposal(self):
        req = {
            "proposalSubmission": MessageToDict(self.submission, including_default_value_fields=True),
        }
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(self.context, self.proposer, req)
        self.proposal_submit_time = time.time()
        # assign proposal close time based on actual trx send timings
        if self.close_time is None:
            self.vote_closure_time = self.proposal_submit_time + int(self.closeTimeOffset)
        else:
            self.vote_closure_time = self.submission.terms.closing_timestamp

        self.wallet_response = wallet_response

    def log_balance(self, submitter_id):
        threshold = token_threshold(type(self).__name__)
        staking_bridge = StakingBridge()
        pubkey = self.context["pubkeys"][submitter_id]
        try:
            eth_address = [combo[pubkey] for combo in self.context["pubkey:eth_address"] if pubkey in combo][0]
        except IndexError:
            logging.info(f"Submitter {submitter_id} has no ethereum address")
            return
        else:
            tokens_staked = staking_bridge.stakingBridgeBalance(eth_address, pubkey)
            logging.info(
                f"Submitter {submitter_id} has {tokens_staked} tokens staked for proposal ref {self.ref} threshold is {threshold}"
            )

    def save_param_change(self):
        # if proposal is network param update then save in context for tear down reset if necessary
        # do not save param if resetting param to new value
        if type(self).__name__ == "NetworkParam":
            if self.reset_param:
                # determine if np or network limit
                network_defaults = self.context[network_params]
                param_default = network_defaults[self.keyChange]
                context_key = test_level_param_changes
                self.context.setdefault(test_level_param_changes, {})
                if not any(self.keyChange in d for d in self.context.setdefault(context_key)):
                    param_dict = {self.keyChange: param_default}
                    logging.info(f"Storing old value in context for {self.keyChange}: {param_default}")
                    self.context[context_key].update(param_dict)
                    return
            else:
                logging.info(f"Test has been configured to not reset param {self.keyChange}")

    def apply_proposal_offsets(self):
        timegm = calendar.timegm(time.gmtime())
        if type(self).__name__ == "FreeFormProposal":
            if self.enactTimeOffset is not None:  # supports negative tests
                self.submission.terms.enactment_timestamp = timegm + int(self.enactTimeOffset)
            else:
                self.enactTimeOffset = int(self.closeTimeOffset)  # supports datanode scan timeout
        else:
            if self.enact_time is None:
                self.submission.terms.enactment_timestamp = timegm + int(self.enactTimeOffset)
            else:
                self.submission.terms.enactment_timestamp = int(self.enact_time)

        if self.close_time is None:
            self.submission.terms.closing_timestamp = timegm + int(self.closeTimeOffset)
        else:
            self.submission.terms.closing_timestamp = int(self.close_time)

        if self._needs_validation_timestamp:
            self.submission.terms.validation_timestamp = timegm + int(self.valTimeOffset)

    def check_wallet_exception(self, wallet_exception_expected, caller="Proposal"):
        """
        handle wallet exceptions / dump events / assert or return

        wallet_exception_expected
        True - we expect the wallet to return an error string as core has rejected trx
        False - we do not expect a core error and should fail if we detect one
        None - return core error if found and return gracefully
        """
        logging.info("Running wallet hash check")
        if "txHash" not in self.wallet_response:
            logging.info(f"Wallet/core response does not contain a tx_hash {self.wallet_response=} - this may be ok")
            if "Proposal" in caller:
                self.wallet_exception = self.wallet_response
            else:
                self.vote_wallet_exception = self.wallet_response
            if wallet_exception_expected is False:
                logging.info(f"{self.submission=}")
                raise AssertionError(f"Unexpected wallet/core response {self.wallet_response=}")
            else:
                logging.info(f"Wallet exception expected and we found <{self.wallet_exception}>")
        else:
            self.wallet_exception = None
            if wallet_exception_expected is True:
                raise AssertionError(
                    f"Wallet/core response contains a hash {self.wallet_response['txHash']} but we expected an exception"
                )

    def check_event_exception(self, exception_expected, event_type=None):
        """
        handle proposal/vote event exceptions / dump events / assert or return

        exception_expected
        True - we expect the proposal workflow to fail so dump logs and return tx error to calling test if found (else not found we fail)
        False - we do not expect proposal workflow to fail, dump logs and raise error
        """
        logging.info(
            f"Running post [{type(self).__name__.upper()}] [{event_type}] event-exception checks (exception expected? {exception_expected})"
        )
        assert event_type in ["Vote", "Proposal"]
        self.exception = False

        event_thread = utils.ThreadWithResult(
            target=utils.scan_events,
            kwargs={
                "evts": busEventTypeDict.get(event_type)["Name"],
                "ref": self.ref,
                "state": self.reqd_event_state,
                "prop": self.id,
                "tmout": self.event_wait_time,
                "rows_reqd": 1,
            },
        )
        event_thread.start()
        if "txHash" in self.wallet_response:
            tx_thread = utils.ThreadWithResult(
                target=utils.find_failed_transaction_by_hash,
                kwargs={"txHash": self.wallet_response["txHash"], "timeout": 5},
            )
            tx_thread.start()
            tx_thread.join()
        event_thread.join()

        if "txHash" in self.wallet_response:
            if "txHash" in tx_thread.result:  # we don't always get a tx_error event so allow for this case
                self.tx_error = tx_thread.result
                logging.info(f"Transaction failed {self.tx_error}")
        else:
            self.tx_error = None

        # dump events always if no required state event found - this may be useful
        # there may be no events due to spam protection - we need to handle that also
        if len(event_thread.result) == 0:
            logging.info(
                f"Event not found - dumping all events/TXError found for ref {self.ref} and hash {self.wallet_response['txHash']})"
            )
            evt_type = busEventTypeDict.get(event_type)["Name"]
            failure_events = utils.scan_events(evt_type, search_list=[], ref=self.ref)
            logging.info(f"Could not find {self.reqd_event_state} event but we found {failure_events}")
            if len(failure_events) > 0:
                # this event will be the last one emitted so may contain a failure
                self.event = json.loads(failure_events[-1])
                if event_type == "Proposal":
                    self.state = self.event["proposal"]["state"]
                    try:
                        self.error_details = self.event["proposal"]["errorDetails"]
                        self.rejection_reason = self.event["proposal"]["reason"]
                    except KeyError:
                        logging.info(f"Failed to get all error fields from failure event - this may be ok")
                        pass
        else:
            self.event = json.loads(event_thread.result[0])  # found proposal event at reqd state
            if event_type == "Proposal":
                self.state = self.event["proposal"]["state"]
                self.state_block = int(self.event["id"].split("-")[0])
                self.state_seq = int(self.event["id"].split("-")[1])
                self.end_state_epoch = networkMod.get_api_epoch_data()["seq"]
                # store final proposal state from event
        if event_type == "Proposal" and self.event is not None:
            self.grab_error_event_details(
                self.event
            )  # regardless, grab any rejection/declined details from proposal event

        if exception_expected == "Spam":
            if len(event_thread.result) > 0:
                logging.info(f"Spam check failed - an event was found but maybe ok {self.event}")
            logging.info("Spam protection expected and handled - returning back to test!")
            return

        # if exception did occur and not expected then fail else just return updated object
        if self.tx_error is not None or len(event_thread.result) == 0:
            if exception_expected is False:
                self.exception = True
                raise AssertionError(
                    f"Exception is not expected but occurred anyway...\n\n"
                    f"state={self.state} "
                    f"rejection_reason={self.rejection_reason} "
                    f"error_details={self.error_details} "
                    f"tx_error={self.tx_error} "
                    f"event_thread.result={len(event_thread.result)} "
                    f"declined_reason={self.declined_reason}"
                )
            else:
                logging.info(
                    f"Exception is expected and we found \n\n"
                    f"rejection_reason={self.rejection_reason} "
                    f"error_details={self.error_details} "
                    f"declined_reason={self.declined_reason}"
                )

    def grab_error_event_details(self, event):
        state = event["proposal"]["state"]
        if state == "STATE_REJECTED":
            self.rejection_reason = event.get("proposal").get("reason")
            self.error_details = event.get("proposal").get("errorDetails")
        elif state == "STATE_DECLINED":
            self.declined_reason = event["proposal"]["reason"]
        elif state == "STATE_FAILED":
            self.error_details = event.get("proposal").get("errorDetails")


def just_submit_vote(context, id, voter, vote_yn):
    vote_num = proposalVoteDict.get(vote_yn)["Val"]
    submission = cmd.VoteSubmission(value=vote_num, proposal_id=id)
    req = {"voteSubmission": MessageToDict(submission, including_default_value_fields=True)}
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, voter, req)
    return wallet_response


class NetworkParam(Proposal):
    _needs_validation_timestamp = False

    def __init__(
        self,
        context,
        closeTimeOffset=PROPOSAL_BASE_TIME,
        enactTimeOffset=PROPOSAL_BASE_TIME,
        keyChange=None,
        valChange=None,
    ):
        super().__init__()
        self.context = context
        self.closeTimeOffset = closeTimeOffset
        self.enactTimeOffset = enactTimeOffset
        self.keyChange = keyChange
        self.valChange = valChange

    def generate_submission(self):
        return cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                update_network_parameter=gov.UpdateNetworkParameter(
                    changes=vega.NetworkParameter(key=self.keyChange, value=self.valChange)
                ),
            ),
            rationale=gov.ProposalRationale(
                title=f"Network Param Update: {self.keyChange}", description="Update network parameter"
            ),
        )


class UpdateMarket(Proposal):
    _needs_validation_timestamp = False

    def __init__(
        self,
        context,
        marketId,
        proposer,
        rmod_ravp=None,
        rmodp_r=None,
        rmodp_sgm=None,
        rmodp_mu=None,
        rmod_tau=None,
        price_mon_triggers: dict | list = None,
        liq_mon_triggers: dict = None,
        ds_settlement_data_source_type=None,
        ds_settlement_key_name=None,
        ds_settlement_key_type=None,
        ds_settlement_condition=None,
        ds_settlement_value=None,
        ds_settlement_public_key=None,
        ds_termination_data_source_type=None,
        ds_termination_key_name=None,
        ds_termination_condition=None,
        ds_termination_value=None,
        ds_termination_key_type=None,
        ds_termination_public_key=None,
        product="Future",
        ins_quote="USD",
        time_window=None,  # core default
        scaling_factor=None,  # core default
        triggering_ratio=None,  # core default
        auction_extension=None,  # core default
        ins_code="CRYPTO:VEGA CORE SYS TEST",
        closeTimeOffset=PROPOSAL_BASE_TIME,
        enactTimeOffset=PROPOSAL_BASE_TIME,
        proposal_title=None,
        lp_price_range=None,
        quadratic_slippage_factor=None,
        linear_slippage_factor=None,
        parent_market_id=None,
        insurance_pool_fraction=None,
    ):
        super().__init__()

        self.linear_slippage_factor = None
        self.marketId = marketId

        # set all fields to current market data and check for updated from params

        self.curr_market_details = marketsTrading.get_market(marketId)

        # params specific to the market update
        self.context = context
        self.closeTimeOffset = closeTimeOffset
        self.enactTimeOffset = enactTimeOffset
        self.proposer = proposer
        self.assetId = self.curr_market_details["tradableInstrument"]["instrument"]["future"]["settlementAsset"]
        self.proposal_title = f"Market Update Proposal: {self.assetId}" if proposal_title is None else proposal_title

        # The following are immutable and cannot be changed:
        # marketID
        # market decimal places
        # position decimal places
        # settlementAsset
        # name
        # oracle setlement number_decimal_places

        if lp_price_range is not None:
            self.lp_price_range = lp_price_range
        else:
            self.lp_price_range = self.curr_market_details["lpPriceRange"]

        if linear_slippage_factor is not None:
            self.linear_slippage_factor = linear_slippage_factor
        else:
            self.linear_slippage_factor = self.curr_market_details["linearSlippageFactor"]

        if quadratic_slippage_factor is not None:
            self.quadratic_slippage_factor = quadratic_slippage_factor
        else:
            self.quadratic_slippage_factor = self.curr_market_details["quadraticSlippageFactor"]

        if rmod_ravp is not None:
            self.rmod_ravp = rmod_ravp
        else:
            self.rmod_ravp = self.curr_market_details["tradableInstrument"]["logNormalRiskModel"][
                "riskAversionParameter"
            ]
        if rmodp_r is not None:
            self.rmodp_r = rmodp_r
        else:
            self.rmodp_r = self.curr_market_details["tradableInstrument"]["logNormalRiskModel"]["params"]["r"]
        if rmodp_sgm is not None:
            self.rmodp_sgm = rmodp_sgm
        else:
            self.rmodp_sgm = self.curr_market_details["tradableInstrument"]["logNormalRiskModel"]["params"]["sigma"]
        if rmodp_mu is not None:
            self.rmodp_mu = rmodp_mu
        else:
            self.rmodp_mu = self.curr_market_details["tradableInstrument"]["logNormalRiskModel"]["params"]["mu"]
        if rmod_tau is not None:
            self.rmod_tau = rmod_tau
        else:
            self.rmod_tau = self.curr_market_details["tradableInstrument"]["logNormalRiskModel"]["tau"]

        if price_mon_triggers:
            self.pmParams = define_price_monitoring_trigger(price_mon_triggers)
        else:
            self.pmParams = define_price_monitoring_trigger(
                {"horizon": None, "probability": None, "auctionExtension": None}
            )

        if liq_mon_triggers:
            self.lmParams = define_liquidity_monitoring_params(liq_mon_triggers)
        else:
            # extract current triggers and check for overwrite from update only if user adjusted one of them
            price_liq_params = {}
            if time_window is not None:
                self.time_window = time_window
            else:
                self.time_window = self.curr_market_details["liquidityMonitoringParameters"]["targetStakeParameters"][
                    "timeWindow"
                ]
            price_liq_params["time_window"] = self.time_window
            if scaling_factor is not None:
                self.scaling_factor = scaling_factor
            else:
                self.scaling_factor = self.curr_market_details["liquidityMonitoringParameters"][
                    "targetStakeParameters"
                ]["scalingFactor"]
            price_liq_params["scaling_factor"] = self.scaling_factor
            if triggering_ratio is not None:
                self.triggering_ratio = triggering_ratio
            else:
                self.triggering_ratio = self.curr_market_details["liquidityMonitoringParameters"]["triggeringRatio"]
            price_liq_params["triggering_ratio"] = self.triggering_ratio
            # supply nothing if not requested to change as this field is optional
            if auction_extension is not None:
                self.auction_extension = auction_extension
            else:
                self.auction_extension = self.curr_market_details["liquidityMonitoringParameters"]["auctionExtension"]
            price_liq_params["auction_extension"] = self.auction_extension
            self.lmParams = define_liquidity_monitoring_params(price_liq_params)

        if ins_quote is not None:
            self.ins_quote = ins_quote
        else:
            self.ins_code = self.curr_market_details["tradableInstrument"]["instrument"]["future"]["quoteName"]

        # Since "None" means something, we sadly have to insist on always passing the parent market if you want to keep
        # it the same
        self.parent_market_id = parent_market_id

        # Also set insurance pool, if specified.
        if insurance_pool_fraction is not None:
            self.insurance_pool_fraction = insurance_pool_fraction
        elif "insurancePoolFraction" in self.curr_market_details:
            self.insurance_pool_fraction = self.curr_market_details["insurancePoolFraction"]

        # build termination spec from attributes (updated and current)
        self.ds_settlement_data_source_type = ds_settlement_data_source_type
        self.ds_settlement_key_name = ds_settlement_key_name
        self.ds_settlement_key_type = ds_settlement_key_type
        self.ds_settlement_condition = ds_settlement_condition
        self.ds_settlement_value = ds_settlement_value
        self.ds_settlement_public_key = ds_settlement_public_key
        self.ds_termination_data_source_type = ds_termination_data_source_type
        self.ds_termination_key_name = ds_termination_key_name
        self.ds_termination_condition = ds_termination_condition
        self.ds_termination_value = ds_termination_value
        self.ds_termination_key_type = ds_termination_key_type
        self.ds_termination_public_key = ds_termination_public_key

        self.store_curr_settlement_data()
        self.store_curr_termination_data()
        self.apply_oracle_param_updates()

        # build new specs from current/updated oracle data

        self.oracle = Oracle(
            term_public_key=self.ds_termination_public_key,
            term_data_source_spec_type=self.ds_termination_data_source_type,
            term_filter_value=self.ds_termination_value,
            term_filter_condition=self.ds_termination_condition,
            term_key_name=self.ds_termination_key_name,
            settle_public_key=self.ds_settlement_public_key,
            settle_key_name=self.ds_settlement_key_name,
            settle_filter_value=self.ds_settlement_value,
            settle_filter_condition=self.ds_settlement_condition,
            settle_filter_key_type=self.ds_settlement_key_type,
            settlement_number_decimal_places=self.ds_settlement_number_decimal_places,
        )

        self.ins_code = ins_code
        self.product = product
        self.tags = []
        self.tags.extend(["asset_class:fx/crypto", "product:futures"])
        if self.product == "Future":
            self.fut = update_future_product(
                self.context,
                self.ins_quote,
                self.oracle.settle_spec,
                self.oracle.term_spec,
                self.oracle.binding_spec,
            )
        else:
            self.fut = None

    def apply_oracle_param_updates(
        self,
    ):
        """
        Builds class attributes for data source settlement and termination fields from any supplied attributes
        Else uses current attributes
        """

        self.set_settlement_condition()
        self.set_settlement_key_type()
        self.ds_settlement_key_name = (
            self.ds_settlement_key_name if self.ds_settlement_key_name is not None else self.curr_ds_settlement_key_name
        )
        self.ds_settlement_value = (
            self.ds_settlement_value if self.ds_settlement_value is not None else self.curr_ds_settlement_value
        )
        self.ds_settlement_number_decimal_places = self.curr_ds_settlement_number_dps

        self.ds_settlement_public_key = (
            self.ds_settlement_public_key
            if self.ds_settlement_public_key is not None
            else self.curr_ds_settlement_public_key
        )

        # process termination spec updates

        if self.ds_termination_data_source_type == "external":
            self.ds_termination_public_key = (
                self.ds_termination_public_key
                if self.ds_termination_public_key is not None
                else self.curr_ds_termination_public_key
            )
        else:
            self.ds_termination_public_key = None

        self.ds_termination_data_source_type = (
            self.ds_termination_data_source_type
            if self.ds_termination_data_source_type is not None
            else self.curr_ds_termination_type
        )
        self.ds_termination_key_name = (
            self.ds_termination_key_name
            if self.ds_termination_key_name is not None
            else self.curr_ds_termination_key_name
        )
        self.ds_termination_key_type = (
            self.ds_termination_key_type
            if self.ds_termination_key_type is not None
            else self.curr_ds_termination_key_type
        )
        self.ds_termination_value = (
            self.ds_termination_value
            if self.ds_termination_value is not None
            else self.curr_ds_termination_condition_value
        )
        self.set_termination_condition()

    def store_curr_settlement_data(self):
        self.curr_data_source_settlement = self.curr_market_details["tradableInstrument"]["instrument"]["future"][
            "dataSourceSpecForSettlementData"
        ]["data"]

        logging.info(f"Current specs {self.curr_data_source_settlement=}")

        # process settlement spec updates

        self.curr_ds_settlement_type = "external" if "external" in self.curr_data_source_settlement else "internal"
        self.curr_ds_settlement_key_name = self.curr_data_source_settlement["external"]["oracle"]["filters"][0]["key"][
            "name"
        ]
        self.curr_ds_settlement_filters = self.curr_data_source_settlement[self.curr_ds_settlement_type]["oracle"][
            "filters"
        ][0]
        self.curr_ds_settlement_key_type = self.curr_ds_settlement_filters["key"]["type"]
        self.curr_ds_settlement_condition = self.curr_ds_settlement_filters["conditions"][0]["operator"]
        self.curr_ds_settlement_value = self.curr_ds_settlement_filters["conditions"][0]["value"]
        self.curr_ds_settlement_number_dps = self.curr_ds_settlement_filters["key"]["numberDecimalPlaces"]
        self.curr_ds_settlement_public_key = self.curr_data_source_settlement["external"]["oracle"]["signers"][0][
            "pubKey"
        ]["key"]

    def store_curr_termination_data(self):
        self.curr_data_source_termination = self.curr_market_details["tradableInstrument"]["instrument"]["future"][
            "dataSourceSpecForTradingTermination"
        ]["data"]

        logging.info(f"Current specs {self.curr_data_source_termination=}")

        self.curr_ds_termination_type = "external" if "external" in self.curr_data_source_termination else "internal"
        if self.curr_ds_termination_type == "external":
            self.curr_ds_termination_filter = self.curr_data_source_termination[self.curr_ds_termination_type]["oracle"]
            self.curr_ds_termination_key_name = self.curr_ds_termination_filter["filters"][0]["key"]["name"]
            self.curr_ds_termination_key_type = self.curr_ds_termination_filter["filters"][0]["key"]["type"]
            self.curr_ds_termination_condition_operator = self.curr_ds_termination_filter["filters"][0]["conditions"][
                0
            ]["operator"]
            self.curr_ds_termination_condition_value = self.curr_ds_termination_filter["filters"][0]["conditions"][0][
                "value"
            ]
            if self.curr_ds_termination_condition_value in ["True", "False"]:
                self.curr_ds_termination_condition_value = ast.literal_eval(self.curr_ds_termination_condition_value)

            self.curr_ds_termination_public_key = self.curr_data_source_termination["external"]["oracle"]["signers"][0][
                "pubKey"
            ]["key"]
        else:
            self.curr_ds_termination_key_name = self.curr_market_details["tradableInstrument"]["instrument"]["future"][
                "dataSourceSpecBinding"
            ]["tradingTerminationProperty"]
            self.curr_ds_termination_key_type = "Timestamp"
            self.curr_ds_termination_condition_operator = self.curr_data_source_termination["internal"]["time"][
                "conditions"
            ][0]["operator"]
            self.curr_ds_termination_condition_value = self.curr_data_source_termination["internal"]["time"][
                "conditions"
            ][0]["value"]
            self.curr_ds_termination_public_key = None  # internal termination pubkey is not applicable.

    def set_settlement_condition(self):
        if self.ds_settlement_condition is None:
            check_ds_settlement_condition = self.curr_ds_settlement_condition
            # find condition key
            for key, value in oracleCondOper.items():
                if check_ds_settlement_condition == value["Name"]:
                    self.ds_settlement_condition = key
                    break
        else:
            check_ds_settlement_condition = self.ds_settlement_condition
            assert oracleCondOper[
                check_ds_settlement_condition
            ], f"Supplied oracle settlement condition is not a known condition {check_ds_settlement_condition}"
            self.ds_settlement_condition = check_ds_settlement_condition

        if self.ds_settlement_condition is None:
            raise AssertionError(f"Supplied oracle condition is not a known condition {check_ds_settlement_condition}")

    def set_settlement_key_type(self):
        # Field Validation
        assert self.ds_settlement_key_type in ["Timestamp", "Boolean", "Integer", None]

        # convert external key types to internal for submitting
        self.ds_settlement_key_type = (
            self.ds_settlement_key_type if self.ds_settlement_key_type is not None else self.curr_ds_settlement_key_type
        )
        if self.ds_settlement_key_type == "TYPE_INTEGER":
            self.ds_settlement_key_type = "Integer"
        elif self.ds_settlement_key_type == "TYPE_BOOLEAN":
            self.ds_settlement_key_type = "Boolean"
        else:
            raise AssertionError(
                f"Supplied oracle condition key type cannot be converted to source type {self.ds_settlement_key_type}"
            )

    def set_termination_condition(self):
        if self.ds_termination_condition is None:
            check_ds_termination_condition = self.curr_ds_termination_condition_operator
            # find condition key
            for key, value in oracleCondOper.items():
                if check_ds_termination_condition == value["Name"]:
                    self.ds_termination_condition = key
                    break
        else:
            check_ds_termination_condition = self.ds_termination_condition
            assert oracleCondOper[
                check_ds_termination_condition
            ], f"Supplied oracle settlement condition is not a known condition {check_ds_termination_condition}"
            self.ds_termination_condition = check_ds_termination_condition

        if self.ds_termination_condition is None:
            raise AssertionError(f"Supplied oracle condition is not a known condition {check_ds_termination_condition}")

    def generate_submission(self):
        submission = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                update_market=gov.UpdateMarket(
                    market_id=self.marketId,
                    changes=gov.UpdateMarketConfiguration(
                        instrument=gov.UpdateInstrumentConfiguration(code=self.ins_code, future=self.fut),
                        log_normal=mrkt.LogNormalRiskModel(
                            risk_aversion_parameter=self.rmod_ravp,
                            tau=self.rmod_tau,
                            params=mrkt.LogNormalModelParams(r=self.rmodp_r, sigma=self.rmodp_sgm, mu=self.rmodp_mu),
                        ),
                        metadata=self.tags,
                        liquidity_monitoring_parameters=self.lmParams,
                        price_monitoring_parameters=self.pmParams,
                        lp_price_range=str(self.lp_price_range),
                        linear_slippage_factor=str(self.linear_slippage_factor),
                        quadratic_slippage_factor=str(self.quadratic_slippage_factor),
                    ),
                ),
            ),
            rationale=gov.ProposalRationale(
                title=self.proposal_title,
                description="Update market",
            ),
        )

        # If we're updating successor terms, do that.
        if self.parent_market_id is not None:
            insurance_pool_fraction = ""
            if self.insurance_pool_fraction is not None:
                insurance_pool_fraction = str(self.insurance_pool_fraction)

            successor = gov.SuccessorConfiguration(
                parent_market_id=self.parent_market_id,
            )
            if hasattr(self, "insurance_pool_fraction"):
                successor.insurance_pool_fraction = insurance_pool_fraction

            submission.terms.update_market.changes.successor = successor

        return submission


class FreeFormProposal(Proposal):
    """
    Class definition for free form proposals
    Enactment offset invalid but provided for datanode search time window
    """

    _needs_validation_timestamp = False

    def __init__(
        self,
        context,
        proposer,
        voter,
        ref=None,
        closeTimeOffset=PROPOSAL_BASE_TIME,
        enactTimeOffset=None,
        description=None,
    ):
        super().__init__()
        self.context = context
        self.proposer = proposer
        ref = utils.stringRand(15) if ref is None else ref
        self.ref = ref
        self.closeTimeOffset = closeTimeOffset
        self.enactTimeOffset = enactTimeOffset
        self.description = description

    @property
    def enactment_time(self):
        """Returns the time the proposal is expected to enact"""
        # Freeform proposals are special, in that they don't specify an enactment timestamp in the submission, but
        # instead, enact when the proposal closes.
        # Times expressed in nanoseconds, but expected auction will be rounded to nearest second.
        expected_auction_end = utils.seconds_to_nanoseconds(self.submission.terms.closing_timestamp)
        return expected_auction_end

    def generate_submission(self):
        submission = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                new_freeform=gov.NewFreeform(),
            ),
            rationale=gov.ProposalRationale(
                title=f"Freeform Proposal",
                description=self.description,
            ),
        )

        if self.ref:
            submission.reference = self.ref
        return submission


class GovernanceTransfer(Proposal):
    """
    Class definition for governance transfers
    """

    _needs_validation_timestamp = False

    def __init__(
        self,
        source_type=None,
        destination_type=None,
        asset_id=None,
        amount=1,
        transfer_type="Best_Effort",
        source="",
        destination="",
        one_off=None,
        start_offset=None,
        end_offset=None,
        start_epoch=None,
        end_epoch=None,
        fraction_of_balance: float = 0.01,
        closeTimeOffset=PROPOSAL_BASE_TIME,
        enactTimeOffset=PROPOSAL_BASE_TIME,
        transfer_deliver_on=0,
        expected_end_status="STATUS_DONE",
        already_scaled=False,
        calc_balances=True,
        check_transfer_amount=None,
        reference=None,
        get_balances=True,
        cancel_submitter=None,
        transfer_id=None,
        ref=None,
    ):
        super().__init__()

        self.transfer_id = transfer_id
        self.submission_type = None
        self.cancel_block = None
        self.cancel_txHash = None
        self.cancel_submitter = cancel_submitter
        self.context = settings.context
        self.confirmed_transfer_total = None
        self.transfer_type = transfer_type
        self.expected_end_status = expected_end_status
        self.check_transfer_amount = check_transfer_amount
        self.one_off = one_off
        self.closeTimeOffset = closeTimeOffset
        self.enactTimeOffset = enactTimeOffset
        self.already_scaled = already_scaled
        self.fraction_of_balance = fraction_of_balance

        # if transfer id supplied then assume cancellation therefore
        # no need for attribute validation
        if transfer_id is not None:
            return

        # Valid transfers will have valid source_type, destination_type if supplied
        # Supplied invalid asset/pubkey will be used for trx if deemed invalid

        try:
            valid_source_type = settings.accTypeDict.get(source_type)["Name"]
            self.source_type = source_type
        except TypeError:
            raise AssertionError(f"Invalid source_type supplied {source_type}")

        try:
            valid_source_type = settings.accTypeDict.get(destination_type)["Name"]
            self.destination_type = destination_type
        except TypeError:
            raise AssertionError(f"Invalid destination_type supplied {destination_type}")

        self.asset_id = asset_id
        try:
            next((key for key, value in settings.context.items() if value == self.asset_id))
        except StopIteration:
            logging.info(f"Supplied asset not found in context for governance transfer proposal")
        self.source = source
        self.transfer_type = transfer_type
        self.destination = destination

        if self.destination_type == "General":
            try:
                self.destination_pk = settings.context["pubkeys"][self.destination]
            except KeyError:
                self.destination_pk = self.destination
        elif self.destination_type == "Insurance":
            self.destination_pk = self.destination
        else:
            self.destination_pk = ""

        # define a time for delivery
        if start_offset is not None:
            self.start_offset = start_offset
            self.end_offset = end_offset
            cur_epoch = networkMod.getEpochData().epoch.seq
            self.start_epoch = cur_epoch + self.start_offset
            self.end_epoch = cur_epoch + self.end_offset
        else:
            self.start_epoch = start_epoch
            self.end_epoch = end_epoch
        logging.info(f"Recurring transfer {self.start_epoch=}")
        logging.info(f"Recurring transfer {self.end_epoch=}")

        if transfer_deliver_on is not 0:
            transfer_deliver_on = utils.seconds_to_nanoseconds(int(transfer_deliver_on))
        self.transfer_deliver_on = transfer_deliver_on

        if not self.already_scaled:
            self.amount = astsMod.scale_to_asset_decimal_places(asset=self.asset_id, amount=amount)
        else:
            self.amount = amount

        ref = utils.stringRand(15) if ref is None else ref
        self.ref = ref
        self.calc_balances = calc_balances

        # allow for test to calc and dictate what the actual transfer_amount should be rather
        # than calculate in the class
        if calc_balances:
            self.calculated_transfer_amount()
        elif check_transfer_amount is not None:
            self.calc_transfer_amount = check_transfer_amount

        if get_balances:
            self.pre_source_balance = self.get_source_account_balance()
            self.pre_destination_balance = self.get_destination_account_balance()
        else:
            self.pre_source_balance = 0
            self.pre_destination_balance = 0

    def generate_cancel(self):
        changes = gov.CancelTransferConfiguration(transfer_id=self.transfer_id)
        terms = gov.ProposalTerms(
            cancel_transfer=gov.CancelTransfer(changes=changes),
        )
        submission = cmd.ProposalSubmission(
            terms=terms,
            rationale=gov.ProposalRationale(
                title=f"Governance Cancel Transfer", description="Submit Governance Cancel Transfer"
            ),
        )
        return submission

    def generate_transfer(self):
        if self.start_epoch is not None:
            changes = gov.NewTransferConfiguration(
                recurring=gov.RecurringTransfer(start_epoch=self.start_epoch, end_epoch=self.end_epoch)
            )
        else:
            changes = gov.NewTransferConfiguration(one_off=gov.OneOffTransfer(deliver_on=self.transfer_deliver_on))

        changes.source_type = settings.accTypeDict.get(self.source_type)["Val"]
        changes.source = self.source

        try:
            changes.transfer_type = settings.gov_transfer_type_dict.get(self.transfer_type)["Val"]
        except TypeError:
            changes.transfer_type = self.transfer_type

        changes.amount = str(self.amount)
        changes.asset = self.asset_id
        changes.fraction_of_balance = str(self.fraction_of_balance)
        changes.destination_type = settings.accTypeDict.get(self.destination_type)["Val"]
        changes.destination = self.destination_pk

        terms = gov.ProposalTerms(
            new_transfer=gov.NewTransfer(changes=changes),
        )

        submission = cmd.ProposalSubmission(
            terms=terms,
            rationale=gov.ProposalRationale(
                title=f"Governance Transfer: {self.transfer_type}", description="Submit Governance Transfer"
            ),
        )
        submission.reference = self.ref
        return submission

    def generate_submission(self):
        if self.transfer_id is not None:
            return self.generate_cancel()
        else:
            return self.generate_transfer()

    def get_source_account_balance(self, expected_value=None):
        if self.source_type == "Reward":
            bal = int(rewardMod.get_api_asset_reward_pool(asset_id=self.asset_id, expected_value=expected_value))
        elif self.source_type == "Insurance":
            bal = int(
                accountsMod.get_market_accounts(market_id=self.source, acct_type="Insurance", asset_id=self.asset_id)[
                    "balance"
                ]
            )
        else:
            bal = 0
            logging.info(f"No account balance available for source_type supplied {self.source_type=}")
        return bal

    def get_destination_account_balance(self):
        if self.destination_type == "Reward":
            bal = int(rewardMod.get_api_asset_reward_pool(asset_id=self.asset_id))
        elif self.destination_type == "Insurance":
            bal = int(
                accountsMod.get_market_accounts(
                    market_id=self.destination, acct_type="Insurance", asset_id=self.asset_id
                )["balance"]
            )
        elif self.destination_type == "General":
            balances = accountsMod.get_balances([self.destination], "General", self.asset_id)
            bal = int(balances[0])
        else:
            bal = 0
            logging.info(f"No account balance available for destination_type supplied {self.destination_type=}")
        return bal

    def calculated_transfer_amount(self, source_balance=None):
        """
        If the proposal is successful and enacted, the amount will be transferred from the source account to the destination account on the enactment date.
        The amount is calculated by

          transfer_amount = min(
            proposal.fraction_of_balance * source.balance,
            proposal.amount,
            NETWORK_MAX_AMOUNT,
            NETWORK_MAX_FRACTION * source.balance )

        Balances are taken as is from datanode which may yet to be updated by a current transaction
        """
        self.network_max_amount = int(
            networkMod.get_network_param("governance.proposal.transfer.maxAmount").network_parameter.value
        )
        self.network_max_fraction = float(
            networkMod.get_network_param("governance.proposal.transfer.maxFraction").network_parameter.value
        )
        if source_balance is None:
            self.source_balance = self.get_source_account_balance()
        else:
            self.source_balance = source_balance

        mpmath.mp.dps = 18  # Set decimal precision
        self.fraction_of_source_balance = int(mpmath.mpf(str(self.fraction_of_balance)) * Decimal(self.source_balance))
        self.network_fraction_of_source_balance = self.network_max_fraction * self.source_balance

        # best effort calc
        if self.transfer_type == "Best_Effort":
            min_calculated = min(
                self.fraction_of_source_balance,
                self.amount,
                self.network_max_amount,
                self.network_fraction_of_source_balance,
            )

            logging.info(
                f"Calculating transfer amount->{min_calculated=} {self.fraction_of_balance=} {self.amount=} {self.fraction_of_source_balance=} {self.source_balance=} {self.network_max_amount=} {self.network_max_fraction=} {self.network_fraction_of_source_balance=}"
            )
        elif self.transfer_type == "All_Or_Nothing":
            min_calculated = min(
                self.fraction_of_source_balance,
                self.amount,
            )

            logging.info(
                f"Calculating transfer amount->{min_calculated=} {self.amount=} {self.fraction_of_source_balance=}"
            )
        else:
            min_calculated = 0
        if source_balance is not None:
            return min_calculated
        else:
            self.calc_transfer_amount = min_calculated

    @timefunc
    def confirm_transfer_persisted(self, status_to_find="STATUS_DONE", vote_count=1, expected=True):
        """
        Search for transfer event using proposal id
        """

        if self.transfer_deliver_on != 0:
            secs_to_deliver = int(utils.nanoseconds_to_seconds(self.transfer_deliver_on)) - int(
                utils.nanoseconds_to_seconds(self.enactment_time)
            )
            if secs_to_deliver <= 0:  # delivery in the past
                tmout = 5
            else:
                tmout = secs_to_deliver + 5
        else:
            tmout = 5

        self.transfer_status = status_to_find
        assert self.id is not None
        logging.info(f"Confirm transfer hash via event...{self.id}")
        self.transfer_events = utils.scan_events(
            busEventTypeDict.get("Transfer")["Name"],
            search_list=[self.id, self.transfer_status],
            rows_reqd=1,
            tmout=time.time() + tmout,
        )
        if not expected:
            assert (
                len(self.transfer_events) == 0
            ), f"Didnt expect any transfer events but found some {self.transfer_events}"
            return

        self.check_transfer_event()
        self.assert_transfer_event(self.transfer_events[0])

        # verify transfer using API

        assert len(GetProposalByID(self.id)) > 0
        assert CheckFinalProposalState(settings.context, self.ref, max_wait=5, state="Enacted")
        assert GetVoteCountForProposalId(settings.context, self.id, "yes") == vote_count

    def check_transfer_event(self):
        if len(self.transfer_events) == 0:
            logging.info(
                f"Failed to find transfer events using {self.id} {self.transfer_status}, dumping all associated events for id={self.id}..."
            )
            self.transfer_events = utils.scan_events(
                busEventTypeDict.get("Transfer")["Name"],
                search_list=[self.id],
            )
            raise AssertionError(f"Confirmation using event failed - found {self.transfer_events} for id={self.id}")
        else:
            assert (
                len(self.transfer_events) == 1
            ), f"Expected only {self.transfer_status} transfer event - found {self.transfer_events}"
            logging.info(f"Transfer event found {self.transfer_events[0]}")
            self.transfer_status = json.loads(self.transfer_events[0])["transfer"]["status"]
            self.transfer_event = json.loads(self.transfer_events[0])["transfer"]

    def assert_transfer_event(self, event):
        """
        Ensure transfer event data matches expected
        """
        logging.info(f"Validating transfer event")
        dict_event = json.loads(event)
        transfer_dict = dict_event["transfer"]
        if self.transfer_status == "STATUS_DONE":
            assert math.isclose(Decimal(transfer_dict["amount"]), Decimal(self.calc_transfer_amount))
        else:
            assert transfer_dict["amount"] == str(0)
        assert transfer_dict["asset"] == self.asset_id
        assert transfer_dict["fromAccountType"] == settings.accTypeDict.get(self.source_type)["Name"]
        if self.transfer_deliver_on != 0:
            assert transfer_dict["oneOffGovernance"]["deliverOn"] == str(self.transfer_deliver_on)
        if self.start_epoch is not None:
            assert transfer_dict["recurringGovernance"].get("startEpoch") == str(self.start_epoch)
            if self.end_epoch is not None:
                assert transfer_dict["recurringGovernance"].get("endEpoch") == str(self.end_epoch)
        else:
            assert "recurringGovernance" not in transfer_dict
        assert transfer_dict["reference"] == self.ref
        assert transfer_dict["status"] == self.transfer_status
        assert transfer_dict["toAccountType"] == settings.accTypeDict.get(self.destination_type)["Name"]

    def wait_for_delivery_time(self):
        """
        Wait for time_update block time to exceed deliverOn time for transfer
        We dont expect transfer to appear until then
        """
        secs_transfer_deliver_on = utils.nanoseconds_to_seconds(self.transfer_deliver_on)

        # loop on time_update event
        hit_delivery_time = False
        timeout = 60

        i = 0
        block_time = None
        now = time.time()

        while not hit_delivery_time and not now + timeout < time.time():
            block_time = utils.latest_block_time()
            hit_delivery_time = block_time >= secs_transfer_deliver_on
            if not hit_delivery_time:
                i += 1
                if i % 30 == 0:
                    logging.info(f"Waiting for {block_time=} >= {secs_transfer_deliver_on=}")
                time.sleep(0.2)
        if not hit_delivery_time:
            raise AssertionError(
                f"Timed out waiting for block time > delivery time {block_time=} {secs_transfer_deliver_on}"
            )
        else:
            logging.info(f"Found {block_time=} >= {secs_transfer_deliver_on=}")
            return True

    def confirm_recurring_epochs(self, expected_last_epoch=None):
        """
        iterate over recurring epoch and confirm source/destination balance for each epoch
        """

        logging.info(f"Confirming recurring transfer amounts across epochs {self.start_epoch=} {self.end_epoch=}")

        start_epoch_source = self.get_source_account_balance()
        start_epoch_destination = self.get_destination_account_balance()
        logging.info(
            f"Starting balances {start_epoch_source=} {start_epoch_destination=} current epoch={int(networkMod.getEpochData().epoch.seq)}"
        )

        self.confirmed_transfer_total = 0
        actual_transfer_amount = 0
        log_undetected = True
        reached_end = False
        prev_epoch = 0
        waiting_start = 0
        transfer_epoch = 0

        # always verify epoch calcs in epoch after transfer occurred

        transfer_epoch_source = self.get_source_account_balance()
        transfer_epoch_destination = self.get_destination_account_balance()

        while not reached_end:
            this_epoch = int(networkMod.getEpochData().epoch.seq)

            if this_epoch < self.start_epoch:
                waiting_start += 1
                if waiting_start % 1000 == 0:
                    logging.info(f"Waiting to start reconciliation {this_epoch=} <= {self.start_epoch=}")

                continue

            if this_epoch > self.end_epoch + 1:
                reached_end = True
                # status done event will contain last actual transfer amount
                self.calc_transfer_amount = actual_transfer_amount
                continue

            if this_epoch > prev_epoch and prev_epoch != 0:
                # now in next epoch
                if transfer_epoch != this_epoch - 1:
                    transfer_epoch = this_epoch - 1
                    logging.info(f"Reconciling {this_epoch=} {transfer_epoch=}")

                # New epoch - find balance change in source and destination accounts before verifying
                # wait for the whole duration of the epoch
                # Increase in source_account will be ignored for this epoch

                this_epoch_source = self.get_source_account_balance()
                this_epoch_destination = self.get_destination_account_balance()
                if this_epoch_source == transfer_epoch_source:
                    if log_undetected:
                        logging.info(
                            f"No source balance change detected...{this_epoch=} {transfer_epoch=} {this_epoch_source=} {transfer_epoch_source=}"
                        )
                        log_undetected = False
                        actual_transfer_amount = 0
                    continue

                # did we detect a change in the destination account?

                if this_epoch_destination == transfer_epoch_destination:
                    # small delay in transfer possible - so wait for updated balance - timeout less than epoch
                    timeout = int(networkMod.get_network_param("validators.epoch.length").network_parameter.value) - 2
                    now = time.time()
                    while (
                        self.get_destination_account_balance() == this_epoch_destination and now + timeout > time.time()
                    ):
                        logging.info(f"Waiting for destination balance to update after transfer...")
                        time.sleep(0.5)
                    if self.get_destination_account_balance() == this_epoch_destination:
                        raise AssertionError(
                            f"Source balance changed but destination didn't? {this_epoch_destination=} {transfer_epoch_destination=} {this_epoch_source=} {transfer_epoch_source=}"
                        )

                logging.info(f"Detected account balance change on change of epoch {this_epoch=} {transfer_epoch=}")
                actual_transfer_amount = this_epoch_destination - transfer_epoch_destination

                # cater for transfer in during current epoch
                if this_epoch_source > transfer_epoch_source:
                    logging.info(
                        f"Detected a transfer to source account {this_epoch=} {transfer_epoch=} - source "
                        f"balance increased from {transfer_epoch_source} to {this_epoch_source}, destination balance increased"
                        f" to {this_epoch_destination} from {transfer_epoch_destination}"
                    )

                    # need to work out the expected transfer amount - taking into account the topup in prev epoch
                    calc_source_balance = this_epoch_source
                    expected_transfer_amount = self.calculated_transfer_amount(
                        source_balance=calc_source_balance + actual_transfer_amount
                    )
                    logging.info(
                        f"Verifying recurring epoch {this_epoch=} {transfer_epoch=} "
                        f"{actual_transfer_amount=} == {expected_transfer_amount=}"
                    )
                    if not math.isclose(expected_transfer_amount, actual_transfer_amount):
                        raise AssertionError(
                            f"Failed to reconcile after transfer in during target epoch {transfer_epoch} {actual_transfer_amount=} {expected_transfer_amount=}"
                        )

                else:
                    logging.info(
                        f"Detected source account depleted {this_epoch=} {transfer_epoch=} - source balance"
                        f" decreased from {transfer_epoch_source} to {this_epoch_source}, destination balance increased"
                        f" to {this_epoch_destination} from {transfer_epoch_destination}"
                    )

                    expected_transfer_amount = self.calculated_transfer_amount(source_balance=transfer_epoch_source)
                    logging.info(
                        f"Verifying recurring epoch {this_epoch=} {transfer_epoch=} "
                        f"{actual_transfer_amount=} == {expected_transfer_amount=}"
                    )
                    if not transfer_epoch_source - actual_transfer_amount == this_epoch_source:
                        raise AssertionError(
                            f"Failed to reconcile decrease in source balance for target epoch {this_epoch=} {transfer_epoch=} {actual_transfer_amount=} {this_epoch_source=} {transfer_epoch_source=}"
                        )

                    if not math.isclose(expected_transfer_amount, actual_transfer_amount):
                        raise AssertionError(
                            f"Failed to reconcile after transfer in during target epoch {this_epoch=} {transfer_epoch=} {actual_transfer_amount=} {expected_transfer_amount=}"
                        )

                transfer_epoch_source = self.get_source_account_balance()
                transfer_epoch_destination = self.get_destination_account_balance()
                self.confirmed_transfer_total += actual_transfer_amount
                logging.info(f"Reconciled {this_epoch=} {transfer_epoch=} using {expected_transfer_amount=}")
                prev_epoch = this_epoch

            else:
                prev_epoch = this_epoch

        return


class Market(Proposal):
    """
    Class param notes

    triggering_ratio - 0.01 - enforce there being some supplied stake.  The supplied stake must be >= 1% of the target
    stake so if the LP gets cancelled, we'll never be able to leave auction, making issues in other tests quite easy to
    diagnose

    """

    _needs_validation_timestamp = False

    def __init__(
        self,
        context,
        proposer,
        assetId=None,
        rmod_ravp=0.001,
        rmodp_r=0.016,
        rmodp_sgm=1.5,
        rmodp_mu=0,
        price_mon_triggers=None,
        liq_mon_triggers=None,
        maturity=None,
        liqProv=None,
        product="Future",
        dec=5,
        pos_dec=5,
        ins_code="CRYPTO:VEGA CORE SYS TEST",
        ins_name="Futures System-Tests Market",
        ins_base="GBP",
        ins_quote="USD",
        rmod_tau=0.00011407711613050422,
        closeTimeOffset=PROPOSAL_BASE_TIME,
        enactTimeOffset=PROPOSAL_BASE_TIME + 1,  # Can make 0 after https://github.com/vegaprotocol/vega/issues/8477
        close_time=None,
        enact_time=None,
        time_window=10,
        scaling_factor=5,
        triggering_ratio=0.01,
        auction_extension=1,
        lp_price_range=1.0,
        lp_provider=None,
        quadratic_slippage_factor=0,
        linear_slippage_factor=0.01,
        submit_lp=True,
        oracle=None,
        rationale_title="Market Proposal",
        rationale_description=f"Proposal submitted to enact a new Market",
        parent_market_id=None,
        insurance_pool_fraction=None,
    ):
        super().__init__()
        self.submit_lp = submit_lp
        self.liq_prov_hash = None
        self.quadratic_slippage_factor = quadratic_slippage_factor
        self.linear_slippage_factor = linear_slippage_factor
        self.lp_price_range = lp_price_range
        self.liqProv = liqProv
        self.cmt_amnt = 0
        self.context = context
        self.closeTimeOffset = closeTimeOffset
        self.enactTimeOffset = enactTimeOffset
        self.close_time = close_time
        self.enact_time = enact_time
        self.assetId = assetId
        self.proposer = proposer
        self.lp_provider = lp_provider
        self.rmod_ravp = rmod_ravp
        self.rmodp_r = rmodp_r
        self.rmodp_sgm = rmodp_sgm
        self.rmodp_mu = rmodp_mu
        self.price_monitoring_triggers = price_mon_triggers
        self.liq_monitoring_triggers = liq_mon_triggers
        self.maturity = maturity
        self.oracle = oracle
        self.liq_prov = LiquidityProvider()

        # setup default oracle specs
        if self.oracle is None:
            oracle = Oracle(
                term_key_name="oracle.test.termination" + utils.stringRand(5),
                term_filter_condition="Equals",
                settle_key_name="oracle.test.settlement" + utils.stringRand(5),
                settle_filter_condition="GtThanEqual",
                settle_filter_value="0",
                settlement_number_decimal_places=dec,
                settle_wallet_id=proposer,
            )
            self.oracle = oracle

        self.ins_code = ins_code
        self.ins_name = ins_name
        self.ins_base = ins_base
        self.ins_quote = ins_quote
        self.product = product
        self.rmod_tau = rmod_tau
        self.dec = dec
        self.pos_dec = pos_dec
        if self.assetId is None:
            # Utility function grabs default asset from context, or creates if necessary.
            self.assetId = astsMod.create_asset(context)

        if self.liqProv is None:
            logging.info(f"Will build and supply default liqProv")
            self.liqProv = LiquidityProvider().build_liq_profile(self.assetId)
        else:
            # use custom liq profile whatever provided
            if self.liqProv != {}:
                logging.info(f"Custom liqProv supplied")
                lp_keys = ["assetId", "provider", "commitment", "fee", "buy_shape", "sell_shape"]

                # check structure supplied for unexpected keys
                if not all([key in lp_keys for key in self.liqProv]):
                    raise AssertionError(f"Custom liqprov structure incorrect - example {settings.example_liqprov()}")

                # pass supplied liq_prov therough liqprov formatter to format shapes
                # takes dict and list ->list[list]

                self.liqProv = self.liq_prov.build_liq_profile(
                    self.liqProv.get("assetId", self.assetId),
                    commitment=self.liqProv.get("commitment", None),
                    fee=self.liqProv.get("fee", None),
                    sell_shape=self.liqProv.get("sell_shape", None),
                    buy_shape=self.liqProv.get("buy_shape", None),
                )
            else:
                logging.info(f"No liq provision required for this proposal")

        if len(self.liqProv) > 0:
            self.cmt_amnt = self.liqProv.get("commitment")
            self.lpfee = self.liqProv.get("fee")
            self.lp_buys = self.liqProv.get("buy_shape")
            self.lp_sells = self.liqProv.get("sell_shape")

        if self.maturity is None:
            fmt = "%Y-%m-%dT%H:%M:%SZ"
            t = datetime.datetime.now() + datetime.timedelta(seconds=(86400 * 90))
            self.maturity = datetime.datetime.strftime(t, fmt)
        self.pmParams = define_price_monitoring_trigger(self.price_monitoring_triggers)

        if self.liq_monitoring_triggers is None:
            self.liq_monitoring_triggers = {
                "triggering_ratio": triggering_ratio,
                "scaling_factor": scaling_factor,
                "time_window": time_window,
                "auction_extension": auction_extension,
            }

        self.lmParams = define_liquidity_monitoring_params(self.liq_monitoring_triggers)
        self.tags = []
        self.tags.extend(["asset_class:fx/crypto", "product:futures"])
        if self.product == "Future":
            self.fut = create_future_product(
                self.context,
                self.assetId,
                self.ins_quote,
                settl_spec=oracle.settle_spec,
                term_spec=oracle.term_spec,
                binding_spec=oracle.binding_spec,
            )
        elif self.product == "Future_test":
            self.fut = create_future_product(
                self.context,
                None,
                self.ins_quote,
                settl_spec=oracle.settle_spec,
                term_spec=oracle.term_spec,
                binding_spec=oracle.binding_spec,
            )
        else:
            self.fut = None
        self.rationale_title = rationale_title
        self.rationale_description = rationale_description

        if parent_market_id is not None:
            self.parent_market_id = parent_market_id
            if insurance_pool_fraction is None:
                self.insurance_pool_fraction = 0.0
            else:
                self.insurance_pool_fraction = insurance_pool_fraction
        else:
            self.parent_market_id = None
            self.insurance_pool_fraction = None

    def propose(
        self,
        proposer,
        voter_profile=None,
        ref=None,
        vote_profile="Y",
        state="Enacted",
        confirm_vote=False,
        no_vote=False,
        wallet_exception_expected=False,
        proposal_exception_expected=False,
        vote_wallet_exception=None,
        vote_exception_expected=None,
        submit_only=False,
    ):
        self.proposer = proposer
        super().propose(
            proposer,
            voter_profile,
            ref,
            vote_profile,
            state,
            confirm_vote,
            no_vote,
            wallet_exception_expected,
            proposal_exception_expected,
            vote_wallet_exception,
            vote_exception_expected,
            submit_only,
        )
        if self.reqd_event_state not in ["STATE_DECLINED", "STATE_REJECTED"] and not self.spam_expected:
            if not self.exception and not self.wallet_exception:
                if not self.submit_only and self.submit_lp:
                    logging.info(f"Proposal Enacted - now submitting liquidity provision order")
                    # only submit liquidity if required state is not a rejection or decline
                    if self.cmt_amnt > 0:
                        self.submit_liquidity_provision()
                    return

    def generate_submission(self):
        successor = None

        if self.parent_market_id is not None:
            insurance_pool_fraction = ""
            if self.insurance_pool_fraction is not None:
                insurance_pool_fraction = str(self.insurance_pool_fraction)

            successor = gov.SuccessorConfiguration(
                parent_market_id=self.parent_market_id,
                insurance_pool_fraction=insurance_pool_fraction,
            )

        return cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                new_market=gov.NewMarket(
                    changes=gov.NewMarketConfiguration(
                        instrument=gov.InstrumentConfiguration(code=self.ins_code, name=self.ins_name, future=self.fut),
                        log_normal=mrkt.LogNormalRiskModel(
                            risk_aversion_parameter=self.rmod_ravp,
                            tau=self.rmod_tau,
                            params=mrkt.LogNormalModelParams(r=self.rmodp_r, sigma=self.rmodp_sgm, mu=self.rmodp_mu),
                        ),
                        decimal_places=self.dec,
                        position_decimal_places=self.pos_dec,
                        metadata=self.tags,
                        price_monitoring_parameters=self.pmParams,
                        lp_price_range=str(self.lp_price_range),
                        linear_slippage_factor=str(self.linear_slippage_factor),
                        quadratic_slippage_factor=str(self.quadratic_slippage_factor),
                        successor=successor,
                    ),
                ),
            ),
            rationale=gov.ProposalRationale(
                title=self.rationale_title,
                description=self.rationale_description,
            ),
        )

    def submit_liquidity_provision(self):
        logging.info(f"[{type(self).__name__.upper()}] submitting liquidity provision {self.id}")

        asset_name = next((key for key, value in self.context.items() if value == self.assetId))
        #
        # setup/topup lp_provider if provided
        #
        if self.lp_provider is not None:
            lp_provider = self.lp_provider
        else:
            lp_provider = self.proposer

        networkMod.top_up_asset_balance([lp_provider], asset=asset_name)

        liq_prov = self.liq_prov.ProvideLiquidity(
            context=self.context,
            marketId=self.id,
            trader=lp_provider,
            commitment=str(self.cmt_amnt),
            fee=self.lpfee,
            buyshape=self.lp_buys,
            sellshape=self.lp_sells,
            ref="default_market_lp",
            already_scaled=True,
        )
        try:
            self.liq_prov_hash = liq_prov["transactionHash"]
            assert (
                len(
                    utils.scan_events(
                        "BUS_EVENT_TYPE_LIQUIDITY_PROVISION",
                        marketId=self.id,
                        tx_hash=liq_prov["transactionHash"],
                        rows_reqd=1,
                    )
                )
                == 1
            )
        except KeyError:
            raise AssertionError(f"Liquidity Provision failed - no hash {liq_prov}")

    def reset_market(self, state_reqd):
        ordersMod.reset_market(self.context, self.id, state_reqd=state_reqd)


# Rename this later once we rename Market(Proposal) into MarketProposal(Propsal)
class BaseMarket:
    @classmethod
    def from_proposal(cls, proposal):
        """Returns a market from a proposal"""
        market = cls()
        market.proposal = proposal
        return market

    @property
    def id(self):
        return self.proposal.id


class BaseAssetProposal(Proposal):
    def __init__(
        self,
        context,
        closeTimeOffSec=PROPOSAL_BASE_TIME + 1,
        enactTimeOffSec=PROPOSAL_BASE_TIME + 1,
        validTimeOffSec=PROPOSAL_BASE_TIME + 1,
        name="test_asset",
        sym="TAS",
        ref=None,
        decimals=18,
        maxDeposit=100000000,
        quantum=None,
    ):
        super().__init__()
        self.context = context
        self.closeTimeOffset = closeTimeOffSec
        self.enactTimeOffset = enactTimeOffSec
        self.valTimeOffset = validTimeOffSec
        self.name = name
        self.sym = sym
        self.decimals = decimals
        if quantum is None:
            self.quantum = astsMod.scale_to_asset_decimal_places(override_asset_precision=decimals, amount=1)
        else:
            self.quantum = quantum
        # max deposit/mintable tokens base value is 1000 with no asset precision
        # increase this according to required asset precision
        self.maxDeposit = ("%.{0}f".format(self.decimals) % maxDeposit).replace(".", "")
        if ref is None:
            self.ref = utils.stringRand(10)
        else:
            self.ref = ref

    @property
    def builtin_asset(self):
        raise NotImplementedError("Must implement this function in subclass")

    def generate_submission(self):
        sub = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + self.closeTimeOffset,
                enactment_timestamp=calendar.timegm(time.gmtime()) + self.enactTimeOffset,
                validation_timestamp=calendar.timegm(time.gmtime()) + self.valTimeOffset,
                new_asset=gov.NewAsset(
                    changes=assets.AssetDetails(
                        name=self.name,
                        symbol=self.sym,
                        decimals=self.decimals,
                        quantum=str(self.quantum),
                    )
                ),
            ),
            rationale=gov.ProposalRationale(
                title=f"Asset Proposal: {self.name}",
                description="New asset",
            ),
        )
        sub.reference = self.ref
        return sub


class BuiltinAssetProposal(BaseAssetProposal):
    """
    Class which assists with the creation of a built-in asset in vega.
    """

    @property
    def builtin_asset(self):
        return True

    def generate_submission(self):
        sub = super().generate_submission()
        sub.terms.new_asset.changes.builtin_asset.max_faucet_amount_mint = self.maxDeposit
        return sub


class AssetProposal(BuiltinAssetProposal):
    """Default asset for testing is a built-in asset."""

    pass


class ERC20AssetProposal(BaseAssetProposal):
    """
    Class which assists with the creation of an ERC20 Asset in both ganache and vega network.
    """

    def __init__(
        self,
        *args,
        contract_address=None,  # None if token is not yet deployed.
        lifetime_limit=None,
        withdraw_threshold=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.contract_address = contract_address
        self.lifetime_limit = lifetime_limit
        self.withdraw_threshold = withdraw_threshold

    @property
    def builtin_asset(self):
        return False

    def generate_submission(self):
        sub = super().generate_submission()
        sub.terms.new_asset.changes.erc20.contract_address = self.contract_address
        if self.lifetime_limit:
            sub.terms.new_asset.changes.erc20.lifetime_limit = str(self.lifetime_limit)
        if self.withdraw_threshold:
            sub.terms.new_asset.changes.erc20.withdraw_threshold = str(self.withdraw_threshold)
        return sub


class BaseAssetUpdateProposal(BaseAssetProposal):
    """Override Asset Proposal to do an asset update instead"""

    _needs_validation_timestamp = False

    def __init__(
        self,
        *args,
        lifetime_limit=None,
        withdraw_threshold=None,
        vega_asset_id=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.lifetime_limit = lifetime_limit
        self.withdraw_threshold = withdraw_threshold
        self._vega_asset_id = vega_asset_id

    def generate_submission(self):
        """Generates an update proposal for the asset object, replacing the proposal used to create the asset"""
        sub = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + self.closeTimeOffset,
                enactment_timestamp=calendar.timegm(time.gmtime()) + self.enactTimeOffset,
                update_asset=gov.UpdateAsset(
                    changes=assets.AssetDetailsUpdate(
                        quantum=str(self.quantum),
                    ),
                    asset_id=self.vega_asset_id,
                ),
            ),
            rationale=gov.ProposalRationale(
                title=f"Update asset: {self.vega_asset_id}",
                description="Update asset",
            ),
        )
        sub.reference = self.ref
        return sub


class BuiltinAssetUpdateProposal(BaseAssetUpdateProposal):
    """
    Class which assists with the update of a built-in asset in vega.
    """

    @property
    def builtin_asset(self):
        return True

    def generate_submission(self):
        sub = super().generate_submission()
        sub.terms.update_asset.changes.builtin_asset.max_faucet_amount_mint = self.maxDeposit
        return sub


class AssetUpdateProposal(BuiltinAssetUpdateProposal):
    """Default asset for testing is a built-in asset."""

    pass


class ERC20AssetUpdateProposal(BaseAssetUpdateProposal):
    """
    Class which assists with the update of an ERC20 Asset in both ganache and vega network.
    """

    def __init__(
        self,
        *args,
        contract_address=None,
        vega_asset_id=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.contract_address = contract_address
        self.vega_asset_id = vega_asset_id

    @property
    def builtin_asset(self):
        return False

    def generate_submission(self):
        sub = super().generate_submission()
        if self.lifetime_limit:
            sub.terms.update_asset.changes.erc20.lifetime_limit = str(self.lifetime_limit)
        if self.withdraw_threshold:
            sub.terms.update_asset.changes.erc20.withdraw_threshold = str(self.withdraw_threshold)
        return sub


################ Asset Classes


class BaseAsset:
    def __init__(
        self,
        closeTimeOffSec=PROPOSAL_BASE_TIME + 1,
        enactTimeOffSec=PROPOSAL_BASE_TIME + 1,
        validTimeOffSec=PROPOSAL_BASE_TIME,
        name="test_asset",
        sym="TAS",
        ref=None,
        decimals=18,
        maxDeposit=100000000,
        quantum=None,
    ):
        super().__init__()
        self.closeTimeOffset = closeTimeOffSec
        self.enactTimeOffset = enactTimeOffSec
        self.valTimeOffset = validTimeOffSec
        self.name = name
        self.sym = sym
        self.decimals = decimals
        if quantum is None:
            if type(decimals) == int and decimals > 0:
                self.quantum = astsMod.scale_to_asset_decimal_places(override_asset_precision=decimals, amount=1)
            else:
                self.quantum = 1
        else:
            self.quantum = quantum
        self._vega_asset_id = None
        self.current_proposal = None
        # max deposit/mintable tokens base value is 1000 with no asset precision
        # increase this according to required asset precision
        self.maxDeposit = maxDeposit
        if ref is None:
            self.ref = utils.stringRand(10)
        else:
            self.ref = ref

    @property
    def builtin_asset(self):
        raise NotImplementedError("Must implement this function in subclass")

    @property
    def id(self):
        return self.vega_asset_id

    @property
    def vega_asset_id(self):
        if self._vega_asset_id is not None:
            return self._vega_asset_id
        elif self.current_proposal is not None:
            logging.info(f"Vega asset id is: {self.current_proposal.id}")
            self._vega_asset_id = self.current_proposal.id
            return self._vega_asset_id
        raise Exception("Asset ID not set. You must either set it, or propose the asset in vega if a new asset.")

    def propose(self, *args, **kwargs):
        self.current_proposal = BuiltinAssetProposal(
            context=settings.get_context(),
            closeTimeOffSec=self.closeTimeOffset,
            enactTimeOffSec=self.enactTimeOffset,
            validTimeOffSec=self.valTimeOffset,
            name=self.name,
            sym=self.sym,
            ref=self.ref,
            decimals=self.decimals,
            maxDeposit=self.maxDeposit,
            quantum=self.quantum,
        )
        self.current_proposal.reference = self.ref
        self.current_proposal.propose(*args, **kwargs)

    def update_propose(self, *args, **kwargs):
        """
        Makes an update proposal on the current asset using the values set on the current asset Once the proposal
        succeeds, it is necessary to update the bridge contract (such as by calling set_asset_limits() .
        """
        raise NotImplementedError("Need to implement to test for internal assets")


class BuiltinAsset(BaseAsset):
    """
    Class which assists with the creation of a built-in asset in vega.
    """

    @property
    def builtin_asset(self):
        return True


class Asset(BuiltinAsset):
    """Default asset for testing is a built-in asset."""

    pass


class ERC20Asset(BaseAsset):
    """
    Class which assists with the creation of an ERC20 Asset in both ganache and vega network.
    """

    def __init__(
        self,
        *args,
        faucet_amount=1000000000000000000,
        totalSupply=100000000000,
        contract_address=None,  # None if token is not yet deployed.
        lifetime_limit=None,
        withdraw_threshold=None,
        vega_asset_id=None,
        context_name=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.faucet_amount = faucet_amount
        self.totalSupply = totalSupply
        self.contract_address = contract_address
        self.lifetime_limit = lifetime_limit
        self.withdraw_threshold = withdraw_threshold
        self._vega_asset_id = vega_asset_id
        if context_name is None:
            context_name = "ERC20Asset_" + utils.stringRand(6)
        self.context_name = context_name
        if self.contract_address:
            self.token = Token(erc20_token=self.sym, contract_address=contract_address)
            asset = astsMod.get_asset_by_id(vega_asset_id)
            # We were given the address for a token vega already knows about, load details.
            if asset:
                logging.info(f"Retrieving token details from vega.")
                self.lifetime_limit = asset["details"]["erc20"]["lifetimeLimit"]
                self.withdraw_threshold = asset["details"]["erc20"]["withdrawThreshold"]
                self.name = asset["details"]["name"]
                self.sym = asset["details"]["symbol"]
                self.decimals = asset["details"]["decimals"]
                self.quantum = asset["details"]["quantum"]
                settings.get_context()[self.context_name] = self.vega_asset_id

    @property
    def builtin_asset(self):
        return False

    def deploy_contract(self):
        """Deploys the ERC20 contract by calling Vega Capsule with appropriate parameters."""
        assert (
            not self.contract_address
        ), "Contract address supplied or already made. Does deploying a new contract make sense?"
        token, tx_receipt = networkMod.register_new_token_to_ethereum(
            name=self.name,
            symbol=self.sym,
            decimals=self.decimals,
            total_supply=self.totalSupply,
            faucet_amount=self.faucet_amount,
        )
        self.token = Token(erc20_token=self.name, contract_instance=token)
        self.deployer_eth = get_w3().eth.accounts[0]
        self.contract_address = tx_receipt.contractAddress

    def list_asset(self):
        """
        List the asset on the bridge contract, collecting the bundle from vega first.
        """
        bundle, nonce = self.wait_for_signature_bundle()
        bridge = ERC20Bridge()
        bridge.list_asset(
            asset_source=self.contract_address,
            vega_asset_id=self.vega_asset_id,
            lifetime_limit=self.lifetime_limit,
            withdraw_threshold=self.withdraw_threshold,
            signature_bundle=bundle,
            nonce=nonce,
        )

        # Use non-caching API call to all assets due to https://github.com/vegaprotocol/data-node/issues/768
        # TODO: When fixed, revert to single API call. Will clean up test code.
        # status = astsMod.get_asset_by_id(self.vega_asset_id)["status"]
        assets = astsMod.get_api_assets()["assets"]
        if len([a for a in assets if a["id"] == self.vega_asset_id]) > 0:
            status = [a for a in assets if a["id"] == self.vega_asset_id][0]["status"]
        expected_status = "STATUS_ENABLED"
        now = time.time()
        while time.time() <= now + 40 and status != expected_status:
            if status == expected_status:
                break
            time.sleep(0.2)
            # status = astsMod.get_asset_by_id(self.vega_asset_id)["status"]
            assets = astsMod.get_api_assets()["assets"]
            if len([a for a in assets if a["id"] == self.vega_asset_id]) > 0:
                status = [a for a in assets if a["id"] == self.vega_asset_id][0]["status"]

        assert status == expected_status

    def set_asset_limits(self):
        """
        Sets the asset limits on the smart contract (i.e: Updates an asset after an update asset proposal in vega).
        """
        bundle, nonce = self.wait_for_signature_bundle(update=True)
        bridge = ERC20Bridge()
        bridge.set_asset_limits(
            asset_source=self.contract_address,
            lifetime_limit=self.lifetime_limit,
            withdraw_threshold=self.withdraw_threshold,
            signature_bundle=bundle,
            nonce=nonce,
        )

        # Use non-caching API call to all assets due to https://github.com/vegaprotocol/data-node/issues/768
        # TODO: When fixed, revert to single API call. Will clean up test code.
        # status = astsMod.get_asset_by_id(self.vega_asset_id)["status"]
        expected_status = "STATUS_ENABLED"
        assets = astsMod.get_api_assets()["assets"]

        def asset_correct(asset):
            logging.info(
                f"Expecting lifetimelimit {self.lifetime_limit} and withdrawThreshold {self.withdraw_threshold}. Found: {asset['details']['erc20']}"
            )
            return (
                asset["details"]["erc20"]["lifetimeLimit"] == str(self.lifetime_limit)
                and asset["details"]["erc20"]["withdrawThreshold"] == str(self.withdraw_threshold)
                and asset["status"] == expected_status
            )

        if len([a for a in assets if a["id"] == self.vega_asset_id]) > 0:
            updated = asset_correct([a for a in assets if a["id"] == self.vega_asset_id][0])
        now = time.time()
        while time.time() <= now + 40 and not updated:
            time.sleep(0.2)
            # status = astsMod.get_asset_by_id(self.vega_asset_id)["status"]
            assets = astsMod.get_api_assets()["assets"]
            if len([a for a in assets if a["id"] == self.vega_asset_id]) > 0:
                updated = asset_correct([a for a in assets if a["id"] == self.vega_asset_id][0])

        assert updated, f"Asset limits not updated: {[a for a in assets if a['id'] == self.vega_asset_id][0]}"

    def wait_for_signature_bundle(self, update=False):
        """
        Retrieves the signature bundle to list or update the asset on the smart contract.
        """
        if not update:
            # Create/list asset
            sig_call = networkMod.get_list_asset_bundle
        else:
            # Update asset
            sig_call = networkMod.get_set_asset_limit_bundle
        # Signature bundle may be empty until data node catches up with core
        timeout = 5
        now = time.time()
        result = None
        num_nodes = len(networkMod.get_node_details())
        expected_sig_length = 130 * num_nodes + 2
        while time.time() <= now + timeout:
            result = sig_call(self.current_proposal.id)
            assert "signatures" in result
            if len(result["signatures"]) == 0:
                sigs_returned = 0
            else:
                sigs_returned = (len(result["signatures"]) - 2) / 130
            assert int(sigs_returned) == sigs_returned, f"Weird data returned for signature: {result}"
            if len(result["signatures"]) <= 2:
                logging.info(f"Waiting for valid signature bundle in data node.")
                time.sleep(0.2)
            elif sigs_returned < num_nodes:
                logging.info(f"Waiting for signatures from all nodes. Currently have: {sigs_returned} / {num_nodes}")
                time.sleep(0.2)
            elif sigs_returned > num_nodes:
                raise Exception(f"Too many signatures returned: {result}")
            else:
                break
        bundle = result["signatures"]
        nonce = result["nonce"]
        assert len(bundle) > 2, f"Bad list asset bundle: {result}"
        return bundle, nonce

    def deposit_asset(self, vega_pubkey, amount, from_eth_acc=None, add_precision=True, eth_index=0):
        """
        Makes an ERC20 deposit to the asset bridge, for the supplied vega wallet, from the supplied eth account (or
        the account used to deploy the contract if not specified). By default, adds decimal precision to listed amount.
        """
        if from_eth_acc is None:
            from_eth_acc = get_w3().eth.accounts[
                eth_index
            ]  # Account we deploy the contract with by default, which is given tokens
        if add_precision:
            amount = astsMod.scale_to_asset_decimal_places(asset=self.vega_asset_id, amount=amount)
        logging.info(
            f"Depositing {amount} of asset {self.vega_asset_id} to vega wallet: {vega_pubkey} from eth account: {from_eth_acc}"
        )
        trader = utils.inverse_trader_lookup(get_context(), pubkey=vega_pubkey)
        balance_before = accountsMod.get_balances([trader], asset=self.vega_asset_id)[0]
        logging.info(f"Trader starting balance for asset {self.vega_asset_id}: {balance_before}")
        bridge = ERC20Bridge()
        bridge.erc20_deposit_workflow(
            self.token,
            wallet_public_key=vega_pubkey,
            test_eth_account=from_eth_acc,
            no_of_tokens_to_mint_override=amount,
        )
        accountsMod.check_account_balances([trader], [balance_before], diff=[amount], wait=60, asset=self.vega_asset_id)

    def withdraw_asset(
        self,
        from_vega_wallet,
        amount=None,
        to_eth_acc=None,
        add_precision=True,
        withdraw_retry=False,
        expected_status="STATUS_FINALIZED",
    ):
        """
        Makes an ERC20 withdrawal via the asset bridge, from the supplied vega wallet, to the supplied eth account (or
        the account used to deploy the contract if not specified). By default adds decimal precision to listed amount.
        """

        # if no amount supplied then use the minimum withdrawal amount from NP
        if amount is None:
            asset_quantum = int(astsMod.get_asset_by_id(asset=self.vega_asset_id)["details"]["quantum"])
            get_quantum_multiple = networkMod.get_network_param(key="spam.protection.minimumWithdrawalQuantumMultiple")
            amount = int(get_quantum_multiple.network_parameter.value) * asset_quantum
            add_precision = False
            logging.info(f"erc20 asset withdrawal - no amount supplied will use spam minimum {amount}")

        if to_eth_acc is None:
            to_eth_acc = get_w3().eth.accounts[
                0
            ]  # Account we deploy the contract with by default, which is given tokens.
        logging.info(
            f"Withdrawing {amount} of asset {self.vega_asset_id} from vega wallet: {from_vega_wallet} to eth account: {to_eth_acc}"
        )
        if add_precision:
            amount = astsMod.scale_to_asset_decimal_places(asset=self.vega_asset_id, amount=amount)
        trader = utils.inverse_trader_lookup(get_context(), pubkey=from_vega_wallet)

        balance_before = accountsMod.get_balances([trader], asset=self.vega_asset_id)[0]
        logging.info(f"Trader starting balance for asset {self.vega_asset_id}: {balance_before}")
        bridge = ERC20Bridge()
        withdrawal_logs = bridge.erc20_withdrawals(
            get_context(),
            self.token,
            trader=trader,
            trader_eth=to_eth_acc,
            amount=amount,
            already_scaled=True,
            expected_status=expected_status,
            withdraw_retry=withdraw_retry,
        )
        if expected_status != "STATUS_FINALIZED":
            assert expected_status in withdrawal_logs
            return withdrawal_logs

        accountsMod.check_account_balances(
            [trader], [balance_before], diff=[-amount], wait=60, asset=self.vega_asset_id
        )
        return withdrawal_logs

    def propose(self, *args, **kwargs):
        self.current_proposal = ERC20AssetProposal(
            get_context(),
            closeTimeOffSec=kwargs.get("closeTimeOffSec", self.closeTimeOffset),
            enactTimeOffSec=kwargs.get("enactTimeOffSec", self.enactTimeOffset),
            validTimeOffSec=kwargs.get("validTimeOffSec", self.valTimeOffset),
            name=self.name,
            sym=self.sym,
            ref=self.ref,
            decimals=self.decimals,
            maxDeposit=self.maxDeposit,
            quantum=self.quantum,
            withdraw_threshold=self.withdraw_threshold,
            lifetime_limit=self.lifetime_limit,
            contract_address=self.contract_address,
        )
        self.current_proposal.propose(*args, **kwargs)
        # Proposing the asset is the point at which we get a vega asset ID.
        # Update context object so that it can check stakeholder balances etc... in test utility functions.
        settings.get_context()[self.context_name] = self.vega_asset_id

    def update_propose(self, *args, **kwargs):
        # First set up the new proposal
        self.current_proposal = ERC20AssetUpdateProposal(
            context=get_context(),
            closeTimeOffSec=self.closeTimeOffset,
            enactTimeOffSec=self.enactTimeOffset,
            validTimeOffSec=self.valTimeOffset,
            name=self.name,
            sym=self.sym,
            ref=self.ref,
            withdraw_threshold=self.withdraw_threshold,
            lifetime_limit=self.lifetime_limit,
            contract_address=self.contract_address,
            vega_asset_id=self.vega_asset_id,
        )
        # Now call propose.
        self.current_proposal.propose(*args, **kwargs)


def SubmitVoteForProposal(context, voter_profile, propID, vote_profile=None, vote_closure_time=0, confirm_vote=False):
    if vote_profile is None:
        vote_profile = ["Y"]
    else:
        vote_profile = [vote_profile] if type(vote_profile) != list else vote_profile
    assert len(voter_profile) > 0, f"voter_profile is empty, expecting list of context references of stakeholders"
    voter_profile = [voter_profile] if type(voter_profile) != list else voter_profile
    assert len(voter_profile) == len(
        vote_profile
    ), f"Supplied different length voter profile and vote profile, voters: {len(voter_profile)}, votes: {len(vote_profile)}"
    for idx, vote in enumerate(vote_profile):
        if vote.lower() == "y":
            vote_num = proposalVoteDict.get("Yes")["Val"]
        elif vote.lower() == "n":
            vote_num = proposalVoteDict.get("No")["Val"]
        else:
            vote_num = proposalVoteDict.get("Unspecified")["Val"]

        voter = voter_profile[idx]
        submission = cmd.VoteSubmission(value=vote_num, proposal_id=propID)
        req = {"voteSubmission": MessageToDict(submission, including_default_value_fields=True)}
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, voter, req)
        pubkey = context["pubkeys"][voter]
        logging.info(f"Submitted vote {vote} pubkey {pubkey} prop {propID} voter {voter}")
        if not "txHash" in wallet_response:
            return wallet_response
        if not confirm_vote:
            continue
        vote_search = [v["Name"] for v in proposalVoteDict.values() if v["Val"] == vote_num][0]
        allow_time_for_block_to_return = 4

        # If vote closure time isn't set, assume essentially no timeout. (Still allow for networkMod & data node update).
        if vote_closure_time == 0:
            tmout = time.time() + allow_time_for_block_to_return
        else:
            tmout = vote_closure_time + allow_time_for_block_to_return

        vstrm = utils.scan_events(
            busEventTypeDict.get("Vote")["Name"], search_list=[vote_search], tmout=tmout, prop=propID, rows_reqd=1
        )
        assert len(vstrm) > 0, f"Unable to locate vote {propID} {vote_search}"
        logging.info(f"Found proposal voter {voter} vote on event stream {propID} {vote_search}")
    return True


def UpdateNetworkParam(
    context,
    proposer,
    voter,
    closeTimeOffset=12,
    enactTimeOffset=13,
    valTimeOffset=0,
    voteVal="Y",
    state="Enacted",
    keyChange=None,
    valChange=None,
):
    party = context["pubkeys"][proposer]
    voter = [voter] if not type(voter) == list else voter
    prop_retry = 0
    while prop_retry <= max_prop_retry:
        prop_retry += 1

        now = time.time()
        vote_closure_time = now + closeTimeOffset
        enactment_time = now + enactTimeOffset
        ref = utils.stringRand(15)

        logging.info(
            f"PROPOSING NETWORK PARAM CHANGE Party {party} {ref} at state {utils.propstate(state)} - retry {prop_retry}"
        )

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

        ebus = utils.scan_events(
            busEventTypeDict.get("Proposal")["Name"],
            search_list=[],
            tmout=vote_closure_time,
            ref=ref,
            state="STATE_OPEN",
        )

        if len(ebus) == 0:
            continue
        else:
            prop_id = json.loads(ebus[0])["proposal"].get("id")
            logging.info(f"Proposal Id = {prop_id}")

        if prop_id is None:
            return None

        if state == "Rejected" or state == "Open" or voter is None:
            return prop_id

        logging.info(f"time left to find vote {vote_closure_time - time.time()}")
        found_vote = SubmitVoteForProposal(
            voter_profile=voter,
            propID=prop_id,
            vote_profile=voteVal,
            context=context,
            vote_closure_time=int(vote_closure_time),
        )

        if found_vote:
            # wait extended as delay between passed and enacted
            ebus = utils.scan_events(
                busEventTypeDict.get("Proposal")["Name"],
                search_list=[],
                tmout=enactment_time + 10,
                ref=ref,
                state=utils.proposalStateDict[state].get("Name"),
            )
            if len(ebus) == 0:
                continue
            else:
                assert len(ebus) == 1, f"Unable to continue with proposal without one event"
            prop_id = json.loads(ebus[0])["proposal"].get("id")
            logging.info("Found {} Asset: {}".format(state, prop_id))
            return prop_id
    assert False, f"Unable to process proposal trx after {max_prop_retry} retries"


class Oracle:
    def __init__(
        self,
        term_wallet_id: str = None,
        term_public_key: str = None,
        term_data_source_spec_type: str = None,
        term_key_name: str = "vegaprotocol.builtin.timestamp",
        term_filter_condition: str = "Equals",
        term_filter_key_type="Integer",
        term_filter_value=True,
        settle_wallet_id: str = None,
        settle_public_key: str = None,
        settle_data_source_spec_type: str = "external",
        settle_filter_condition="GtThanEqual",
        settle_filter_key_type="Integer",
        settle_filter_value="0",
        settle_key_name: str = None,
        settlement_number_decimal_places: int = 3,
        open_oracle_keys: list = [],
        settlement_filters=None,
    ):
        self.exception_expected = None
        self.error = None
        self.source = None
        self.message = None
        self.term_wallet_id = term_wallet_id
        self.term_public_key = term_public_key
        self.term_data_source_spec_type = term_data_source_spec_type
        self.term_key_name = term_key_name
        self.term_filter_key_type = term_filter_key_type
        self.term_filter_condition = term_filter_condition
        self.term_filter_value = term_filter_value
        self.settle_data_source_spec_type = settle_data_source_spec_type
        self.settle_wallet_id = settle_wallet_id
        self.settle_public_key = settle_public_key
        if settle_key_name is None:
            # ensure key_name is unique for oracle object
            self.settle_key_name = "prices.BTC.value" + utils.stringRand(5)
        else:
            self.settle_key_name = settle_key_name
        self.settle_filter_value = settle_filter_value
        self.settle_filter_condition = settle_filter_condition
        self.settle_filter_key_type = settle_filter_key_type
        self.settlement_number_decimal_places = settlement_number_decimal_places
        self.open_oracle_keys = open_oracle_keys
        self.settlement_filters = settlement_filters
        self.context = settings.context

        # general oracle assignemnt rules below

        """
        *Termination*

        internal
        key_name="vegaprotocol.builtin.timestamp"
        filter_key_type="Timestamp"

        external
        key_name=can be anything (including "vegaprotocol.builtin.timestamp")
        filter_key_type=Boolean/Timestamp
        filter_value=True/False/Some timestamp
        eth-key/signer=must be supplied

        open_oracle
        key_name=can be anything (including "vegaprotocol.builtin.timestamp")
        filter_key_type=Boolean/Timestamp
        filter_value=True/False/Some timestamp
        ethererum_key=must be supplied

        *Settlement*

        external
        key_name=can be anything
        filter_key_type=Boolean/Integer
        filter_value=True/False/Some integer
        eth-key/signer=must be supplied

        open_oracle
        key_name=can be anything
        filter_key_type=Boolean/Integer/Timestamp
        filter_value=True/False/Some Integer/Some timestamp
        ethererum_key=must be supplied
        """

        self.assign_signers()
        self.set_data_source_spec()
        self.set_term_filter_types()
        if not self.settlement_filters:
            self.set_source_specs()
            self.binding_settle_key_name = self.settle_key_name
        else:
            # list of settlement filters supplied - have to be unique
            # binding key name to always be first key_name (core will store all filters)
            key_names = [filter[0] for filter in self.settlement_filters]
            if len(key_names) == len(set(key_names)):
                self.binding_settle_key_name = key_names[0]
            else:
                raise AssertionError(f"Filter key names must be unique {filter=}")

        # self.assign_term_attributes()
        self.settle_spec = self.create_datasource_settlement_spec()
        self.term_spec = self.create_datasource_termination_spec()
        self.binding_spec = mrkt.DataSourceSpecToFutureBinding(
            settlement_data_property=self.binding_settle_key_name, trading_termination_property=self.term_key_name
        )

    def set_source_specs(self):
        # Establish spec source types
        assert self.term_data_source_spec_type in ["internal", "external", "open"]
        assert self.settle_data_source_spec_type in ["internal", "external", "open"]
        if self.term_data_source_spec_type is None:
            if self.term_key_name == "vegaprotocol.builtin.timestamp":
                self.term_data_source_spec_type = "internal"
            elif len(self.open_oracle_keys) > 0:
                self.term_data_source_spec_type = "open"
            else:
                self.term_data_source_spec_type = "external"

        if self.settle_data_source_spec_type is None:
            if len(self.open_oracle_keys) > 0:
                self.settle_data_source_spec_type = "open"
            else:
                self.settle_data_source_spec_type = "external"

    def set_data_source_spec(self):
        if self.term_key_name != "vegaprotocol.builtin.timestamp" and self.term_data_source_spec_type is None:
            self.term_data_source_spec_type = "external"

    def set_term_filter_types(self):
        # set filter tyoe based on other attributes if not supplied
        if self.term_data_source_spec_type == "internal":
            self.term_filter_key_type = "Timestamp"
        elif self.term_data_source_spec_type == "external":
            if self.term_filter_value is None:
                # default boolean True for external unsupplied value
                self.term_filter_value = True
            if type(self.term_filter_value) == bool:
                self.term_filter_key_type = "Boolean"
            elif type(self.term_filter_value) in [int, str]:
                self.term_filter_key_type = "Timestamp"
        elif self.term_data_source_spec_type == "open":
            if type(self.term_filter_value) == bool:
                self.term_filter_key_type = "Boolean"
            elif type(self.term_filter_value) in [int, str]:
                self.term_filter_key_type = "Timestamp"

        if self.term_filter_value is None:
            raise AssertionError(
                f"Oracle spec failed - term_filter_value needs an assigned value {self.term_data_source_spec_type=}"
            )

    def create_datasource_settlement_spec(self):
        # create signed spec for settlements
        # handle single filter and multiple filters

        if self.settlement_filters is not None:
            fltrs = []
            for each_filter in self.settlement_filters:
                key_name, key_type, condition, value = each_filter
                try:
                    cond = spec.Condition(value=value, operator=oracleCondOper.get(condition)["Val"])
                except TypeError:
                    raise AssertionError(f"Supplied condition {condition} cannot be converted for spec")
                fltr = spec.Filter(
                    key=spec.PropertyKey(number_decimal_places=self.settlement_number_decimal_places), conditions=[cond]
                )
                fltr.key.name = key_name
                fltr.key.type = oraclePropKeyType.get(key_type)["Val"]
                fltrs.append(fltr)
        else:
            cond = spec.Condition(
                value=str(self.settle_filter_value), operator=oracleCondOper.get(self.settle_filter_condition)["Val"]
            )
            fltr = spec.Filter(key=spec.PropertyKey(), conditions=[cond])
            fltr.key.name = self.settle_key_name
            fltr.key.type = oraclePropKeyType.get(self.settle_filter_key_type)["Val"]
            fltr.key.number_decimal_places = int(self.settlement_number_decimal_places)
            fltrs = [fltr]

        data_source_spec_config = self.build_signers_for_data_source_spec(
            self.settle_public_key, fltrs, self.open_oracle_keys
        )
        external_source_config = data_source.DataSourceDefinitionExternal(oracle=data_source_spec_config)
        dsrcSpecForSettlementData = data_source.DataSourceDefinition(external=external_source_config)
        return dsrcSpecForSettlementData

    def create_datasource_termination_spec(self):
        try:
            condition = oracleCondOper.get(self.term_filter_condition)["Val"]
        except TypeError:
            raise AssertionError(f"Failed to convert termination condition - is {self.term_filter_condition} valid?")

        cond2 = spec.Condition(value=str(self.term_filter_value), operator=condition)
        fltr = spec.Filter(key=spec.PropertyKey(), conditions=[cond2])
        fltr.key.name = self.term_key_name
        fltr.key.type = oraclePropKeyType.get(self.term_filter_key_type)["Val"]
        fltrs = [fltr]

        if self.term_data_source_spec_type == "internal":
            data_source_spec_config = self.build_signers_for_data_source_spec_internal(fltrs)
            tt = data_source.DataSourceSpecConfigurationTime(conditions=[cond2])
            internal_source_config = data_source.DataSourceDefinitionInternal(time=tt)
            orclSpecForTradingTermination = data_source.DataSourceDefinition(internal=internal_source_config)
        elif self.term_data_source_spec_type in ["external", "open"]:
            data_source_spec_config = self.build_signers_for_data_source_spec(
                self.term_public_key, fltrs, self.open_oracle_keys
            )
            external_source_config = data_source.DataSourceDefinitionExternal(oracle=data_source_spec_config)
            orclSpecForTradingTermination = data_source.DataSourceDefinition(external=external_source_config)
        else:
            assert f"unknown data source type {self.term_data_source_spec_type}"
        return orclSpecForTradingTermination

    def build_signers_for_data_source_spec_internal(self, fltrs):
        data_source_spec_config = data_source.DataSourceSpecConfiguration(filters=fltrs)
        return data_source_spec_config

    def build_signers_for_data_source_spec(self, pubkey, fltrs, open_oracle_keys=[]):
        pubkeys = []

        if not isinstance(pubkey, list):
            pubkeys.append(pubkey)
        # handle multiple oracle pk signers
        else:
            for each in pubkey:
                pubkeys.append(each)
        signers_pk = [data.Signer(pub_key=data.PubKey(key=pubkey)) for pubkey in pubkeys]
        signers_eth = [data.Signer(eth_address=data.ETHAddress(address=eth)) for eth in open_oracle_keys]
        data_source_spec_config = data_source.DataSourceSpecConfiguration(
            signers=signers_pk + signers_eth, filters=fltrs
        )
        return data_source_spec_config

    def assign_signers(self):
        # convert wallets to public keys if keys not supplied
        # can term and settle on diff keys

        self.settle_public_key = self.settle_public_key or self.term_public_key
        self.term_public_key = self.term_public_key or self.settle_public_key
        self.settle_wallet_id = self.settle_wallet_id or self.term_wallet_id
        self.term_wallet_id = self.term_wallet_id or self.settle_wallet_id

        if self.settle_public_key is None:
            assert self.settle_wallet_id is not None, f"Settle Wallet ID is not supplied"
            if type(self.settle_wallet_id) == list:
                pubkeys = [utils.trader_lookup(wallet) for wallet in self.settle_wallet_id]
                self.settle_public_key = pubkeys
            else:
                self.settle_public_key = utils.trader_lookup(self.settle_wallet_id)
        else:
            # iterate over supplied keys to get walletIds
            if type(self.settle_public_key) == list:
                wallets = [utils.inverse_trader_lookup(self.context, key) for key in self.settle_public_key]
                self.settle_wallet_id = wallets

        if self.term_public_key is None:
            assert self.term_wallet_id is not None, f"Term Wallet ID is not supplied"
            if type(self.term_wallet_id) == list:
                pubkeys = [utils.trader_lookup(wallet) for wallet in self.term_wallet_id]
                self.term_public_key = pubkeys
            else:
                self.term_public_key = utils.trader_lookup(self.term_wallet_id)
        else:
            # iterate over supplied keys to get walletIds
            if type(self.term_public_key) == list:
                wallets = [utils.inverse_trader_lookup(self.context, key) for key in self.term_public_key]
                self.term_wallet_id = wallets

    def assign_term_attributes(self):
        if self.term_filter_condition == True:
            assert (
                self.term_data_source_spec_type == "external"
            ), f"Boolean conditons are only applicable for external termination data sources"

        if self.term_key_name == "vegaprotocol.builtin.timestamp":
            self.term_data_source_spec_type = "internal"
        else:
            self.term_data_source_spec_type = "external"

        if self.term_data_source_spec_type == "internal":
            if self.term_filter_value is None:
                self.term_filter_value = "True"
                self.term_filter_condition = "Equals"
                self.term_filter_key_type = "Boolean"

        elif self.term_data_source_spec_type == "external":
            if self.term_public_key is None:
                self.term_public_key = utils.trader_lookup(self.term_wallet_id)
            else:
                assert self.term_public_key is not None
            self.term_key_name = "trading.termination" if self.term_key_name is None else self.term_key_name

            if self.term_key_name == "vegaprotocol.builtin.timestamp":
                if self.term_filter_value is None:
                    self.term_filter_value = "True"
                    self.term_filter_condition = "Equals"
                    self.term_filter_key_type = "Boolean"
            else:
                # test submits unique spec type so check value to determine filter key type
                if type(self.term_filter_value) == bool:
                    self.term_filter_key_type = "Boolean"
                else:
                    # could be price or timestamp - check conversion works
                    try:
                        float(self.term_filter_value)
                    except ValueError:
                        raise AssertionError(
                            f"Supplied value {self.term_filter_value} assumed numeric and cannot be converted to a float"
                        )
                    self.term_filter_key_type = "Integer"
        else:
            assert f"unknown data source type {self.term_data_source_spec_type}"

    def send_message(
        self,
        message: dict,
        pubkey: str = None,
        source=settings.ORACLE_SOURCE_JSON,
        exception_expected=False,
        error=None,
    ):
        """
        Source is parametrized, to allow for different oracle sources in the future (open oracle, coinbase, etc)
        """

        # if pubkey not supplied use settlement then term attributes to derive wallet_id
        if not pubkey:
            if self.settle_public_key is not None:
                wallet_id = utils.inverse_trader_lookup(self.context, self.settle_public_key)
            elif self.term_public_key is not None:
                wallet_id = utils.inverse_trader_lookup(self.context, self.term_public_key)
            else:
                raise AssertionError(f"Cannot determine wallet_id to send oracle trx")
        else:
            wallet_id = utils.inverse_trader_lookup(self.context, pubkey)

        # build oracle trx payload
        payload = bytes(json.dumps(message), "utf-8")
        msg = orcl.OracleDataSubmission(
            source=source,
            payload=payload,
        )

        req = {"oracleDataSubmission": MessageToDict(msg, including_default_value_fields=True)}
        logging.info(f"Sending data source data message {source=} {payload=} {error=} {exception_expected=}")
        resp = walletsMod.wallet_sign_submit_txn_v2(get_context(), wallet_id, req)
        if error:
            assert error in resp
        else:
            if "transactionHash" not in resp and exception_expected:
                return
            assert "transactionHash" in resp and not exception_expected
        return resp

    def send_settlement_data(
        self,
        price,
        precision=None,
        already_scaled=False,
        pubkey=None,
        source=settings.ORACLE_SOURCE_JSON,
        exception_expected=False,
    ):
        if not already_scaled:
            if precision is None:
                precision = self.settlement_number_decimal_places
            scaled_price = marketsTrading.apply_market_precision(override_market_precision=precision, price=price)
        else:
            scaled_price = price
        if pubkey is None:
            pubkey = self.settle_public_key
        self.send_message(
            message={self.settle_key_name: str(scaled_price)},
            pubkey=pubkey,
            source=source,
            exception_expected=exception_expected,
        )

    def send_termination_value(self, value):
        """Sends the oracle termination value"""
        self.send_message({self.term_key_name: value})


def create_future_product(context, f_asset, ins_quote, settl_spec, term_spec, binding_spec):
    if f_asset is not None:
        fut = gov.FutureProduct(
            settlement_asset=f_asset,
            quote_name=ins_quote,
            data_source_spec_binding=binding_spec,
            data_source_spec_for_settlement_data=settl_spec,
            data_source_spec_for_trading_termination=term_spec,
        )
    else:
        fut = gov.FutureProduct(
            quote_name=ins_quote,
            data_source_spec_binding=binding_spec,
            data_source_spec_for_settlement_data=settl_spec,
            data_source_spec_for_trading_termination=term_spec,
        )
    return fut


def update_future_product(context, ins_quote, settl_spec, term_spec, binding_spec):
    try:
        fut = gov.UpdateFutureProduct(
            quote_name=ins_quote,
            data_source_spec_binding=binding_spec,
            data_source_spec_for_settlement_data=settl_spec,
            data_source_spec_for_trading_termination=term_spec,
        )
    except Exception as future_build_err:
        logging.info(future_build_err)
        raise
    return fut


def UpdateNetworkParam_Chain_Submission(
    context, trader, ref, closeTimeOffSec, enactTimeOffSec, validTimeOffSec, key, val
):
    if validTimeOffSec >= closeTimeOffSec:
        sys.exit("validTimeOffSec >= closeTimeOffSec")
    submission = cmd.ProposalSubmission(
        terms=gov.ProposalTerms(
            closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
            enactment_timestamp=calendar.timegm(time.gmtime()) + enactTimeOffSec,
            validation_timestamp=calendar.timegm(time.gmtime()) + validTimeOffSec,
            update_network_parameter=gov.UpdateNetworkParameter(changes=vega.NetworkParameter(key=key, value=val)),
        ),
        rationale=gov.ProposalRationale(
            title=f"Network Param Update: {key}",
            description="Update networkMod parameter",
        ),
    )

    if ref:
        submission.reference = ref
    try:
        req = {"proposalSubmission": MessageToDict(submission, including_default_value_fields=True)}
        err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        if "txHash" not in err:
            return False
        else:
            return True
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL or e.code() == grpc.StatusCode.INVALID_ARGUMENT:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e


def CheckVoteForProposalId(context, trader, propId, vote):
    req = api.trd_v2.GetGovernanceDataRequest(proposal_id=propId)
    now = time.time()
    voteCheck = False
    while now + 10 > time.time():
        resp = api.grpc_stub_trd_data_v2.GetGovernanceData(req)
        jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
        vl = jsons["data"][vote]
        if vl:
            for j in range(0, len(jsons["data"][vote])):
                if (
                    jsons["data"][vote][j]["partyId"] == context["pubkeys"][trader]
                    and jsons["data"][vote][j]["proposalId"] == propId
                    and jsons["data"][vote][j]["value"] == proposalVoteDict.get(vote.upper())["Name"]
                ):
                    logging.info(f"Found {vote} vote for prop/party on data-node")
                    voteCheck = True
            break
    return voteCheck


def GetVoteCountForProposalId(context, propId, vote, partyId=None):
    req = api.trd_v2.GetGovernanceDataRequest(proposal_id=propId)
    now = time.time()
    voteCount = 0
    while now + 10 > time.time():
        resp = api.grpc_stub_trd_data_v2.GetGovernanceData(req)
        jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
        vl = jsons["data"][vote]
        if vl:
            for j in range(0, len(jsons["data"][vote])):
                if partyId:
                    if (
                        jsons["data"][vote][j]["partyId"] == context["pubkeys"][partyId]
                        and jsons["data"][vote][j]["value"] == proposalVoteDict.get(vote.upper())["Name"]
                    ):
                        voteCount += 1
                else:
                    voteCount += 1
            break
    return voteCount


def GetVoteCountForParty(propId, party, vote):
    req = api.trd_v2.GetGovernanceDataRequest(proposal_id=propId)
    resp = api.grpc_stub_trd_data_v2.GetGovernanceData(req)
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
    ebus = utils.scan_events(
        busEventTypeDict.get("Proposal")["Name"],
        search_list=[],
        ref=ref,
        state=utils.proposalStateDict[state].get("Name"),
        tmout=tmout + 10,
    )
    assert len(ebus) > 0, f"Unable to find proposal for {ref} {state}"
    prop_id = json.loads(ebus[0])["proposal"].get("id")
    for event_str in ebus:
        event = json.loads(event_str, object_hook=lambda d: SimpleNamespace(**d))
        logging.info(f"Event state found {event.proposal.state} search state required {search_state}")
        # if event.proposal.state == 5 and search_state != 5:
        #     assert False, f"Proposal {event.proposal.reference} unexpectedly Declined"
        if search_state is not None and event.proposal.state != search_state:
            continue
        if ref is not None and event.proposal.reference != ref:
            continue
        logging.info(f"Found proposal {event.proposal.id} {event.proposal.state}")
        return event.proposal.id

    return None


def GetBusErrStream(estream=None):
    logging.info("Reading for Err Stream...")
    start = time.time()
    while time.time() - start <= max_wait:
        try:
            for eprop in estream:
                eevts = eprop.events
                for eevent in eevts:
                    logging.info("error event %s" % eevent)

        except grpc.RpcError as e:
            logging.info("End of Error Stream")


def GetProposalByRef(context, ref=None, state=None, partyId=None):
    req = api.trd_v2.GetGovernanceDataRequest(reference=ref)
    try:
        resp = api.grpc_stub_trd_data_v2.GetGovernanceData(req)
        jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    except grpc.RpcError as e:
        logging.info(str(e))
        assert False, str(e)
    if ref:
        assert jsons["data"]["proposal"]["reference"] == ref
    if state:
        assert jsons["data"]["proposal"]["state"] == utils.proposalStateDict.get(state)["Name"]
    assert jsons["data"]["proposal"]["id"] != ""
    if partyId and partyId in context["pubkeys"]:
        assert jsons["data"]["proposal"]["party_id"] == context["pubkeys"][partyId]
        return jsons["data"]["proposal"]["id"]
    return None


def CheckFinalProposalState(context, ref, state, propId=None, partyId=None, rejectReason=None, max_wait=max_wait):
    start = time.time()
    logging.info(f"Checking final proposal state is {state} propID {propId} or for ref {ref} waiting {max_wait}s")
    while time.time() - start <= max_wait:
        try:
            if propId:
                req = api.trd_v2.GetGovernanceDataRequest(proposal_id=propId)
                resp = api.grpc_stub_trd_data_v2.GetGovernanceData(req)
                jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
                logging.debug(jsons)
                if rejectReason:
                    if not jsons["data"]["proposal"]["reason"] == proposalErrDict.get(rejectReason)["Name"]:
                        continue
                if not jsons["data"]["proposal"]["state"] == utils.proposalStateDict.get(state)["Name"]:
                    continue
                logging.info(f"Matched proposal with required state at {state}")
                return True
            else:
                req = api.trd_v2.GetGovernanceDataRequest(reference=ref)
                resp = api.grpc_stub_trd_data_v2.GetGovernanceData(req)
                jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
                assert jsons["data"]["proposal"]["id"] != ""
                if partyId and partyId in context["pubkeys"]:
                    if not jsons["data"]["proposal"]["partyId"] == context["pubkeys"][partyId]:
                        continue
                if rejectReason:
                    if not jsons["data"]["proposal"]["reason"] == proposalErrDict.get(rejectReason)["Name"]:
                        continue
                if not jsons["data"]["proposal"]["state"] == utils.proposalStateDict.get(state)["Name"]:
                    continue
                logging.info(f"Matched proposal with required state at {state} (returning propID)")
                return jsons["data"]["proposal"]["id"]
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                logging.info("Core - Internal error...Retry")
    return False


def NewBuiltInAsset_Proposal_Chain_Submission(
    context,
    trader,
    ref,
    closeTimeOffSec,
    enactTimeOffSec,
    validTimeOffSec,
    name,
    sym,
    decimals,
    maxDeposit,
):
    submission = cmd.ProposalSubmission(
        terms=gov.ProposalTerms(
            closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
            enactment_timestamp=calendar.timegm(time.gmtime()) + enactTimeOffSec,
            validation_timestamp=calendar.timegm(time.gmtime()) + validTimeOffSec,
            new_asset=gov.NewAsset(
                changes=assets.AssetDetails(
                    name=name,
                    symbol=sym,
                    decimals=decimals,
                    quantum="1",
                    builtin_asset=assets.BuiltinAsset(
                        max_faucet_amount_mint=str(maxDeposit),
                    ),
                )
            ),
        ),
        rationale=gov.ProposalRationale(
            title=f"Asset Proposal: {name}",
            description="New asset",
        ),
    )

    if ref:
        submission.reference = ref

    req = {"proposalSubmission": MessageToDict(submission, including_default_value_fields=True)}
    err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    if "txHash" not in err:
        return False
    else:
        return True


@timefunc
def check_network_param(key, val, wait=20):
    """
    Asserts that the provided network parameter is equal to the provided value.
    """
    logging.info(f"Checking networkMod param {key} = {val} (waiting max {wait}s)")
    resp = networkMod.GetNetworkParams()
    paramVal = [x["value"] for x in resp["networkParameters"] if x["key"] == key]
    now = time.time()
    matched = False
    while time.time() <= now + wait and not matched:
        resp = networkMod.GetNetworkParams()
        paramVal = [x["value"] for x in resp["networkParameters"] if x["key"] == key]
        if str(val) == str(paramVal[0]):
            matched = True
            break
        else:
            time.sleep(0.2)
    logging.info(f"Found networkMod param set to: {paramVal[0]}, expected={val}")
    assert len(paramVal) > 0, f"Network param not found: {key}"
    assert matched, f"Param not set as expected in {wait} seconds. Found: {paramVal[0]}, expected={val}"


def network_param_equals(key, val: str):
    """
    Returns whether the provided network parameter is equal to the provided value.
    """
    current = networkMod.get_network_param(key).network_parameter.value
    logging.info(f"Returning if network param {key} is equal to: {val}. Current: {current}")
    return current == val


def check_network_limits(key, val, wait=0):
    logging.info(f"Checking networkMod limits {key} = {val}")
    resp = networkMod.get_network_limits()
    try:
        paramVal = resp["networkLimits"][key]
    except KeyError:
        logging.info(f"{key} does not exist in the networkMod limits response")
        return False
    now = time.time()
    while time.time() <= now + wait:
        if len(paramVal) > 0:
            break
        time.sleep(0.2)
        resp = networkMod.get_network_limits()
        paramVal = resp["networkLimits"][key]
    logging.info(f"Found networkMod limit set to: {paramVal}")
    return val == paramVal


def NoProposalByRef(ref):
    logging.info("Checking no proposal created for ref %s" % ref)
    time.sleep(4)
    req = api.trd_v2.GetGovernanceDataRequest(reference=ref)
    try:
        with pytest.raises(ValueError) as e_info:
            try:
                api.grpc_stub_trd_data_v2.GetGovernanceData(req)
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
        voteVal = proposalVoteDict.get("Yes")["Val"]
    elif voteYN.lower() == "n":
        voteVal = proposalVoteDict.get("No")["Val"]
    else:
        voteVal = proposalVoteDict.get("Unspecified")["Val"]

    submission = cmd.VoteSubmission(value=voteVal, proposal_id=propID)
    req = {"voteSubmission": MessageToDict(submission, including_default_value_fields=True)}
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    if vstrm is None:
        return True
    return Vote_Registered_Proposal(context, vstrm, trader, propID, voteYN)


def Vote_Registered_Proposal(context, vstrm, trader, propID, voteYN):
    if voteYN.lower() == "y":
        voteVal = proposalVoteDict.get("Yes")["Val"]
    elif voteYN.lower() == "n":
        voteVal = proposalVoteDict.get("No")["Val"]
    else:
        voteVal = proposalVoteDict.get("Unspecified")["Val"]
    # start = time.time()
    # while time.time() - start < conftest.max_wait:
    for vote in vstrm:
        evts = vote.events
        # print('Vote Events are: ', evts)
        for event in evts:
            # print("Found vote: ", event)
            if event.vote.party_id == context["pubkeys"][trader]:
                if event.vote.proposal_id == propID and event.vote.value == voteVal:
                    assert event.vote.timestamp != ""
                    return True
    return False


def GetProposalByID(propID=None, extra_wait=0, expect_err_message=None, expect_err_status=None):
    req = api.trd_v2.GetGovernanceDataRequest(proposal_id=propID)
    now = time.time()
    while time.time() <= now + (extra_wait + 10):
        try:
            resp = api.grpc_stub_trd_data_v2.GetGovernanceData(req)
            jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
            if expect_err_message is None:
                return jsons
            else:
                raise AssertionError(f"Did not receive expected error: {expect_err_message} ({expect_err_status})")
        except grpc.RpcError as e:
            if expect_err_message:
                assert f'grpc_message:"{expect_err_message}"' in str(e)
                assert f"grpc_status:{expect_err_status}" in str(e)
                logging.info(
                    f"Found expected error when querying proposal ID: {expect_err_message} ({expect_err_status})"
                )
                return
            logging.info(str(e))
        time.sleep(0.2)
    logging.info(f"Failed to return a response from GetProposalByID {propID}")


def wait_for_proposal_votes(prop_id, no=0, yes=0, wait=5):
    now = time.time()
    while now + wait > time.time():
        prop = GetProposalByID(prop_id)
        if len(prop["data"]["no"]) == no and len(prop["data"]["yes"]) == yes:
            break
        logging.info(f"Did not find expected number of proposal votes.")
        time.sleep(0.2)
    logging.info(f"Found {len(prop['data']['no'])} no votes and {len(prop['data']['yes'])} yes votes.")
    assert len(prop["data"]["no"]) == no and len(prop["data"]["yes"]) == yes


def wait_for_proposal_state(prop_id, state="STATE_OPEN", wait=5):
    logging.info(f"looking for proposal {prop_id} in state {state}")
    prop = GetProposalByID(prop_id)
    c = 0
    now = time.time()
    while time.time() <= now + wait:
        if prop["data"]["proposal"]["state"] == state:
            break
        c += 1
        if c % 5 == 0:
            logging.info(f"Did not find expected proposal state, got {prop['data']['proposal']['state']} {prop_id=}")
        time.sleep(0.2)
        prop = GetProposalByID(prop_id)
    logging.info(f"Found proposal state: {prop['data']['proposal']['state']}")
    assert prop["data"]["proposal"]["state"] == state


def minimum_proposer_stake(type="NetworkParam"):
    rp = 0
    if type == "NetworkParam":
        rp = Decimal(get_context()[network_params]["governance.proposal.updateNetParam.minProposerBalance"])
    if type == "Market":
        rp = Decimal(get_context()[network_params]["governance.proposal.market.minProposerBalance"])
    if type == "UpdateMarket":
        rp = Decimal(get_context()[network_params]["governance.proposal.updateMarket.minProposerBalance"])
    if type == "Asset":
        rp = Decimal(get_context()[network_params]["governance.proposal.asset.minProposerBalance"])
    return int(rp)


def token_threshold(type="NetworkParam"):
    token = Token()
    total_supply = token.totalSupply()
    rp = 0
    if type == "NetworkParam":
        rp = Decimal(get_context()[network_params]["governance.proposal.updateNetParam.requiredParticipation"])
    if type == "Market":
        rp = Decimal(get_context()[network_params]["governance.proposal.market.requiredParticipation"])
    if type == "UpdateMarket":
        rp = Decimal(get_context()[network_params]["governance.proposal.updateMarket.requiredParticipation"])
    if type == "Asset":
        rp = Decimal(get_context()[network_params]["governance.proposal.asset.requiredParticipation"])
    if type == "NewFreeFormProposal":
        rp = Decimal(get_context()[network_params]["governance.proposal.freeform.requiredParticipation"])
    threshold = total_supply * rp
    return int(threshold)


def param_change(context, keyChange, valChange, proposer=None, voter=None, reset_param=True, **kwargs):
    if proposer is None:
        logging.info(f"No proposer supplied for param_change? so will have to generate stakeholders....")
        networkMod.stakeholders(context)
        proposer = context["valid_proposer"][0][0]
        voter_profile = proposer
    else:
        voter_profile = voter
    proposal = NetworkParam(context, keyChange=keyChange, valChange=str(valChange), **kwargs)
    proposal.reset_param = reset_param
    proposal.propose(proposer, voter_profile=voter_profile, state="Enacted")
    check_network_param(keyChange, valChange, wait=30)
    return proposal


def just_propose_market(context, proposer, state, ref=None, enactTimeOffset=PROPOSAL_BASE_TIME, **kwargs):
    _market = Market(context, proposer=proposer, enactTimeOffset=enactTimeOffset)
    _market.spam_expected = kwargs.get("proposal_exception_expected", False) == "Spam"
    _market.propose(
        proposer=proposer,
        state=state,
        ref=ref,
        submit_only=True,
        **kwargs,
    )
    return _market.wallet_response


def just_propose_state(market_id, proposer, update_type, settle_price, **kwargs):
    _proposal_state = UpdateMarketStateProposal(market_id, update_type=update_type, settle_price=settle_price, **kwargs)
    _proposal_state.propose(proposer, **kwargs)
    return _proposal_state.event


def get_proposals():
    try:
        request = api.trd_v2.ListGovernanceDataRequest()
        response = api.grpc_stub_trd_data_v2.ListGovernanceData(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            return {}
    except Exception as e:
        raise e
    assert response is not None
    data = [MessageToDict(edge.node) for edge in response.connection.edges]
    return {"data": data}


def market(
    context,
    state="Enacted",
    prefix="MarketID",
    asset_to_use="AssetID",
    create_new=False,
    continuous=True,
    reset=False,
    price_monitoring_triggers: dict | list = None,
    proposal_exception_expected=None,
    oracle=None,
):
    create_new = create_new and not USE_CACHE
    marketKey = f"{prefix}"
    logging.info(f"Create [Market] - {marketKey} - force new {create_new}")

    state_reqd = "TRADING_MODE_CONTINUOUS" if continuous else "TRADING_MODE_MONITORING_AUCTION"

    # check if market is in a resettable state (not closed/suspended) - if so force create new

    if marketKey in context:
        current_state = marketsTrading.get_market_state(context[marketKey])
        create_new = True if not ["AUCTION", "CONTINUOUS"] in current_state else create_new

    if not marketKey in context or create_new:
        if not asset_to_use in context:
            logging.info(f"Create [Market] - No existing asset {asset_to_use}")
            astsMod.create_asset(context, asset_name=asset_to_use)
            # create proposer with threshold tokens (and reuse proposer for voting if necessary)
        stakeholder_type = ("valid_proposer", 1, int(token_threshold(type="Market")))
        available_stakeholders = networkMod.stakeholders(
            context, stakeholder_type, force_new=False, asset_to_deposit=asset_to_use
        )
        proposer = available_stakeholders[0][0]
        if price_monitoring_triggers:
            price_mon_triggers = price_monitoring_triggers
            sgm = 2.0
        else:
            price_mon_triggers = {"horizon": None, "probability": None, "auctionExtension": None}
            sgm = 1.5
        logging.info(f"Create [Market] - {marketKey} - in progress")
        _market = Market(
            context=context,
            proposer=proposer,
            assetId=context[asset_to_use],
            rmodp_sgm=sgm,
            price_mon_triggers=price_mon_triggers,
            oracle=oracle,
        )
        _market.propose(proposer=proposer, state=state, proposal_exception_expected=proposal_exception_expected)
        assert (
            _market.success is True
        ), f"Market proposal fails to reach state required {state} - check logs for event found"
        context[marketKey] = _market.id
        if continuous:
            logging.info(f"Create [Market] - {marketKey} - resetting market")
            if "traders" not in context:
                context["traders"] = []
            ordersMod.reset_market(
                context,
                market=context[marketKey],
                asset_to_use=asset_to_use,
                state_reqd=state_reqd,
            )
    else:
        logging.info(f"Create [Market] - {marketKey} - found existing")
        found_market = context[marketKey]

        if reset or USE_CACHE:  # If we're using the cache, we want to reset the market instead of creating new.
            logging.info(
                f"Create [Market] - {marketKey} - resetting order book and price data and then submitting default LP"
            )
            ordersMod.reset_market(context, market=found_market, state_reqd=state_reqd)
        md = marketsTrading.get_market_data(marketId=context[marketKey])
        current_state = md["marketTradingMode"]
        logging.info(md)
        if current_state != state_reqd and not reset:
            logging.info(
                f"Requested [Market] {marketKey} not in expected state: {state_reqd}. Found: {current_state}. Resetting."
            )
            ordersMod.reset_market(context, market=found_market, state_reqd=state_reqd)
        marketsTrading.market_check(found_market, reqd_state=state_reqd)
    return context[marketKey]


def pool_np_proposals(context, profile, a_sync=False):
    logging.info(f"Create NP proposals - submitting - {profile}")
    _now = time.time()
    _pool_instance = utils.return_pool(workers=len(profile))
    if a_sync:
        _pool_call = _pool_instance.starmap_async
    else:
        _pool_call = _pool_instance.starmap

    """
    context,
    proposer,
    voter,
    closeTimeOffset=10,
    enactTimeOffset=12,
    valTimeOffset=0,
    voteVal="Y",
    state="Enacted",
    keyChange=None,
    valChange=None
    """
    props = _pool_call(
        UpdateNetworkParam,
        [
            (
                context,
                param[0],
                param[1],
                param[2],
                param[3],
                param[4],
                param[5],
                param[6],
                param[7],
                param[8],
            )
            for param in profile
        ],
    )
    if not a_sync:
        _pool_instance.close()
        _pool_instance.join()
    else:
        return props
    logging.info(f"Create NP Proposals - submitted - {(time.time() - _now)}s")
    return props


def propose_market_open_state(context, proposer, closeTimeOffset=15, enactTimeOffset=20):
    _market = Market(context, proposer=proposer, closeTimeOffset=closeTimeOffset, enactTimeOffset=enactTimeOffset)
    ref = utils.stringRand(10)

    expected_state = "Open"
    _market.propose(
        proposer=proposer,
        state=expected_state,
        ref=ref,
        no_vote=True,
    )
    assert _market.success == True and _market.state == settings.proposalStateDict.get(expected_state)["Name"]
    return _market


class Voter:
    def __init__(self, wallet_name, public_key) -> None:
        self.wallet_name = wallet_name
        self.public_key = public_key


def submit_vote_and_check_rejected(context: dict, proposal_id: str, voter: Voter):
    vote_submission = just_submit_vote_without_wallet(context, proposal_id, voter)
    assert (
        voted_max_times_err_msg in vote_submission.data
    ), f"Failed to check confirm that vote has been pre-block rejected"


# check_voter_banned submits a vote every second for ban_duration time and expects the tx to be rejected
def check_voter_banned(context: dict, proposal_id: str, voter: Voter, ban_duration_seconds=25):
    check_until = time.time() + ban_duration_seconds

    while time.time() < check_until:
        submit_vote_and_check_rejected(context, proposal_id, voter)
        time.sleep(1)


voted_max_times_err_msg = "party has already voted the maximum number of times per proposal per epoch"


def just_submit_vote_without_wallet(context: dict, proposal_id: str, voter: Voter):
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a random transaction ID and calculate nonce to reuse
    tx_id = utils.get_new_transaction_identifier()
    logging.info(f"Transaction ID is {tx_id}")
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, _ = walletsMod.proof_of_work(
        blockHash=block_hash,
        txID=tx_id,
        difficulty=pow_difficulty,
        hashFunction="sha3_24_rounds",
    )

    # Log in to wallet ready to sign transactions
    wallet_name = voter.wallet_name
    pub_key = voter.public_key
    wcli = walletsMod.get_wallet_client(get_base_url()["walletserver"])
    r = wcli.login(wallet_name, good_wallet_pass())
    assert r.status_code == 200

    input_data, input_data_serialised = walletsMod.prepare_transaction_to_submit(
        proposal_id=proposal_id,
        block_height=block_height,
        chain_id=chain_id,
    )

    # Generate the signature for the input data
    base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
    r = wcli.signtx(base64_input_data, pub_key)
    hex_signature = json.loads(r.text)["hexSignature"]

    resp = walletsMod.submit_transaction(
        input_data=input_data,
        signature=hex_signature,
        pub_key=pub_key,
        tx_id=tx_id,
        nonce=nonce,
    )

    return resp


def submit_and_confirm_votes(num_of_votes, proposal_id, voter, vote_yn):
    start_epoch = networkMod.getEpochData().epoch.seq
    start_block = networkMod.get_api_statistics().statistics.block_height
    logging.info(f"Submitting {num_of_votes} votes in epoch {start_epoch} block {start_block}")

    votes = [{"id": proposal_id, "voter": voter, "vote_yn": vote_yn} for _ in range(num_of_votes)]

    pool = utils.return_pool(workers=num_of_votes)
    votes_submissions = [
        pool.apply_async(
            just_submit_vote,
            (settings.context, v["id"], v["voter"], v["vote_yn"]),
        )
        for v in votes
    ]

    # wait for the next block so there is a chance of finding the transaction results
    utils.wait_next_block(start_block=start_block)
    submitted_votes = [sub.get() for sub in votes_submissions]
    logging.info(
        f"Submitted {num_of_votes} async vote submit complete in block {networkMod.get_api_statistics().statistics.block_height}"
    )

    num_of_retries = 0
    while submitted_votes and num_of_retries < 3:
        tx = submitted_votes.pop(0)
        if not is_vote_submitted(tx, proposal_id):
            submitted_votes.append(tx)
            num_of_retries += 1

    assert len(submitted_votes) == 0, f"Failed to submit and confirm {len(submitted_votes)} votes"


# scan for the event produced by transaction
# raise an error in case an error event associated with transaction has been found
def is_vote_submitted(tx, proposal_id) -> bool:
    if type(tx) != dict:
        raise TypeError(f"Expected tx to be dictionary but got {tx}")

    tx_hash = tx["txHash"]

    found_txs = utils.scan_events(
        busEventTypeDict.get("Vote")["Name"],
        search_list=[tx_hash],
        tmout=time.time() + 5,
        prop=proposal_id,
        rows_reqd=1,
    )

    # expected transaction has been found
    if len(found_txs) > 0:
        return True

    # check if there was an error associated with the transaction
    found_errs = utils.find_failed_transaction_by_hash(tx_hash)

    # no error found just return
    if len(found_errs) == 0:
        return False

    raise AssertionError(f"Found unexpected transaction error {found_errs[0]}")


class UpdateMarketStateProposal(Proposal):

    """
    https://github.com/vegaprotocol/specs/blob/cosmicelevator/protocol/0028-GOVE-governance.md#6-change-market-state

    Supports proposing a market state update:-
    Terminate
    Suspend
    Resume
    """

    _needs_validation_timestamp = False

    def __init__(
        self,
        market_id,
        update_type,
        settle_price="",
        submit_price=True,
        closeTimeOffset=PROPOSAL_BASE_TIME + 1,
        enactTimeOffset=PROPOSAL_BASE_TIME + 1,
        proposal_exception_expected=False,
        state="Enacted",
        close_time=None,
        enact_time=None,
    ):
        super().__init__()
        self.context = settings.context
        self.closeTimeOffset = closeTimeOffset
        self.enactTimeOffset = enactTimeOffset
        self.market_id = market_id
        self.settle_price = str(settle_price)
        self.update_type = update_type
        self.submit_price = submit_price
        self.proposal_exception_expected = proposal_exception_expected
        self.closeTimeOffset = closeTimeOffset
        self.enactTimeOffset = enactTimeOffset
        self.state = state
        self.close_time = close_time
        self.enact_time = enact_time

    def generate_submission(self):
        logging.info(f"Generate submission for {self.update_type=} for {self.market_id=}")
        sub = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                update_market_state=gov.UpdateMarketState(
                    changes=gov.UpdateMarketStateConfiguration(
                        market_id=self.market_id,
                        update_type=settings.gov_market_state_update.get(self.update_type)["Val"],
                    )
                ),
            ),
            rationale=gov.ProposalRationale(
                title=f"Market State Update Proposal: {self.update_type}",
                description="Market State Update",
            ),
        )
        if self.submit_price and self.update_type == "Terminate":
            sub.terms.update_market_state.changes.price = self.settle_price
        return sub

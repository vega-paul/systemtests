import logging
import json
import time
import grpc
import pytest

from modules import exceptionHandler
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.networkMod import networkMod
from modules.govMod import governMod

import settings
from modules.walletMod import walletsMod, utils as walletUtils
from vega.commands.v1 import commands_pb2 as cmd
from modules.utils import utils
from google.protobuf.json_format import MessageToDict
from data_node.api.v2 import trading_data_pb2 as trd_v2


class ReferralSet:
    def __init__(
        self,
        referer=None,
        referee=None,
        referral_set_id=None,
        is_team=False,
        team_name=None,
        team_url=None,
        team_avatar_url=None,
        team_is_closed=False,
        confirm_event=True,
        confirm_datanode=True,
        expected_error_message=None,
        wallet_exception=None,
    ):
        self.referer = referer
        self.referee = referee
        self.is_team = is_team
        self.team_name = team_name
        self.team_url = team_url
        self.team_avatar_url = team_avatar_url
        self.team_is_closed = team_is_closed
        self.confirm_event = confirm_event
        self.confirm_datanode = confirm_datanode
        self.expected_error_message = expected_error_message
        self.wallet_exception = wallet_exception
        self.wallet_response = None
        self.referral_set_id = referral_set_id

    def create_referral_code(self):
        submission = cmd.CreateReferralSet()
        submission.is_team = self.is_team
        if self.is_team:
            submission.team.name = self.team_name
            submission.team.team_url = self.team_url
            submission.team.avatar_url = self.team_avatar_url
            submission.team.closed = self.team_is_closed

        request = {"create_referral_set": MessageToDict(submission, including_default_value_fields=True)}
        self.wallet_response = walletsMod.wallet_sign_submit_txn_v2(settings.context, self.referer, request)
        walletsMod.verify_wallet_response(wallet_response=self.wallet_response, error_msg=self.expected_error_message)

        if self.expected_error_message:
            return

        create_referral_code_event = utils.scan_events(
            settings.busEventTypeDict.get("CreateReferralSet")["Name"],
            tx_hash=self.wallet_response["txHash"],
        )

        if self.is_team:
            create_team_event = utils.scan_events(
                settings.busEventTypeDict.get("TeamCreated")["Name"],
                tx_hash=self.wallet_response["txHash"],
            )
            logging.info(f"Team creation even - {create_team_event}")

        logging.info(f"Referral code creation event - {create_referral_code_event}")
        self.referral_set_id = walletUtils.deterministic_id(self.wallet_response)

    def update_team(self, expect_event="TeamUpdated"):
        submission = cmd.UpdateReferralSet()
        submission.id = self.referral_set_id
        submission.is_team = self.is_team
        if self.is_team:
            submission.team.name = self.team_name
            submission.team.team_url = self.team_url
            submission.team.avatar_url = self.team_avatar_url
            submission.team.closed = self.team_is_closed

        request = {"update_referral_set": MessageToDict(submission, including_default_value_fields=True)}
        self.wallet_response = walletsMod.wallet_sign_submit_txn_v2(settings.context, self.referer, request)
        walletsMod.verify_wallet_response(wallet_response=self.wallet_response, error_msg=self.expected_error_message)

        if self.expected_error_message:
            return

        update_referral_code_events = utils.scan_events(
            settings.busEventTypeDict.get(expect_event)["Name"],
            tx_hash=self.wallet_response["txHash"],
        )

        update_referral_code_event = json.loads(update_referral_code_events[0])

        lower_event_name = expect_event[0].lower() + expect_event[1:]
        assert update_referral_code_event[lower_event_name]["name"] == self.team_name
        assert update_referral_code_event[lower_event_name]["teamUrl"] == self.team_url
        assert update_referral_code_event[lower_event_name]["avatarUrl"] == self.team_avatar_url

    def apply_referral_code(self):
        submission = cmd.ApplyReferralCode()
        submission.id = self.referral_set_id

        request = {"apply_referral_code": MessageToDict(submission, including_default_value_fields=True)}
        self.wallet_response = walletsMod.wallet_sign_submit_txn_v2(settings.context, self.referee, request)
        walletsMod.verify_wallet_response(wallet_response=self.wallet_response, error_msg=self.expected_error_message)

    def check_referee_by_referrer(self, expected_referees_partyId: list, count=1):
        all_referee_by_referrer = self.get_referees_by_referrer()
        assert len(all_referee_by_referrer["edges"]) == count, f"expected {count} referee, {all_referee_by_referrer=}"

        actual_referees = []
        for referee in all_referee_by_referrer["edges"]:
            assert (
                self.referral_set_id == referee["node"]["referralSetId"]
            ), f"referee not added to the correct referer set id {all_referee_by_referrer=}"
            actual_referees.append(referee["node"]["referee"])

        actual_referees.sort()
        expected_referees_partyId.sort()
        assert (
            expected_referees_partyId == actual_referees
        ), f"referees do not match expected - {expected_referees_partyId} actual - {actual_referees}"

        return all_referee_by_referrer

    def get_referees_by_referrer(self, wait=5):
        partyId = settings.context["pubkeys"][self.referer]
        request = trd_v2.ListReferralSetRefereesRequest(referrer=partyId)
        timeout = time.time() + wait
        while time.time() < timeout:
            try:
                response = apiMod.get_api().grpc_stub_trd_data_v2.ListReferralSetReferees(request)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e

            response_dict = MessageToDict(response)
            logging.info(f"get_referees_in_team {response_dict}")
            if "edges" in response_dict:
                break
            time.sleep(0.2)

        return response_dict["referralSetReferees"]

    def get_referral_set_by_referrer(self):
        partyId = settings.context["pubkeys"][self.referer]
        request = trd_v2.ListReferralSetsRequest(referrer=partyId)
        return self._list_referral_set(request)

    def get_referral_set_by_referee(self):
        partyId = settings.context["pubkeys"][self.referee]
        request = trd_v2.ListReferralSetsRequest(referee=partyId)
        return self._list_referral_set(request)

    def _list_referral_set(self, request, wait=5):
        timeout = time.time() + wait
        while time.time() < timeout:
            try:
                response = apiMod.get_api().grpc_stub_trd_data_v2.ListReferralSets(request)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
            response_dict = MessageToDict(response)
            logging.info(f"get_referees_in_team {response_dict}")
            if "edges" in response_dict:
                break
            time.sleep(0.2)

        return response_dict["referralSets"]

    def get_team_by_referrer(self):
        partyId = settings.context["pubkeys"][self.referer]
        return self._get_team_by_party(partyId)

    def get_team_by_referee(self):
        partyId = settings.context["pubkeys"][self.referee]
        return self._get_team_by_party(partyId)

    def _get_team_by_party(self, partyId, wait=5):
        request = trd_v2.ListTeamsRequest(party_id=partyId)
        timeout = time.time() + wait
        while time.time() < timeout:
            try:
                response = apiMod.get_api().grpc_stub_trd_data_v2.ListTeams(request)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e

            response_dict = MessageToDict(response)
            logging.info(f"get_referees_in_team {response_dict}")
            if "edges" in response_dict:
                break
            time.sleep(0.2)

        return response_dict["teams"]

    @staticmethod
    def get_referees_in_team(team_id, wait=5):
        request = trd_v2.ListTeamRefereesRequest(team_id=team_id)
        timeout = time.time() + wait
        while time.time() < timeout:
            try:
                response = apiMod.get_api().grpc_stub_trd_data_v2.ListTeamReferees(request)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
            response_dict = MessageToDict(response)
            logging.info(f"get_referees_in_team {response_dict}")
            if "edges" in response_dict:
                break
            time.sleep(0.2)

        return response_dict["teamReferees"]

    def get_referral_set_stats_by_id(self):
        request = trd_v2.GetReferralSetStatsRequest(referral_set_id=self.referral_set_id)
        return self._get_referral_set_stats(request)

    def _get_referral_set_stats(self, request, wait=5):
        timeout = time.time() + wait
        while time.time() < timeout:
            try:
                response = apiMod.get_api().grpc_stub_trd_data_v2.GetReferralSetStats(request)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
            response_dict = MessageToDict(response)
            logging.info(f"get_referees_in_team {response_dict}")
            if "stats" in response_dict:
                break
            time.sleep(0.2)

        return response_dict["stats"]


def wait_for_current_referral_program_to_end(update_referral_program=None, max_wait=10):
    start = time.time()
    while time.time() - start <= max_wait:
        curr_referral_program = get_current_referral_program(update_referral_program.id)
        if "endedAt" in curr_referral_program["currentReferralProgram"].keys():
            if int(curr_referral_program["currentReferralProgram"]["endedAt"]) > int(
                curr_referral_program["currentReferralProgram"]["endOfProgramTimestamp"]
            ):
                return
            else:
                time.sleep(1)
        else:
            time.sleep(1)

    assert (
        False
    ), f"Referral program not ended within expected timeout {max_wait}, retrieved referral program is {curr_referral_program}"


def get_current_referral_program(expected_id=None, max_wait=10):
    request = trd_v2.GetCurrentReferralProgramRequest()
    start = time.time()
    while time.time() - start <= max_wait:
        try:
            response = apiMod.get_api().grpc_stub_trd_data_v2.GetCurrentReferralProgram(request)
            response_dict = MessageToDict(response)
            if "currentReferralProgram" in response_dict:
                if expected_id is None:
                    return response_dict
                else:
                    referral_program_id = response_dict["currentReferralProgram"]["id"]
                    if referral_program_id == expected_id:
                        return response_dict
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                # if there are no active referral programs or
                # if the request is made before the referral program
                # is known to datanode this error is thrown
                # retry the request
                continue
            else:
                raise e
        except Exception as e:
            raise e
        time.sleep(0.2)

    if expected_id is not None:
        assert False, f"Referral program id not found, expected {expected_id} , retrieved {referral_program_id}"
    else:
        # Its possible that there has never been a referral program on the network, hence the below for that scenario
        return None


def get_current_referral_fee_stats_by_asset_market(
    market=None, assetId="AssetID", epoch_seq=None, error_on_no_response=True
):
    asset = settings.context[assetId]
    request = trd_v2.GetReferralFeeStatsRequest(asset_id=asset, market_id=market, epoch_seq=epoch_seq)
    return _get_current_referral_fee_stats(request, error_on_no_response=error_on_no_response)


def _get_current_referral_fee_stats(request, max_wait=10, error_on_no_response=True):
    start = time.time()
    while time.time() - start <= max_wait:
        try:
            response = apiMod.get_api().grpc_stub_trd_data_v2.GetReferralFeeStats(request)
            response_dict = MessageToDict(response)
            if "feeStats" in response_dict:
                return response_dict
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e
        time.sleep(0.2)

    assert error_on_no_response, f"Referral fee stats not found for the request - {request=}"


def assert_current_referral_program_details(update_referral_program=None):
    curr_referral_program = get_current_referral_program(update_referral_program.id)
    assert len(curr_referral_program["currentReferralProgram"]["benefitTiers"]) == len(
        update_referral_program.benefit_tiers
    )
    for i in range(len(curr_referral_program["currentReferralProgram"]["benefitTiers"])):
        assert (
            curr_referral_program["currentReferralProgram"]["benefitTiers"][i]["minimumRunningNotionalTakerVolume"]
            == update_referral_program.benefit_tiers[i]["minimum_running_notional_taker_volume"]
        )
        assert (
            curr_referral_program["currentReferralProgram"]["benefitTiers"][i]["minimumEpochs"]
            == update_referral_program.benefit_tiers[i]["minimum_epochs"]
        )
        assert (
            curr_referral_program["currentReferralProgram"]["benefitTiers"][i]["referralRewardFactor"]
            == update_referral_program.benefit_tiers[i]["referral_reward_factor"]
        )
        assert (
            curr_referral_program["currentReferralProgram"]["benefitTiers"][i]["referralDiscountFactor"]
            == update_referral_program.benefit_tiers[i]["referral_discount_factor"]
        )

    assert len(curr_referral_program["currentReferralProgram"]["stakingTiers"]) == len(
        update_referral_program.staking_tiers
    )

    for i in range(len(curr_referral_program["currentReferralProgram"]["stakingTiers"])):
        assert (
            curr_referral_program["currentReferralProgram"]["stakingTiers"][i]["minimumStakedTokens"]
            == update_referral_program.staking_tiers[i]["minimum_staked_tokens"]
        )
        assert (
            curr_referral_program["currentReferralProgram"]["stakingTiers"][i]["referralRewardMultiplier"]
            == update_referral_program.staking_tiers[i]["referral_reward_multiplier"]
        )

    assert curr_referral_program["currentReferralProgram"]["id"] == update_referral_program.id
    assert curr_referral_program["currentReferralProgram"]["windowLength"] == str(
        update_referral_program.program_window_length
    )
    assert curr_referral_program["currentReferralProgram"]["endOfProgramTimestamp"] == str(
        utils.seconds_to_nanoseconds(update_referral_program.program_end_timestamp)
    )


def wait_for_referral_balance_snapshot():
    bal_snapshot_frequency = int(networkMod.return_network_param("spam.protection.balanceSnapshotFrequency")[:-1])
    time.sleep(bal_snapshot_frequency)


def get_referral_code_from_event(txhash):
    ev = utils.scan_events(
        settings.busEventTypeDict.get("CreateReferralSet")["Name"],
        tx_hash=txhash,
    )
    assert len(ev) > 0
    return json.loads(ev[0])["referralSetCreated"]["setId"]


def check_and_close_existing_referral_program(proposer=None):
    curr_referral_program_id = get_current_referral_program_id()
    # If the endedAt element is returned , then it means there aren't any referral programs active
    if curr_referral_program_id is None:
        return
    else:
        is_referral_program_active = check_if_referral_program_is_active(curr_referral_program_id)

    if not is_referral_program_active:
        return
    else:
        # Create a new referral program that closes immediately, so we have a clean start
        new_referral_program = governMod.CreateReferralProgram(program_end_time_offset=settings.PROPOSAL_BASE_TIME + 3)
        new_referral_program.propose(proposer)
        referral_program_ended_event = utils.scan_events(
            settings.busEventTypeDict.get("ReferralProgramEnded")["Name"],
            prop=new_referral_program.id,
        )
        assert len(referral_program_ended_event) == 1
        wait_for_referral_program_status_update()
        curr_referral_program_id = get_current_referral_program_id()
        is_referral_program_active = check_if_referral_program_is_active(curr_referral_program_id)
        assert not is_referral_program_active, f"Referral program {curr_referral_program_id} still active, investigate"


def get_current_referral_program_id():
    curr_referral_program = get_current_referral_program()
    if curr_referral_program is None:
        return None
    else:
        return curr_referral_program["currentReferralProgram"]["id"]


def check_if_referral_program_is_active(referral_program_id=None):
    curr_referral_program = get_current_referral_program()
    logging.info(f"Current referral program is {curr_referral_program}")
    if referral_program_id is None:
        if "endedAt" in curr_referral_program["currentReferralProgram"].keys():
            return False
        else:
            return True
    else:
        if (
            "endedAt" in curr_referral_program["currentReferralProgram"].keys()
            and curr_referral_program["currentReferralProgram"]["id"] == referral_program_id
        ):
            return False
        else:
            return True


def get_referral_program_enactment_epoch(referral_program_id=None, referral_program_ref=None):
    proposal_enact_event = utils.scan_events(
        settings.busEventTypeDict.get("Proposal")["Name"],
        state="STATE_ENACTED",
        prop=referral_program_id,
        ref=referral_program_ref,
    )
    assert len(proposal_enact_event) == 1
    proposal_enact_epoch = utils.get_epoch_for_event(proposal_enact_event[0])
    return proposal_enact_epoch


def get_epoch_for_referral_program_event(event_type="ReferralProgramStarted", referral_program_id=None):
    referral_program_event = utils.scan_events(
        settings.busEventTypeDict.get(event_type)["Name"],
        prop=referral_program_id,
    )
    assert len(referral_program_event) == 1
    referral_program_event_epoch = utils.get_epoch_for_event(referral_program_event[0])
    return referral_program_event_epoch


def wait_for_referral_program_status_update(expected_status="Active", max_wait=10):
    start = time.time()
    while time.time() - start <= max_wait:
        curr_referral_program = get_current_referral_program()
        referral_program_ended = "endedAt" in curr_referral_program["currentReferralProgram"].keys()
        if expected_status == "Active" and not referral_program_ended:
            return
        elif expected_status == "Ended" and referral_program_ended:
            return
        else:
            time.sleep(0.02)

    assert (
        False
    ), f"Referral program status not updated, expected status {expected_status} after waiting for {max_wait} secs - {curr_referral_program}"


def validate_activity_streak_event(
    party_id,
    epoch_seq,
    max_wait=15,
    active_for=0,
    inactive_for=0,
):
    event_type = "ActivityStreak"
    search_list = [f'"party":"{party_id}"', f'"epoch":"{epoch_seq}"']

    activity_streaks = utils.scan_events(
        settings.busEventTypeDict.get(event_type)["Name"],
        tmout=time.time() + max_wait,
        search_list=search_list,
    )

    assert len(activity_streaks) == 1, f"Expected to find one activity streak event, but found {len(activity_streaks)}"
    activity_streak = json.loads(activity_streaks[0])

    if active_for > 0:
        assert (
            activity_streak["partyActivityStreak"]["activeFor"] == active_for,
            f"Active for want: {active_for}, got {activity_streak['partyActivityStreak']['activeFor']}",
        )
    if inactive_for > 0:
        assert (
            activity_streak["partyActivityStreak"]["inactiveFor"] == inactive_for,
            f"Active for want: {inactive_for}, got {activity_streak['partyActivityStreak']['inactiveFor']}",
        )

    (
        reward_distribution_activity_multiplier,
        reward_vesting_activity_multiplier,
    ) = get_reward_vesting_multipler_for_activity_streak(minimum_activity_streak=active_for)

    assert (
        activity_streak["partyActivityStreak"]["rewardDistributionActivityMultiplier"]
        == reward_distribution_activity_multiplier,
        f"Reward distribution activity multiplier want: {reward_distribution_activity_multiplier}, got {activity_streak['partyActivityStreak']['rewardDistributionActivityMultiplier']}",
    )
    assert (
        activity_streak["partyActivityStreak"]["rewardVestingActivityMultiplier"] == reward_vesting_activity_multiplier,
        f"Reward vesting activity multiplier want: {reward_vesting_activity_multiplier}, got {activity_streak['partyActivityStreak']['rewardVestingActivityMultiplier']}",
    )


def get_reward_vesting_multipler_for_activity_streak(minimum_activity_streak=0):
    activity_streak_benefit_tiers = json.loads(networkMod.return_network_param("rewards.activityStreak.benefitTiers"))
    found = False

    if minimum_activity_streak > 0:
        for tier in activity_streak_benefit_tiers["tiers"]:
            if minimum_activity_streak >= int(tier["minimum_activity_streak"]):
                reward_distribution_activity_multiplier = tier["reward_multiplier"]
                reward_vesting_activity_multiplier = tier["vesting_multiplier"]
                found = True
    else:
        reward_distribution_activity_multiplier = str(1)
        reward_vesting_activity_multiplier = str(1)
        found = True

    assert found, f"Activity streak benefit tier not found for {minimum_activity_streak=}"
    return reward_distribution_activity_multiplier, reward_vesting_activity_multiplier

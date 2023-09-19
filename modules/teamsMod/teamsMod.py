import logging
import json

import settings
from modules.walletMod import walletsMod, utils as walletUtils
from vega.commands.v1 import commands_pb2 as cmd
from modules.utils import utils
from google.protobuf.json_format import MessageToDict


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
            submission.name = self.team_name
            submission.team_url = self.team_url
            submission.avatar_url = self.team_avatar_url
            submission.closed = self.team_is_closed

        request = {"create_referral_set": MessageToDict(submission, including_default_value_fields=True)}
        self.wallet_response = walletsMod.wallet_sign_submit_txn_v2(settings.context, self.referer, request)
        walletsMod.verify_wallet_response(wallet_response=self.wallet_response, error_msg=self.expected_error_message)

        create_referral_code_event = utils.scan_events(
            settings.busEventTypeDict.get("CreateReferralSet")["Name"],
            tx_hash=self.wallet_response["txHash"],
        )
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

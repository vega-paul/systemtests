import json
import time
from google.protobuf.json_format import MessageToJson, MessageToDict
from modules import grpc_stub_trd, exceptionHandler, grpc_stub_trd_data
from modules.walletMod import walletsMod
from settings import *
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from vegaapiclient.generated.vega.commands.v1 import commands as cmd

from managers import layer

prep_data = layer.Prep_data()


class transfers():

    """
    As a user all transfers (margin top-up, release, MTM settlement) are calculated and communicated (via events) in asset precision (0070-MKTD-004)
    """
    def __init__(self,
                 context,
                 transfer_from_account=None,
                 transfer_from_account_type="General",
                 transfer_to_account=None,
                 transfer_to_account_type="General",
                 transfer_asset=None,
                 transfer_market=None,
                 transfer_amount="1000",
                 transfer_reference="TestTransfer",
                 transfer_start_epoch=None,
                 transfer_end_epoch=None,
                 transfer_fee_factor=None,
                 transfer_type="SINGLE",
                 ):
        self.context = context
        if transfer_from_account is not None:
            self.transfer_from_account = transfer_from_account
        else:
            self.transfer_from_account = self.context['trader'][0][0]

        self.transfer_from_account_type = accTypeDict.get(transfer_from_account_type)["Name"]
        self.transfer_to_account = transfer_to_account
        self.transfer_to_account_type = accTypeDict.get(transfer_to_account_type)["Name"]
        if transfer_asset is not None:
            self.transfer_asset = transfer_asset
        else:
            self.transfer_asset = context["AssetID"]
        if transfer_market is not None:
            self.transfer_market = transfer_market
        else:
            self.transfer_market = None
        self.transfer_amount = transfer_amount
        self.transfer_reference = transfer_reference
        self.transfer_start_epoch = transfer_start_epoch
        self.transfer_end_epoch = transfer_end_epoch
        self.transfer_fee_factor = transfer_fee_factor
        self.transfer_type = transfer_type

    def transfer_oneoff(self, transfer_deliver_on=None, different_keys=False, different_traders=False):
        transfer_req = cmd.Transfer(
            from_account_type=self.transfer_from_account_type,
            to_account_type=self.transfer_to_account_type,
            to=self.transfer_to_account,
            asset=self.transfer_asset,
            market=self.transfer_market,
            amount=self.transfer_amount,
            reference=self.transfer_reference,
            one_off=cmd.OneOffTransfer(
                deliver_on=transfer_deliver_on
            )
        )
        resp = self.submit_transfer(transfer_req=transfer_req, different_keys=different_keys,
                                    different_traders=different_traders)
        return resp

    def transfer_recurring(self,
                           transfer_start_epoch=None,
                           transfer_end_epoch=None,
                           transfer_factor="1",
                           transfer_number_of_recurrences=None
                           ):


        if transfer_number_of_recurrences is not None:
            transfer_end_epoch = transfer_start_epoch + transfer_number_of_recurrences
            transfer_end_epoch = vega_pb2.Uint64Value(
                value=transfer_end_epoch)

        transfer_req = cmd.Transfer(
            from_account_type=self.transfer_from_account_type,
            to_account_type=self.transfer_to_account_type,
            to=self.transfer_to_account,
            asset=self.transfer_asset,
            market=self.transfer_market,
            amount=self.transfer_amount,
            reference=self.transfer_reference,
            recurring=cmd.RecurringTransfer(
                start_epoch=transfer_start_epoch,
                end_epoch=transfer_end_epoch,
                factor=transfer_factor
            )
        )
        resp = self.submit_transfer(transfer_req=transfer_req)
        return resp

    def transfer_cancel(self, transfer_id=None):
        cancel_req = cmd.CancelTransfer(
            transfer_id=transfer_id
        )
        resp = self.submit_transfer_cancel(transfer_req=cancel_req)
        return resp

    def submit_transfer(self, transfer_req, different_keys=False,
                        different_traders=False):
        req = {
            'transfer': MessageToDict(transfer_req, including_default_value_fields=True),
        }
        logging.info(f"Wallet Transfer Req is {req}")
        logging.info(f"Transfer From Trader is {self.transfer_from_account}")
        if different_keys:
            wallet_response = walletsMod.wallet_sign_submit_txn_v2_same_trader_different_pubkey(self.context,
                                                                                                self.transfer_from_account,
                                                                                                req)
        elif different_traders:
            wallet_response = walletsMod.wallet_sign_submit_txn_v2_different_trader_different_pubkey(self.context,
                                                                                                     self.transfer_from_account,
                                                                                                     req)
        else:
            wallet_response = walletsMod.wallet_sign_submit_txn_v2(self.context, self.transfer_from_account, req)
        logging.info(f"Wallet Response is {wallet_response}")
        return wallet_response

    def submit_transfer_cancel(self, transfer_req):
        req = {
            'cancelTransfer': MessageToDict(transfer_req, including_default_value_fields=True),
        }
        logging.info(f"Wallet Transfer Req is {req}")
        logging.info(f"Transfer From Trader is {self.transfer_from_account}")
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(self.context, self.transfer_from_account, req)
        logging.info(f"Wallet Response is {wallet_response}")
        return wallet_response


def get_transfer_requests_for_party_old(context, party_id=None, is_to=None, is_from=None):
    request = trd.TransfersRequest(pubkey=party_id, is_from=is_from, is_to=is_to)
    response = grpc_stub_trd_data().Transfers(request)
    if response:
        jsons = json.loads(
            MessageToJson(response, including_default_value_fields=True)
        )
        logging.info(f"Transfers response is {jsons}")
        return jsons
    else:
        return None


def get_transfer_requests_for_party(context, party_id=None, is_to=None, is_from=None, expected_no_of_transfers=None,
                                    expected_status=None):
    jsons = None
    now = time.time()
    while time.time() < now + 10:
        request = trd.TransfersRequest(pubkey=party_id, is_from=is_from, is_to=is_to)
        response = grpc_stub_trd_data().Transfers(request)
        if response:
            jsons = json.loads(
                MessageToJson(response, including_default_value_fields=True)
            )
            logging.info(f"Transfers response is {jsons}")
            if expected_no_of_transfers is None and expected_status is None:
                return jsons
            elif expected_no_of_transfers is not None and len(jsons["transfers"]) == expected_no_of_transfers:
                return jsons
            elif expected_status is not None and jsons["transfers"][0]["status"] == expected_status:
                return jsons
            else:
                time.sleep(0.2)
                continue
        else:
            time.sleep(0.2)
            continue
    return jsons

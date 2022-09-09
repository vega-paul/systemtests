import json
import time
from data_node.api.v2 import trading_data_pb2 as trd_v2
from google.protobuf.json_format import MessageToDict

from modules.assetsMod import astsMod
from modules.networkMod import networkMod
from vega.commands.v1 import commands_pb2 as cmd

from modules.apiMod.apiMod import API
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import *

api = API()


class Transfers:
    """
    As a user all transfers (margin top-up, release, MTM settlement) are calculated and communicated (via events) in asset precision (0070-MKTD-004)
    """

    def __init__(self,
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
                 txHash=None,
                 recurring=None,
                 wallet_response=None
                 # transfer_factor=None,
                 ):
        self.txHash = None
        self.recurring = False
        self.context = get_context()
        if transfer_from_account is not None:
            assert transfer_from_account in self.context[
                'pubkeys'], "Will not be able to set up this transfer. Don't have pubkey associated with this account."
            self.transfer_from_account = transfer_from_account
        else:
            self.transfer_from_account = self.context['trader'][0][0]

        self.transfer_from_account_type = accTypeDict.get(transfer_from_account_type)["Name"]
        self.transfer_to_account = transfer_to_account
        self.transfer_to_account_type = accTypeDict.get(transfer_to_account_type)["Name"]
        if transfer_asset is not None:
            self.transfer_asset = transfer_asset
        else:
            self.transfer_asset = self.context['AssetID']
        if transfer_market is not None:
            self.transfer_market = transfer_market
        else:
            self.transfer_market = None
        self.transfer_amount = transfer_amount
        self.transfer_reference = transfer_reference
        self.transfer_start_epoch = transfer_start_epoch
        self.transfer_end_epoch = transfer_end_epoch
        self.transfer_fee_factor = transfer_fee_factor
        self.wallet_response = wallet_response

    def transfer_oneoff(self, transfer_deliver_on=None, different_keys=False, different_traders=False):
        transfer_req = cmd.Transfer(
            from_account_type=self.transfer_from_account_type,
            to_account_type=self.transfer_to_account_type,
            to=self.transfer_to_account,
            asset=self.transfer_asset,
            amount=str(self.transfer_amount),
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
            transfer_end_epoch = transfer_end_epoch

        transfer_req = cmd.Transfer(
            from_account_type=self.transfer_from_account_type,
            to_account_type=self.transfer_to_account_type,
            to=self.transfer_to_account,
            asset=self.transfer_asset,
            amount=str(self.transfer_amount),
            reference=self.transfer_reference,
            recurring=cmd.RecurringTransfer(
                start_epoch=transfer_start_epoch,
                end_epoch=transfer_end_epoch,
                factor=transfer_factor
            )
        )
        resp = self.submit_transfer(transfer_req=transfer_req)
        assert "txHash" in resp
        self.tx_hash = resp["txHash"]
        search_list = [
            f'"from":"{self.context["pubkeys"][self.transfer_from_account]}"',
            f'"to":"{self.transfer_to_account}',
            f'"toAccountType":"{self.transfer_to_account_type}',
            f'"asset":"{self.transfer_asset}',
            f'"status":"STATUS_PENDING',
            f'"amount":"{self.transfer_amount}',
            f'txHash":"{self.tx_hash}',
        ]
        if self.transfer_start_epoch:
            search_list.append('"recurring":{"startEpoch":"' + f'{self.transfer_start_epoch}')
        transfer_events = utils.scan_events(busEventTypeDict.get("Transfer")["Name"],
                                            search_list=search_list,
                                            )
        assert len(transfer_events) == 1
        self.transfer_id = json.loads(transfer_events[0])["transfer"]["id"]
        return resp

    def transfer_recurring_with_dispatch_strategy(self,
                                                  transfer_start_epoch=None,
                                                  transfer_end_epoch=None,
                                                  transfer_factor="1",
                                                  transfer_number_of_recurrences=None,
                                                  reward_market_list=None
                                                  ):

        if transfer_number_of_recurrences is not None:
            transfer_end_epoch = transfer_start_epoch + transfer_number_of_recurrences
            transfer_end_epoch = transfer_end_epoch

        if self.transfer_to_account_type == "ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES":
            metric_type = "DISPATCH_METRIC_MAKER_FEES_PAID"
        elif self.transfer_to_account_type == "ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES":
            metric_type = "DISPATCH_METRIC_MAKER_FEES_RECEIVED"
        elif self.transfer_to_account_type == "ACCOUNT_TYPE_REWARD_LP_RECEIVED_FEES":
            metric_type = "DISPATCH_METRIC_LP_FEES_RECEIVED"
        elif self.transfer_to_account_type == "ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS":
            metric_type = "DISPATCH_METRIC_MARKET_VALUE"

        if reward_market_list is None:
            reward_market_list = []

        transfer_req = cmd.Transfer(
            from_account_type=self.transfer_from_account_type,
            to_account_type=self.transfer_to_account_type,
            to=self.transfer_to_account,
            asset=self.transfer_asset,
            amount=str(self.transfer_amount),
            reference=self.transfer_reference,
            recurring=cmd.RecurringTransfer(
                start_epoch=transfer_start_epoch,
                end_epoch=transfer_end_epoch,
                factor=transfer_factor,
                dispatch_strategy=vega_pb2.DispatchStrategy(
                    asset_for_metric=self.context["AssetID"],
                    metric=metric_type,
                    markets=reward_market_list
                )
            )
        )
        resp = self.submit_transfer(transfer_req=transfer_req)
        assert "txHash" in resp
        self.tx_hash = resp["txHash"]
        search_list = [
            f'"from":"{self.context["pubkeys"][self.transfer_from_account]}"',
            f'"to":"{self.transfer_to_account}',
            f'"toAccountType":"{self.transfer_to_account_type}',
            f'"asset":"{self.transfer_asset}',
            f'"status":"STATUS_PENDING',
            f'"amount":"{self.transfer_amount}',
            f'txHash":"{self.tx_hash}',
        ]
        if self.transfer_start_epoch:
            search_list.append('"recurring":{"startEpoch":"' + f'{self.transfer_start_epoch}')
        transfer_events = utils.scan_events(busEventTypeDict.get("Transfer")["Name"],
                                            search_list=search_list,
                                            )
        assert len(transfer_events) == 1
        return resp

    def transfer_cancel(self, transfer_id=None):
        if transfer_id is None:
            transfer_id = self.transfer_id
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

        if 'txHash' in wallet_response:
            self.txHash = wallet_response['txHash']
        else:
            logging.info(f"No txHash in wallet response {wallet_response}")

        self.wallet_response = wallet_response
        return self.wallet_response


    def submit_transfer_cancel(self, transfer_req):
        req = {
            'cancelTransfer': MessageToDict(transfer_req, including_default_value_fields=True),
        }
        logging.info(f"Wallet Transfer Req is {req}")
        logging.info(f"Transfer From Trader is {self.transfer_from_account}")
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(self.context, self.transfer_from_account, req)
        if 'txHash' in wallet_response:
            self.txHash = wallet_response['txHash']
        else:
            raise AssertionError(f"No txHash in wallet response")
        return wallet_response

    def check_account_balance_from_events(self, event_type=None, max_wait=10, market_id=None, account_type=None,
                                          balance=None,
                                          asset_id=None):

        str_balance = str(balance)
        if market_id is None:
            search_list = [account_type, str_balance, asset_id]
        else:
            search_list = [account_type, str_balance, asset_id, market_id]

        account_balances = utils.scan_events(busEventTypeDict.get(event_type)["Name"],
                                             tmout=time.time() + max_wait,
                                             marketId=market_id,
                                             search_list=search_list,
                                             tx_hash=self.txHash)

        # Assert the data
        for acc_balance in account_balances:
            logging.info(f"Reward Acc {account_type} is {acc_balance}")
            acc_balance = json.loads(acc_balance)
            assert acc_balance["account"]["balance"] == str_balance
            assert acc_balance["account"]["asset"] == asset_id
            if market_id is None:
                assert acc_balance["account"]["marketId"] == "!"
            else:
                assert acc_balance["account"]["marketId"] == market_id
            assert acc_balance["account"]["type"] == account_type

    def calculate_transfer_amounts(self, amount=None, asset_id=None, part=None, total_parts=None):
        amount = astsMod.scale_to_asset_decimal_places(asset=asset_id, amount=amount)
        self.transfer_amount = int(part / total_parts * amount)

    def transfer_to_reward_account(self, reward_market_list=None):
        self.transfer_amount = astsMod.scale_to_asset_decimal_places(asset=self.transfer_asset,
                                                                     amount=self.transfer_amount)

        if self.recurring is False:
            self.transfer_oneoff()
            # If one off transfer to reward accounts , they will NOT have the market ID
            self.check_account_balance_from_events(
                event_type="Account",
                market_id=self.transfer_market,
                account_type=self.transfer_to_account_type,
                balance=self.transfer_amount,
                asset_id=self.transfer_asset)
        else:
            # ensure we roll to a new epoch before every recurring test where we get the start and end
            utils.pause_until_new_epoch()
            epoch = networkMod.getEpochData()
            start_epoch = epoch.epoch.seq
            self.transfer_recurring_with_dispatch_strategy(transfer_start_epoch=start_epoch,
                                                           transfer_number_of_recurrences=3,
                                                           transfer_factor="1",
                                                           reward_market_list=reward_market_list)

    def check_reward_payouts_from_events(self, event_type=None, max_wait=15, party_id=None, amount=None,
                                         reward_type=None, market_id=None,
                                         asset_id=None, percentage_reward=None, expected_events=None):
        if self.txHash is None:
            self.txHash = ""
        if amount is None and asset_id is None:
            search_list = [party_id, self.txHash]
        else:
            search_list = [party_id, amount, asset_id, reward_type, market_id, self.txHash]
        reward_payouts = utils.scan_events(busEventTypeDict.get(event_type)["Name"],
                                           tmout=time.time() + max_wait,
                                           search_list=search_list
                                           )
        # Assert the data
        if expected_events == 0:
            assert reward_payouts == [], f"Expected no events BUT received {reward_payouts}"
        else:
            for reward_payout in reward_payouts:
                logging.info(f"Reward Payout is {reward_payout}")
                reward_payout = json.loads(reward_payout)
                assert reward_payout["rewardPayout"]["party"] == party_id
                assert reward_payout["rewardPayout"]["asset"] == asset_id
                assert reward_payout["rewardPayout"]["amount"] == amount
                assert reward_payout["rewardPayout"]["percentOfTotalReward"] == percentage_reward


def get_transfer_requests_for_party(party_id=None, is_to=None, is_from=None, expected_no_of_transfers=None,
                                    expected_status=None):
    if is_from and not is_to:
        direction = trd_v2.TRANSFER_DIRECTION_TRANSFER_FROM
    elif is_to and not is_from:
        direction = trd_v2.TRANSFER_DIRECTION_TRANSFER_TO
    else:
        assert False, "only support transfers to or from a party"

    transfers = None
    now = time.time()
    while time.time() <= now + 10:
        request = trd_v2.ListTransfersRequest(pubkey=party_id, direction=direction)
        response = api.grpc_stub_trd_data_v2.ListTransfers(request)
        if response:
            response = MessageToDict(response, including_default_value_fields=True)
            transfers = [edge['node'] for edge in response['transfers']['edges']]
            logging.info(f"Transfers response is {transfers}")
            if not expected_no_of_transfers and not expected_status:
                return {"transfers": transfers}
            elif expected_no_of_transfers and len(transfers) == expected_no_of_transfers:
                return {"transfers": transfers}
            elif expected_status and len(transfers) > 0 and \
                    transfers[0]["status"] == expected_status:
                return {"transfers": transfers}
        time.sleep(0.2)
    return transfers

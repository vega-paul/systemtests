import json
import time
from data_node.api.v2 import trading_data_pb2 as trd_v2
from google.protobuf.json_format import MessageToDict
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from vega.commands.v1 import commands_pb2 as cmd

from modules.apiMod.apiMod import get_api
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import *

api = get_api()


class Transfers:
    """
    As a user all transfers (margin top-up, release, MTM settlement) are calculated and communicated (via events) in asset precision (0070-MKTD-004)
    """

    def __init__(
        self,
        transfer_submitter=None,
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
        recurring=False,
        wallet_response=None,
        already_scaled=False,
    ):
        self.txHash = None
        self.recurring = recurring
        self.context = get_context()
        self.transfer_from_account_type = accTypeDict.get(transfer_from_account_type)["Name"]
        self.transfer_to_account = transfer_to_account
        self.transfer_to_account_type = accTypeDict.get(transfer_to_account_type)["Name"]
        if transfer_asset is not None:
            self.transfer_asset = transfer_asset
        else:
            self.transfer_asset = self.context["AssetID"]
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
        self.already_scaled = already_scaled

        # test supplied subitter to use
        if transfer_submitter is None:
            if "transfer_submitter" not in self.context:
                transfer_submitter = marketsTrading.traders(
                    self.context,
                    deposit=True,
                    update_balance=True,
                    trader_type="transfer_submitters",
                )[0]
                # Fees are paid from 'transfer from asset' so top up with default amount and also some VEGA
                deposit_asset_id_tokens = 2000
                from modules.vegacapsule.network import Token, ERC20Bridge

                ERC20Bridge().erc20_deposits(
                    self.context,
                    Token(),
                    transfer_submitter,
                    networkMod.get_eth_accounts()[8],
                    deposit_asset_id_tokens,
                )
                context["transfer_submitter"] = transfer_submitter
            self.transfer_submitter = self.context["transfer_submitter"]
        else:
            self.transfer_submitter = transfer_submitter

    def transfer_oneoff(self, transfer_deliver_on=None, different_keys=False, different_traders=False):
        transfer_req = cmd.Transfer(
            from_account_type=self.transfer_from_account_type,
            to_account_type=self.transfer_to_account_type,
            to=self.transfer_to_account,
            asset=self.transfer_asset,
            amount=str(self.transfer_amount),
            reference=self.transfer_reference,
            one_off=cmd.OneOffTransfer(deliver_on=transfer_deliver_on),
        )
        resp = self.submit_transfer(
            transfer_req=transfer_req, different_keys=different_keys, different_traders=different_traders
        )
        self.response = resp
        return resp

    def transfer_recurring(
        self,
        transfer_start_epoch=None,
        transfer_end_epoch=None,
        transfer_factor="1",
        transfer_number_of_recurrences=None,
        confirm_transfer=True,
        add_precision=False,
    ):
        if transfer_number_of_recurrences is not None:
            transfer_end_epoch = transfer_start_epoch + transfer_number_of_recurrences
            transfer_end_epoch = transfer_end_epoch

        if add_precision:
            self.transfer_amount = astsMod.scale_to_asset_decimal_places(
                self.transfer_asset, amount=self.transfer_amount
            )

        transfer_req = cmd.Transfer(
            from_account_type=self.transfer_from_account_type,
            to_account_type=self.transfer_to_account_type,
            to=self.transfer_to_account,
            asset=self.transfer_asset,
            amount=str(self.transfer_amount),
            reference=self.transfer_reference,
            recurring=cmd.RecurringTransfer(
                start_epoch=transfer_start_epoch, end_epoch=transfer_end_epoch, factor=transfer_factor
            ),
        )
        resp = self.submit_transfer(transfer_req=transfer_req)
        self.response = resp
        if confirm_transfer:
            self.transfer_verify()
        return resp

    def transfer_recurring_with_dispatch_strategy(
        self,
        transfer_start_epoch=None,
        transfer_end_epoch=None,
        transfer_factor="1",
        transfer_number_of_recurrences=None,
        reward_market_list=None,
        asset_for_metric=None,
        failure_expected=False,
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
                    asset_for_metric=asset_for_metric, metric=metric_type, markets=reward_market_list
                ),
            ),
        )
        resp = self.submit_transfer(transfer_req=transfer_req)
        self.response = resp
        if not failure_expected:
            self.transfer_verify()
        else:
            assert "txHash" not in self.response, f"Expected transfer failure but found txHash {self.response}"
        return resp

    def transfer_verify(self, status=None, txHash=None):
        logging.info(f"Scanning for Transfer event")
        assert "txHash" in self.response
        self.tx_hash = self.response["txHash"]
        if txHash is not None:
            search_list = [txHash]
        else:
            if status is not None:
                search_status = status
            else:
                search_status = "STATUS_PENDING"
            search_list = [
                f'"from":"{self.context["pubkeys"][self.transfer_submitter]}"',
                f'"to":"{self.transfer_to_account}',
                f'"toAccountType":"{self.transfer_to_account_type}',
                f'"asset":"{self.transfer_asset}',
                f'"status":"{search_status}',
                f'"amount":"{self.transfer_amount}',
                f'txHash":"{self.tx_hash}',
            ]
            if self.transfer_start_epoch:
                search_list.append('"recurring":{"startEpoch":"' + f"{self.transfer_start_epoch}")
        transfer_events = utils.scan_events(
            busEventTypeDict.get("Transfer")["Name"],
            search_list=search_list,
            rows_reqd=1,
        )
        if len(transfer_events) == 0:
            assert len(transfer_events) > 0, f"no transfer events found for {search_list=}"
        if len(transfer_events) > 1:
            raise AssertionError(f"Expected only STATUS_PENDING transfer event - found {transfer_events}")
        self.transfer_id = json.loads(transfer_events[0])["transfer"]["id"]
        logging.info(f"Transfer STATUS_PENDING event found")

    def transfer_cancel(self, transfer_id=None):
        if transfer_id is None:
            transfer_id = self.transfer_id
        cancel_req = cmd.CancelTransfer(transfer_id=transfer_id)
        resp = self.submit_transfer_cancel(transfer_req=cancel_req)
        return resp

    def submit_transfer(self, transfer_req, different_keys=False, different_traders=False):
        req = {
            "transfer": MessageToDict(transfer_req, including_default_value_fields=True),
        }
        logging.info(f"Wallet Transfer Req is {req}")
        logging.info(f"Submitter is {self.transfer_submitter} {self.context['pubkeys'][self.transfer_submitter]}")
        if different_keys:
            wallet_response = walletsMod.wallet_sign_submit_txn_v2_same_trader_different_pubkey(
                self.context, self.transfer_submitter, req
            )
        elif different_traders:
            wallet_response = walletsMod.wallet_sign_submit_txn_v2_different_trader_different_pubkey(
                self.context, self.transfer_submitter, req
            )
        else:
            wallet_response = walletsMod.wallet_sign_submit_txn_v2(self.context, self.transfer_submitter, req)

        if "txHash" in wallet_response:
            self.txHash = wallet_response["txHash"]
        else:
            logging.info(f"No txHash in wallet response {wallet_response}")
        logging.info(f"transfer wallet response {wallet_response}")
        self.wallet_response = wallet_response
        return self.wallet_response

    def submit_transfer_cancel(self, transfer_req):
        req = {
            "cancelTransfer": MessageToDict(transfer_req, including_default_value_fields=True),
        }
        logging.info(f"Wallet Transfer Req is {req}")
        logging.info(f"Submitter {self.transfer_submitter}")
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(self.context, self.transfer_submitter, req)
        if "txHash" in wallet_response:
            self.txHash = wallet_response["txHash"]
        else:
            raise AssertionError(f"No txHash in wallet response")
        return wallet_response

    def check_account_balance_from_events(
        self,
        event_type=None,
        max_wait=10,
        market_id=None,
        account_type=None,
        balance=None,
        asset_id=None,
        add_precision=False,
    ):
        if add_precision:
            str_balance = str(astsMod.scale_to_asset_decimal_places(asset=asset_id, amount=int(balance)))
        else:
            str_balance = str(balance)

        str_balance = str(balance)
        if market_id is None:
            search_list = [account_type, str_balance, asset_id]
        else:
            search_list = [account_type, str_balance, asset_id, market_id]

        account_balances = utils.scan_events(
            busEventTypeDict.get(event_type)["Name"],
            tmout=time.time() + max_wait,
            marketId=market_id,
            search_list=search_list,
            tx_hash=self.txHash,
        )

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

    def transfer_to_reward_account(self, reward_market_list=None, asset_for_metric=None, failure_expected=False):
        if not self.already_scaled:
            self.transfer_amount = astsMod.scale_to_asset_decimal_places(
                asset=self.transfer_asset, amount=self.transfer_amount
            )

        if self.recurring is False:
            self.transfer_oneoff()
            # If one off transfer to reward accounts , they will NOT have the market ID
            self.check_account_balance_from_events(
                event_type="Account",
                market_id=self.transfer_market,
                account_type=self.transfer_to_account_type,
                balance=self.transfer_amount,
                asset_id=self.transfer_asset,
            )
        else:
            if asset_for_metric is None:
                asset_for_metric = self.context["AssetID"]

            epoch_data = networkMod.getEpochData()
            reward_epoch_expiry_time = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
            logging.info(f"{reward_epoch_expiry_time - time.time()}s left until epoch expires")
            if reward_epoch_expiry_time - time.time() < 5:
                logging.info(f"Less than 5s left so we pause until new epoch to submit transfer in new epoch")
                utils.pause_until_new_epoch()
            curr_epoch = networkMod.getEpochData().epoch.seq
            resp = self.transfer_recurring_with_dispatch_strategy(
                transfer_start_epoch=curr_epoch,
                transfer_number_of_recurrences=3,
                transfer_factor="1",
                reward_market_list=reward_market_list,
                asset_for_metric=asset_for_metric,
                failure_expected=failure_expected,
            )
            return resp


def get_transfer_requests_for_party(
    party_id=None,
    is_to=None,
    is_from=None,
    expected_no_of_transfers=None,
    expected_status=None,
    wait_time=10,
):
    if is_from and not is_to:
        direction = trd_v2.TRANSFER_DIRECTION_TRANSFER_FROM
    elif is_to and not is_from:
        direction = trd_v2.TRANSFER_DIRECTION_TRANSFER_TO
    else:
        assert False, "only support transfers to or from a party"

    transfers = None
    now = time.time()
    while time.time() <= now + wait_time:
        request = trd_v2.ListTransfersRequest(pubkey=party_id, direction=direction)
        response = api.grpc_stub_trd_data_v2.ListTransfers(request)
        if response:
            response = MessageToDict(response, including_default_value_fields=True)
            transfers = [edge["node"] for edge in response["transfers"]["edges"]]
            logging.info(f"Transfers response is {transfers}")
            if expected_no_of_transfers is None and expected_status is None:
                return {"transfers": transfers}
            elif type(expected_no_of_transfers) == int and len(transfers) == expected_no_of_transfers:
                return {"transfers": transfers}
            elif type(expected_status) == str and len(transfers) > 0 and transfers[0]["status"] == expected_status:
                return {"transfers": transfers}
        logging.info(
            f"list transfers iteration...{expected_no_of_transfers=} {len(transfers)=} {expected_status=} {response=}"
        )
        time.sleep(0.2)
    raise AssertionError(
        f"ListTransfers failed to produce expected data {expected_no_of_transfers=} {expected_status=}"
    )


def confirm_transfer(search_id=None, status_to_find="STATUS_DONE"):
    """
    {"id":"4300-41","block":"10E585232A8314A822FEF69A86302DCD943D6901A9EB689B4E2136ABB17FE655","type":"BUS_EVENT_TYPE_TRANSFER","transfer":{"id":"27ea8a93eb4060b05b978700199710451bd2e055e2b137134119056304905341","from":"*","fromAccountType":"ACCOUNT_TYPE_GLOBAL_REWARD","to":"*","toAccountType":"ACCOUNT_TYPE_GLOBAL_REWARD","asset":"7f2bb6329b925222d7d82cfb04cad06c14d1e050de05013010287e0a4986e900","amount":"0","reference":"66D26B3DFE","status":"STATUS_REJECTED","timestamp":"1685699276538345000","reason":"unsupported from account for TransferFunds: ACCOUNT_TYPE_GLOBAL_REWARD","oneOffGovernance":{}},"version":1,"chainId":"testnet-001","txHash":"10E585232A8314A822FEF69A86302DCD943D6901A9EB689B4E2136ABB17FE655"}

    """
    assert search_id is not None
    logging.info(f"Confirm transfer hash via event...{search_id}")
    # else:
    #     if status is not None:
    #         search_status = status
    #     else:
    #         search_status = "STATUS_PENDING"
    #     search_list = [
    #         f'"from":"{self.context["pubkeys"][self.transfer_submitter]}"',
    #         f'"to":"{self.transfer_to_account}',
    #         f'"toAccountType":"{self.transfer_to_account_type}',
    #         f'"asset":"{self.transfer_asset}',
    #         f'"status":"{search_status}',
    #         f'"amount":"{self.transfer_amount}',
    #         f'txHash":"{self.tx_hash}',
    #     ]
    #     if self.transfer_start_epoch:
    #         search_list.append('"recurring":{"startEpoch":"' + f"{self.transfer_start_epoch}")
    transfer_events = utils.scan_events(
        busEventTypeDict.get("Transfer")["Name"],
        search_list=[search_id, status_to_find],
        rows_reqd=1,
    )
    if len(transfer_events) == 0:
        assert len(transfer_events) > 0, f"no transfer events found for {search_id=} {status_to_find=}"
    if len(transfer_events) > 1:
        raise AssertionError(f"Expected only STATUS_PENDING transfer event - found {transfer_events}")

    logging.info(f"Transfer {status_to_find} event found")

import json
import time

import pytest

from data_node.api.v2 import trading_data_pb2 as trd_v2
from google.protobuf.json_format import MessageToDict
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
import settings
from vega.commands.v1 import commands_pb2 as cmd
from vega import vega_pb2

from modules.apiMod.apiMod import get_api
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import *

api = get_api()


class DispatchStrategy:
    def __init__(
        self,
        window_length=1,
        lock_period=1,
        metric_type=None,
        asset_for_metric=None,
        n_top_performers=None,
        staking_requirement=None,
        notional_twap_requirement=None,
        markets=None,
        team_scope=None,
        rank_table=None,
        entity_scope="Individual",
        individual_scope="All",
        distribution_strategy="ProRata",
    ):
        self.dispatch_strategy = vega_pb2.DispatchStrategy(
            asset_for_metric=asset_for_metric,
            metric=settings.dispatch_metric.get(metric_type)["Name"],
            entity_scope=settings.entity_scope.get(entity_scope)["Val"],
            distribution_strategy=settings.distribution_strategy.get(distribution_strategy)["Val"],
            window_length=window_length,
            lock_period=lock_period,
        )

        # Set the optional DispatchStrategy fields
        for attr, val in [
            ("metric", metric_type if metric_type == None else dispatch_metric.get(metric_type)["Val"]),
            ("asset_for_metric", asset_for_metric),
            (
                "individual_scope",
                individual_scope
                if individual_scope == None
                else settings.individual_scope.get(individual_scope)["Val"],
            ),
            ("n_top_performers", n_top_performers),
            ("staking_requirement", staking_requirement),
            (
                "notional_time_weighted_average_position_requirement",
                notional_twap_requirement,
            ),
        ]:
            if val is not None:
                setattr(self.dispatch_strategy, attr, val)

        if markets is not None:
            self.dispatch_strategy.markets.extend(markets)
        if team_scope is not None:
            self.dispatch_strategy.team_scope.extend(team_scope)
        if rank_table is not None:
            self.dispatch_strategy.rank_table.extend(rank_table)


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
                self.context["transfer_submitter"] = transfer_submitter
            self.transfer_submitter = self.context["transfer_submitter"]
        else:
            self.transfer_submitter = transfer_submitter

    def transfer_oneoff(self, transfer_deliver_on=None, different_keys=False, different_traders=False, confirm=True):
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
        if confirm:
            assert "txHash" in self.response, f"Failed {self.response=}"
        return resp

    def transfer_recurring(
        self,
        transfer_start_epoch=None,
        transfer_end_epoch=None,
        transfer_factor="1",
        transfer_number_of_recurrences=None,
        confirm_transfer=True,
        add_precision=False,
        entity_scope="Individual",
        use_dispatch_strategy=False,
        asset_for_metric=None,
        metric=None,
        window_length=1,  # Add only if metrics is None
        lock_period=1,
        distribution_strategy="ProRata",  # Add only if metrics is None
        markets=None,
        team_scope=None,
        individual_scope="All",
        n_top_performers=None,
        staking_requirement=None,
        notional_twap_requirement=None,
        rank_table=None,  # {int start_rank, int share_ratio}
    ):
        """
        Create a recurring transfer of funds.

        Function can be used to setup a recurring transfer of funds between two keys or
        between a key and a network reward pool. If funding a reward pool, a dispatch
        strategy can be specified to fund a specific pool.

        Args:
            from_key_name (str):
                The key name of the source account.
            from_account_type (vega_protos.vega.AccountType):
                The account type of the source account.
            to_account_type (vega_protos.vega.AccountType):
                The account type of the destination account.
            distribution_strategy (vega_protos.vega.DistributionStrategy)
                Controls how the reward is distributed between qualifying parties
            window_length (int)
                Number of epochs to evaluate the metric on
            asset (str):
                The id of the asset to transfer.
            amount (float):
                The amount of the asset to transfer.
            to_key_name (Optional[str], optional):
                The key name of the destination account. Defaults to None.
            reference (Optional[str], optional):
                A reference string for the transfer. Defaults to None.
            from_wallet_name (Optional[str], optional):
                The name of the source wallet. Defaults to None.
            to_wallet_name (Optional[str], optional):
                The name of the destination wallet. Defaults to None.
            start_epoch (Optional[int], optional):
                The epoch to start the transfer. Defaults to None (next epoch).
            end_epoch (Optional[int], optional):
                The epoch to end the transfer. Defaults to None (never ends).
            factor (float, optional):
                The factor to adjust the transfer amount by each epoch. Defaults to 1.
            asset_for_metric (Optional[str], optional):
                The asset to use for the dispatch metric. Defaults to None.
            metric (Optional[vega_protos.vega.DispatchMetric], optional):
                The dispatch metric. Defaults to None.
            markets (Optional[List[str]], optional):
                The list of markets to apply the dispatch strategy. Defaults to None.

        Raises:
            Exception:
                If a value is provided for one but not all non-optional
                DispatchStrategy fields.

        """

        if transfer_number_of_recurrences is not None:
            transfer_end_epoch = transfer_start_epoch + transfer_number_of_recurrences
            transfer_end_epoch = transfer_end_epoch

        if add_precision:
            self.transfer_amount = astsMod.scale_to_asset_decimal_places(
                self.transfer_asset, amount=self.transfer_amount
            )

        if use_dispatch_strategy:
            strategy = DispatchStrategy(
                window_length,
                lock_period,
                metric,
                asset_for_metric,
                n_top_performers,
                staking_requirement,
                notional_twap_requirement,
                markets,
                team_scope,
                rank_table,
                entity_scope=entity_scope,
                distribution_strategy=distribution_strategy,
                individual_scope=individual_scope,
            )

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
                    dispatch_strategy=strategy.dispatch_strategy,
                ),
            )
        else:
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
        metric_type=None,
    ):
        if transfer_number_of_recurrences is not None:
            transfer_end_epoch = transfer_start_epoch + transfer_number_of_recurrences
            transfer_end_epoch = transfer_end_epoch

        # TODO: To be reworked when working on referral program feature
        # Set the values for entity and individual scope and distribution strategy
        entity_scope = "Individual"
        individual_scope = "All"
        distribution_strategy = "ProRata"
        window_length = 1

        if self.transfer_to_account_type == "ACCOUNT_TYPE_REWARD_MAKER_PAID_FEES":
            metric_type = "MakerFeesPaid"
        elif self.transfer_to_account_type == "ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES":
            metric_type = "MakerFeesReceived"
        elif self.transfer_to_account_type == "ACCOUNT_TYPE_REWARD_LP_RECEIVED_FEES":
            metric_type = "LPFeesReceived"
        elif self.transfer_to_account_type == "ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS":
            metric_type = "MarketValue"
            asset_for_metric = ""
            distribution_strategy = "Unspecified"
            window_length = 0

        if reward_market_list is None:
            reward_market_list = []

        strategy = DispatchStrategy(
            window_length=window_length,
            asset_for_metric=asset_for_metric,
            metric_type=metric_type,
            markets=reward_market_list,
            entity_scope=entity_scope,
            individual_scope=individual_scope,
            distribution_strategy=distribution_strategy,
        )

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
                dispatch_strategy=strategy.dispatch_strategy,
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

    def transfer_to_reward_account(
        self, reward_market_list=None, asset_for_metric=None, failure_expected=False, confirm_transfer=True
    ):
        if not self.already_scaled:
            self.transfer_amount = astsMod.scale_to_asset_decimal_places(
                asset=self.transfer_asset, amount=self.transfer_amount
            )

        if self.recurring is False:
            if failure_expected:
                self.transfer_oneoff(confirm=False)
            else:
                self.transfer_oneoff()
            # If one off transfer to reward accounts , they will NOT have the market ID
            if confirm_transfer:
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
            transfers = [edge["node"]["transfer"] for edge in response["transfers"]["edges"]]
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


def get_transfer_request_for_party_with_fees(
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
            if expected_no_of_transfers is None and expected_status is None:
                return {"transfers": transfers}
            elif type(expected_no_of_transfers) == int and len(transfers) == expected_no_of_transfers:
                return {"transfers": transfers}
            elif type(expected_status) == str and len(transfers) > 0 and transfers[0]["status"] == expected_status:
                return {"transfers": transfers}
        time.sleep(0.2)
    raise AssertionError(
        f"ListTransfers failed to produce expected data {expected_no_of_transfers=} {expected_status=}"
    )


def get_all_transfers(wait_time=10):
    now = time.time()
    while time.time() <= now + wait_time:
        request = trd_v2.ListTransfersRequest()
        response = api.grpc_stub_trd_data_v2.ListTransfers(request)
        if response:
            response = MessageToDict(response, including_default_value_fields=True)
            transfers = [edge["node"]["transfer"] for edge in response["transfers"]["edges"]]
            return transfers
    raise AssertionError(f"ListTransfers failed to produce expected data - no data")


def get_all_transfers_with_fees(wait_time=10):
    request = trd_v2.ListTransfersRequest()
    max_time = time.time() + wait_time
    while time.time <= max_time:
        resp = api.grpc_stub_trd_data_v2.ListTransfers(request)
        if resp:
            response = MessageToDict(resp, including_default_value_fields=True)
            return [edge["node"] for edge in response["transfers"]["edges"]]
    raise AssertionError("ListTransfers failed to produce expected data - no data")


def wait_for_tranfers_done(transfer_ids, timeout=60):
    """
    Waits until all transfers supplied reach a status of Done
    """
    all_done = False
    start = time.time()
    while not all_done and time.time() < start + timeout:
        transfers = get_all_transfers()
        for tr in transfers:
            try:
                transfer_index = transfer_ids.index(tr["id"])
            except ValueError:
                continue

            if tr["status"] != "STATUS_DONE":
                break
            else:
                transfer_ids.pop(transfer_index)
                logging.info(f"Transfer confirmed {tr}")
        if len(transfer_ids) == 0:
            all_done = True

    assert all_done, f"Did not find all transfers to reach STATUS_DONE, outstanding {transfer_ids}"
    now = time.time()
    logging.info(f"Found all correct transfers in {[now - start]}secs")


def scan_for_transfers_by_id_status(transfer_id, status, amount, rows_reqd=None):
    transfer_events = utils.scan_events(
        busEventTypeDict.get("Transfer")["Name"], search_list=[transfer_id, status, str(amount)], rows_reqd=rows_reqd
    )
    return transfer_events

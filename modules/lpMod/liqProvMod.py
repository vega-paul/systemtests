import json
import logging
import multiprocessing
import threading
import time
import uuid
from google.protobuf.json_format import MessageToDict
from google.protobuf.json_format import MessageToJson
import grpc
from modules import exceptionHandler

import settings
from modules.apiMod import apiMod
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from data_node.api.v2 import trading_data_pb2 as trd_v2
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.utils.enums import LPOrdersFilter
from modules.walletMod import walletsMod
from vega import vega_pb2 as vega
from vega.commands.v1 import commands_pb2 as cmd
from settings import (
    get_base_url,
    peggOrdRef,
    INVALID_TEST_ASSET_ID,
    sla_default_commitment,
    get_context,
    liqProvisionDict,
)


class LiquidityProvider:
    def __init__(
        self,
        market_id=None,
        asset_id=None,
        sla_provider=None,
        commit_amount=None,
        fee=0.3,
        ref=None,
        already_scaled=False,
    ):
        self._api = apiMod.get_api()
        self.market_id = market_id
        self.fee = str(fee)
        self.ref = ref
        self.sla_provider = sla_provider
        self.already_scaled = already_scaled
        self._new_prov_wallet_response = None
        self._amend_prov_wallet_response = None
        self._context = get_context()
        self._cancel_prov_wallet_response = None

        assert self.market_id is not None and type(self.market_id) == str, f"No market ID supplied"

        if asset_id is None:
            self.asset_id = marketsTrading.get_product(self.market_id)["settlementAsset"]
        else:
            self.asset_id = asset_id

        if commit_amount is None:
            commit_amount = settings.sla_default_commitment

        if already_scaled:
            self.commit_amount = commit_amount
        else:
            self.raw_commit_amount = commit_amount
            self.commit_amount = astsMod.scale_to_asset_decimal_places(self.asset_id, self.raw_commit_amount)
            self.already_scaled = True

        # Keep assert commented until we migrate existing tests to use new SLA

        # assert self.trader is not None
        # assert self.commit_amount is not None
        # assert self.fee is not None

    @property
    def new_prov_wallet_response(self):
        return self._new_prov_wallet_response

    @new_prov_wallet_response.setter
    def new_prov_wallet_response(self, response):
        self._new_prov_wallet_response = response

    @property
    def amend_prov_wallet_response(self):
        return self._amend_prov_wallet_response

    @amend_prov_wallet_response.setter
    def amend_prov_wallet_response(self, response):
        self._amend_prov_wallet_response = response

    @property
    def cancel_prov_wallet_response(self):
        return self._cancel_prov_wallet_response

    @cancel_prov_wallet_response.setter
    def cancel_prov_wallet_response(self, response):
        self._cancel_prov_wallet_response = response

    @classmethod
    def log_and_check_lp_status(cls, lp, valid_status=["Pending", "Active", "Undeployed"]):
        valid_status = [liqProvisionDict[status]["Name"] for status in valid_status]

        if "edges" in lp["liquidityProvisions"]:
            if len(lp["liquidityProvisions"]["edges"]) > 0:
                lp_commitment = lp["liquidityProvisions"]["edges"][0]["node"]["commitmentAmount"]
                marketId = lp["liquidityProvisions"]["edges"][0]["node"]["marketId"]
                lp_fee = lp["liquidityProvisions"]["edges"][0]["node"]["fee"]
                lp_id = lp["liquidityProvisions"]["edges"][0]["node"]["id"]
                lp_party_id = lp["liquidityProvisions"]["edges"][0]["node"]["partyId"]
                lp_status = lp["liquidityProvisions"]["edges"][0]["node"]["status"]
                lp_ref = lp["liquidityProvisions"]["edges"][0]["node"]["reference"]
                logging.info(
                    f"LP {marketId=} {lp_status=} {lp_id=} {lp_ref=} {lp_commitment=} {lp_fee=} {lp_party_id=}"
                )

                assert lp_status in valid_status, "LP is not in a recoverable status!!"
            else:
                logging.info(f"No LP data to log")
        else:
            logging.info(f"LP API returns empty response - no data to log")

    def _get_recent_lp_trader(self, market_lps):
        if len(market_lps) == 1:
            json_lps = market_lps[0]["node"]
            lp_party = json_lps["partyId"]
        else:
            lps_ascending = sorted(market_lps, key=lambda d: d["node"]["updatedAt"])[
                0
            ]  # may need to sort ascending by created ts
            lp = lps_ascending["node"]
            lp_party = lp["partyId"]
            logging.info(
                f"Multiple LPs exist for this market - using earliest updated LP record to find provider to top-up"
            )
        lp_trader = utils.inverse_trader_lookup(self._context, lp_party)
        return lp_trader

    def _build_request(self, request_template):
        assert self.market_id is not None
        request_template.market_id = self.market_id
        request_template.commitment_amount = str(self.commit_amount)
        request_template.fee = self.fee

        if self.ref is None:
            self.ref = utils.stringRand(15)
        request_template.reference = self.ref
        return request_template

    def _get_lps(
        self,
        filter: LPOrdersFilter = LPOrdersFilter.MARKET,
        live=True,
        expected_count=None,
        expected_commitment_amount=None,
        max_wait=5,
    ):
        match filter:
            case LPOrdersFilter.TRADER_AND_MARKET:
                request = trd_v2.ListLiquidityProvisionsRequest(
                    market_id=self.market_id, party_id=self._context["pubkeys"][self.sla_provider], live=live
                )
            case LPOrdersFilter.REFERENCE_AND_MARKET:
                request = trd_v2.ListLiquidityProvisionsRequest(market_id=self.market_id, reference=self.ref, live=live)
            case LPOrdersFilter.TRADER:
                request = trd_v2.ListLiquidityProvisionsRequest(
                    party_id=self._context["pubkeys"][self.sla_provider], live=live
                )
            case _:
                request = trd_v2.ListLiquidityProvisionsRequest(market_id=self.market_id, live=live)

        jsons = {}
        logged_found_less_expected = False
        logged_found_expected_commitment_amt = False
        start = time.time()
        while time.time() - start <= max_wait:
            response = self._api.grpc_stub_trd_data_v2.ListLiquidityProvisions(request)
            jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
            lps = jsons["liquidityProvisions"]["edges"]

            if expected_commitment_amount is not None:
                if lps[0]["node"]["commitmentAmount"] != str(expected_commitment_amount):
                    logging.info(f"LP commitment amount not yet updated, waiting ...")
                    continue
                else:
                    logged_found_expected_commitment_amt = True

            if expected_count is not None:
                total_lps = len(lps)
                if total_lps == expected_count:
                    logging.info(f"Found expected number of LPs")
                    return lps
                elif total_lps < expected_count:
                    if not logged_found_less_expected:
                        logging.info(f"Not yet found expected number of LPs")
                        logged_found_less_expected = True
                    continue
                else:
                    logging.info(f"Found more {total_lps} lp orders than expected {expected_count}!")
                    return lps
            else:
                # just return what we find
                return lps

        if expected_commitment_amount is not None and not logged_found_expected_commitment_amt:
            raise AssertionError(
                f"LP commitment amount not updated for LPs for market {self.market_id=} {self.sla_provider=} {self.ref=} {expected_commitment_amount=}"
            )

        # Raise error if we reach this point
        raise AssertionError(
            f"Did not find expected LPs for market {self.market_id=} {self.sla_provider=} {self.ref=} {expected_count=}"
        )

    def _api_build_request_variables(self, trader=True, marketId=True):
        variables = {}
        if trader is True and marketId is True:
            variables = {"marketId": self.market_id, "partyId": self._context["pubkeys"][self.sla_provider]}
        elif trader is True:
            variables = {"partyId": self._context["pubkeys"][self.sla_provider]}
        else:
            #  marketId is True
            variables = {"marketId": self.market_id}
        return variables

    def _rest_get_fee_share(self, trader=True, marketId=True):
        lp_feeshare_endpoint = "/api/v2/liquidity/providers"
        data_node_url = get_base_url()["data_rest_url"]
        variables = self._api_build_request_variables(trader, marketId)

        return (
            apiMod.get_api().get_rest(rest_base_url=data_node_url, urls=[lp_feeshare_endpoint], params=variables).json()
        )

    def rest_get_lp_fee_share(self):
        return self._rest_get_fee_share(trader=True, marketId=False)

    def rest_get_lp_market_fee_share(self):
        return self._rest_get_fee_share()

    def rest_get_market_fee_share(self):
        return self._rest_get_fee_share(trader=False, marketId=False)

    def _gql_get_fee_share(self, trader=True, marketId=True):
        gqlQuery = "query ($partyId:ID, $marketId:ID) {liquidityProviders (partyId:$partyId, marketId:$marketId) {edges {node {partyId marketId feeShare{party {id} equityLikeShare averageEntryValuation averageScore virtualStake}}}}}"

        variables = self._api_build_request_variables(trader, marketId)
        return apiMod.API.execute_graphql_query(gqlQuery, variables)

    def gql_get_lp_fee_share(self):
        return self._gql_get_fee_share(trader=True, marketId=False)

    def gql_get_lp_market_fee_share(self):
        return self._gql_get_fee_share()

    def gql_get_market_fee_share(self):
        return self._gql_get_fee_share(trader=False, marketId=True)

    def _grpc_get_fee_share(self, trader=True, marketId=True):
        request = None
        if trader is True and marketId is True:
            request = trd_v2.ListLiquidityProvidersRequest(
                market_id=self.market_id, party_id=self._context["pubkeys"][self.sla_provider]
            )
        elif trader is True:
            request = trd_v2.ListLiquidityProvidersRequest(party_id=self._context["pubkeys"][self.sla_provider])
        else:
            #  marketId is True
            request = trd_v2.ListLiquidityProvidersRequest(market_id=self.market_id)

        try:
            response = apiMod.get_api().grpc_stub_trd_data_v2.ListLiquidityProviders(request)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                exceptionHandler.get_status_metadata(e)
            else:
                raise e
        except Exception as e:
            raise e

        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        return jsons

    def get_market_fee_share(self):
        return self._grpc_get_fee_share(trader=False, marketId=True)

    def get_lp_market_fee_share(self):
        return self._grpc_get_fee_share()

    def get_lp_fee_share(self):
        return self._grpc_get_fee_share(trader=True, marketId=False)

    def top_up_provider(self):
        asset_name = next(key for key, value in settings.context.items() if value == self.asset_id)
        # do we have an existing LP(s) for this market
        market_lps = self.get_lps_by_market(expected_count=None, live=False)

        if len(market_lps) == 0:
            logging.info(f"No LP exists for market - no provider to top-up")
            return

        else:
            lp_trader = self._get_recent_lp_trader(market_lps)
            networkMod.top_up_asset_balance([lp_trader], asset=asset_name)

    def new_provision(self, error_msg=None, confirm=True, create_new_provider=False):
        if self.sla_provider is None or create_new_provider:
            asset_name = next((key for key, value in settings.context.items() if value == self.asset_id))
            self.sla_provider = marketsTrading.traders(
                settings.context,
                deposit=True,
                asset_to_deposit=asset_name,
                trader_type=settings.sla_party,
                new_trader_set=True,
            )[0]

        request_template = cmd.LiquidityProvisionSubmission()
        request = self._build_request(request_template)
        logging.info(
            f"New liquidity provision request {self.market_id=} {self.sla_provider=} {self.commit_amount=} {self.fee=} {self.ref=}"
        )

        req = {"liquidityProvisionSubmission": MessageToDict(request, including_default_value_fields=True)}
        self.new_prov_wallet_response = walletsMod.wallet_sign_submit_txn_v2(self._context, self.sla_provider, req)
        logging.info(f"New liquidity provision response is: {self.new_prov_wallet_response=} ")
        wallet_response = walletsMod.verify_wallet_response(self.new_prov_wallet_response, error_msg)
        if confirm:
            confirm_lp_state([wallet_response["txHash"], "STATUS_ACTIVE"])

    def cancel_provision(self, error_msg=None, confirm=True):
        logging.info(f"Cancel liquidity provision {self.market_id=} {self.sla_provider=} {confirm=}")

        submission = cmd.LiquidityProvisionCancellation(market_id=self.market_id)
        req = {"liquidityProvisionCancellation": MessageToDict(submission, including_default_value_fields=True)}
        self.cancel_prov_wallet_response = walletsMod.wallet_sign_submit_txn_v2(self._context, self.sla_provider, req)
        logging.info(f"Cancel liquidity provision response is: {self.cancel_prov_wallet_response=}")
        wallet_response = walletsMod.verify_wallet_response(self.cancel_prov_wallet_response, error_msg)
        if confirm:
            # warning - cancellations outside opening auction complete at end of epoch
            confirm_lp_state([wallet_response["txHash"], "STATUS_CANCELLED"])

    def amend_provision(
        self, commit_amount=None, fee=None, ref=None, error_msg=None, already_scaled=None, confirm=True
    ):
        if already_scaled is not None:
            self.already_scaled = already_scaled

        old_commit_amount = self.commit_amount
        old_fee = self.fee
        old_ref = self.ref
        old_already_scaled = self.already_scaled

        if commit_amount is not None:
            self.commit_amount = str(commit_amount)
            if not self.already_scaled:
                self.commit_amount = astsMod.scale_to_asset_decimal_places(self.asset_id, amount=self.commit_amount)

        if fee is not None:
            self.fee = str(fee)

        if ref is not None:
            self.ref = ref

        if already_scaled is not None:
            self.already_scaled = already_scaled

        if not self.already_scaled:
            self.commit_amount = astsMod.scale_to_asset_decimal_places(self.asset_id, self.commit_amount)
            self.already_scaled = True

        request_template = cmd.LiquidityProvisionAmendment()
        request = self._build_request(request_template)
        logging.info(
            f"Amend liquidity provision {self.market_id=} {self.sla_provider=} {self.commit_amount=} {self.fee=} {self.ref=}"
        )

        req = {"liquidityProvisionAmendment": MessageToDict(request, including_default_value_fields=True)}
        self.amend_prov_wallet_response = walletsMod.wallet_sign_submit_txn_v2(self._context, self.sla_provider, req)
        logging.info(f"Amend liquidity provision response is: {self.amend_prov_wallet_response=} ")
        wallet_response = walletsMod.verify_wallet_response(self._amend_prov_wallet_response, error_msg)

        if confirm:
            confirm_lp_state([wallet_response["txHash"], "STATUS_ACTIVE"])
            self.get_lps_by_market_trader(expected_commitment_amount=self.commit_amount)

        if error_msg:  # revert attributes as error confirmed
            self.commit_amount = old_commit_amount
            self.fee = old_fee
            self.ref = old_ref
            self.already_scaled = old_already_scaled

    def cancel_market_lps(self):
        """
        Cancel all lps and LP orders
        """
        logging.info(f"Cancel all lps and LP orders on {self.market_id=}")
        lps = self.get_lps_by_market(max_wait=1)

        for lp_nodes in lps:
            lp = lp_nodes["node"]
            lp_trader = utils.inverse_trader_lookup(self._context, lp["partyId"])
            # cancel LP
            liq_prov = LiquidityProvider(market_id=self.market_id, sla_provider=lp_trader)
            liq_prov.cancel_provision()
            utils.get_transaction_result([liq_prov.cancel_prov_wallet_response["txHash"], "STATUS_CANCELLED"])
            # cancel LP orders
            ordersMod.cancel_traders_orders(settings.context, [lp_trader])
        return

    def get_lps_by_market_trader(self, live=True, expected_count=None, expected_commitment_amount=None, max_wait=5):
        return self._get_lps(
            LPOrdersFilter.TRADER_AND_MARKET, live, expected_count, expected_commitment_amount, max_wait
        )

    def get_lps_by_trader(self, live=True, expected_count=None, max_wait=5):
        return self._get_lps(LPOrdersFilter.TRADER, live, expected_count, max_wait=max_wait)

    def get_lps_by_market_reference(self, live=True, expected_count=None, max_wait=5):
        lps = self._get_lps(LPOrdersFilter.REFERENCE_AND_MARKET, live, expected_count, max_wait=max_wait)
        try:
            return lps[0]["node"]
        except IndexError:
            return []
        except KeyError:
            return []

    def get_lps_by_market(self, live=True, expected_count=None, max_wait=5):
        return self._get_lps(LPOrdersFilter.MARKET, live, expected_count, max_wait=max_wait)

    def wait_for_lp_state(self, live=True, expected_count=1, max_wait=10, state_reqd="STATUS_ACTIVE"):
        now = time.time()
        while now + max_wait > time.time():
            # Cancelled LP event does not emit REFERENCE
            lps = self._get_lps(LPOrdersFilter.TRADER_AND_MARKET, live, expected_count, max_wait=max_wait)
            try:
                lp = lps[0]["node"]
            except KeyError or IndexError:
                continue
            current_state = lp["status"]
            if current_state == state_reqd:
                return
            else:
                logging.info(f"Waiting for LP {current_state=} {state_reqd=}")
                time.sleep(0.5)
        raise AssertionError(f"Unable to find LP at {state_reqd=} for {self.market_id=} {self.ref=}")

    def submit_sla(
        self,
        submit_orders=True,
        buy_price=None,
        sell_price=None,
        order_size=None,
        error_msg=None,
        already_scaled=False,
        use_previous_lp=False,
    ):
        logging.info(f"[{type(self).__name__.upper()}] SLA setup...")

        if use_previous_lp:
            market_lps = self.get_lps_by_market(expected_count=None, live=False)
            assert len(market_lps) > 0, f"Expecting market to have had a liquidity provider in the past"
            self.sla_provider = self._get_recent_lp_trader(market_lps)

        if self.sla_provider is None:
            asset_name = next((key for key, value in settings.context.items() if value == self.asset_id))
            self.sla_provider = marketsTrading.traders(
                settings.context,
                deposit=True,
                asset_to_deposit=asset_name,
                trader_type=settings.sla_party,
                new_trader_set=True,
            )[0]

        self.new_provision(error_msg)

        if error_msg is not None:
            assert self.get_lps_by_market_reference()["status"] == "STATUS_ACTIVE"

        if not submit_orders:
            return

        if order_size is None:
            total_order_size = self.raw_commit_amount
        else:
            total_order_size = order_size
        if not already_scaled:
            total_order_size = marketsTrading.apply_position_precision(self.market_id, size=total_order_size)

        buy_price = 1 if buy_price is None else buy_price
        sell_price = 10000 if sell_price is None else sell_price

        # use un scaled commitment
        if not already_scaled:
            buy_price = marketsTrading.apply_market_precision(self.market_id, price=buy_price)
            sell_price = marketsTrading.apply_market_precision(self.market_id, price=sell_price)

        if not multiprocessing.current_process().daemon:
            order_profile_dict = [
                {
                    "market": self.market_id,
                    "size": total_order_size,
                    "price": buy_price,
                    "side": "Buy",
                    "trader": self.sla_provider,
                    "tforce": "GTC",
                    "already_scaled": True,
                },
                {
                    "market": self.market_id,
                    "size": 1,
                    "price": sell_price,
                    "side": "Sell",
                    "trader": self.sla_provider,
                    "tforce": "GTC",
                    "already_scaled": True,
                },
            ]
            utils.submit_to_pool(self._context, ordersMod.limit_order_submit, order_profile_dict)
        else:
            ordersMod.limit_order_submit(
                self._context,
                size=total_order_size,
                price=buy_price,
                market=self.market_id,
                side="Buy",
                trader=self.sla_provider,
                tforce="GTC",
                already_scaled=True,
            )
            ordersMod.limit_order_submit(
                self._context,
                size=1,
                price=sell_price,
                market=self.market_id,
                side="Sell",
                trader=self.sla_provider,
                tforce="GTC",
                already_scaled=True,
            )

    #  -------------------------- OLD LP ------------------------------
    #  This can all be removed and replaced with the above methods
    #  LiqProvisionSubmission > new_provision
    #  LiqProvisionCancellation > cancel_provision
    #  LiqProvisionAmendment > amend_provision
    #  GetLiqProvOrders > get_lps
    #  cancel_additional_lps > cancel_additional_lps (single input param)
    #
    #  The methods below will be removed. LP orders are treated as regular orders and OrdersMod
    #  should be used to handle lp orders
    #  Methods to be removed:
    #  LiqProOrderShapes, top_up_default_lp_provider, build_liq_profile, ProvideLiquidity, AmendLiquidity

    def LiqProvisionSubmission(
        self,
        context,
        marketId=None,
        trader=None,
        commitAmt=None,
        fee=None,
        sells=None,
        buys=None,
        ref=None,
        error_msg=None,
    ):
        submission = cmd.LiquidityProvisionSubmission(market_id=marketId)
        submission.fee = str(fee)
        submission.commitment_amount = str(commitAmt)
        submission.buys.extend(buys)
        submission.sells.extend(sells)
        submission.reference = ref
        req = {"liquidityProvisionSubmission": MessageToDict(submission, including_default_value_fields=True)}
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        logging.info(f"Liquidity submission response was: {wallet_response=} ")
        if "txHash" not in wallet_response:
            return wallet_response

        if error_msg:
            txHash = wallet_response["txHash"]
            tx_error = utils.find_failed_transaction_by_hash(txHash)
            assert len(tx_error) > 0, f"Cant find event failed transaction result for {txHash}"
            assert (
                error_msg in json.loads(tx_error)["transactionResult"]["failure"]["error"]
            ), f"Error message mismatch {error_msg} in {tx_error}"
        return wallet_response

    def LiqProvisionCancellation(self, context, trader, marketId=None, confirm=True):
        logging.info(f"Submitting LP order cancellation {marketId=} {trader=}")
        submission = cmd.LiquidityProvisionCancellation(market_id=marketId)
        req = {"liquidityProvisionCancellation": MessageToDict(submission, including_default_value_fields=True)}
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        assert "txHash" in wallet_response
        if confirm:
            utils.get_transaction_result([wallet_response["txHash"], "STATUS_CANCELLED"])
        return wallet_response

    def LiqProvisionAmendment(
        self,
        context,
        marketId=None,
        trader=None,
        commitAmt=None,
        fee=None,
        sells=None,
        buys=None,
        ref=None,
    ):
        submission = cmd.LiquidityProvisionAmendment(market_id=marketId)
        submission.fee = str(fee)
        submission.commitment_amount = str(commitAmt)
        submission.buys.extend(buys)
        submission.sells.extend(sells)
        submission.reference = ref
        req = {"liquidityProvisionAmendment": MessageToDict(submission, including_default_value_fields=True)}
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        return wallet_response

    def LiqProOrderShapes(self, shapeL=None, market=None, prec=None):
        ordList = []
        if shapeL is None:
            return ordList
        if len(shapeL[0]) > 0:
            for i in range(len(shapeL)):
                offset = str(shapeL[i][2])
                if prec is not None:
                    offset_prec = marketsTrading.apply_market_precision(
                        market=None, price=offset, market_precision=prec
                    )
                else:
                    if market is not None:
                        offset_prec = marketsTrading.apply_market_precision(market=market, price=offset)
                    else:
                        offset_prec = offset
                lpord = vega.LiquidityOrder(
                    reference=peggOrdRef.get(shapeL[i][1])["Val"],
                    proportion=int((shapeL[i][0])),
                    offset=str(offset_prec),
                )
                ordList.append(lpord)
        return ordList

    def build_liq_profile(
        self,
        assetId: str = None,
        commitment: int = None,
        fee: str = None,
        already_scaled=False,
        sell_shape=None,
        buy_shape=None,
    ):
        # shape=proportion, reference, offset
        assert assetId is not None
        commitment = sla_default_commitment if commitment is None else commitment
        fee = "0.3" if fee is None else fee
        sell_shape = (
            [{"proportion": 13, "reference": "bestOfferPrice", "offset": 1}] if sell_shape is None else sell_shape
        )
        buy_shape = [{"proportion": 2, "reference": "bestBidPrice", "offset": 1}] if buy_shape is None else buy_shape

        liqProvDict = dict()
        if assetId == INVALID_TEST_ASSET_ID:
            already_scaled = True
        if already_scaled:
            liqProvDict["commitment"] = commitment
        else:
            liqProvDict["commitment"] = astsMod.scale_to_asset_decimal_places(assetId, commitment)
        liqProvDict["fee"] = fee

        sell_shapes = []
        buy_shapes = []

        for ss_dict in sell_shape:
            if type(ss_dict) == dict:
                sell_shapes.append(list(ss_dict.values()))
            if type(ss_dict) == list:
                assert len(ss_dict) == 3
                sell_shapes.append(ss_dict)
        for bs_dict in buy_shape:
            if type(bs_dict) == dict:
                buy_shapes.append(list(bs_dict.values()))
            if type(bs_dict) == list:
                assert len(bs_dict) == 3
                buy_shapes.append(bs_dict)

        liqProvDict["buy_shape"] = buy_shapes
        liqProvDict["sell_shape"] = sell_shapes
        return liqProvDict

    def GetLiqProvOrders(
        self, context, partyId=None, marketId=None, live=True, reference=None, expected_count=0, max_wait=5
    ):
        if partyId is None and reference is None:
            request = trd_v2.ListLiquidityProvisionsRequest(market_id=marketId, live=live)
        elif partyId in context["pubkeys"]:
            request = trd_v2.ListLiquidityProvisionsRequest(
                market_id=marketId, party_id=context["pubkeys"][partyId], live=live
            )
        elif reference is not None:
            request = trd_v2.ListLiquidityProvisionsRequest(market_id=marketId, reference=reference, live=live)
        jsons = {}
        logged_found_less_expected = False
        start = time.time()
        while time.time() - start <= max_wait:
            response = self._api.grpc_stub_trd_data_v2.ListLiquidityProvisions(request)
            jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
            if expected_count > 0:
                total_lps = len(jsons["liquidityProvisions"]["edges"])
                if total_lps == expected_count:
                    logging.info(f"Found expected number of LPs")
                    return jsons
                elif total_lps < expected_count:
                    if not logged_found_less_expected:
                        logging.info(f"Not yet found expected number of LPs")
                        logged_found_less_expected = True
                    continue
                else:
                    logging.info(f"Found more {total_lps} lp orders than expected {expected_count}!")
                    return jsons
            else:
                if len(jsons["liquidityProvisions"]["edges"]) == 0:
                    time.sleep(0.2)
                else:
                    return jsons
        if expected_count > 0:
            raise AssertionError(
                f"Did not find expected LPs for market {marketId=} {partyId=} {reference=} {expected_count=}"
            )
        else:
            return jsons

    def ProvideLiquidity(
        self,
        context,
        marketId=None,
        trader=None,
        commitment=None,
        fee=None,
        buyshape=None,
        sellshape=None,
        ref=None,
        already_scaled=False,
        error_msg=None,
    ):
        assert commitment is not None, "Must provide commitment when creating an LP"
        bshp = self.LiqProOrderShapes(buyshape, market=marketId)
        sshp = self.LiqProOrderShapes(sellshape, market=marketId)
        if not already_scaled:
            asset = marketsTrading.get_product(marketId)["settlementAsset"]
            commitment_prec = astsMod.scale_to_asset_decimal_places(asset=asset, amount=commitment)
        else:
            commitment_prec = commitment
        # Most places from where this function is called, the ref is set to some random 10 characters
        # This now is being replaced by a more meaningful reference
        if ref is None:
            ref = f"LIQPROV-{context['current_test_name'][:82]}-{str(uuid.uuid4())[:8]}"
        return self.LiqProvisionSubmission(
            context,
            marketId=marketId,
            trader=trader,
            commitAmt=commitment_prec,
            fee=fee,
            sells=sshp,
            buys=bshp,
            ref=ref,
            error_msg=error_msg,
        )

    def AmendLiquidity(
        self,
        context,
        marketId=None,
        trader=None,
        commitment=None,
        fee=None,
        buyshape=None,
        sellshape=None,
        ref="",
    ):
        bshp = self.LiqProOrderShapes(buyshape, market=marketId)
        sshp = self.LiqProOrderShapes(sellshape, market=marketId)
        asset = marketsTrading.get_product(marketId)["settlementAsset"]
        commitment_prec = astsMod.scale_to_asset_decimal_places(asset=asset, amount=commitment)
        return self.LiqProvisionAmendment(
            context,
            marketId=marketId,
            trader=trader,
            commitAmt=commitment_prec,
            fee=fee,
            sells=sshp,
            buys=bshp,
            ref=ref,
        )

    def cancel_additional_lps(self, context, marketId):
        """
        Cancel all lps except the first one
        """
        logging.info(f"Remove all but first LP on {self.market_id=}")
        all_lp_for_market = self.GetLiqProvOrders(context, marketId=marketId)
        lps = all_lp_for_market["liquidityProvisions"]["edges"]

        # consider first LP found to be the market default
        first_id = None
        default_lp = None
        for lp_nodes in lps:
            lp = lp_nodes["node"]
            if first_id is None:
                first_id = lp["id"]
                default_lp = lp
                continue
            assert lp["id"] != first_id
            lp_trader = utils.inverse_trader_lookup(context, lp["partyId"])
            self.LiqProvisionCancellation(context, lp_trader, marketId=marketId)
        return default_lp


def min_lp_commitment(asset_id):
    minLpStakeQuantumMultiple = networkMod.get_network_param(
        "market.liquidityProvision.minLpStakeQuantumMultiple"
    ).network_parameter.value

    quantum = astsMod.get_asset_by_id(asset_id)["details"]["quantum"]
    return int(quantum) * int(minLpStakeQuantumMultiple)


def wait_for_liquidity_fee_distribution(market_id, sla_party, asset_id, fee):
    """
    Scans events for the account record which shows a token movement of liquidity fees
    in the market settlement asset from the trade aggressor to the LP party
    """
    confirmed_lfee_dist = utils.scan_events(
        settings.busEventTypeDict.get("Account")["Name"],
        search_list=[
            "ACCOUNT_TYPE_LP_LIQUIDITY_FEES",
            market_id + sla_party + asset_id,
            fee,
        ],
        rows_reqd=1,
    )
    assert len(confirmed_lfee_dist) > 0, f"Cannot confirm liquidity fee distribution to sla_party"
    logging.info(f"Confirmed liquidity fee {fee} distributed to LP {sla_party} {market_id=} {asset_id=}")


def wait_for_ledger_movement(type, market_id, party, asset_id, amount, wait=30):
    """
    Scans events for the ledger record which shows a token movement of liquidity fees
    in the market settlement asset from the trade aggressor to the LP party
    """

    assert wait > 10, f"Wait time too small"
    found = False
    now = time.time()
    while not found and now + wait > time.time():
        confirmed_lfee_dist = utils.scan_events(
            settings.busEventTypeDict.get("Txfer")["Name"],
            search_list=[market_id, party, asset_id, amount],
        )
        found = False
        for e in confirmed_lfee_dist:
            e_json = json.loads(e)
            entries = e_json["ledgerMovements"]["ledgerMovements"][0]["entries"]
            for entry in entries:
                try:
                    if entry["toAccount"]["assetId"] == asset_id:
                        if entry["toAccount"]["owner"] == party:
                            if entry["toAccount"]["marketId"] == market_id:
                                if entry["amount"] == str(amount):
                                    if entry["type"] == type:
                                        found = True
                                        break
                except KeyError as err:
                    logging.info(f"Found invalid account entry {entry=}")
                    continue
        if found:
            break
    assert found, f"Cannot find ledger movement for {type=} {market_id=} {party=} {asset_id=} {amount=}"


def get_fees_from_trade(trade: dict):
    """
    Depending trade aggressor, extract fees and return
    Expects trade param to be a dict
    """
    aggressor = trade["aggressor"]
    if aggressor == "SIDE_BUY":
        fees = trade["buyerFee"]
    else:
        fees = trade["sellerFee"]

    return {
        "makerFee": fees["makerFee"],
        "infrastructureFee": fees["infrastructureFee"],
        "liquidityFee": fees["liquidityFee"],
    }


def confirm_lp_state(attributes: list, timeout=10):
    logging.info(f"Scanning for LP provision event using {attributes=}")
    evts = utils.scan_events(
        utils.busEventTypeDict.get("LiqProvision")["Name"],
        search_list=attributes,
        tmout=time.time() + timeout,
        rows_reqd=1,
    )
    assert len(evts) > 0
    logging.info(f"Found liquidity provision event: {evts=}")

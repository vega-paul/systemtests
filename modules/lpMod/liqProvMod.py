import json
import logging
import time
import uuid
from google.protobuf.json_format import MessageToDict
from google.protobuf.json_format import MessageToJson

import settings
from modules.apiMod import apiMod
from decorators import timefunc
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from data_node.api.v2 import trading_data_pb2 as trd_v2
from modules.orderMod import ordersMod
from modules.utils import utils
from modules.utils.enums import LPOrdersFilter
from modules.walletMod import walletsMod
from vega import vega_pb2 as vega
from vega.commands.v1 import commands_pb2 as cmd
from settings import peggOrdRef, INVALID_TEST_ASSET_ID, sla_default_commitment, get_context, liqProvisionDict


class LiquidityProvider:
    def __init__(
        self, asset_id, market_id=None, trader=None, commit_amount=None, fee=None, ref=None, already_scaled=False
    ):
        self._api = apiMod.get_api()
        self.market_id = market_id
        self.trader = trader
        if commit_amount is None:
            commit_amount = settings.sla_default_commitment
            raw_commit_amount = commit_amount
        if not already_scaled:
            raw_commit_amount = commit_amount
            commit_amount = astsMod.scale_to_asset_decimal_places(asset_id, commit_amount)
        self.commit_amount = str(commit_amount)
        self.raw_commit_amount = raw_commit_amount
        self.fee = str(fee)
        self.ref = ref
        self.asset_id = (asset_id,)

        self._new_prov_wallet_response = None
        self._amend_prov_wallet_response = None
        self._context = get_context()
        self._cancel_prov_wallet_response = None

        # Keep assert commented until we migrate existing tests to use new SLA
        # assert self.marketId is not None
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

    def _build_request(self, request_template):
        request_template.market_id = self.market_id
        request_template.commitment_amount = self.commit_amount
        request_template.fee = self.fee

        if self.ref is None:
            self.ref = utils.stringRand(15)
        request_template.reference = self.ref

        return request_template

    def _get_lp_orders(self, filter: LPOrdersFilter = LPOrdersFilter.MARKET, live=True, expected_count=0, max_wait=5):
        match filter:
            case LPOrdersFilter.TRADER_AND_MARKET:
                request = trd_v2.ListLiquidityProvisionsRequest(
                    market_id=self.market_id, party_id=self._context["pubkeys"][self.trader], live=live
                )
            case LPOrdersFilter.REFERENCE_AND_MARKET:
                request = trd_v2.ListLiquidityProvisionsRequest(market_id=self.market_id, reference=self.ref, live=live)
            case _:
                request = trd_v2.ListLiquidityProvisionsRequest(market_id=self.market_id, live=live)

        jsons = {}
        logged_found_less_expected = False
        start = time.time()
        while time.time() - start <= max_wait:
            response = self._api.grpc_stub_trd_data_v2.ListLiquidityProvisions(request)
            jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
            lp_orders = jsons["liquidityProvisions"]["edges"]
            if expected_count > 0:
                total_lps = len(lp_orders)
                if total_lps == expected_count:
                    logging.info(f"Found expected number of LPs")
                    return lp_orders
                elif total_lps < expected_count:
                    if not logged_found_less_expected:
                        logging.info(f"Not yet found expected number of LPs")
                        logged_found_less_expected = True
                    continue
                else:
                    logging.info(f"Found more {total_lps} lp orders than expected {expected_count}!")
                    return lp_orders
            else:
                if len(lp_orders) == 0:
                    time.sleep(0.2)
                else:
                    return lp_orders

        if expected_count > 0:
            raise AssertionError(
                f"Did not find expected LPs for market {self.market_id=} {self.trader=} {self.ref=} {expected_count=}"
            )
        else:
            return lp_orders

    def new_provision(self, error_msg=None):
        request_template = cmd.LiquidityProvisionSubmission()
        request = self._build_request(request_template)
        logging.info(
            f"New liquidity provision request {self.market_id=} {self.trader=} {self.commit_amount=} {self.fee=} {self.ref=}"
        )

        req = {"liquidityProvisionSubmission": MessageToDict(request, including_default_value_fields=True)}
        self.new_prov_wallet_response = walletsMod.wallet_sign_submit_txn_v2(self._context, self.trader, req)
        logging.info(f"New liquidity provision response is: {self.new_prov_wallet_response=} ")
        walletsMod.verify_wallet_response(self.new_prov_wallet_response, error_msg)

    def cancel_provision(self, error_msg=None):
        logging.info(f"Cancel liquidity provision {self.market_id=} {self.trader=}")

        submission = cmd.LiquidityProvisionCancellation(market_id=self.market_id)
        req = {"liquidityProvisionCancellation": MessageToDict(submission, including_default_value_fields=True)}
        self.cancel_prov_wallet_response = walletsMod.wallet_sign_submit_txn_v2(self._context, self.trader, req)
        logging.info(f"Cancel liquidity provision response is: {self.cancel_prov_wallet_response=} ")

        walletsMod.verify_wallet_response(self.cancel_prov_wallet_response, error_msg)

    def amend_provision(
        self,
        commit_amount=None,
        fee=None,
        ref=None,
        error_msg=None,
    ):
        if commit_amount is not None:
            self.commit_amount = str(commit_amount)

        if fee is not None:
            self.fee = str(fee)

        if ref is not None:
            self.ref = ref

        request_template = cmd.LiquidityProvisionAmendment()
        request = self._build_request(request_template)
        logging.info(
            f"Amend liquidity provision {self.market_id=} {self.trader=} {self.commit_amount=} {self.fee=} {self.ref=}"
        )

        req = {"liquidityProvisionAmendment": MessageToDict(request, including_default_value_fields=True)}
        self.amend_prov_wallet_response = walletsMod.wallet_sign_submit_txn_v2(self._context, self.trader, req)
        logging.info(f"Amend liquidity provision response is: {self.cancel_prov_wallet_response=} ")
        walletsMod.verify_wallet_response(self._amend_prov_wallet_response, error_msg)

    def cancel_additional_lps_on_market(self):
        """
        Cancel all lps except the first one

        BEWARE: SHOULD ONLY USE IN TEST FIXTURES
        LPs in a natural scenario are not able to cancel their provisions using liquidityProvisionCancellation.
        LP cancellation is affectively LiquidityProvisionAmendment with commit_amount=0

        """
        logging.info(f"Remove all but first LP on {self.market_id=}")
        lps = self.get_lp_orders_by_market()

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
            lp_trader = utils.inverse_trader_lookup(self._context, lp["partyId"])
            self.LiqProvisionCancellation(self._context, lp_trader, marketId=self.market_id)
        return default_lp

    def get_lp_orders_by_market_trader(self, live=True, expected_count=0, max_wait=5):
        return self._get_lp_orders(LPOrdersFilter.TRADER_AND_MARKET, live, expected_count, max_wait)

    def get_lp_orders_by_market_reference(self, live=True, expected_count=0, max_wait=5):
        lps = self._get_lp_orders(LPOrdersFilter.REFERENCE_AND_MARKET, live, expected_count, max_wait)
        try:
            return lps[0]["node"]
        except KeyError or IndexError:
            return []

    def get_lp_orders_by_market(self, live=True, expected_count=0, max_wait=5):
        return self._get_lp_orders(LPOrdersFilter.MARKET, live, expected_count, max_wait)

    def submit_sla(self):
        logging.info(f"Proposal Enacted - submitting liquidity provision {self.commit_amount=} {self.trader=}")
        self.new_provision()
        assert self.get_lp_orders_by_market_reference()["status"] == "STATUS_ACTIVE"

        # use un scaled commitment
        total_order_size = self.raw_commit_amount
        buy_price = marketsTrading.apply_market_precision(self.market_id, price=1)
        sell_price = marketsTrading.apply_market_precision(self.market_id, price=10000)
        order_profile_dict = [
            {
                "market": self.market_id,
                "size": total_order_size,
                "price": buy_price,
                "side": "Buy",
                "trader": self.trader,
                "tforce": "GTC",
                "already_scaled": True,
            },
            {
                "market": self.market_id,
                "size": 1,
                "price": sell_price,
                "side": "Sell",
                "trader": self.trader,
                "tforce": "GTC",
                "already_scaled": True,
            },
        ]
        utils.submit_to_pool(self._context, ordersMod.limit_order_submit, order_profile_dict)

    #  -------------------------- OLD LP ------------------------------
    #  This can all be removed and replaced with the above methods
    #  LiqProvisionSubmission > new_provision
    #  LiqProvisionCancellation > cancel_provision
    #  LiqProvisionAmendment > amend_provision
    #  GetLiqProvOrders > get_lp_orders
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

    def LiqProvisionCancellation(self, context, trader, marketId=None):
        logging.info(f"Submitting LP order cancellation {marketId=} {trader=}")
        submission = cmd.LiquidityProvisionCancellation(market_id=marketId)
        req = {"liquidityProvisionCancellation": MessageToDict(submission, including_default_value_fields=True)}
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        assert "txHash" in wallet_response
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

    @timefunc
    def top_up_default_lp_provider(self, context, market, exception=False):
        """
        Checks if a default LP exists for the market
        Ensures the supplied market has a liquidity profile for the supplied provider, and tops up the provider
        If not we create one using proposer as the LP provider
        if we find the LP we top the feeShare party from the LP data to avoid the LP cancelling
        """
        ref = "default_market_lp"

        logging.info(f"Search for existing market {ref} LPs and topup or create one {market=} {exception=}")

        lp = self.GetLiqProvOrders(context, live=False, reference=ref, marketId=market, max_wait=10)

        def asset_id_from_market(market_id):
            instrument = marketsTrading.get_market(marketId=market_id)["tradableInstrument"]["instrument"]
            if instrument.get("future") is not None:
                return instrument.get("future")["settlementAsset"]
            if instrument.get("perpetual") is not None:
                return instrument.get("perpetual")["settlementAsset"]

            assert False, f"unknown instrument product: {instrument}"

        assetId = asset_id_from_market(market)

        found_lp = False
        if "edges" in lp["liquidityProvisions"]:
            if len(lp["liquidityProvisions"]["edges"]) > 0:
                found_lp = True

        if found_lp:
            self.log_and_check_lp_status(lp)
            lp_provider = lp["liquidityProvisions"]["edges"][0]["node"]["partyId"]
            lp_wallet_id = utils.inverse_trader_lookup(context, lp_provider)
            logging.info(
                f"Found a Market LP {ref} topping up party to reduce risk of distressing the party and undeploying LP"
            )
            # setup/topup lp_provider if provided
            logging.info("Attempting LP party top-up")
            asset_name = next((key for key, value in context.items() if value == assetId))
            networkMod.top_up_asset_balance([lp_wallet_id], asset=asset_name, min_required=100000000)

            # recheck LP
            lp = self.GetLiqProvOrders(context, live=False, partyId=lp_wallet_id, marketId=market, max_wait=10)
            self.log_and_check_lp_status(lp)

        else:
            proposer = governMod.GetProposalByID(propID=market)["data"]["proposal"]["partyId"]
            wallet_id = utils.inverse_trader_lookup(context, proposer)
            logging.info(f"Market has no LP for provider {lp=} - will create one {market} using proposer {wallet_id}")
            liqProv = self.build_liq_profile(assetId)

            result = self.ProvideLiquidity(
                context,
                marketId=market,
                trader=wallet_id,
                commitment=liqProv.get("commitment"),
                fee=liqProv.get("fee"),
                buyshape=liqProv.get("buy_shape"),
                sellshape=liqProv.get("sell_shape"),
                ref=ref,
                already_scaled=True,
            )
            if exception:
                return result
            assert "transactionHash" in result, f"ProvideLiquidity trx failed {result}"
            scan_hash = result["transactionHash"]
            lp_event = utils.scan_events("BUS_EVENT_TYPE_LIQUIDITY_PROVISION", marketId=market, rows_reqd=1)
            if len(lp_event) > 0:
                assert "STATUS_PENDING" in lp_event[0]
                lp = self.GetLiqProvOrders(context, live=False, partyId=wallet_id, marketId=market, max_wait=10)
                self.log_and_check_lp_status(lp)
                return result
            else:
                tx_err = utils.find_tx_errors([market, ref])
                raise AssertionError(
                    f"Could not find liquidityProvisionSubmission event for confirmation {ref=} {tx_err=} {market=} {scan_hash=}"
                )
            return result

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
            market_details = marketsTrading.get_market(marketId=marketId)
            asset = market_details["tradableInstrument"]["instrument"]["future"]["settlementAsset"]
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
        market_details = marketsTrading.get_market(marketId=marketId)
        asset = market_details["tradableInstrument"]["instrument"]["future"]["settlementAsset"]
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

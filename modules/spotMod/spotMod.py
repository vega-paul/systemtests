from __future__ import annotations
import uuid
from decorators import timefunc
from google.protobuf.empty_pb2 import Empty
from modules.govMod.governMod import (
    Proposal,
    Oracle,
    define_price_monitoring_trigger,
)
from modules import utils
from modules import networkMod
import datetime
import logging
from modules.walletMod import walletsMod
from settings import sideDict, tifDict, orderTypeDict

from vega import (
    governance_pb2 as gov,
    markets_pb2 as mrkt,
)
from vega.commands.v1 import commands_pb2 as cmd
import settings
from modules.apiMod.apiMod import get_api
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils
from settings import (
    get_context,
    PROPOSAL_BASE_TIME
)

api = get_api()


class SpotMarket(Proposal):
    """
    class creates spot market object
    """

    _needs_validation_timestamp = False

    def __init__(
        self,
        rmod_ravp=0.001,
        rmodp_r=0.016,
        rmodp_sgm=1.5,
        rmodp_mu=0,
        price_mon_triggers=None,
        maturity=None,
        product="Spot",
        dec=5,
        pos_dec=5,
        ins_code="CRYPTO:VEGA CORE SYS TEST",
        ins_name="BTC/ETH",
        rmod_tau=0.00011407711613050422,
        closeTimeOffset=PROPOSAL_BASE_TIME,
        enactTimeOffset=PROPOSAL_BASE_TIME + 1,  # Can make 0 after https://github.com/vegaprotocol/vega/issues/8477
        close_time=None,
        enact_time=None,
        scaling_factor=5,
        time_window=10,

        base_asset=None,
        quote_asset=None
    ):
        super().__init__()
        self.cmt_amnt = 0
        self.context = get_context()
        self.closeTimeOffset = closeTimeOffset
        self.enactTimeOffset = enactTimeOffset
        self.close_time = close_time
        self.enact_time = enact_time
        self.rmod_ravp = rmod_ravp
        self.rmodp_r = rmodp_r
        self.rmodp_sgm = rmodp_sgm
        self.rmodp_mu = rmodp_mu
        self.price_monitoring_triggers = price_mon_triggers
        self.maturity = maturity
        self.ins_code = ins_code
        self.ins_name = ins_name
        self.product = product
        self.rmod_tau = rmod_tau
        self.dec = dec
        self.pos_dec = pos_dec
        self.time_window = time_window
        self.scaling_factor = scaling_factor

        if base_asset is None:
            self.base_asset = self.context["base_asset"]
        else:
            self.base_asset = base_asset
        if quote_asset is None:
            self.quote_asset = self.context["quote_asset"]
        else:
            self.quote_asset = quote_asset

        self.spot_product = create_spot_product(self.base_asset, self.quote_asset, self.ins_name)

        if self.maturity is None:
            fmt = "%Y-%m-%dT%H:%M:%SZ"
            t = datetime.datetime.now() + datetime.timedelta(seconds=(86400 * 90))
            self.maturity = datetime.datetime.strftime(t, fmt)
        self.pmParams = define_price_monitoring_trigger(self.price_monitoring_triggers)


        self.liq_monitoring_triggers = {
            "scaling_factor": self.scaling_factor,
            "time_window": self.time_window,

        }

        self.tags = ["asset_class:n/a", "product:spot"]

    def generate_submission(self):
        logging.info("Generate submission called for submitting new spot market")
        return cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                new_spot_market=gov.NewSpotMarket(
                    changes=gov.NewSpotMarketConfiguration(
                        instrument=gov.InstrumentConfiguration(
                            code=self.ins_code, name=self.ins_name, spot=gov.SpotProduct(
                                base_asset=self.base_asset,
                                quote_asset=self.quote_asset,
                                name=self.ins_name
                            )
                        ),
                        log_normal=mrkt.LogNormalRiskModel(
                            risk_aversion_parameter=self.rmod_ravp,
                            tau=self.rmod_tau,
                            params=mrkt.LogNormalModelParams(r=self.rmodp_r, sigma=self.rmodp_sgm, mu=self.rmodp_mu),
                        ),
                        decimal_places=self.dec,
                        position_decimal_places=self.pos_dec,
                        metadata=self.tags,
                        price_monitoring_parameters=self.pmParams,
                        target_stake_parameters=mrkt.TargetStakeParameters(
                            time_window=self.liq_monitoring_triggers["time_window"],
                            scaling_factor=self.liq_monitoring_triggers["scaling_factor"],
                        ),
                    ),
                ),
            ),
            rationale=gov.ProposalRationale(
                title="Spot Market Proposal",
                description="Proposal submitted to enact a new Spot Market",
            ),
        )

    def submit_liquidity_provision(self):
        logging.info(f"[{type(self).__name__.upper()}] submitting liquidity provision {self.id}")

        asset_name = next((key for key, value in self.context.items() if value == self.ins_quote))
        #
        # setup/topup lp_provider if provided
        #
        if self.lp_provider is not None:
            lp_provider = self.lp_provider
        else:
            lp_provider = self.proposer

        networkMod.top_up_asset_balance([lp_provider], asset=asset_name)

        liq_prov = ordersMod.ProvideLiquidity(
            context=self.context,
            marketId=self.id,
            trader=lp_provider,
            commitment=str(self.cmt_amnt),
            fee=self.lpfee,
            # buyshape=self.lp_buys,
            # sellshape=self.lp_sells,
            ref="spot_market_lp",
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

    @timefunc
    def reset_market(
            self,
            context,
            state_reqd="TRADING_MODE_CONTINUOUS",
            bestBid=100,
            bestAsk=100000,
            recursive=False
    ):
        md = marketsTrading.get_market_data(marketId=self.id)
        current_state = md["marketTradingMode"]
        market_state = md["marketState"]
        supplied_stake = md["suppliedStake"]
        target_stake = md["targetStake"]
        lp_fee = md["liquidityProviderFeeShare"]
        logging.info(
            f"Current spot market data {current_state=} {market_state=} {target_stake=} {supplied_stake=} {lp_fee=}")

    @timefunc
Marking files as viewed can help keep track of your progress, but will not affect your submitted reviewViewed
Comment on this file
@@ -0,0 +1,526 @@
from __future__ import annotations
import uuid
from decorators import timefunc
from modules import govMod
from modules.govMod import governMod
from google.protobuf.empty_pb2 import Empty
from modules.govMod.governMod import (
    Proposal,
    Oracle,
    define_price_monitoring_trigger,
)
from modules import utils
from modules import networkMod
import datetime
import logging
from modules.walletMod import walletsMod
from settings import sideDict, tifDict, orderTypeDict

from vega import (
    governance_pb2 as gov,
    markets_pb2 as mrkt,
)
from vega.commands.v1 import commands_pb2 as cmd
import settings
from modules.apiMod.apiMod import get_api
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils

api = get_api()


class SpotMarket(Proposal):
    """
    class creates spot market object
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
        product="Spot",
        dec=5,
        pos_dec=5,
        ins_code="CRYPTO:VEGA CORE SYS TEST",
        ins_name="BTC/ETH",
        ins_base=None,
        ins_quote=None,
        rmod_tau=0.00011407711613050422,
        closeTimeOffset=10,
        enactTimeOffset=12,
        close_time=None,
        enact_time=None,
        time_window=10,
        scaling_factor=5,
        target_stake_factor=0.1,
        triggering_ratio=0.01,
        auction_extension=1,
        lp_price_range=1.0,
        lp_provider=None,
        quadratic_slippage_factor=0,
        linear_slippage_factor=0.01,
        submit_lp=True,
        oracle=None,
        rationale_title="Spot Market Proposal",
        rationale_description=f"Proposal submitted to enact a new Spot Market",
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

        self.ins_code = ins_code
        self.ins_name = ins_name
        self.ins_base = ins_base
        self.ins_quote = ins_quote
        self.product = product
        self.rmod_tau = rmod_tau
        self.dec = dec
        self.pos_dec = pos_dec
        # if self.assetId is None:
        #     self.assetId = context["AssetID"]

        self.spot_product = create_spot_product(self.ins_base, self.ins_quote, self.ins_name)
        # included in genesis.tmpl
        # govMod.governMod.param_change(context, keyChange="limits.markets.proposeSpotEnabled", valChange="1")

        if self.submit_lp is True:
            if self.liqProv is None:
                logging.info(f"Will build and supply default liqProv")
                self.liqProv = marketsTrading.build_liq_profile(self.assetId)
            elif self.liqProv != {}:
                # use custom liq profile whatever provided
                logging.info(f"Custom liqProv supplied")
                lp_keys = ["assetId", "provider", "commitment", "fee"]
                # lp_keys = ["assetId", "provider", "commitment", "fee", "buy_shape", "sell_shape"]

                # check structure supplied for unexpected keys
                if not all([key in lp_keys for key in self.liqProv]):
                    raise AssertionError(f"Custom liqprov structure incorrect - example {settings.example_liqprov()}")

                # pass supplied liq_prov through liqprov formatter to format shapes
                # takes dict and list ->list[list]

                self.liqProv = marketsTrading.build_liq_profile(
                    self.liqProv.get("assetId", self.assetId),
                    commitment=self.liqProv.get("commitment", None),
                    fee=self.liqProv.get("fee", None),
                    # sell_shape=self.liqProv.get("sell_shape", None),
                    # buy_shape=self.liqProv.get("buy_shape", None),
                )
            else:
                raise AssertionError(f"Submit LP is {self.submit_lp} but LP not provided")
        else:
            logging.info(f"No liq provision required for this proposal")

        if self.submit_lp is True and len(self.liqProv) > 0:
            self.cmt_amnt = self.liqProv.get("commitment")
            self.lpfee = self.liqProv.get("fee")
            # self.lp_buys = self.liqProv.get("buy_shape")
            # self.lp_sells = self.liqProv.get("sell_shape")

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
                "target_stake_factor": target_stake_factor,
                "auction_extension": auction_extension,
            }

        self.lmParams = define_spot_liquidity_monitoring_params(self.liq_monitoring_triggers)
        self.tags = []
        self.tags.extend(["asset_class:fx/crypto", "product:spot"])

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
        spot=None,
    ):
        self.proposer = proposer
        self.spot = spot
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
        logging.info("Generate submisson called for submitting new spot market")
        return cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                new_spot_market=gov.NewSpotMarket(
                    changes=gov.NewSpotMarketConfiguration(
                        instrument=gov.InstrumentConfiguration(
                            code=self.ins_code, name=self.ins_name, spot=gov.SpotProduct(
                                base_asset=self.ins_base,
                                quote_asset=self.ins_quote,
                                name=self.ins_name
                            )
                        ),
                        log_normal=mrkt.LogNormalRiskModel(
                            risk_aversion_parameter=self.rmod_ravp,
                            tau=self.rmod_tau,
                            params=mrkt.LogNormalModelParams(r=self.rmodp_r, sigma=self.rmodp_sgm, mu=self.rmodp_mu),
                        ),
                        decimal_places=self.dec,
                        position_decimal_places=self.pos_dec,
                        metadata=self.tags,
                        price_monitoring_parameters=self.pmParams,
                        target_stake_parameters=mrkt.TargetStakeParameters(
                            time_window=self.liq_monitoring_triggers["time_window"],
                            scaling_factor=self.liq_monitoring_triggers["scaling_factor"],
                        ),
                    ),
                ),
            ),
            rationale=gov.ProposalRationale(
                title="New Spot Market Creation",
                description="New Spot market is created with spots",
            ),
        )

    def submit_liquidity_provision(self):
        logging.info(f"[{type(self).__name__.upper()}] submitting liquidity provision {self.id}")

        asset_name = next((key for key, value in self.context.items() if value == self.ins_quote))
        #
        # setup/topup lp_provider if provided
        #
        if self.lp_provider is not None:
            lp_provider = self.lp_provider
        else:
            lp_provider = self.proposer

        networkMod.top_up_asset_balance([lp_provider], asset=asset_name)

        liq_prov = ordersMod.ProvideLiquidity(
            context=self.context,
            marketId=self.id,
            trader=lp_provider,
            commitment=str(self.cmt_amnt),
            fee=self.lpfee,
            # buyshape=self.lp_buys,
            # sellshape=self.lp_sells,
            ref="spot_market_lp",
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

    @timefunc
    def reset_market(
        self,
        context,
        state_reqd="TRADING_MODE_CONTINUOUS",
        bestBid=100,
        bestAsk=100000,
        recursive=False
    ):
        md = marketsTrading.get_market_data(marketId=self.id)
        current_state = md["marketTradingMode"]
        market_state = md["marketState"]
        supplied_stake = md["suppliedStake"]
        target_stake = md["targetStake"]
        lp_fee = md["liquidityProviderFeeShare"]
        logging.info(f"Current spot market data {current_state=} {market_state=} {target_stake=} {supplied_stake=} {lp_fee=}")


        if "CONTINUOUS" in state_reqd and "AUCTION" in current_state:
            # opening auction also falls in here
            ordersMod.cancel_all_market_orders(context, self.id)
            self.submit_price_orders_volume(context, self.id, bestBid, bestAsk)

        try:
            marketsTrading.market_check(self.id, reqd_state=state_reqd)
        except AssertionError:
            if not recursive:
                # Very occasionally there wasn't long enough left to read all required state and cancel the correct orders.
                # By *this* point, however, data-node has had 5 seconds to catch up, and a single recursive call will allow
                # another 3 seconds. If state hasn't caught up by this point, that's a bug. If there's still a failure to reset
                # after here, it's like a sign that something is actually wrong.
                logging.info(
                    "Failed to reset market. Very occasionally, this happens because data-node is slow. Retry once."
                )
                self.reset_market(
                    context,
                    market=self.id,
                    state_reqd=state_reqd,
                    bestBid=bestBid,
                    bestAsk=bestAsk,
                    keep_orders=False,
                    recursive=True,  # So that we don't potentially enter an infinite loop!
                )
            else:
                logging.info("!!!!!!!!!!!!Second attempt to reset market failed!")
                # We already failed once, we've been called again. raise the error!
                raise

    @timefunc
    def submit_price_orders_volume(self, context, marketId, worstBid=100, worstAsk=100100):
        logging.info("Provide market liquidity - create/update auction trader sets")
        marketsTrading.traders(context, trader_type="auction_buy_volume_traders", count=1, asset_to_deposit=self.ins_quote)
        marketsTrading.traders(context, trader_type="auction_sell_volume_traders", count=1, asset_to_deposit=self.ins_base)
        networkMod.top_up_asset_balance(context["auction_buy_volume_traders"], asset=self.ins_quote, min_required=10000)
        networkMod.top_up_asset_balance(context["auction_sell_volume_traders"], asset=self.ins_base, min_required=10000)

        logging.info(f"Provide market liquidity - submit orders to provide price and volume to market")
        _buy_tr = context["auction_buy_volume_traders"]
        _sell_tr = context["auction_sell_volume_traders"]

        # ensure market exists on datanode
        marketsTrading.get_market(marketId)

        logging.info(f"Lets now create orders to price price and liquidity {marketId}")
        order_profile_dict = [
            {"market": marketId, "size": 5, "price": 1001, "side": "Buy", "trader": _buy_tr[0], "tforce": "GTC"},
            {"market": marketId, "size": 5, "price": 951, "side": "Sell", "trader": _sell_tr[0], "tforce": "GTC"},
            {"market": marketId, "size": 5, "price": 900, "side": "Buy", "trader": _buy_tr[0], "tforce": "GTC"},
            {"market": marketId, "size": 5, "price": 1200, "side": "Sell", "trader": _sell_tr[0], "tforce": "GTC"},
            {"market": marketId, "size": 1, "price": worstBid, "side": "Buy", "trader": _buy_tr[0], "tforce": "GTC"},
            {"market": marketId, "size": 1, "price": worstAsk, "side": "Sell", "trader": _sell_tr[0], "tforce": "GTC"},
        ]
        order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

        # one pair of orders should have matched so we wait for that
        passive_id = order_list[0][1]
        aggressive_id = order_list[1][1]
        marketsTrading.wait_for_trade(marketId, passive_id, aggressive_id, wait_time=60)



def limit_order_submit(
    self,
    context,
    market,
    side,
    price,
    trader,
    tforce,
    size=1,
    expireInSecs=None,
    confirm_order=True,
    confirm_datanode=False,
    ord_ref=None,
    already_scaled=False,
    confirm_status=True,
    reason=None,
    tx_err=None,
    return_request_command=False,
    return_epoch=False,
    post_only: bool = False,
    reduce_only: bool = False,
):
    # check and convert price and size in case set to exponential
    pubkey = context["pubkeys"][trader]
    ord_id = None
    if ord_ref is None:
        ord_ref = f"{context['current_test_name']}-{str(uuid.uuid4())[:8]}"
    else:
        if ord_ref in context["current_test_name"]:
            raise AssertionError(
                f"Cannot submit order with reference partially matching testId - pls choose a unique order reference"
            )
    expiresAt = 0
    if expireInSecs:
        if isinstance(expireInSecs, int):
            expiresAt = int(api.grpc_stub_trd_data_v2.GetVegaTime(Empty()).timestamp) + int(expireInSecs) * 1000000000
        else:
            expiresAt = int(expireInSecs)

    if not already_scaled:
        precision_size = marketsTrading.apply_position_precision(market, size)
        precision_price = marketsTrading.apply_market_precision(market, price)
    else:
        precision_price = price
        precision_size = size

    req = {
        "orderSubmission": {
            "marketId": market,
            "price": str(precision_price),
            "size": str(precision_size),
            "side": sideDict.get(side)["Val"],
            "timeInForce": tifDict.get(tforce)["Val"],
            "expiresAt": expiresAt,
            "type": orderTypeDict.get("Limit")["Val"],
            "reference": ord_ref,
            "post_only": post_only,
            "reduce_only": reduce_only,
        }
    }
    if return_request_command:
        return req
    logging.info(f"Submitting Limit order with ref: {ord_ref} {req}")
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    epoch_seq = networkMod.getEpochData().epoch.seq
    if "txHash" not in wallet_response:
        assert not confirm_order, f"Unexpected error for order: {wallet_response}"
        logging.info(f"txHash not in wallet_response: {wallet_response=}")
        return wallet_response
    if tx_err:
        assert tx_err in utils.find_failed_transaction_by_hash(wallet_response["txHash"])
        return
    txHash = wallet_response["txHash"]

    if confirm_order:
        logging.info(f"Confirming limit order {ord_ref}")
        try:
            ord_id = self.find_and_verify_order_event(
                context,
                market=market,
                trader=trader,
                size=precision_size,
                side=side,
                price=precision_price,
                ordRef=ord_ref,
                tforce=tforce,
                ordtype="Limit",
                already_scaled=True,
                status=confirm_status,
                reason=reason,
                post_only=post_only,
                reduce_only=reduce_only,
            )
        except Exception as e:
            if "Could not find expected order event" in str(e):
                trace_missing_order(ord_ref, pubkey, txHash)
            raise
        if ord_id in [None, False]:
            trace_missing_order(ord_ref, pubkey, txHash)
            logging.info(f"Could not find order in event stream. Checking to see if it can be found via API:")
            order = Get_Order_ByRef(ord_ref)
            raise AssertionError(
                f"Could not find expected order event in event log by ID. Finding by order reference found: {order}"
            )
        if return_epoch:
            return_params = ord_ref, ord_id, epoch_seq
        else:
            return_params = ord_ref, ord_id
    else:
        return_params = wallet_response
    if confirm_datanode:
        Get_Order_ByRef(ord_ref)
    else:
        set_last_order(ord_ref)
    return return_params



def create_spot_product(ins_base, ins_quote, ins_name):
    spot_product = gov.SpotProduct(base_asset=ins_base, quote_asset=ins_quote, name=ins_name)
    return spot_product


def update_future_product(context, ins_quote, settl_spec, term_spec, binding_spec):
    raise "Spot Product cannot be updated "


def define_spot_liquidity_monitoring_params(triggers: dict = None):
    """Trigger dictionary or list of trigger dictionaries containing: timeWindow, scalingFactor, triggeringRatio"""

    if all(x in triggers for x in ["time_window", "target_stake_factor"]):
        ts_params = mrkt.TargetStakeParameters(
            time_window=int(triggers["time_window"]),
            scaling_factor=int(triggers["scaling_factor"])
            # target_stake_factor=int(triggers["target_stake_factor"])  #not implemented yet
        )
    else:
        ts_params = mrkt.TargetStakeParameters()

    logging.info(f"triggering liquidity monitor parameter {ts_params}")
    logging.info(f"triggers for the triggering parameter {triggers}")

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

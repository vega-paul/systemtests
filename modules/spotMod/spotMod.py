from __future__ import annotations
from modules import govMod
from modules.govMod import governMod
from modules.govMod.governMod import (
    Proposal,
    Oracle,
    define_price_monitoring_trigger,
)
from modules import utils
from modules import networkMod
import datetime
import logging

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
        if self.assetId is None:
            self.assetId = context["AssetID"]

        self.spot_product = create_spot_product(self.ins_base, self.ins_quote, self.ins_name)
        govMod.governMod.param_change(context, keyChange="limits.markets.proposeSpotEnabled", valChange="1")

        if self.liqProv is None:
            logging.info(f"Will build and supply default liqProv")
            self.liqProv = marketsTrading.build_liq_profile(self.assetId)
        else:
            # use custom liq profile whatever provided
            if self.liqProv != {}:
                logging.info(f"Custom liqProv supplied")
                lp_keys = ["assetId", "provider", "commitment", "fee", "buy_shape", "sell_shape"]

                # check structure supplied for unexpected keys
                if not all([key in lp_keys for key in self.liqProv]):
                    raise AssertionError(f"Custom liqprov structure incorrect - example {settings.example_liqprov()}")

                # pass supplied liq_prov through liqprov formatter to format shapes
                # takes dict and list ->list[list]

                self.liqProv = marketsTrading.build_liq_profile(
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
        logging.info("Generate submisson called for submitting  new spot market")
        return cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                new_spot_market=gov.NewSpotMarket(
                    changes=gov.NewSpotMarketConfiguration(
                        instrument=gov.InstrumentConfiguration(
                            code=self.ins_code, name=self.ins_name, spot=self.spot_product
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

        asset_name = next((key for key, value in self.context.items() if value == self.assetId))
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
            buyshape=self.lp_buys,
            sellshape=self.lp_sells,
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

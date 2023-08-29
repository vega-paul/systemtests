from __future__ import annotations

import settings
from decorators import timefunc
from modules.assetsMod import astsMod
from modules.govMod import governMod

from modules.govMod.governMod import Proposal, BaseMarket
from modules import utils

import logging


from vega import (
    governance_pb2 as gov,
    markets_pb2 as mrkt,
)
from vega.commands.v1 import commands_pb2 as cmd

from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.utils import utils
from settings import get_context, PROPOSAL_BASE_TIME


class SpotMarketProposal(Proposal):
    """
    class creates spot market object
    """

    _needs_validation_timestamp = False
    TAGS = ["asset_class:n/a", "product:spot"]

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
        quote_asset=None,
        auction_price=950,
        sla_price_range="0.1",
        sla_commitment_min_time_fraction="1",
        sla_providers_fee_calculation_time_step=1,
        sla_performance_hysteresis_epochs=1,
        sla_competition_factor="1",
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
        self.pmParams = governMod.define_price_monitoring_trigger(self.price_monitoring_triggers)
        self.maturity = maturity
        self.ins_code = ins_code
        self.ins_name = ins_name
        self.product = product
        self.rmod_tau = rmod_tau
        self.dec = dec
        self.pos_dec = pos_dec
        self.time_window = time_window
        self.scaling_factor = scaling_factor
        # self.auction_price = auction_price
        self.sla_price_range = sla_price_range
        self.sla_commitment_min_time_fraction = sla_commitment_min_time_fraction
        self.sla_providers_fee_calculation_time_step = sla_providers_fee_calculation_time_step
        self.sla_performance_hysteresis_epochs = sla_performance_hysteresis_epochs
        self.sla_competition_factor = sla_competition_factor

        if base_asset is None:
            try:
                self.base_asset_id = self.context["base_asset"]
            except KeyError:
                self.base_asset_id = astsMod.create_asset(context=self.context, asset_name="base_asset")
            finally:
                self.base_asset = "base_asset"
        else:
            self.base_asset_id = base_asset
        if quote_asset is None:
            try:
                self.quote_asset_id = self.context["quote_asset"]
            except KeyError:
                self.quote_asset_id = astsMod.create_asset(context=self.context, asset_name="quote_asset")
            finally:
                self.quote_asset = "quote_asset"
        else:
            self.quote_asset_id = quote_asset
        self.spot_product = gov.SpotProduct(
            base_asset=self.base_asset_id, quote_asset=self.quote_asset_id, name=self.ins_name
        )

    def generate_submission(self):
        logging.info("Generate submission called for submitting new spot market")
        return cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                new_spot_market=gov.NewSpotMarket(
                    changes=gov.NewSpotMarketConfiguration(
                        instrument=gov.InstrumentConfiguration(
                            code=self.ins_code,
                            name=self.ins_name,
                            spot=gov.SpotProduct(
                                base_asset=self.base_asset_id, quote_asset=self.quote_asset_id, name=self.ins_name
                            ),
                        ),
                        log_normal=mrkt.LogNormalRiskModel(
                            risk_aversion_parameter=self.rmod_ravp,
                            tau=self.rmod_tau,
                            params=mrkt.LogNormalModelParams(r=self.rmodp_r, sigma=self.rmodp_sgm, mu=self.rmodp_mu),
                        ),
                        decimal_places=self.dec,
                        position_decimal_places=self.pos_dec,
                        price_monitoring_parameters=self.pmParams,
                        metadata=SpotMarketProposal.TAGS,
                        target_stake_parameters=mrkt.TargetStakeParameters(
                            time_window=self.time_window,
                            scaling_factor=self.scaling_factor,
                        ),
                        sla_params=mrkt.LiquiditySLAParameters(
                            price_range=self.sla_price_range,
                            commitment_min_time_fraction=self.sla_commitment_min_time_fraction,
                            providers_fee_calculation_time_step=self.sla_providers_fee_calculation_time_step,
                            performance_hysteresis_epochs=self.sla_performance_hysteresis_epochs,
                            sla_competition_factor=self.sla_competition_factor,
                        ),
                    ),
                ),
            ),
            rationale=gov.ProposalRationale(
                title="Spot Market Proposal",
                description="Proposal submitted to enact a new Spot Market",
            ),
        )


class SpotMarket(BaseMarket):
    def __init__(self):
        self.context = settings.get_context()

    @property
    def base_asset(self):
        return self.proposal.base_asset

    @property
    def quote_asset(self):
        return self.proposal.quote_asset

    @timefunc
    def reset_market(self, state_reqd="TRADING_MODE_CONTINUOUS"):
        md = marketsTrading.get_market_data(marketId=self.id)
        current_state = md["marketTradingMode"]
        market_state = md["marketState"]
        supplied_stake = md["suppliedStake"]
        target_stake = md["targetStake"]
        lp_fee = md["liquidityProviderFeeShare"]
        logging.info(
            f"Current spot market data {current_state=} {market_state=} {target_stake=} {supplied_stake=} {lp_fee=}"
        )

        if "CONTINUOUS" in state_reqd and "AUCTION" in current_state:
            # opening auction also falls in here
            ordersMod.cancel_all_market_orders(self.context, self.id)
            self.submit_price_orders_volume()

        if "CONTINUOUS" in state_reqd and "AUCTION" in current_state:
            ordersMod.cancel_all_market_orders(self.context, self.id)

        marketsTrading.market_check(self.id, reqd_state=state_reqd)

    def submit_price_orders_volume(self):
        self.auction_traders = marketsTrading.traders(
            self.context, count=2, trader_type="AUCTION_TRADERS", asset_to_deposit=[self.base_asset, self.quote_asset]
        )
        self.submit_spot_crossing_orders()

    def submit_spot_crossing_orders(
        self,
        auction_price=950,
    ):
        order_profile_dict = [
            {
                "market": self.id,
                "size": 1,
                "price": auction_price,
                "side": "Buy",
                "trader": self.auction_traders[0],
                "tforce": "GTC",
            },
            {
                "market": self.id,
                "size": 1,
                "price": auction_price,
                "side": "Sell",
                "trader": self.auction_traders[1],
                "tforce": "GTC",
            },
        ]

        order_list = utils.submit_to_pool(self.context, ordersMod.limit_order_submit, order_profile_dict)
        passive_id = order_list[0][1]
        aggressive_id = order_list[1][1]
        marketsTrading.wait_for_trade(self.id, passive_id, aggressive_id, wait_time=10)

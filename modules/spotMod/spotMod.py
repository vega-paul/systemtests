from __future__ import annotations

import settings
from decorators import timefunc

from modules.govMod.governMod import (
    Proposal,

)
from modules import utils
from modules import networkMod

import logging


from vega import (
    governance_pb2 as gov,
    markets_pb2 as mrkt,
)
from vega.commands.v1 import commands_pb2 as cmd

from modules.apiMod.apiMod import get_api
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod import ordersMod
from modules.utils import utils
from settings import get_context, PROPOSAL_BASE_TIME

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
        quote_asset=None,
        auction_price=950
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
        self.auction_price = auction_price
        if base_asset is None:
            self.base_asset_id = self.context["base_asset"]
            self.base_asset = "base_asset"
        else:
            self.base_asset_id = base_asset
            self.base_asset =  next((key for key, value in settings.context.items() if value == self.base_asset_id))
        if quote_asset is None:
            self.quote_asset_id = self.context["quote_asset"]
            self.quote_asset = "quote_asset"
        else:
            self.quote_asset_id = quote_asset
            self.quote_asset = next((key for key, value in settings.context.items() if value == self.quote_asset_id))

        self.spot_product = gov.SpotProduct(
            base_asset=self.base_asset_id, quote_asset=self.quote_asset_id, name=self.ins_name
        )
        self.tags = ["asset_class:n/a", "product:spot"]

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
                        metadata=self.tags,
                        target_stake_parameters=mrkt.TargetStakeParameters(
                            time_window=self.time_window,
                            scaling_factor=self.scaling_factor,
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

    def submit_price_orders_volume(self):
        self.top_up_spot_traders()
        self.submit_spot_crossing_orders()

    def top_up_spot_traders(self):
        logging.info("Provide market liquidity - create/update auction trader sets")
        self.auction_traders = marketsTrading.spot_traders(
            self.context,
            trader_type="reset_spot_traders",
            count=2,
            deposit=True,
            update_balance=True,
            assets_to_deposit=[self.base_asset, self.quote_asset],
        )

    def submit_spot_crossing_orders(self):
        order_profile_dict = [
            {"market": self.id, "size": 1, "price": self.auction_price, "side": "Buy", "trader": self.auction_traders[0], "tforce": "GTC"},
            {"market": self.id, "size": 1, "price": self.auction_price, "side": "Sell", "trader": self.auction_traders[1], "tforce": "GTC"},
        ]

        order_list = utils.submit_to_pool(self.context, ordersMod.limit_order_submit, order_profile_dict)
        passive_id = order_list[0][1]
        aggressive_id = order_list[1][1]
        marketsTrading.wait_for_trade(self.id, passive_id, aggressive_id, wait_time=10)
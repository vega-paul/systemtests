"""
base spec:
https://github.com/vegaprotocol/specs/blob/master/protocol/0011-MARA-check_order_allocate_margin.md

links to:
https://github.com/vegaprotocol/vega/blob/develop/core/integration/features/verified/risk-parameters-sigma-test.feature
https://github.com/vegaprotocol/specs/blob/master/protocol/0006-POSI-positions_core.md
https://github.com/vegaprotocol/specs/blob/master/protocol/0018-RSKM-quant_risk_models.ipynb
https://github.com/vegaprotocol/specs/blob/master/protocol/0019-MCAL-margin_calculator.md
https://github.com/vegaprotocol/specs/blob/master/protocol/0010-MARG-margin_orchestration.md
"""
from statistics import NormalDist
import math
from modules.marketTrad import marketsTrading


class MarginCalculator:
    """building blocks
    position record = [open_volume, buy_orders, sell_orders]  #
    riskiest long = max( open_volume + buy_orders , 0 )
    riskiest short = min( open_volume + sell_orders, 0 )
    """

    def __init__(self,
                 market,
                 trader_pubkey
                 ):
        self.market_id = market
        self.market_details = marketsTrading.get_market(market),
        self.market_data = marketsTrading.get_market_data(market),
        self.market_depth = marketsTrading.get_market_depth(market)
        self.trader_pubkey = trader_pubkey

    def get_risk_factors(self):
        """
        Calculation baseline taken from here
        https://docs.google.com/spreadsheets/d/1wxqW9m8p-D9yp2W2wcR4ev1rJfPq4zvE/edit#gid=725589921

        """
        risk_model_params = self.market_details[0]["tradableInstrument"]["logNormalRiskModel"]

        lambd = risk_model_params["riskAversionParameter"]
        tau = risk_model_params["tau"]
        mu = risk_model_params["params"]["mu"]
        sigma = risk_model_params["params"]["sigma"]

        # NORM.INV(lambd, mean, standard_deviation) -> NormalDist(mean, standard_deviation).inv_cdf(lambd)
        sigmaBar = math.sqrt(tau) * sigma
        muBar = (mu - 0.5 * sigma * sigma) * tau
        quantileForLambda = NormalDist(0, 1).inv_cdf(lambd)  # todo are mean and sigma always 0 1 or do we get the values from market? Jiajia to come back with the values
        quantileForOneMinusLambda = NormalDist(0, 1).inv_cdf(1-lambd)

        # NORM.S.DIST -> NormalDist().cdf()
        # =(1/C4)*EXP(C10+C9*C9*0.5) * ( 1 - NORM.S.DIST(C12-C9))
        NegativeLogNormalEs = (1 / lambd) * math.exp(muBar + sigmaBar * sigmaBar * 0.5) * (1 - NormalDist(0, 1).cdf(quantileForOneMinusLambda - sigmaBar))
        # =-(1/C4)*EXP(C10+C9*C9*0.5) * NORM.S.DIST(C11-C9)
        LogNormalEs =        -(1 / lambd) * math.exp(muBar + sigmaBar * sigmaBar * 0.5) * NormalDist(0, 1).cdf(quantileForLambda - sigmaBar)

        RiskFactorShort = NegativeLogNormalEs - 1
        RiskFactorLong = LogNormalEs + 1
        # CorrectOrder
        assert RiskFactorShort > RiskFactorLong
        return RiskFactorLong, RiskFactorShort

    @property
    def buy_orders_volume(self):
        buy_side = self.market_depth[0]["buy"]
        volume_scaled = sum([int(each["volume"]) for each in buy_side])
        # buy_volume = volume_scaled / 10**int(self.market_details[0]["decimalPlaces"])
        return volume_scaled

    @property
    def sell_orders_volume(self):
        sell_side = self.market_depth[0]["sell"]
        volume_scaled = sum([int(each["volume"]) for each in sell_side])
        # sell_volume = volume_scaled / 10 ** int(self.market_details[0]["decimalPlaces"])
        return volume_scaled

    def calculate_weighted_price(self, prices_and_volumes):
        covered_volume = 0
        total_price_for_volume = 0

        for price, volume in prices_and_volumes:
            if volume + covered_volume <= self.open_volume:
                covered_volume += volume
                total_price_for_volume += volume * price
            elif volume + covered_volume > self.open_volume:
                required_volume = self.open_volume - covered_volume
                total_price_for_volume += required_volume * price
        weighted_price = total_price_for_volume / self.open_volume
        return weighted_price

    @property
    def buy_side_weighted_price(self):
        buy_side = self.market_depth[0]["buy"]
        all_prices_and_volumes = sorted([(int(each["price"]), int(each["volume"])) for each in buy_side])
        all_prices_and_volumes.reverse()  # best buy price is biggest price, so we need them descending

        weighted_price_for_buy_side = self.calculate_weighted_price(all_prices_and_volumes)
        return weighted_price_for_buy_side
    @property
    def sell_side_weighted_price(self):
        sell_side = self.market_depth[0]["sell"]
        all_prices_and_volumes = sorted([(int(each["price"]), int(each["volume"])) for each in sell_side])

        weighted_price_for_buy_side = self.calculate_weighted_price(all_prices_and_volumes)
        return weighted_price_for_buy_side

    def get_riskiest_long_and_short_positions(self):
        riskiest_long = self.open_volume + self.buy_orders_volume
        riskiest_short = self.open_volume - self.sell_orders_volume
        return riskiest_long, riskiest_short

    @property
    def exit_price(self):
        riskiest_long, riskiest_short = self.get_riskiest_long_and_short_positions()
        if riskiest_long > 0 and self.buy_orders_volume == 0:
            exit_price = self.market_data[0]["markPrice"]
        elif riskiest_long > 0 and 0 < self.buy_orders_volume < riskiest_long:
            exit_price = self.buy_side_weighted_price
        elif riskiest_short < 0 and self.sell_orders_volume == 0:
            exit_price = self.market_data[0]["markPrice"]
        elif riskiest_short < 0 and 0 < abs(self.sell_orders_volume):
            exit_price = self.sell_side_weighted_price
        return exit_price

    @property
    def open_volume(self):
        """Retrieve and downscale the volume on trader's position on the market"""
        position = marketsTrading.get_party_market_position(party_id=self.trader_pubkey, market_id=self.market_id)
        open_volume = int(position["openVolume"])
        # open_volume = open_volume_scaled / 10 ** int(self.market_details[0]["decimalPlaces"])
        return open_volume

    @property
    def market_observable_price(self):
        if self.market_data[0]["marketTradingMode"] == "TRADING_MODE_CONTINUOUS":
            market_observable = int(self.market_data[0]["markPrice"])  # todo make sure this is the same as "settlement_mark_price" Roman to check
        else:
            market_observable = int(self.market_data[0]["indicativePrice"])
        return market_observable

    def maintenance_for_riskiest_long(self):
        # this will be returned by the class object and can be used for assertions in tests
        # todo figure out what of the below is retrievable through API or network params
        risk_factors_long, _ = self.get_risk_factors()
        riskiest_long, _ = self.get_riskiest_long_and_short_positions()

        if self.open_volume > 0:
            slippage_per_unit = self.market_observable_price - self.exit_price,
        else:
            slippage_per_unit = 0
        slippage_volume = max(self.open_volume, 0)

        maintenance_margin_long_open_position = max(slippage_volume * slippage_per_unit, 0) + slippage_volume * risk_factors_long * self.market_observable_price
        maintenance_margin_long_open_orders = self.buy_orders_volume * risk_factors_long * self.market_observable_price

        if riskiest_long == 0:
            maintenance_margin_long = 0
        else:
            maintenance_margin_long = maintenance_margin_long_open_position + maintenance_margin_long_open_orders
        return maintenance_margin_long

    def maintenance_for_riskiest_short(self):
        _, riskiest_short = self.get_riskiest_long_and_short_positions()
        _, risk_factors_short = self.get_risk_factors()

        slippage_volume = min(self.open_volume, 0)
        slippage_per_unit = -1 * (self.market_observable_price - self.exit_price)

        maintenance_margin_short_open_position = max(abs(slippage_volume) * slippage_per_unit, 0) + abs(slippage_volume) * risk_factors_short * self.market_observable_price
        maintenance_margin_short_open_orders = abs(self.sell_orders_volume) * risk_factors_short * self.market_observable_price

        if riskiest_short == 0:
            maintenance_margin_short = 0
        else:
            maintenance_margin_short = maintenance_margin_short_open_position + maintenance_margin_short_open_orders

        return maintenance_margin_short

    @property
    def scaling_factors(self) -> dict:
        return self.market_details[0]["tradableInstrument"]["marginCalculator"]["scalingFactors"]

    @property
    def maintenance_margin(self):
        return 100 # max(self.maintenance_for_riskiest_long(), self.maintenance_for_riskiest_short())

    @property
    def collateral_search_level(self):
        return self.maintenance_margin * float(self.scaling_factors["searchLevel"])

    @property
    def initial_level(self):
        return self.maintenance_margin * float(self.scaling_factors["initialMargin"])

    @property
    def collateral_release_level(self):
        return self.maintenance_margin * float(self.scaling_factors["collateralRelease"])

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
import logging

from modules.marketTrad import marketsTrading


class MarginCalculator:
    """Quickly estimate all margin levels"""

    def __init__(self,
                 market,
                 trader_pubkey
                 ):
        self.market_id = market
        self.market_details = marketsTrading.get_market(market),
        self.market_data = marketsTrading.get_market_data(market),
        self.market_depth = marketsTrading.get_market_depth(market)
        self.trader_pubkey = trader_pubkey

    def get_long_and_short_risk_factors(self):
        risk_factors = marketsTrading.get_risk_factors(self.market_id)
        risk_factor_long = float(risk_factors["long"])
        risk_factor_short = float(risk_factors["short"])
        return risk_factor_long, risk_factor_short

    @property
    def open_volume(self):
        """Retrieve the position size of the trader, if one exists"""
        try:
            position = marketsTrading.get_party_market_position(party_id=self.trader_pubkey, market_id=self.market_id)
            open_volume = int(position["openVolume"])
        except:
            open_volume = 0
        return open_volume

    @property
    def buy_orders_volume(self):
        """Total volume for bids orders on the book"""
        buy_side = self.market_depth["buy"]
        volume = sum([int(each["volume"]) for each in buy_side])
        return volume

    @property
    def sell_orders_volume(self):
        """Total volume for asks on the book"""
        sell_side = self.market_depth["sell"]
        volume = sum([int(each["volume"]) for each in sell_side])
        return volume

    def calculate_weighted_price(self, prices_and_volumes):
        """Potential weighted price against what would it take to close open volume"""
        if self.open_volume > 0:
            covered_volume = 0
            total_price_for_volume = 0
            for price, volume in prices_and_volumes:
                if volume + covered_volume <= self.open_volume:
                    covered_volume += volume
                    total_price_for_volume += volume * price
                elif volume + covered_volume > self.open_volume:
                    remaining_required_volume = self.open_volume - covered_volume
                    total_price_for_volume += remaining_required_volume * price
            weighted_price = total_price_for_volume / self.open_volume
            return weighted_price

    @property
    def buy_side_weighted_price(self):
        """Get weighted price for the best priced buy side volume equivalent to existing open volume"""
        buy_side = self.market_depth["buy"]
        all_prices_and_volumes = sorted([(int(each["price"]), int(each["volume"])) for each in buy_side])
        all_prices_and_volumes.reverse()  # best buy price is biggest price, so we need them descending

        weighted_price_for_buy_side = self.calculate_weighted_price(all_prices_and_volumes)
        return weighted_price_for_buy_side

    @property
    def sell_side_weighted_price(self):
        """Get weighted price for the best priced sell side volume equivalent to existing open volume"""

        sell_side = self.market_depth["sell"]
        all_prices_and_volumes = sorted([(int(each["price"]), int(each["volume"])) for each in sell_side])

        weighted_price_for_buy_side = self.calculate_weighted_price(all_prices_and_volumes)
        return weighted_price_for_buy_side

    def get_riskiest_long_and_short_positions(self):
        """Return calculated riskiest positions"""
        riskiest_long = self.open_volume + self.buy_orders_volume
        riskiest_short = self.open_volume - self.sell_orders_volume
        return riskiest_long, riskiest_short

    @property
    def exit_price(self):
        """Calculate exit price according to MCAL 004-007 specs"""
        riskiest_long, riskiest_short = self.get_riskiest_long_and_short_positions()
        if riskiest_long > 0 and self.buy_orders_volume == 0:
            exit_price = self.market_data[0]["markPrice"]
        elif riskiest_long > 0 and 0 < self.buy_orders_volume < riskiest_long:
            exit_price = self.buy_side_weighted_price
        elif riskiest_short < 0 and self.sell_orders_volume == 0:
            exit_price = self.market_data[0]["markPrice"]
        elif riskiest_short < 0 and 0 < abs(self.sell_orders_volume):
            exit_price = self.sell_side_weighted_price
        return int(exit_price)

    @property
    def market_observable_price(self):
        """Choose between indicative and settlement price"""
        if self.market_data[0]["marketTradingMode"] == "TRADING_MODE_CONTINUOUS":
            market_observable = int(self.market_data[0]["markPrice"])  # todo make sure this is the same as "settlement_mark_price" Roman to check
        else:
            market_observable = int(self.market_data[0]["indicativePrice"])
        return market_observable

    def maintenance_for_riskiest_long(self):
        risk_factors_long, _ = self.get_long_and_short_risk_factors()
        riskiest_long, _ = self.get_riskiest_long_and_short_positions()

        if self.open_volume > 0:
            slippage_per_unit = self.market_observable_price - self.exit_price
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
        _, risk_factors_short = self.get_long_and_short_risk_factors()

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
        logging.info(f'Retrieving scaling factors...')
        return self.market_details[0]["tradableInstrument"]["marginCalculator"]["scalingFactors"]

    @property
    def maintenance_margin(self):
        """Base margin value to calculate the other levels"""
        return max(self.maintenance_for_riskiest_long(), self.maintenance_for_riskiest_short())

    @property
    def collateral_search_level(self):
        return self.maintenance_margin * float(self.scaling_factors["searchLevel"])

    @property
    def initial_level(self):
        return self.maintenance_margin * float(self.scaling_factors["initialMargin"])

    @property
    def collateral_release_level(self):
        return self.maintenance_margin * float(self.scaling_factors["collateralRelease"])

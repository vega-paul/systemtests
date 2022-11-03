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


class MarginCalculator:
    """building blocks
    position record = [open_volume, buy_orders, sell_orders]  #
    riskiest long = max( open_volume + buy_orders , 0 )
    riskiest short = min( open_volume + sell_orders, 0 )
    """

    def __init__(self,
                 market,
                 position_record,
                 mark_price,
                 scaling_levels,
                 quantitative_risk_factors):
        self.market = market,
        self.position_record = position_record,
        self.mark_price = mark_price,
        self.scaling_levels = scaling_levels,
        self.quantitative_risk_factors = quantitative_risk_factors

    @staticmethod
    def calculate_risk_factors(market):
        # https://docs.google.com/spreadsheets/d/1wxqW9m8p-D9yp2W2wcR4ev1rJfPq4zvE/edit#gid=725589921
        # todo replace below with calculation from the sheet
        riskiest_long = None
        riskiest_short = None
        return riskiest_long, riskiest_short

    def maintenance_level(self):
        # this will be returned by the class object and can be used for assertions in tests
        # todo figure out what of the below is retrievable through API or network params
        riskiest_long, riskiest_short = self.calculate_risk_factors(self.market)
        buy_orders = None # take from position record param
        open_volume = None # take from position record param
        Product = None  # todo where is this?
        market_observable = None # todo
        exit_price = None  # todo

        slippage_per_unit = None
        if open_volume > 0:
            slippage_per_unit = Product.value(market_observable) - Product.value(exit_price),
        else:
            slippage_per_unit = 0

        slippage_volume = max(open_volume, 0)
        quantitative_model = None

        risk_factors_long = None

        settlement_mark_price = None  # take from market details
        indicative_uncrossing_price = None  # take from market details
        market_trading_mode = None  # take from market details
        if market_trading_mode == "TRADING_CONTINUOUS":
            market_observable = settlement_mark_price
        else:
            market_observable = indicative_uncrossing_price

        maintenance_margin_long_open_position = max(slippage_volume * slippage_per_unit, 0) + slippage_volume * [
            quantitative_model.risk_factors_long] * [Product.value(market_observable)]
        maintenance_margin_long_open_orders = buy_orders * [quantitative_model.risk_factors_long] * [
            Product.value(market_observable)]

        if riskiest_long == 0:
            maintenance_margin_long = 0
        else:
            maintenance_margin_long = maintenance_margin_long_open_position + maintenance_margin_long_open_orders

        return maintenance_margin_long

    @property
    def collateral_search_level(self):
        # this will be returned by the class object and can be used for assertions in tests
        return

    @property
    def initial_level(self):
        # this will be returned by the class object and can be used for assertions in tests
        return

    @property
    def collateral_release_level(self):
        # this will be returned by the class object and can be used for assertions in tests
        return

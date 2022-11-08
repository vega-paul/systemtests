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
from modules.marketTrad import marketsTrading

"""
WHAT IS AVAILABLE THROUGH API

MARKET DETAILS
{
   "id":"6c8c533910544a130d2c0a44bca07944d9299b89ba4623603eb6a14785119d40",
   "tradableInstrument":{
      "instrument":{
         "code":"CRYPTO:VEGA CORE SYS TEST",
         "name":"Futures System-Tests Market",
         "metadata":{
            "tags":[
               "asset_class:fx/crypto",
               "product:futures"
            ]
         },
         "future":{
            "settlementAsset":"7f3f71adf62dab9da59079ec039ca863429ddf87c4b5bdcbc5b241f75495c005",
            "quoteName":"USD",
            "dataSourceSpecForSettlementData":{
               "id":"09dd78f57074091c4551b058934a9d5c1a2cba700475864b8fe4dc1de2eceb23",
               "config":{
                  "signers":[
                     {
                        "pubKey":{
                           "key":"a57500adbf68b0852d990b7696838bebeacacd576d8cc16db84251d4c28ad441"
                        }
                     }
                  ],
                  "filters":[
                     {
                        "key":{
                           "name":"oracle.test.settlement2BD26",
                           "type":"TYPE_INTEGER"
                        },
                        "conditions":[
                           {
                              "operator":"OPERATOR_GREATER_THAN_OR_EQUAL",
                              "value":"0"
                           }
                        ]
                     }
                  ]
               },
               "createdAt":"0",
               "updatedAt":"0",
               "status":"STATUS_UNSPECIFIED"
            },
            "dataSourceSpecForTradingTermination":{
               "id":"fd17c9a320f2b8151e9c75ff43089f75616e4ba5079beb4d97fc9c3c8f1d2984",
               "config":{
                  "signers":[
                     {
                        "pubKey":{
                           "key":"a57500adbf68b0852d990b7696838bebeacacd576d8cc16db84251d4c28ad441"
                        }
                     }
                  ],
                  "filters":[
                     {
                        "key":{
                           "name":"oracle.test.terminationF3E97",
                           "type":"TYPE_BOOLEAN"
                        },
                        "conditions":[
                           {
                              "operator":"OPERATOR_EQUALS",
                              "value":"True"
                           }
                        ]
                     }
                  ]
               },
               "createdAt":"0",
               "updatedAt":"0",
               "status":"STATUS_UNSPECIFIED"
            },
            "dataSourceSpecBinding":{
               "settlementDataProperty":"oracle.test.settlement2BD26",
               "tradingTerminationProperty":"oracle.test.terminationF3E97"
            },
            "settlementDataDecimals":5
         },
         "id":""
      },
      "marginCalculator":{
         "scalingFactors":{
            "searchLevel":1.1,
            "initialMargin":1.2,
            "collateralRelease":1.4
         }
      },
      "logNormalRiskModel":{
         "riskAversionParameter":0.001,
         "tau":0.00011407711613050422,
         "params":{
            "r":0.016,
            "sigma":1.5,
            "mu":0.0
         }
      }
   },
   "decimalPlaces":"5",
   "fees":{
      "factors":{
         "makerFee":"0.004",
         "infrastructureFee":"0.001",
         "liquidityFee":"0.3"
      }
   },
   "openingAuction":{
      "duration":"11",
      "volume":"0"
   },
   "priceMonitoringSettings":{
      "parameters":{
         "triggers":[

         ]
      }
   },
   "liquidityMonitoringParameters":{
      "targetStakeParameters":{
         "timeWindow":"10",
         "scalingFactor":5.0
      },
      "auctionExtension":"1",
      "triggeringRatio":0.0
   },
   "tradingMode":"TRADING_MODE_CONTINUOUS",
   "state":"STATE_ACTIVE",
   "marketTimestamps":{
      "proposed":"1667564086226173000",
      "pending":"1667564096722585000",
      "open":"1667564116405584000",
      "close":"0"
   },
   "positionDecimalPlaces":"5"
}



MARKET DATA

{
   "markPrice":"97600000",
   "bestBidPrice":"90000000",
   "bestBidVolume":"500000",
   "bestOfferPrice":"120000000",
   "bestOfferVolume":"500000",
   "bestStaticBidPrice":"90000000",
   "bestStaticBidVolume":"500000",
   "bestStaticOfferPrice":"120000000",
   "bestStaticOfferVolume":"500000",
   "midPrice":"105000000",
   "staticMidPrice":"105000000",
   "market":"6c8c533910544a130d2c0a44bca07944d9299b89ba4623603eb6a14785119d40",
   "timestamp":"1667564118631696000",
   "openInterest":"500000",
   "indicativePrice":"0",
   "marketTradingMode":"TRADING_MODE_CONTINUOUS",
   "targetStake":"1349076000000000000000",
   "suppliedStake":"3905000000000000000000000",
   "marketValueProxy":"3905000000000000000000000",
   "liquidityProviderFeeShare":[
      {
         "party":"a57500adbf68b0852d990b7696838bebeacacd576d8cc16db84251d4c28ad441",
         "equityLikeShare":"1",
         "averageEntryValuation":"3905000000000000000000000"
      }
   ],
   "marketState":"STATE_ACTIVE", 
   "auctionEnd":"0",
   "auctionStart":"0",
   "indicativeVolume":"0",
   "trigger":"AUCTION_TRIGGER_UNSPECIFIED",
   "extensionTrigger":"AUCTION_TRIGGER_UNSPECIFIED",
   "priceMonitoringBounds":[

   ]
}


"""
from statistics import NormalDist
import math


class MarginCalculator:
    """building blocks
    position record = [open_volume, buy_orders, sell_orders]  #
    riskiest long = max( open_volume + buy_orders , 0 )
    riskiest short = min( open_volume + sell_orders, 0 )
    """

    def __init__(self,
                 market,
                 # position_record,
                 # mark_price,
                 # scaling_levels,
                 # quantitative_risk_factors
                 ):
        self.market_details = marketsTrading.get_market(market),
        self.market_data = marketsTrading.get_market_data(market),
        # self.position_record = position_record,
        # self.mark_price = mark_price,
        # self.scaling_levels = scaling_levels,
        # self.quantitative_risk_factors = quantitative_risk_factors

    def get_risk_factors(self):
        """
        Calculation baseline taken from here todo: Validate with Jiajia
        https://docs.google.com/spreadsheets/d/1wxqW9m8p-D9yp2W2wcR4ev1rJfPq4zvE/edit#gid=725589921

        """
        risk_model_params = self.market_details["tradableInstrument"]["logNormalRiskModel"]

        lambd = risk_model_params["riskAversionParameter"]
        tau = risk_model_params["tau"]
        sigma = risk_model_params["params"]["sigma"]
        mu = risk_model_params["params"]["mu"]

        # NORM.INV(lambd, mean, standard_deviation) -> NormalDist(mean, standard_deviation).inv_cdf(lambd)
        sigmaBar = math.sqrt(tau) * sigma
        muBar = (mu - 0.5 * sigma * sigma) * tau
        quantileForLambda = NormalDist(0, 1).inv_cdf(lambd)
        quantileForOneMinusLambda = NormalDist(0, 1).inv_cdf(1-lambd)

        # NORM.S.DIST -> NormalDist().cdf()
        # =(1/C4)*EXP(C10+C9*C9*0.5) * ( 1 - NORM.S.DIST(C12-C9))
        # todo get mu and sigma for the normal distribution or ask Jiajia for correct defaults
        NegativeLogNormalEs = (1 / lambd) * math.exp(muBar + sigmaBar * sigmaBar * 0.5) * (1 - NormalDist(...).cdf(quantileForOneMinusLambda - sigmaBar))
        # =-(1/C4)*EXP(C10+C9*C9*0.5) * NORM.S.DIST(C11-C9)
        LogNormalEs =        -(1 / lambd) * math.exp(muBar + sigmaBar * sigmaBar * 0.5) * NormalDist(...).cdf(quantileForLambda - sigmaBar)

        RiskFactorShort = NegativeLogNormalEs - 1
        RiskFactorLong = LogNormalEs + 1
        # CorrectOrder
        assert RiskFactorShort > RiskFactorLong
        # Leverage todo: do we need these leverage values here?
        Short = 1 / RiskFactorShort
        Long = 1 / RiskFactorLong

        return RiskFactorLong, RiskFactorShort

    @staticmethod
    def exit_price(market):
        pass

    @staticmethod
    def open_volume(market):
        open_volume = None  # todo replace with calculation
        return open_volume

    @property
    def market_observable_price(self):
        if self.market_data["marketTradingMode"] == "TRADING_MODE_CONTINUOUS":
            market_observable = int(self.market_data["markPrice"])  #todo make sure this is the same as "settlement_mark_price"
        else:
            market_observable = int(self.market_data["indicativePrice"])
        return market_observable

    # def maintenance_for_riskiest_long(self):
    #     # this will be returned by the class object and can be used for assertions in tests
    #     # todo figure out what of the below is retrievable through API or network params
    #     riskiest_long, _ = self.get_risk_factors()
    #     buy_orders = None  # take from position record param
    #     open_volume = self.open_volume()
    #     Product = None  # todo where is this?
    #     # slippage_per_unit = None
    #     if open_volume > 0:
    #         slippage_per_unit = Product.value(self.market_observable_price) - Product.value(self.exit_price()),
    #     else:
    #         slippage_per_unit = 0
    #
    #     slippage_volume = max(open_volume, 0)
    #     quantitative_model = None
    #
    #     risk_factors_long = None  # todo where is this?
    #
    #     maintenance_margin_long_open_position = max(slippage_volume * slippage_per_unit, 0) + slippage_volume * [
    #         quantitative_model.risk_factors_long] * [Product.value(self.market_observable_price)]
    #     maintenance_margin_long_open_orders = buy_orders * [quantitative_model.risk_factors_long] * [
    #         Product.value(self.market_observable_price)]
    #
    #     if riskiest_long == 0:
    #         maintenance_margin_long = 0
    #     else:
    #         maintenance_margin_long = maintenance_margin_long_open_position + maintenance_margin_long_open_orders
    #
    #     return maintenance_margin_long
    #
    # def maintenance_for_riskiest_short(self):
    #     _, riskiest_short = self.calculate_risk_factors(self.market)
    #     sell_orders = None  # todo
    #     slippage_volume = min(self.open_volume, 0)
    #     slippage_per_unit = -1 * (Product.value(self.market_observable) - Product.value(self.exit_price))
    #     maintenance_margin_short_open_position = max(abs(slippage_volume) * slippage_per_unit, 0) + abs(slippage_volume
    #                                                                                                     ) * [
    #                                                  quantitative_model.risk_factors_short] * [
    #                                                  Product.value(self.market_observable)]
    #
    #     maintenance_margin_short_open_orders = abs(sell_orders) * [quantitative_model.risk_factors_short] * [
    #         Product.value(self.market_observable)]
    #
    #     if riskiest_short == 0:
    #         maintenance_margin_short = 0
    #     else:
    #         maintenance_margin_short = maintenance_margin_short_open_position + maintenance_margin_short_open_orders
    #
    #     return maintenance_margin_short

    @property
    def scaling_factors(self) -> dict:
        return self.market_details["tradableInstrument"]["marginCalculator"]["scalingFactors"]

    @property
    def maintenance_margin(self):
        return 100 #max(self.maintenance_for_riskiest_long(), self.maintenance_for_riskiest_short())

    @property
    def collateral_search_level(self):
        return self.maintenance_margin * float(self.scaling_factors["searchLevel"])

    @property
    def initial_level(self):
        return self.maintenance_margin * float(self.scaling_factors["initialMargin"])

    @property
    def collateral_release_level(self):
        return self.maintenance_margin * float(self.scaling_factors["collateralRelease"])

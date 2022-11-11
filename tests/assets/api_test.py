import grpc
from google.protobuf.empty_pb2 import Empty
import json
import pytest
from google.protobuf.json_format import MessageToDict
from modules import exceptionHandler
from modules.apiMod.apiMod import get_api
import logging

from modules.govMod import governMod
from modules.marketTrad import marketsTrading

api = get_api()


@pytest.fixture(autouse=True, scope='module')
def setup(context):
    marketsTrading.traders(context, count=5, deposit=True, trader_type='traders')
    governMod.market(context, reset=True)


@pytest.mark.full
def test_Markets(context):
    """
    Gets all the markets and checks that
    data structure is as expected.
    """
    logging.info("Step1. Get list of all Markets")
    markets = marketsTrading.list_markets()['markets']['edges']

    logging.info("Step2. Iterate through the Markets and validate" "data structure")
    for each in markets:
        market = each['node']
        assert "id" in market
        assert "tradableInstrument" in market
        assert "instrument" in market["tradableInstrument"]
        assert "id" in market["tradableInstrument"]["instrument"]
        assert "code" in market["tradableInstrument"]["instrument"]
        assert "name" in market["tradableInstrument"]["instrument"]
        assert "metadata" in market["tradableInstrument"]["instrument"]
        assert "future" in market["tradableInstrument"]["instrument"]
        assert (
                "settlementAsset"
                in market["tradableInstrument"]["instrument"]["future"]
        )
        assert (
                "dataSourceSpecForSettlementData"
                in market["tradableInstrument"]["instrument"]["future"]
        )
        assert (
                "dataSourceSpecForTradingTermination"
                in market["tradableInstrument"]["instrument"]["future"]
        )
        assert (
                "id"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForSettlementData"
                ]
        )
        assert (
                "signers"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForSettlementData"
                ]['data']['external']['oracle']
        )
        assert (
                "filters"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForSettlementData"
                ]['data']['external']['oracle']
        )
        assert (
                "conditions"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForSettlementData"
                ]["data"]['external']['oracle']["filters"][0]
        )
        assert (
                "key"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForSettlementData"
                ]["data"]['external']['oracle']["filters"][0]
        )

        assert (
                "id"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForTradingTermination"
                ]
        )
        assert (
                "signers"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForTradingTermination"
                ]["data"]['external']['oracle']
        )
        assert (
                "filters"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForTradingTermination"
                ]["data"]['external']['oracle']
        )
        assert (
                "conditions"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForTradingTermination"
                ]["data"]['external']['oracle']["filters"][0]
        )
        assert (
                "key"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecForTradingTermination"
                ]["data"]['external']['oracle']["filters"][0]
        )
        assert (
                "dataSourceSpecBinding"
                in market["tradableInstrument"]["instrument"]["future"]
        )
        assert (
                "settlementDataProperty"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecBinding"
                ]
        )
        assert (
                "tradingTerminationProperty"
                in market["tradableInstrument"]["instrument"]["future"][
                    "dataSourceSpecBinding"
                ]
        )
        assert "marginCalculator" in market["tradableInstrument"]
        assert (
                "scalingFactors"
                in market["tradableInstrument"]["marginCalculator"]
        )
        assert (
                "searchLevel"
                in market["tradableInstrument"]["marginCalculator"][
                    "scalingFactors"
                ]
        )
        assert (
                int(
                    market["tradableInstrument"]["marginCalculator"][
                        "scalingFactors"
                    ]["initialMargin"]
                )
                > 0
        )
        assert (
                int(
                    market["tradableInstrument"]["marginCalculator"][
                        "scalingFactors"
                    ]["collateralRelease"]
                )
                > 0
        )
        assert "logNormalRiskModel" in market["tradableInstrument"]
        assert (
                "riskAversionParameter"
                in market["tradableInstrument"]["logNormalRiskModel"]
        )
        assert (
                "tau" in market["tradableInstrument"]["logNormalRiskModel"]
        )
        assert (
                "params"
                in market["tradableInstrument"]["logNormalRiskModel"]
        )
        assert "decimalPlaces" in market
        assert "fees" in market
        assert "factors" in market["fees"]
        assert "makerFee" in market["fees"]["factors"]
        assert "infrastructureFee" in market["fees"]["factors"]
        assert "liquidityFee" in market["fees"]["factors"]

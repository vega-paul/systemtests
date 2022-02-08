import grpc
from google.protobuf.empty_pb2 import Empty
import json
import pytest
from google.protobuf.json_format import MessageToJson
from modules import grpc_stub_trd_data, exceptionHandler
import logging
from managers import layer

prep_data = layer.Prep_data()


@pytest.fixture(autouse=True, scope='module')
def setup(context):
    prep_data.traders(context, count=5, deposit=True, trader_type='traders')
    prep_data.market(context, reset=True)
    return


@pytest.mark.smoke
@pytest.mark.full
def test_Markets(context):

    """
    Gets all the markets and checks that
    data structure is as expected.
    """

    logging.info("Step1. Get list of all Markets")
    try:
        response = grpc_stub_trd_data().Markets(Empty())
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e
    if response:
        jsons = json.loads(MessageToJson(response, including_default_value_fields=True))
        logging.info(
            "Step2. Iterate through the Markets and validate" "data structure"
        )
        for i in range(0, len(jsons["markets"])):
            assert "id" in jsons["markets"][i]
            assert "tradableInstrument" in jsons["markets"][i]
            assert "instrument" in jsons["markets"][i]["tradableInstrument"]
            assert "id" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            assert "code" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            assert "name" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            assert "metadata" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            assert "future" in jsons["markets"][i]["tradableInstrument"]["instrument"]
            assert (
                    "maturity"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                    "settlementAsset"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                    "oracleSpecForSettlementPrice"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                    "oracleSpecForTradingTermination"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                    "id"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForSettlementPrice"
                    ]
            )
            assert (
                    "pubKeys"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForSettlementPrice"
                    ]
            )
            assert (
                    "filters"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForSettlementPrice"
                    ]
            )
            assert (
                    "conditions"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForSettlementPrice"
                    ]["filters"][0]
            )
            assert (
                    "key"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForSettlementPrice"
                    ]["filters"][0]
            )

            assert (
                    "id"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForTradingTermination"
                    ]
            )
            assert (
                    "pubKeys"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForTradingTermination"
                    ]
            )
            assert (
                    "filters"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForTradingTermination"
                    ]
            )
            assert (
                    "conditions"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForTradingTermination"
                    ]["filters"][0]
            )
            assert (
                    "key"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecForTradingTermination"
                    ]["filters"][0]
            )
            assert (
                    "oracleSpecBinding"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"]
            )
            assert (
                    "settlementPriceProperty"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecBinding"
                    ]
            )
            assert (
                    "tradingTerminationProperty"
                    in jsons["markets"][i]["tradableInstrument"]["instrument"]["future"][
                        "oracleSpecBinding"
                    ]
            )
            assert "marginCalculator" in jsons["markets"][i]["tradableInstrument"]
            assert (
                    "scalingFactors"
                    in jsons["markets"][i]["tradableInstrument"]["marginCalculator"]
            )
            assert (
                    "searchLevel"
                    in jsons["markets"][i]["tradableInstrument"]["marginCalculator"][
                        "scalingFactors"
                    ]
            )
            assert (
                    int(
                        jsons["markets"][i]["tradableInstrument"]["marginCalculator"][
                            "scalingFactors"
                        ]["initialMargin"]
                    )
                    > 0
            )
            assert (
                    int(
                        jsons["markets"][i]["tradableInstrument"]["marginCalculator"][
                            "scalingFactors"
                        ]["collateralRelease"]
                    )
                    > 0
            )
            assert "logNormalRiskModel" in jsons["markets"][i]["tradableInstrument"]
            assert (
                    "riskAversionParameter"
                    in jsons["markets"][i]["tradableInstrument"]["logNormalRiskModel"]
            )
            assert (
                    "tau" in jsons["markets"][i]["tradableInstrument"]["logNormalRiskModel"]
            )
            assert (
                    "params"
                    in jsons["markets"][i]["tradableInstrument"]["logNormalRiskModel"]
            )
            assert "decimalPlaces" in jsons["markets"][i]
            assert "fees" in jsons["markets"][i]
            assert "factors" in jsons["markets"][i]["fees"]
            assert "makerFee" in jsons["markets"][i]["fees"]["factors"]
            assert "infrastructureFee" in jsons["markets"][i]["fees"]["factors"]
            assert "liquidityFee" in jsons["markets"][i]["fees"]["factors"]
            assert "tickSize" in jsons["markets"][i]["continuous"]

    else:
        assert False, "No response for Markets()"